"""
Ties every note to its printed notehead, and every bar to its box on the original page.

The AI gives a rough position for each note; the locator gives exact noteheads. We
line the two up staff by staff, like matching two spellings of the same sentence.
Results are stored in the score:  <note at="page,x,y">  <measure box="page,x0,y0,x1,y1">
"""
import re
from statistics import median

import cv2
import numpy as np
from lxml import etree

from .locator import line_at
from .repair import timeline

STEPS = "CDEFGAB"
CLEF_REF = {"G": 32, "F": 24, "C": 28}


def unit_of(staff):
    return median((g[5] - g[1]) / 4 for g in staff["grid"])


def rough(note):
    for c in note.xpath("./comment()"):
        hit = re.search(r"imgpos:\s*(-?\d+),\s*(-?\d+)", c.text or "")
        if hit:
            return float(hit[1]), float(hit[2])
    return None


def bar_lines(dark, staffs):
    """x positions where a vertical line crosses every staff of the system from top to bottom."""
    x0 = int(min(g[0] for s in staffs for g in s["grid"]))
    x1 = int(max(g[0] for s in staffs for g in s["grid"]))
    unit = median(unit_of(s) for s in staffs)
    full = None
    for s in staffs:
        hits = np.zeros(x1 - x0 + 41, bool)
        for i in range(len(hits)):
            x = min(dark.shape[1] - 1, max(0, x0 - 20 + i))
            ys = line_at(s["grid"], x)
            col = dark[int(ys[0]):int(ys[4]) + 1, max(0, x - 1):x + 2]
            hits[i] = col.size > 0 and col.any(axis=1).mean() > .93
        # a photo may lean: let staffs disagree by a few pixels
        hits = np.convolve(hits, np.ones(int(unit * .5) | 1), "same") > 0
        full = hits if full is None else full & hits
    found, i = [], 0
    while full is not None and i < len(full):
        if full[i]:
            j = i
            while j + 1 < len(full) and full[j + 1]:
                j += 1
            if j - i < unit * 3:
                found.append(x0 - 20 + (i + j) / 2)
            i = j
        i += 1
    merged = []
    for x in found:
        if merged and x - merged[-1][-1] < unit * 1.6:
            merged[-1].append(x)
        else:
            merged.append([x])
    return [sum(g) / len(g) for g in merged], x0, x1


def choose(lines, x0, x1, count, marks, unit):
    """Pick the count+1 edges of the bars in one system. `marks` are rough x positions per bar."""
    inner = [x for x in lines if x0 + 4 * unit < x < x1 - 3 * unit]
    if len(inner) == count - 1:
        return [x0] + inner + [x1]
    want = []
    for a, b in zip(marks, marks[1:]):
        want.append((max(a) + min(b)) / 2 if a and b else None)
    edges, last = [x0], x0
    for k, w in enumerate(want):
        if w is None:
            w = last + (x1 - last) / (count - k)
        near = [x for x in inner if x > last + 3 * unit and abs(x - w) < 9 * unit]
        pick = min(near, key=lambda x: abs(x - w)) if near else max(last + unit, w)
        edges.append(pick)
        last = pick
    return edges + [x1]


def left_ink(dark, x, y, lines):
    """How much is printed just left of a notehead, not counting the staff lines. An accidental shows up here."""
    u = (lines[4] - lines[0]) / 4
    x0, x1, y0, y1 = int(x - 2.1 * u), int(x - .85 * u), int(y - 1.2 * u), int(y + 1.2 * u)
    if x0 < 0 or y0 < 0 or x1 <= x0 or y1 >= dark.shape[0]:
        return 0.0
    box = dark[y0:y1, x0:x1].copy()
    pad = max(2, int(u * .16))
    for ly in lines:
        a, b = int(ly) - pad - y0, int(ly) + pad + 1 - y0
        if b > 0 and a < box.shape[0]:
            box[max(0, a):b] = False
    return float(box.mean())


