"""Reads PDFs and photos with homr, a music-recognition AI that runs on this computer."""
import copy
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import traceback
from pathlib import Path

import pypdfium2
from lxml import etree
from PIL import Image, ImageOps

from . import importer, placer, repair, rules

Image.MAX_IMAGE_PIXELS = 80_000_000
MAX_PAGES = 30
PAGE_TIMEOUT = 900


def make_pages(src, folder):
    """Turn the uploaded file into page-1.png, page-2.png ..."""
    if src.suffix.lower() == ".pdf":
        try:
            pdf = pypdfium2.PdfDocument(str(src))
        except Exception as e:
            raise importer.ImportError_("This PDF can't be opened. It may be locked or damaged.") from e
        if len(pdf) > MAX_PAGES:
            raise importer.ImportError_(f"This PDF has {len(pdf)} pages. The limit is {MAX_PAGES}; split it first.")
        out = []
        for i in range(len(pdf)):
            page = pdf[i]
            scale = min(300 / 72, 3600 / max(page.get_size()))
            out.append(folder / f"page-{i + 1}.png")
            page.render(scale=scale).to_pil().convert("RGB").save(out[-1])
        return out
    if src.suffix.lower() in (".heic", ".heif"):           # iPhone photos
        png = folder / "converted.png"
        done = subprocess.run(["/usr/bin/sips", "-s", "format", "png", str(src), "--out", str(png)], capture_output=True)
        if done.returncode:
            raise importer.ImportError_("This iPhone photo couldn't be converted. Export it as JPEG and try again.")
        src = png
    try:
        im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    except Exception as e:
        raise importer.ImportError_("This picture can't be opened.") from e
    im.thumbnail((4000, 4000))
    out = folder / "page-1.png"
    im.save(out)
    return [out]


def read_page(png):
    """Run the AI on one page. Returns the MusicXML root or None if it found no music."""
    log = png.with_suffix(".log")
    with open(log, "w") as f:
        try:
            subprocess.run([sys.executable, "-c", "from homr.main import main; main()", "--no-title", str(png)], stdout=f, stderr=subprocess.STDOUT,
                           timeout=PAGE_TIMEOUT, env={**os.environ, "OMP_NUM_THREADS": "4"})
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return None
    xml = png.with_suffix(".musicxml")
    for junk in png.parent.glob(png.stem + "_teaser*"):
        junk.unlink()
    return importer.parse(xml.read_bytes()) if xml.exists() else None


def cross_check(root, png):
    """Two more readings of the page vote with the first, bar by bar. See second.py."""
    from . import second
    others = []
    for name in second.VIEWS:
        try:
            others.append(second.read(png, name))
        except Exception as e:                        # a failed extra reading must never spoil the first
            print("extra reading failed:", repr(e))
    second.prepare(root)
    for o in others:
        if o is not None:
            second.prepare(o)
    return second.vote(root, others)


def look_at_page(png):
    """Find noteheads, bar lines and words. Runs apart so its memory is freed afterwards."""
    out = png.with_suffix(".places.json")
    if not out.exists():
        try:
            subprocess.run([sys.executable, "-m", "reader.locator", str(png), str(out)], timeout=PAGE_TIMEOUT,
                           cwd=Path(__file__).parent.parent, capture_output=True,
                           env={**os.environ, "OMP_NUM_THREADS": "4"})
        except subprocess.TimeoutExpired:
            return None
    try:
        return json.loads(out.read_text())
    except (OSError, ValueError):
        return None


def finish_page(root, png, number):
    """Mend the timing, then tie the notes to the printed page."""
    repair.repair(root)
    repair.tidy(root)
    places = look_at_page(png)
    if not places:
        return []
    placer.place(root, places, png, number)
    placer.drop_ghosts(root, places)
    placer.octave_lines(root, places, png, number)
    return placer.words(root, places, number)


