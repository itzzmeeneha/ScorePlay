"""
Second and third opinions: the page is read again, slightly resized, tilted and cleaned,
and the readings vote bar by bar. Where they disagree, the bar is worth checking.
"""
import copy
import re
from collections import Counter

import cv2
import numpy as np

from . import importer, repair, rules, scanner

VIEWS = {"b": (.86, .35, True), "c": (1.12, -.3, False)}      # size, tilt in degrees, flatten the background


def view(png, name):
    """Make one altered copy of the page. Returns (path, matrix back to the original)."""
    size, tilt, flat = VIEWS[name]
    out = png.with_name(f"{png.stem}.view-{name}.png")
    im = cv2.imread(str(png))
    if flat:
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32)
        back = cv2.GaussianBlur(cv2.dilate(g, np.ones((25, 25))), (0, 0), 25)
        g = np.clip(g / np.maximum(back, 1) * 255, 0, 255)
        im = cv2.cvtColor(np.clip((g - 128) * 1.15 + 138, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
    else:
        im = cv2.addWeighted(im, 1.5, cv2.GaussianBlur(im, (0, 0), 2), -.5, 0)
    h, w = im.shape[:2]
    W, H = int(w * size), int(h * size)
    m = cv2.getRotationMatrix2D((w / 2, h / 2), tilt, size)
    m[:, 2] += [(W - w) / 2, (H - h) / 2]
    cv2.imwrite(str(out), cv2.warpAffine(im, m, (W, H), flags=cv2.INTER_AREA if size < 1 else cv2.INTER_CUBIC, borderValue=(255, 255, 255)))
    return out, cv2.invertAffineTransform(m)


def read(png, name):
    """One more reading of the page, with positions moved back onto the original."""
    path, back = view(png, name)
    xml = path.with_suffix(".musicxml")
    root = importer.parse(xml.read_bytes()) if xml.exists() else scanner.read_page(path)
    path.unlink(missing_ok=True)
    if root is None or root.find(".//note") is None:
        return None
    for c in root.xpath("//comment()"):
        hit = re.search(r"imgpos:\s*(-?\d+),\s*(-?\d+)", c.text or "")
        if hit:
            x, y = back @ np.array([float(hit[1]), float(hit[2]), 1.0])
            c.text = f" imgpos: {x:.0f}, {y:.0f} "
    return root


def prepare(root):
    """Bring a reading to a comparable state: right bar lengths, then the safe notation rules."""
    repair.repair(root)
    rules.apply(root)
    return root


def bars(root):
    """content[part][bar] = the notes of the bar as comparable facts"""
    out = []
    for part in root.findall("part"):
        div, rows = 1.0, []
        for m in part.findall("measure"):
            for a in m.findall("attributes/divisions"):
                div = float(a.text)
            facts = Counter()
            for els, start, length in repair.timeline(m, div)[0]:
                for e in els:
                    p = rules.pitch_of(e)
                    if p:
                        facts[(e.findtext("staff") or "1", round(start, 2), round(length, 2), p, e.find("grace") is not None)] += 1
            rows.append(facts)
        out.append(rows)
    return out


def soft(facts):
    """Only when and which pitch: lengths and voices are judged separately."""
    return Counter((s, t, p, g) for (s, t, d, p, g), n in facts.items() for _ in range(n))


def vote(first, others):
    """Change `first` where the other readings agree with each other against it. Returns statistics."""
    readings = [first] + [o for o in others if o is not None]
    facts = [bars(r) for r in readings]
    shape = [[len(p) for p in f] for f in facts]
    stats = {"changed": [], "split": [], "used": len(readings)}
    use = [k for k in range(len(readings)) if shape[k] == shape[0]]
    if len(use) < 2:
        return stats
    divs = []
    for r in readings:
        divs.append([next((float(d.text) for d in p.iter("divisions")), 1.0) for p in r.findall("part")])
    for pi, part in enumerate(first.findall("part")):
        ms = [readings[k].findall("part")[pi].findall("measure") for k in use]
        for b in range(shape[0][pi]):
            seen = [soft(facts[k][pi][b]) for k in use]
            if all(s == seen[0] for s in seen):
                continue
            agree = [sum(s == t for t in seen) for s in seen]
            best = max(range(len(use)), key=lambda i: (agree[i], -i))
            if agree[0] >= 2:
                continue                               # somebody else read the same: keep ours
            if agree[best] >= 2 and best != 0:
                mine, new = ms[0][b], copy.deepcopy(ms[best][b])
                ratio = divs[use[0]][pi] / divs[use[best]][pi]
                for el in list(new):
                    if el.tag in ("attributes", "print", "direction", "barline"):
                        new.remove(el)
                whole = True
                for d in new.iter("duration"):
                    v = float(d.text) * ratio
                    whole &= abs(v - round(v)) < 1e-6
                    d.text = str(int(round(v)))
                if not whole:
                    stats["split"].append((pi, b))
                    continue
                head = [e for e in mine if e.tag in ("attributes", "print", "direction") or e.tag == "barline" and e.get("location") == "left"]
                tail = [e for e in mine if e.tag == "barline" and e.get("location") != "left"]
                keep = dict(mine.attrib)
                for el in list(mine):
                    mine.remove(el)
                mine.extend(head + list(new) + tail)
                mine.attrib.update(keep)
                for n in mine.findall("note"):
                    n.set("ai", "vote")
                stats["changed"].append((pi, b))
            else:
                stats["split"].append((pi, b))
                for n in ms[0][b].findall("note"):
                    n.set("hint", "split")
    return stats