def align(cols, dets, unit):
    """Match note columns (what should be there) to notehead columns (what is printed), in order."""
    n, m = len(cols), len(dets)
    cost = np.full((n + 1, m + 1), 1e9)
    step = np.zeros((n + 1, m + 1), int)
    cost[0, 0] = 0
    for i in range(n + 1):
        for j in range(m + 1):
            if i and cost[i - 1, j] + 1.3 < cost[i, j]:
                cost[i, j], step[i, j] = cost[i - 1, j] + 1.3, 1
            if j and cost[i, j - 1] + .7 < cost[i, j]:
                cost[i, j], step[i, j] = cost[i, j - 1] + .7, 2
            if i and j:
                c, d = cols[i - 1], dets[j - 1]
                dx = min(3.0, abs(c["x"] - d["x"]) / unit * .16)
                dy = sum(min(1.5, min(abs(y - h[1]) for h in d["heads"]) / unit) for y in c["ys"]) / len(c["ys"])
                v = cost[i - 1, j - 1] + dx + dy + .12 * abs(len(c["ys"]) - len(d["heads"]))
                if v < cost[i, j]:
                    cost[i, j], step[i, j] = v, 3
    pairs, i, j = {}, n, m
    while i or j:
        if step[i, j] == 3:
            i, j = i - 1, j - 1
            pairs[i] = j
        elif step[i, j] == 1:
            i -= 1
        else:
            j -= 1
    return pairs