def advice(root, found):
    """What the user should know about a scanned piece, in plain words."""
    text = "Read from your page by AI, so trust the page over the bubbles. "
    doubt = len(root.findall(".//note[@doubt]"))
    if doubt:
        text += f"{doubt} notes could not be matched to a printed note, so check them: they have dashed bubbles. "
    if found:
        text += "Also read: " + ", ".join(f"“{w}”" for w in found[:8]) + ". "
    if root.find(".//sound[@tempo]") is None:
        text += "No tempo was found, so it plays at 100. "
    if root.find(".//sound[@dalsegno]") is not None and root.find(".//sound[@segno]") is None:
        text += "It has a D.S., but the segno sign (a fancy S) can't be read: open Fix notes, click its bar and choose Segno. "
    return text


def same(a, b):
    return a is not None and b is not None and etree.tostring(a, method="c14n") == etree.tostring(b, method="c14n")


def join(pages):
    """Glue the pages into one score, dropping the clefs and keys repeated at each page top."""
    root = copy.deepcopy(pages[0])
    parts = root.findall("part")
    for page in pages[1:]:
        more = page.findall("part")
        bars = max((len(p.findall("measure")) for p in more), default=0)
        for i, part in enumerate(parts):
            src = more[i].findall("measure") if i < len(more) else []
            for k in range(bars):
                m = copy.deepcopy(src[k]) if k < len(src) else etree.Element("measure")
                if k == 0:
                    for old in m.findall("print"):
                        m.remove(old)
                    m.insert(0, etree.Element("print", {"new-system": "yes"}))
                part.append(m)
    for part in parts:
        state = {}
        for k, m in enumerate(part.findall("measure")):
            m.set("number", str(k + 1))
            for at in m.findall("attributes"):
                for el in list(at):
                    key = (el.tag, el.get("number") or "1")
                    if el.tag in ("key", "time", "clef", "staves", "part-symbol"):
                        if same(state.get(key), el):
                            at.remove(el)
                        else:
                            state[key] = copy.deepcopy(el)
                if not len(at):
                    m.remove(at)
    for img in root.xpath("//comment()"):
        img.getparent().remove(img)
    return root


def regroup(root, count):
    """Separate staves that were read as one long line: every `count` lines play together."""
    parts = root.findall("part")
    if len(parts) != 1 or not 2 <= count <= 8:
        raise importer.ImportError_("Only music that was read as a single line can be regrouped.")
    lines, state = [], {}
    for m in parts[0].findall("measure"):
        if not lines or any(p.get("new-system") == "yes" for p in m.findall("print")):
            lines.append([])
        here = {}
        for at in m.findall("attributes"):
            for el in at:
                if el.tag in ("divisions", "key", "time", "clef"):
                    here[el.tag] = copy.deepcopy(el)
        if not lines[-1]:                        # each line carries its own clef, key and time
            state.update(here)
            for at in m.findall("attributes"):
                m.remove(at)
            at = etree.Element("attributes")
            at.extend([copy.deepcopy(state[t]) for t in ("divisions", "key", "time", "clef") if t in state])
            m.insert(0, at)
        state.update(here)
        lines[-1].append(m)
    if len(lines) % count:
        raise importer.ImportError_(f"{len(lines)} lines were found on the page, which can't be shared equally between {count} parts.")
    for g in range(0, len(lines), count):
        if len({len(x) for x in lines[g:g + count]}) > 1:
            raise importer.ImportError_("Those lines have different numbers of bars, so they don't seem to belong together.")
    plist = root.find("part-list")
    plist.clear()
    root.remove(parts[0])
    for j in range(count):
        sp = etree.SubElement(plist, "score-part", id=f"P{j + 1}")
        etree.SubElement(sp, "part-name").text = f"Part {j + 1}"
        part, seen, k = etree.SubElement(root, "part", id=f"P{j + 1}"), {}, 0
        for line in lines[j::count]:
            for m in line:
                k += 1
                m.set("number", str(k))
                part.append(m)
                for at in m.findall("attributes"):
                    for el in list(at):
                        if el.tag != "divisions" and same(seen.get(el.tag), el):
                            at.remove(el)
                        else:
                            seen[el.tag] = copy.deepcopy(el)
    return importer.normalise(root)


