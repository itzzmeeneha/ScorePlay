"""
Everything the page can ask for, apart from scanning. Used twice: by app.py on your own computer,
and by the public website, where this same Python runs inside the visitor's browser (see web/).
"""
import json
import re
import time
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import ask, editor, examples, importer, ondevice, tutor
from .library import LOCK
from .performer import perform

WEB_LIMIT = 15 * 1024 * 1024


class Service:
    def __init__(self, library):
        self.library = library

    def pieces(self):
        return sorted(self.library.all(), key=lambda m: not m.get("public"))      # the owner's pieces first

    def add_music(self, filename, data):
        """A MusicXML or MIDI file. Returns the new piece's details."""
        title = re.sub(r"[_\-]+", " ", Path(filename).stem).strip()[:80] or "Untitled"
        root, exact = importer.load(filename, data)
        perform(importer.dump(root), None, exact)            # make sure it plays before keeping it
        pid = self.library.new(title)
        self.library.save_score(pid, root, exact)
        return self.library.meta(pid)

    def piece(self, pid, opened=False, sizes=None):
        lib = self.library
        meta = lib.meta(pid)
        if meta["status"] != "ready":
            return {"meta": meta}
        xml = lib.score(pid)
        scanned = meta.get("scanned", False)
        pages = len([x for x in lib.folder(pid).glob("page-*.png") if ".view-" not in x.name])
        show = perform(xml, meta["instruments"], lib.exact(pid), scanned)
        if opened:
            lib.update(pid, opened=time.time())
        root = importer.parse(xml)
        layout = importer.layout(root)
        if layout:
            layout["pages"] = sizes(pid, pages) if sizes else meta.get("page_sizes", [])
            pages = len(layout["pages"])
        notes = {n.get("id"): (n.get("ai"), n.get("hint")) for n in root.iter("note") if n.get("ai") or n.get("hint")}
        return {"theory": tutor.explain(root, meta["instruments"], scanned), "marks": notes, "meta": meta,
                "xml": importer.plain(root).decode(), "show": show, "pages": pages, "layout": layout,
                "can_undo": any((lib.folder(pid) / "undo").glob("*.musicxml"))}

    def change(self, pid, body):
        meta, new = self.library.meta(pid), {}
        if isinstance(body.get("title"), str) and body["title"].strip():
            new["title"] = body["title"].strip()[:120]
        if isinstance(body.get("composer"), str):
            new["composer"] = body["composer"].strip()[:80]
        if isinstance(body.get("tricky"), list):
            new["tricky"] = sorted({int(x) for x in body["tricky"]})[:500]
        if isinstance(body.get("instruments"), dict):
            new["instruments"] = {str(k): max(-1, min(127, int(v))) for k, v in body["instruments"].items()}
        if body.get("add_minutes"):
            new["minutes"] = round(meta.get("minutes", 0) + min(30, max(0, float(body["add_minutes"]))), 2)
        self.library.update(pid, **new)
        return self.library.meta(pid)

    def edit(self, pid, op):
        lib = self.library
        with LOCK:
            root = importer.parse(lib.score(pid))
            target = op.get("id")
            for n in root.iter("note"):
                n.set("was", n.get("id") or "")
            hit = root.xpath("//note[@id=$i]", i=str(target)) if target else []
            bar = hit[0].getparent() if hit else None
            editor.apply(root, op)
            if bar is not None:
                importer.autobeam(root, bar)
                importer.accidentals(root, bar)
            importer.normalise(root)
            names = {n.attrib.pop("was", ""): n.get("id") for n in root.iter("note")}
            exact = lib.exact(pid)
            if exact:                                       # notes were renumbered: follow them
                drums = {names[k]: v for k, v in exact.pop("drums", {}).items() if k in names and k != target}
                exact = {names[k]: v for k, v in exact.items() if k in names and k != target} | {"drums": drums}
            lib.push_undo(pid)
            (lib.folder(pid) / "score.musicxml").write_bytes(importer.dump(root))
            if exact:
                (lib.folder(pid) / "exact.json").write_text(json.dumps(exact))
        return {"ok": True, "id": names.get(target)}

    def undo(self, pid):
        with LOCK:
            return {"ok": self.library.undo(pid)}

    def looks_right(self, pid, op):
        """The player has compared a note or bar with the page and it is right: stop flagging it."""
        with LOCK:
            root = importer.parse(self.library.score(pid))
            for part in root.findall("part"):
                for i, m in enumerate(part.findall("measure")):
                    for n in m.findall("note"):
                        if n.get("id") == op.get("id") or i == op.get("m"):
                            n.attrib.pop("doubt", None)
                            n.attrib.pop("hint", None)
            (self.library.folder(pid) / "score.musicxml").write_bytes(importer.dump(root))
        return {"ok": True}

    def download(self, pid):
        """(file name, MusicXML bytes)"""
        name = re.sub(r"[^A-Za-z0-9 ]+", "", self.library.meta(pid)["title"]).strip() or "score"
        return name + ".musicxml", importer.plain(importer.parse(self.library.score(pid)))

    def all_examples(self):
        return [{"name": k, "sign": v[0], "text": v[1]} for k, v in examples.E.items()]

    def question(self, body):
        root = meta = None
        if body.get("piece"):
            meta = self.library.meta(body["piece"])
            root = importer.parse(self.library.score(body["piece"]))
        bar = body.get("bar") if isinstance(body.get("bar"), int) else 0
        history = [h for h in body.get("history", []) if isinstance(h, dict)][-3:]
        return ask.answer(str(body.get("q", "")), root, meta, max(0, bar), history)

    def sync_public(self, index):
        """Website: put the owner's published pieces on this visitor's shelf, and take away withdrawn ones."""
        lib, now = self.library, {}
        for p in index:
            now[p["id"]] = p
        for meta in lib.all():
            if meta.get("public") and (meta["id"] not in now or now[meta["id"]]["version"] != meta.get("version")):
                lib.delete(meta["id"])
        have = {m["id"] for m in lib.all()}
        for pid, p in now.items():
            if pid not in have:
                lib.folder(pid).mkdir()
                lib._write(pid, {"opened": 0, "minutes": 0, "tricky": [], "composer": "", "instruments": {}, **p})

    def needs_score(self, pid):
        """Website: has this published piece not been fetched yet?"""
        try:
            return bool(self.library.meta(pid).get("public")) and not (self.library.folder(pid) / "score.musicxml").exists()
        except KeyError:
            return False

    def put_score(self, pid, xml, exact):
        (self.library.folder(pid) / "score.musicxml").write_bytes(xml)
        (self.library.folder(pid) / "exact.json").write_text(exact)

    def add_samples(self, folder):
        """First start: put a few pieces on the shelf so there is something to play."""
        done = self.library.base / ".samples"
        if done.exists():
            return
        for f in sorted(Path(folder).glob("*.musicxml")):
            root, exact = importer.load(f.name, f.read_bytes())
            pid = self.library.new(f.stem, sample=True)
            self.library.save_score(pid, root, exact)
        done.touch()

    # ---------------------------------------------------------- the website's front door
    def web(self, method, url, body=None, filename=None, data=None):
        """Answer one request the way the Flask app would. Returns (status, reply)."""
        parts = urlsplit(url)
        path = [unquote(p) for p in parts.path.strip("/").split("/")]
        body = body or {}
        try:
            if path[:2] == ["api", "pieces"]:
                if len(path) == 2:
                    if method == "GET":
                        return 200, self.pieces()
                    if not filename or data is None:
                        return 400, {"error": "No file arrived."}
                    if len(data) > WEB_LIMIT:
                        return 413, {"error": "That file is larger than 15 MB."}
                    if Path(filename).suffix.lower() in (".pdf", ".png", ".jpg", ".jpeg", ".heic", ".heif", ".webp", ".bmp", ".tif", ".tiff"):
                        return 400, {"error": "Reading PDFs and photos needs the free downloadable app. Here you can open MusicXML or MIDI."}
                    return 200, self.add_music(filename, data)
                pid, act = path[2], path[3] if len(path) > 3 else None
                if act is None:
                    if method == "GET":
                        return 200, self.piece(pid, "open" in parse_qs(parts.query))
                    if method == "PATCH":
                        return 200, self.change(pid, body)
                    if method == "DELETE":
                        self.library.delete(pid)
                        return 200, {"ok": True}
                if act == "edit":
                    return 200, self.edit(pid, body)
                if act == "undo":
                    return 200, self.undo(pid)
                if act == "looksright":
                    return 200, self.looks_right(pid, body)
                if act == "download":
                    name, xml = self.download(pid)
                    return 200, {"name": name, "xml": xml.decode()}
            if path == ["api", "examples"]:
                return 200, self.all_examples()
            if path[:2] == ["api", "examples"]:
                found = examples.example(path[2])
                return (200, found) if found else (404, {"error": "There is no example for that."})
            if path == ["api", "ask"]:
                return 200, ({"state": ondevice.state()} if method == "GET" else self.question(body))
        except KeyError:
            return 404, {"error": "That piece isn't in your library."}
        except (importer.ImportError_, editor.EditError) as e:
            return 400, {"error": str(e)}
        except ImportError:
            return 400, {"error": "That needs the downloadable app."}
        except Exception as e:
            print("failed:", repr(e))
            return 500, {"error": "Something went wrong with that."}
        return 404, {"error": "Not found."}
