"""Small, safe corrections to a score: used to repair scanning mistakes."""
import copy

from lxml import etree

from . import marks

ORDER = "CDEFGAB"
TYPES = {"whole": 4, "half": 2, "quarter": 1, "eighth": .5, "16th": .25, "32nd": .125}
DYNAMICS = {"ppp", "pp", "p", "mp", "mf", "f", "ff", "fff", "sfz"}


class EditError(Exception):
    pass


def text(parent, tag, value, before=()):
    """Set a child's text, creating it in a sensible place."""
    el = parent.find(tag)
    if el is None:
        el = etree.Element(tag)
        for b in before:
            spot = parent.find(b)
            if spot is not None:
                spot.addprevious(el)
                break
        else:
            parent.append(el)
    el.text = str(value)
    return el


def divisions(note):
    """How many 'duration' units make a quarter note at this point in the part."""
    measure = note.getparent()
    found = None
    for m in measure.getparent().findall("measure"):
        for a in m.findall("attributes/divisions"):
            found = float(a.text)
        if m is measure:
            break
    return found or 1.0


def find(root, nid):
    hit = root.xpath("//note[@id=$i]", i=nid)
    if not hit:
        raise EditError("That note is no longer on the page.")
    return hit[0]


def chord_of(note):
    """The first note of the chord plus the notes stacked on it."""
    head = note
    while head.find("chord") is not None:
        head = head.getprevious()
        while head is not None and head.tag != "note":
            head = head.getprevious()
        if head is None:
            raise EditError("This chord is damaged.")
    group, nxt = [head], head.getnext()
    while nxt is not None and nxt.tag == "note" and nxt.find("chord") is not None:
        group.append(nxt)
        nxt = nxt.getnext()
    return group


def set_pitch(note, step, alter, octave):
    if step not in ORDER or not 0 <= octave <= 9 or not -2 <= alter <= 2:
        raise EditError("That pitch is out of range.")
    u = note.find("unpitched")
    if u is not None:
        u.find("display-step").text, u.find("display-octave").text = step, str(octave)
        inst = note.find("instrument")
        if inst is not None:
            note.remove(inst)
        return
    p = note.find("pitch")
    if p is None:
        p = etree.Element("pitch")
        rest = note.find("rest")
        if rest is None:
            raise EditError("This note can't be changed.")
        note.replace(rest, p)
    for c in list(p):
        p.remove(c)
    etree.SubElement(p, "step").text = step
    if alter:
        etree.SubElement(p, "alter").text = str(alter)
    etree.SubElement(p, "octave").text = str(octave)
    for tag in ("accidental", "stem"):
        for el in note.findall(tag):
            note.remove(el)


def drop_ties(note):
    """Changing a tied note breaks its tie; untie the partners too."""
    for el in note.findall("tie") + note.findall("notations/tied"):
        el.getparent().remove(el)


def to_rest(note):
    for tag in ("pitch", "unpitched"):
        el = note.find(tag)
        if el is not None:
            note.replace(el, etree.Element("rest"))
    for tag in ("accidental", "stem", "notehead", "notations", "beam", "lyric", "tie", "instrument"):
        for el in note.findall(tag):
            note.remove(el)


def write_type(note, q, div):
    for el in note.findall("dot") + note.findall("beam") + note.findall("time-modification"):
        note.remove(el)
    text(note, "duration", int(round(q * div)), ("tie", "voice", "type"))
    for name, size in TYPES.items():
        if abs(size - q) < 1e-6 or abs(size * 1.5 - q) < 1e-6:
            t = text(note, "type", name, ("stem", "notehead", "staff", "notations"))
            if abs(size * 1.5 - q) < 1e-6:
                t.addnext(etree.Element("dot"))
            return
    raise EditError("That length can't be written as one note.")


def split_q(q):
    out = []
    while q > .06:
        size = next((s for s in (4, 3, 2, 1.5, 1, .75, .5, .25, .125) if s <= q + 1e-6), None)
        if size is None:
            break
        out.append(size)
        q -= size
    return out