def neutral_names(root):
    """homr calls every single staff a singing voice. Start from a piano sound instead."""
    for k, sp in enumerate(root.findall("part-list/score-part")):
        if sp.findtext("part-name") == "Voice":
            for el in list(sp):
                sp.remove(el)
            etree.SubElement(sp, "part-name").text = f"Part {k + 1}"


class Worker:
    """Scans one upload at a time in the background so the page stays responsive."""

    def __init__(self, library):
        self.library, self.jobs = library, queue.Queue()
        threading.Thread(target=self.run, daemon=True).start()

    def add(self, pid):
        self.jobs.put(pid)

    def add_upgrades(self):
        for meta in self.library.all():
            if meta.get("scanned") and meta["status"] == "ready" and not meta.get("placed"):
                self.library.update(meta["id"], upgrading=True)
                self.jobs.put(meta["id"])

    def run(self):
        while True:
            pid = self.jobs.get()
            try:
                meta = self.library.meta(pid)
                if meta["status"] == "ready" and meta.get("checking"):
                    self.check(pid)
                elif meta["status"] == "ready":
                    self.upgrade(pid)
                else:
                    self.scan(pid)
            except importer.ImportError_ as e:
                self.library.update(pid, status="failed", error=str(e))
            except KeyError:
                pass                                    # removed while waiting
            except Exception as e:
                traceback.print_exc()
                meta = self.library.meta(pid)
                if meta.get("upgrading") or meta.get("checking"):
                    self.library.update(pid, upgrading=False, checking=False)   # still playable as it was
                    continue
                self.library.update(pid, status="failed", error="Something went wrong while reading this page.")

    def scan(self, pid):
        folder = self.library.folder(pid)
        src = next(folder.glob("source.*"))
        pages = make_pages(src, folder)
        self.library.update(pid, status="reading", page=0, pages=len(pages))
        good, missed, found = [], [], []
        for i, png in enumerate(pages):
            if not folder.exists():
                return                          # deleted while waiting
            self.library.update(pid, page=i + 1, stage="reading")
            root = read_page(png)
            if root is not None and root.find(".//note") is not None:
                self.library.update(pid, stage="checking")
                cross_check(root, png)
                found += finish_page(root, png, i + 1)
                good.append(root)
            else:
                missed.append(i + 1)
        if not good:
            raise importer.ImportError_("No music was found. Try a flatter, brighter, closer photo, or a PDF.")
        root = importer.normalise(join(good))
        neutral_names(root)
        rules.apply(root)
        self.library.save_score(pid, root)
        note = advice(root, found)
        if missed:
            note += f"Page {', '.join(map(str, missed))} had no readable music and was skipped."
        self.library.update(pid, status="ready", scanned=True, notice=note, placed=True, checked=True)

    def check(self, pid):
        """Read a finished piece again and vote, without touching any bar the player has corrected."""
        from . import second
        folder, pages = self.library.folder(pid), []
        files = sorted((x for x in folder.glob("page-*.musicxml") if ".view-" not in x.name), key=lambda p: int(p.stem.split("-")[1]))
        for k, xml in enumerate(files):
            self.library.update(pid, page=k + 1, pages=len(files))
            root = importer.parse(xml.read_bytes())
            if root.find(".//note") is None:
                continue
            before = copy.deepcopy(root)
            second.prepare(before)
            finish_page(before, xml.with_suffix(".png"), int(xml.stem.split("-")[1]))
            cross_check(root, xml.with_suffix(".png"))
            finish_page(root, xml.with_suffix(".png"), int(xml.stem.split("-")[1]))
            pages.append((before, root))
        if not pages:
            return self.library.update(pid, checking=False)
        old, new = join([a for a, _ in pages]), join([b for _, b in pages])
        mine = importer.parse(self.library.score(pid))
        repair.tidy(old)
        facts_old, facts_new, facts_mine = second.bars(old), second.bars(new), second.bars(mine)
        changed, kept = [], 0
        for pi, part in enumerate(mine.findall("part")):
            if pi >= len(facts_new):
                break
            src = new.findall("part")[pi].findall("measure")
            for b, m in enumerate(part.findall("measure")):
                if b >= len(src) or b >= len(facts_old[pi]):
                    break
                split = any(n.get("hint") for n in src[b].findall("note"))
                for n in m.findall("note"):
                    n.attrib.pop("hint", None)
                    if split:
                        n.set("hint", "split")
                if not any(n.get("ai") == "vote" for n in src[b].findall("note")):
                    continue
                a, c, d = second.soft(facts_old[pi][b]), second.soft(facts_new[pi][b]), second.soft(facts_mine[pi][b])
                if d == c:
                    continue
                if d != a:
                    kept += 1                          # the player has edited this bar: theirs wins
                    continue
                div_a = next((float(x.text) for x in part.iter("divisions")), 1.0)
                div_b = next((float(x.text) for x in new.findall("part")[pi].iter("divisions")), 1.0)
                fresh = [copy.deepcopy(n) for n in src[b] if n.tag in ("note", "backup", "forward")]
                scaled = [(x, float(x.text) * div_a / div_b) for n in fresh for x in ([n.find("duration")] if n.find("duration") is not None else [])]
                if any(abs(v - round(v)) > 1e-6 for _, v in scaled):
                    continue
                for x, v in scaled:
                    x.text = str(int(round(v)))
                at = next((i for i, n in enumerate(m) if n.tag in ("note", "backup", "forward")), len(m))
                for n in [n for n in m if n.tag in ("note", "backup", "forward")]:
                    m.remove(n)
                for i, n in enumerate(fresh):
                    m.insert(at + i, n)
                changed.append(b)
        fixed = rules.apply(mine)
        repair.tidy(mine)
        importer.normalise(mine)
        for part in mine.findall("part"):
            for m in part.findall("measure"):
                importer.autobeam(mine, m)
                importer.accidentals(mine, m)
        self.library.push_undo(pid)
        self.library.save_score(pid, mine)
        self.library.update(pid, checking=False, checked=True,
                            report={"bars": sorted(set(changed)), "rules": len(fixed), "kept": kept})

    def upgrade(self, pid):
        """Pieces scanned before the original-page view existed: add positions and mend the timing."""
        folder, good, found = self.library.folder(pid), [], []
        for xml in sorted((x for x in folder.glob("page-*.musicxml") if ".view-" not in x.name), key=lambda p: int(p.stem.split("-")[1])):
            number = int(xml.stem.split("-")[1])
            root = importer.parse(xml.read_bytes())
            if root.find(".//note") is None:
                continue
            found += finish_page(root, xml.with_suffix(".png"), number)
            good.append(root)
        if not good:
            return
        new = importer.normalise(join(good))
        neutral_names(new)
        if any((folder / "undo").glob("*.musicxml")):       # corrected by hand: keep every correction
            mine = importer.parse(self.library.score(pid))
            repair.repair(mine)
            lend_positions(new, mine)
            new = importer.normalise(mine)
        shutil.copy(folder / "score.musicxml", folder / "score.before-upgrade.musicxml")
        self.library.save_score(pid, new)
        self.library.update(pid, notice=advice(new, found), placed=True, upgrading=False)


def lend_positions(source, target):
    def key(n):
        p = n.find("pitch")
        return (n.findtext("staff"), p.findtext("step") + p.findtext("octave") if p is not None else "rest")
    for a, b in zip(source.findall("part"), target.findall("part")):
        for ma, mb in zip(a.findall("measure"), b.findall("measure")):
            if ma.get("box"):
                mb.set("box", ma.get("box"))
            pool = {}
            for n in ma.findall("note"):
                if n.get("at"):
                    pool.setdefault(key(n), []).append(n.get("at"))
            for n in mb.findall("note"):
                if pool.get(key(n)):
                    n.set("at", pool[key(n)].pop(0))
