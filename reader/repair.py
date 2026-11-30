"""
Repairs bars that came out of the scanner with the wrong length.

The scanner lists notes in order but does not say when each begins. Where several
voices overlap it sometimes waits for a long note to finish before going on, which
leaves a hole in the bar. Here we rebuild such bars on a proper timeline.
"""
import copy

from lxml import etree

NAMES = [(4, "whole", 0), (3, "half", 1), (2, "half", 0), (1.5, "quarter", 1), (1, "quarter", 0), (.75, "eighth", 1),
         (.5, "eighth", 0), (.375, "16th", 1), (.25, "16th", 0), (.125, "32nd", 0)]


def timeline(m, div, use_forward=True):
    """Every note as [element(s) of one chord, start, length], plus the other things and where they sit."""
    pos, notes, rest, far = 0.0, [], [], 0.0
    for el in m:
        dur = float(el.findtext("duration") or 0) / div if el.tag in ("note", "backup", "forward") else 0
        if el.tag == "backup":
            pos = max(0.0, pos - dur)
        elif el.tag == "forward":
            if use_forward:
                pos += dur
        elif el.tag == "note":
            if el.find("chord") is not None and notes:
                notes[-1][0].append(el)
                continue
            grace = el.find("grace") is not None
            notes.append([[el], pos, 0 if grace else dur])
            pos += 0 if grace else dur
        elif isinstance(el.tag, str):
            rest.append((el, pos))
        far = max(far, pos)
    return notes, rest, far


def fits(m, div, want):
    return abs(timeline(m, div)[2] - want) < .01


def set_length(note, q, div):
    note.find("duration").text = str(int(round(q * div)))
    if note.find("time-modification") is not None:
        return
    for size, name, dots in NAMES:
        if abs(size - q) < 1e-6 and note.find("type") is not None:
            for d in note.findall("dot"):
                note.remove(d)
            t = note.find("type")
            t.text = name
            for _ in range(dots):
                t.addnext(etree.Element("dot"))


def mend(m, div, want):
    """Returns the mended timeline, or None if we can't be sure how to mend it."""
    forwards = [f for f in m.findall("forward")]
    far = timeline(m, div)[2]
    over = far - want
    if over <= .01:
        return None
    # 1. take out the false waits (the fewest that make the bar right)
    for mask in sorted(range(1, 1 << min(len(forwards), 8)), key=lambda k: bin(k).count("1")):
        drop = [f for i, f in enumerate(forwards[:8]) if mask >> i & 1]
        if abs(sum(float(f.findtext("duration")) for f in drop) / div - over) < .01:
            for f in drop:
                m.remove(f)
            return timeline(m, div)
    # 2. a rest at the very start read too long pushes everything after it late
    notes, rest, far = timeline(m, div)
    first = [n for n in notes if n[1] == 0]
    for n in first:
        if n[0][0].find("rest") is not None and n[2] - over > .1 and len(notes) > len(first):
            next_start = min(x[1] for x in notes if x[1] > 0)
            if abs(next_start - n[2]) < .01:
                for x in notes:
                    if x[1] > 0:
                        x[1] -= over
                n[2] -= over
                set_length(n[0][0], n[2], div)
                return notes, rest, far - over
    return None


def rewrite(m, notes, rest, div, want):
    """Write the bar again with tidy voices that never overlap themselves."""
    for el in list(m):
        m.remove(el)
    for el, pos in rest:
        if pos == 0 and el.tag in ("print", "attributes") or el.tag == "barline" and el.get("location") == "left":
            m.append(el)
    later = sorted([(pos, i, el) for i, (el, pos) in enumerate(rest) if el.getparent() is None and el.tag != "barline"],
                   key=lambda x: x[:2])
    staffs = sorted({n[0][0].findtext("staff") or "1" for n in notes})
    cursor, first = 0.0, True

    def move(to):
        nonlocal cursor
        gap = int(round((to - cursor) * div))
        if gap:
            el = etree.SubElement(m, "forward" if gap > 0 else "backup")
            etree.SubElement(el, "duration").text = str(abs(gap))
        cursor = to

    number = 0
    for st in staffs:
        voices = []
        here = sorted([n for n in notes if (n[0][0].findtext("staff") or "1") == st],
                      key=lambda n: (n[1], n[0][0].findtext("voice") or "1"))
        for n in here:
            n[2] = min(n[2], want - n[1]) if n[1] < want else n[2]
            for v in voices:
                if v[-1][1] + v[-1][2] <= n[1] + 1e-6 and (n[2] or not v):
                    v.append(n)
                    break
            else:
                if n[2] == 0 and voices:
                    voices[0].append(n)
                else:
                    voices.append([n])
        for k, v in enumerate(voices[:4]):
            number = (int(st) - 1) * 4 + k + 1
            move(0.0)
            for els, start, length in v:
                while first and later and later[0][0] <= start + 1e-6:
                    at, _, el = later.pop(0)
                    m.append(el)
                move(start)
                for el in els:
                    if el.find("grace") is None and abs(float(el.findtext("duration") or 0) / div - length) > 1e-6:
                        set_length(el, length, div)
                    if el.find("voice") is not None:
                        el.find("voice").text = str(number)
                    m.append(el)
                cursor += length
            first = False
    for _, _, el in later:
        m.append(el)
    move(want)
    for el, _ in rest:
        if el.tag == "barline" and el.get("location") != "left":
            m.append(el)


def repair(root):
    """Mend every bar that is too long. Returns (mended, still wrong)."""
    done, left = 0, 0
    for part in root.findall("part"):
        div, beats, bt = 1.0, 4, 4
        for m in part.findall("measure"):
            for a in m.findall("attributes"):
                div = float(a.findtext("divisions") or div)
                if a.findtext("time/beats"):
                    beats, bt = int(a.findtext("time/beats")), int(a.findtext("time/beat-type"))
            want = beats * 4 / bt
            if timeline(m, div)[2] <= want + .01:
                continue
            keep = copy.deepcopy(m)
            got = mend(m, div, want)
            if got is None:
                left += 1
                continue
            rewrite(m, got[0], got[1], div, want)
            if abs(timeline(m, div)[2] - want) > .01:
                part.replace(m, keep)
                left += 1
            else:
                done += 1
    return done, left


def tidy(root):
    """Untangle the voices of every bar that already has the right length, so it is drawn lined up."""
    count = 0
    for part in root.findall("part"):
        div, beats, bt = 1.0, 4, 4
        for m in part.findall("measure"):
            for a in m.findall("attributes"):
                div = float(a.findtext("divisions") or div)
                if a.findtext("time/beats"):
                    beats, bt = int(a.findtext("time/beats")), int(a.findtext("time/beat-type"))
            want = beats * 4 / bt
            notes, rest, far = timeline(m, div)
            mid = any(el.tag == "attributes" and pos > 0 for el, pos in rest)
            if not notes or mid or abs(far - want) > .01 or m.find("backup") is None:
                continue
            if any(n[0][0].find("grace") is not None for n in notes):
                continue                              # leave grace notes where they are
            keep, before = copy.deepcopy(m), len(m.findall("note"))
            rewrite(m, notes, rest, div, want)
            if abs(timeline(m, div)[2] - want) > .01 or len(m.findall("note")) != before:
                part.replace(m, keep)
            else:
                count += 1
    return count