def make_rest(like, q, div):
    n = etree.Element("note")
    etree.SubElement(n, "rest")
    etree.SubElement(n, "duration").text = str(int(round(q * div)))
    for tag in ("voice", "staff"):
        if like.findtext(tag):
            etree.SubElement(n, tag).text = like.findtext(tag)
    t = etree.Element("type")
    v = n.find("voice")
    if v is not None:
        v.addnext(t)
    else:
        n.append(t)
    write_type(n, q, div)
    return n


def set_length(root, note, q):
    """Change a note's length and keep the bar adding up by using the rests or notes after it."""
    group, div = chord_of(note), divisions(note)
    if note.find("grace") is not None:
        raise EditError("Grace notes have no fixed length.")
    if div * .125 < 1 and abs(q * div - round(q * div)) > 1e-6:
        raise EditError("This score is too coarse for such a short note.")
    old = float(group[0].findtext("duration") or 0) / div
    if old <= 0:
        raise EditError("This note has no length to change.")
    need = q - old
    voice, after = group[0].findtext("voice"), group[-1].getnext()
    eat = []
    got = 0.0
    while need > got + 1e-6:
        if after is None or after.tag != "note" or after.findtext("voice") != voice:
            raise EditError("There isn't room in this bar for a longer note.")
        if after.find("grace") is None and after.find("chord") is None:
            got += float(after.findtext("duration") or 0) / div
        eat.append(after)
        after = after.getnext()
        while after is not None and after.tag == "note" and after.find("chord") is not None:
            eat.append(after)
            after = after.getnext()
    for el in eat:
        el.getparent().remove(el)
    for n in group:
        drop_ties(n)
        write_type(n, q, div)
    for size in reversed(split_q(got - need if need > 0 else -need)):
        group[-1].addnext(make_rest(group[0], size, div))