def place(root, places, png, page):
    """Fills in at= and box= for one page. Returns the share of notes tied to a printed notehead."""
    grey = cv2.imread(str(png), cv2.IMREAD_GRAYSCALE)
    dark = cv2.adaptiveThreshold(grey, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 51, 12) > 0
    staffs = places["staffs"]
    if not staffs:
        return 0.0
    # 1. collect notes per (line of music, part, staff)
    groups, order = {}, {}
    for pi, part in enumerate(root.findall("part")):
        system, div, clefs = 0, 1.0, {}
        for mi, m in enumerate(part.findall("measure")):
            if mi and any(p.get("new-system") == "yes" for p in m.findall("print")):
                system += 1
            order.setdefault(system, [])
            if mi not in order[system]:
                order[system].append(mi)
            for a in m.findall("attributes"):
                div = float(a.findtext("divisions") or div)
                for c in a.findall("clef"):
                    sign, line = c.findtext("sign"), int(c.findtext("line") or 2)
                    clefs[c.get("number") or "1"] = CLEF_REF.get(sign, 32) - 2 * (line - 1)
            for els, start, _ in timeline(m, div)[0]:
                for el in els:
                    xy = rough(el)
                    st = el.findtext("staff") or "1"
                    g = groups.setdefault((system, pi, st), [])
                    pitch = el.find("pitch")
                    if pitch is not None:
                        low = clefs.get(st, 30)
                        place_ = STEPS.index(pitch.findtext("step")) + 7 * int(pitch.findtext("octave")) - low
                        g.append({"el": el, "m": mi, "on": start, "xy": xy, "pos": place_})
                    else:
                        g.append({"el": el, "m": mi, "on": start, "xy": xy, "pos": None})
    # 2. which printed staff is which?
    home = {}
    for key, g in groups.items():
        ys = [n["xy"][1] for n in g if n["xy"] and n["pos"] is not None] or [n["xy"][1] for n in g if n["xy"]]
        if ys:
            y = median(ys)
            home[key] = min(staffs, key=lambda s: abs(sum(s["grid"][len(s["grid"]) // 2][1:]) / 5 - y))
    tied = total = 0
    for system, bars in order.items():
        mine = []
        for (s, _, _), staff in home.items():
            if s == system and staff not in mine:
                mine.append(staff)
        if not mine:
            continue
        mine.sort(key=lambda s: s["grid"][0][1])
        unit = median(unit_of(s) for s in mine)
        lines, x0, x1 = bar_lines(dark, mine)
        marks = [[n["xy"][0] for k, g in groups.items() if k[0] == system for n in g
                  if n["m"] == b and n["xy"] and n["pos"] is not None and k in home] for b in bars]
        edges = choose(lines, x0, x1, len(bars), marks, unit)
        top = min(g[1] for s in mine for g in s["grid"])
        bottom = max(g[5] for s in mine for g in s["grid"])
        for k, b in enumerate(bars):
            box = f"{page},{edges[k]:.0f},{top:.0f},{edges[k + 1]:.0f},{bottom:.0f}"
            for part in root.findall("part"):
                ms = part.findall("measure")
                if b < len(ms):
                    ms[b].set("box", box)
        # 3. line the notes up with the noteheads, bar by bar
        for key, g in groups.items():
            if key[0] != system or key not in home:
                continue
            staff = home[key]
            for k, b in enumerate(bars):
                lo, hi = edges[k], edges[k + 1]
                heads = sorted([h for h in staff["heads"] if lo - unit * .3 <= h[0] <= hi + unit * .3])
                dets = []
                for h in heads:
                    if dets and h[0] - dets[-1]["x"] < unit * .95:
                        dets[-1]["heads"].append(h)
                    else:
                        dets.append({"x": h[0], "heads": [h]})
                for d in dets:
                    d["x"] = sum(h[0] for h in d["heads"]) / len(d["heads"])
                notes = [n for n in g if n["m"] == b and n["pos"] is not None]
                cols = {}
                for n in notes:
                    cols.setdefault(n["on"], []).append(n)
                cols = [{"notes": v, "on": on, "x": median([n["xy"][0] for n in v if n["xy"]] or [(lo + hi) / 2])}
                        for on, v in sorted(cols.items())]
                for c in cols:
                    ys = line_at(staff["grid"], c["x"])
                    u = (ys[4] - ys[0]) / 4
                    c["ys"] = [ys[4] - n["pos"] * u / 2 for n in c["notes"]]
                pairs = align(cols, dets, unit)
                used = set()
                for i, c in enumerate(cols):
                    if i in pairs:
                        cx = dets[pairs[i]]["x"]
                    else:                       # not printed where we looked: sit between the neighbours
                        before = [dets[pairs[q]]["x"] for q in pairs if q < i]
                        after = [dets[pairs[q]]["x"] for q in pairs if q > i]
                        cx = min(max(c["x"], (max(before) if before else lo) + unit), (min(after) if after else hi) - unit)
                    ys = line_at(staff["grid"], cx)
                    u = (ys[4] - ys[0]) / 4
                    near = [h for h in heads if abs(h[0] - cx) < unit * 2] if i in pairs else []
                    todo = []
                    for n in c["notes"]:
                        want = ys[4] - n["pos"] * u / 2
                        todo += [(abs(h[1] - want) / unit + abs(h[0] - cx) / unit * .2, id(n), n, h) for h in near]
                    found = {}
                    for dist, _, n, h in sorted(todo, key=lambda t: t[:2]):
                        if id(n) not in found and tuple(h) not in used and dist < 1.8:
                            found[id(n)] = h
                            used.add(tuple(h))
                    for n in c["notes"]:
                        total += 1
                        h = found.get(id(n))
                        if h is None:            # two voices can share one printed head
                            want = ys[4] - n["pos"] * u / 2
                            share = [q for q in near if abs(q[1] - want) < unit * .4]
                            h = min(share, key=lambda q: abs(q[0] - cx)) if share else None
                        if h is not None:
                            tied += 1
                            x, y = h[0], h[1]
                        else:
                            x, y = cx, ys[4] - n["pos"] * u / 2
                        n["el"].set("at", f"{page},{x:.0f},{y:.0f},{unit:.0f}")
                        if h is not None:        # how many lines-and-spaces the printed head is from what was read
                            yy = line_at(staff["grid"], x)
                            n["el"].set("ink", f"{left_ink(dark, x, y, yy):.2f}")
                            n["el"].set("off", f"{(yy[4] - y) / ((yy[4] - yy[0]) / 8) - n['pos']:.2f}")
                        if h is None and n["pos"] > 13:
                            n["el"].set("high", "1")
                        if h is None and n["pos"] > 11:
                            n["el"].set("lift", "1")
                        if h is None:
                            n["el"].set("doubt", "1")       # nothing printed here: probably misread
                spare = [h for h in heads if tuple(h) not in used and lo <= h[0] <= hi]
                if spare:                        # printed heads that nobody claimed: perhaps missed notes
                    m = root.findall("part")[key[1]].findall("measure")[b]
                    cells = []
                    for h in spare:
                        yy = line_at(staff["grid"], h[0])
                        cells.append(f"{key[2]}:{h[0]:.0f}:{h[1]:.0f}:{(yy[4] - h[1]) / ((yy[4] - yy[0]) / 8):.2f}")
                    m.set("spare", " ".join(filter(None, [m.get("spare")] + cells)))
                for n in g:
                    if n["m"] == b and n["pos"] is None and n["xy"]:
                        x = min(max(n["xy"][0], lo + unit), hi - unit)
                        ys = line_at(staff["grid"], x)
                        n["el"].set("at", f"{page},{x:.0f},{sum(ys) / 5:.0f},{unit:.0f}")
    return tied / total if total else 0.0


def octave_lines(root, places, png, page):
    """8va, 8vb and 15ma: notes under the dashed line sound an octave (or two) away."""
    grey = cv2.imread(str(png), cv2.IMREAD_GRAYSCALE)
    dark = cv2.adaptiveThreshold(grey, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 51, 12) > 0
    staffs, moved = places["staffs"], 0
    if not staffs:
        return 0
    unit = median(unit_of(s) for s in staffs)
    for w in places["words"]:
        t = w["text"].strip().lower().replace(" ", "")
        hit = re.match(r"^(8va|8vb|15ma|15mb|8ba)(bassa)?[^a-z0-9]*[1il|]?$", t)
        if not hit:
            continue
        # follow the dashes to the right
        y0, y1 = int(w["y0"]), int(w["y1"])
        xs = int(w["x0"] + (w["x1"] - w["x0"]) * .25)
        band = dark[max(0, y0 - 2):y1 + 3]
        end, x, gap, dashes, run = w["x1"], int(w["x0"]), 0, 0, 0
        x = int(w["x1"])
        band = dark[int(y0 + (y1 - y0) * .1):int(y1 + (y1 - y0) * .1)]
        while x < band.shape[1] and gap < unit * 3:
            ink = band[:, x].sum()
            if 0 < ink < unit * .6:
                gap, end, run = 0, x, run + 1
            else:
                dashes += run > unit * .35
                gap, run = gap + 1, 0
            x += 1
        mid, yc = (xs + end) / 2, (y0 + y1) / 2
        # By convention 8va is printed above its staff and 8vb below.
        low = "vb" in hit[1] or "mb" in hit[1] or hit[1] == "8ba" or bool(hit[2])
        near = []
        for s in staffs:
            g = line_at(s["grid"], mid)
            d = yc - g[4] if low else g[0] - yc
            if d > -unit * 2:
                near.append((d, id(s), s))
        if not near or min(near)[0] > unit * 14:
            continue
        home_staff, up = min(near)[2], not low
        shift = (2 if "15" in hit[1] else 1) * (1 if up else -1)
        for n in root.iter("note"):
            at = n.get("at")
            if not at or n.find("pitch") is None or n.get("oct"):
                continue
            p, nx, ny, _ = (float(v) for v in at.split(","))
            g = line_at(home_staff["grid"], nx)
            if w["x0"] - unit * 1.2 <= nx <= end + unit * .6 and g[0] - unit * 9 < ny < g[4] + unit * 9:
                home = min(staffs, key=lambda s: abs(sum(line_at(s["grid"], nx)) / 5 - ny))
                if home is home_staff:
                    o = n.find("pitch/octave")
                    o.text = str(max(0, min(9, int(o.text) + shift)))
                    n.set("oct", "1")
                    moved += 1
    return moved


def drop_ghosts(root, places):
    """Chord diagrams above the staff can be mistaken for very high notes. Remove those no head is printed for."""
    from .theory import chord_symbol
    names = [w for w in places["words"] if chord_symbol(w["text"]) and len(w["text"].strip()) <= 9]
    gone = 0

    def under_chord_name(n):
        _, x, y, unit = (float(v) for v in n.get("at").split(","))
        return any(w["x0"] - unit * 2.5 <= x <= w["x1"] + unit * 2.5 and w["y0"] - unit * 2 <= y <= w["y1"] + unit * 9 for w in names)

    for note in list(root.iter("note")) if names else []:
        if note.getparent() is None or note.find("pitch") is None or note.find("chord") is not None:
            continue
        group, nxt = [note], note.getnext()
        while nxt is not None and nxt.tag == "note" and nxt.find("chord") is not None:
            group.append(nxt)
            nxt = nxt.getnext()
        high = [n for n in group if n.get("doubt") and n.get("high") and n.get("at") and under_chord_name(n)]
        if not high:
            continue
        fake = [n for n in group if n.get("doubt") and (n.get("high") or n.get("lift"))]
        real = [n for n in group if n not in fake]
        if real:
            if note in fake:                           # the first note carries the chord: hand that over
                real[0].remove(real[0].find("chord"))
            for n in fake:
                n.getparent().remove(n)
        elif note.find("grace") is not None or note.find("duration") is None:
            for n in fake:
                n.getparent().remove(n)
        else:                                          # keep the time they took up
            gap = etree.Element("forward")
            etree.SubElement(gap, "duration").text = note.findtext("duration")
            note.addprevious(gap)
            for n in fake:
                n.getparent().remove(n)
        gone += len(fake)
    return gone


JUMP = [(r"^d\.?\s?s\.?(\s|$)|^dal segno", "dalsegno"), (r"^d\.?\s?c\.?(\s|$)|^da capo", "dacapo"),
        (r"^to coda", "tocoda"), (r"^coda$", "coda"), (r"^fine\.?$", "fine")]
SPEED = r"^(molto |poco )?(rit|rall|ritard|accel|a tempo|cresc|dim|ritenuto|stringendo)[a-z]*\.?$"


def words(root, places, page):
    """Put printed words that change the performance into the score. Returns the words used."""
    from .marks import add_jump, add_words, set_tempo
    first = root.find("part")
    bars = [(m, [float(v) for v in m.get("box").split(",")]) for m in first.findall("measure") if m.get("box")]
    bars = [(m, b) for m, b in bars if int(b[0]) == page]
    used = []
    if not bars:
        return used
    for w in places["words"]:
        t = w["text"].strip().lower().strip("()*: ")
        yc = (w["y0"] + w["y1"]) / 2

        def home(x, above=False):
            def off(b):           # tempo and jumps are printed above their staff
                dy = b[2] - yc if yc < b[2] else (yc - b[4]) * (5 if above else 1.5) if yc > b[4] else 0
                return dy + (0 if b[1] <= x <= b[3] else min(abs(x - b[1]), abs(x - b[3])) * 3)
            return min(bars, key=lambda mb: off(mb[1]))[0]

        tempo = re.search(r"=\s*(?:c\.?|ca\.?)?\s*(\d{2,3})\b", t)
        if tempo and 30 <= int(tempo[1]) <= 280:
            set_tempo(home(w["x0"], True), int(tempo[1]))
            used.append(w["text"])
            continue
        for pattern, kind in JUMP:
            if re.search(pattern, t) and len(t) < 26:
                right = kind in ("dalsegno", "dacapo", "tocoda", "fine")
                add_jump(home(w["x1"] - 20 if right else w["x0"] + 10, True), kind, w["text"])
                used.append(w["text"])
                break
        else:
            if re.match(SPEED, t):
                m = home(w["x0"])
                if not any((d.text or "").strip().lower() == t for d in m.findall("direction/direction-type/words")):
                    add_words(m, w["text"])
                    used.append(w["text"])
    return used