def apply(root, op):
    kind = op.get("kind")
    if kind == "dynamic":
        return add_dynamic(root, int(op["m"]), op.get("part"), op.get("value"))
    if kind == "mark":
        return add_mark(root, int(op["m"]), op.get("part"), op.get("value"))
    if kind == "jump":
        part = root.find("part")
        bars = part.findall("measure")
        if not 0 <= int(op["m"]) < len(bars):
            raise EditError("That bar doesn't exist.")
        bar = bars[int(op["m"])]
        if op.get("value") == "none":
            return marks.clear_jump(bar)
        if op.get("value") not in marks.JUMPS:
            raise EditError("Unknown jump.")
        return marks.add_jump(bar, op["value"])
    if kind == "tempo":
        return set_tempo(root, float(op["value"]))
    if kind == "regroup":
        from .scanner import regroup
        return regroup(root, int(op["value"]))
    note = find(root, str(op.get("id")))
    note.attrib.pop("doubt", None)
    if kind == "step":
        p = note.find("pitch")
        step_el = note.find("pitch/step") if p is not None else note.find("unpitched/display-step")
        oct_el = note.find("pitch/octave") if p is not None else note.find("unpitched/display-octave")
        if step_el is None:
            raise EditError("Pick a letter first to turn this rest into a note.")
        pos = ORDER.index(step_el.text) + int(oct_el.text) * 7 + max(-14, min(14, int(op["by"])))
        drop_ties(note)
        set_pitch(note, ORDER[pos % 7], 0, pos // 7)
    elif kind == "alter":
        p = note.find("pitch")
        if p is None:
            raise EditError("Only pitched notes can be sharp or flat.")
        drop_ties(note)
        set_pitch(note, p.findtext("step"), int(op["value"]), int(p.findtext("octave")))
    elif kind == "letter":
        octave = int(note.findtext("pitch/octave") or op.get("octave") or 4)
        drop_ties(note)
        set_pitch(note, op["value"], 0, octave)
    elif kind == "length":
        set_length(root, note, float(op["value"]))
    elif kind == "delete":
        group = chord_of(note)
        if len(group) > 1:
            if note is group[0]:
                c = group[1].find("chord")
                group[1].remove(c)
                for el in note.findall("beam"):
                    if not group[1].findall("beam"):
                        group[1].append(copy.deepcopy(el))
            note.getparent().remove(note)
        elif note.find("grace") is not None:
            note.getparent().remove(note)
        else:
            to_rest(note)
    elif kind == "stack":
        base = chord_of(note)[-1]
        p = base.find("pitch")
        if p is None:
            raise EditError("Select a note to stack another on top of it.")
        new = copy.deepcopy(base)
        new.attrib.pop("id", None)
        new.attrib.pop("was", None)
        drop_ties(new)
        if new.get("at"):
            page, x, y, unit = (float(v) for v in new.get("at").split(","))
            new.set("at", f"{page:.0f},{x:.0f},{y - unit:.0f},{unit:.0f}")
        for tag in ("notations", "lyric", "beam"):
            for el in new.findall(tag):
                new.remove(el)
        if new.find("chord") is None:
            new.insert(0, etree.Element("chord"))
        pos = ORDER.index(p.findtext("step")) + int(p.findtext("octave")) * 7 + 2
        set_pitch(new, ORDER[pos % 7], 0, pos // 7)
        base.addnext(new)
    else:
        raise EditError("Unknown change.")


def add_dynamic(root, m, pid, value):
    if value not in DYNAMICS and value != "none":
        raise EditError("Unknown loudness mark.")
    for part in root.findall("part"):
        if pid and part.get("id") != pid:
            continue
        bars = part.findall("measure")
        if not 0 <= m < len(bars):
            raise EditError("That bar doesn't exist.")
        for d in bars[m].findall("direction"):
            if d.find("direction-type/dynamics") is not None:
                bars[m].remove(d)
        if value == "none":
            return
        d = etree.Element("direction", placement="below")
        dy = etree.SubElement(etree.SubElement(d, "direction-type"), "dynamics")
        etree.SubElement(dy, value)
        first = bars[m].find("note")
        if first is None:
            bars[m].append(d)
        else:
            if first.findtext("staff"):
                etree.SubElement(d, "staff").text = first.findtext("staff")
            first.addprevious(d)
        return


def add_mark(root, m, pid, value):
    """Add cresc., dim., rit. or pedal to one bar, or rub all of those out."""
    if value not in ("cresc.", "dim.", "rit.", "pedal", "none"):
        raise EditError("Unknown mark.")
    part = next((p for p in root.findall("part") if not pid or p.get("id") == pid), None)
    bars = part.findall("measure") if part is not None else []
    if not 0 <= m < len(bars):
        raise EditError("That bar doesn't exist.")
    bar = bars[m]
    if value == "none":
        for d in bar.findall("direction"):
            words = (d.findtext("direction-type/words") or "").strip()
            if d.find("direction-type/pedal") is not None or d.find("direction-type/wedge") is not None \
                    or words in ("cresc.", "dim.", "rit."):
                bar.remove(d)
        return
    first = bar.find("note")
    if first is None:
        raise EditError("This bar is empty.")

    def direction(place):
        d = etree.Element("direction", placement=place)
        return d, etree.SubElement(d, "direction-type")

    if value == "pedal":
        staff = "2" if bar.find("note[staff='2']") is not None else None
        for kind, put in (("start", first.addprevious), ("stop", bar.findall("note")[-1].addnext)):
            d, t = direction("below")
            etree.SubElement(t, "pedal", type=kind, line="no", sign="yes")
            if staff:
                etree.SubElement(d, "staff").text = staff
            put(d)
        return
    d, t = direction("above" if value == "rit." else "below")
    etree.SubElement(t, "words", {"font-style": "italic"}).text = value
    if first.findtext("staff"):
        etree.SubElement(d, "staff").text = first.findtext("staff")
    first.addprevious(d)


def set_tempo(root, bpm):
    if not 20 <= bpm <= 300:
        raise EditError("Tempo must be between 20 and 300.")
    first = root.find("part/measure")
    for d in first.findall("direction"):
        if d.find("direction-type/metronome") is not None or d.find("sound[@tempo]") is not None:
            first.remove(d)
    d = etree.Element("direction", placement="above")
    met = etree.SubElement(etree.SubElement(d, "direction-type"), "metronome")
    etree.SubElement(met, "beat-unit").text = "quarter"
    etree.SubElement(met, "per-minute").text = f"{bpm:g}"
    etree.SubElement(d, "sound", tempo=f"{bpm:g}")
    note = first.find("note")
    note.addprevious(d) if note is not None else first.append(d)
