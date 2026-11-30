"""Bring any supported file into one common format: MusicXML with an id on every note."""
import io
import re
import zipfile
from fractions import Fraction

import mido
from lxml import etree

PARSER = dict(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False, remove_blank_text=True)
MAX_XML = 40_000_000


class ImportError_(Exception):
    """A problem we can explain to the user in plain words."""


def parse(data):
    try:
        return etree.fromstring(data, etree.XMLParser(**PARSER))
    except etree.XMLSyntaxError as e:
        raise ImportError_("This file isn't readable MusicXML. It may be damaged.") from e


def dump(root):
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)


def unzip_mxl(data):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        name = None
        if "META-INF/container.xml" in z.namelist():
            c = parse(z.read("META-INF/container.xml"))
            rf = c.find(".//{*}rootfile")
            name = rf.get("full-path") if rf is not None else None
        if name not in z.namelist():
            name = next((n for n in z.namelist() if n.endswith((".xml", ".musicxml"))
                         and not n.startswith("META-INF")), None)
        if not name or z.getinfo(name).file_size > MAX_XML:
            raise ImportError_("There is no score inside this .mxl file.")
        return z.read(name)
    except (zipfile.BadZipFile, KeyError) as e:
        raise ImportError_("This .mxl file is damaged.") from e


def to_partwise(root):
    """Some programs group by bar first, then by part. Flip that round."""
    if root.tag != "score-timewise":
        return root
    new = etree.Element("score-partwise", version="4.0")
    parts = {}
    for el in root:
        if el.tag != "measure":
            new.append(el)
            continue
        for p in el.findall("part"):
            part = parts.setdefault(p.get("id"), etree.Element("part", id=p.get("id")))
            m = etree.SubElement(part, "measure", dict(el.attrib))
            m.extend(list(p))
    new.extend(parts.values())
    return new


def normalise(root):
    """Tidy a score so that the drawing and the sound always agree."""
    root = to_partwise(root)
    if root.tag != "score-partwise" or root.find("part") is None:
        raise ImportError_("This file is XML, but not a MusicXML score.")
    for el in list(root.iter("multiple-rest")):
        style = el.getparent()
        attrs = style.getparent()
        attrs.remove(style)
    for m in root.iter("measure"):
        for b in m.findall("barline"):
            rep = b.find("repeat")
            if rep is not None and rep.get("direction") == "forward" and b.get("location") != "left":
                b.set("location", "left")
                m.remove(b)
                m.insert(0, b)
    autobeam(root)
    accidentals(root)
    k = 0
    for n in root.iter("note"):
        k += 1
        n.set("id", f"n{k}")
    for i, p in enumerate(root.findall("part")):
        for j, m in enumerate(p.findall("measure")):
            m.set("id", f"m{i}-{j}")
    return root


FLAGS = {"eighth": 1, "16th": 2, "32nd": 3, "64th": 4}


def beam_measure(m, div, beats, bt):
    """Join short notes inside each beat with beams, the way printed music does."""
    for b in list(m.iter("beam")):
        b.getparent().remove(b)
    unit = 1.5 if bt == 8 and beats % 3 == 0 else (1 if bt >= 4 else 2)
    pos, voices = 0.0, {}
    for el in m:
        if el.tag == "backup":
            pos -= float(el.findtext("duration") or 0) / div
        elif el.tag == "forward":
            pos += float(el.findtext("duration") or 0) / div
        elif el.tag == "note" and el.find("chord") is None and el.find("grace") is None:
            flags = FLAGS.get(el.findtext("type"), 0) if el.find("rest") is None else 0
            run = voices.setdefault((el.findtext("voice"), el.findtext("staff")), [])
            run.append((int((pos + 1e-6) // unit), flags, el, pos))
            pos += float(el.findtext("duration") or 0) / div
    for run in voices.values():
        i = 0
        while i < len(run):
            j = i
            while j + 1 < len(run) and run[i][1] and run[j + 1][1] and run[j + 1][0] == run[i][0]:
                j += 1
            group = run[i:j + 1]
            if len(group) > 1:
                for k, (_, flags, el, _) in enumerate(group):
                    left = group[k - 1][1] if k else 0
                    right = group[k + 1][1] if k + 1 < len(group) else 0
                    for level in range(1, flags + 1):
                        a, b = left >= level, right >= level
                        word = "continue" if a and b else "end" if a else "begin" if b else \
                            ("backward hook" if left else "forward hook")
                        beam = etree.Element("beam", number=str(level))
                        beam.text = word
                        spot = el.find("notations")
                        spot = el.find("lyric") if spot is None else spot
                        spot.addprevious(beam) if spot is not None else el.append(beam)
            i = j + 1


def autobeam(root, only=None):
    """Beam a score that came without beams, or just one bar after a correction."""
    if only is None and root.find(".//beam") is not None:
        return
    for part in root.findall("part"):
        div, beats, bt = 1.0, 4, 4
        for m in part.findall("measure"):
            for a in m.findall("attributes"):
                try:
                    div = float(a.findtext("divisions") or div)
                    beats = int(a.findtext("time/beats") or beats)
                    bt = int(a.findtext("time/beat-type") or bt)
                except ValueError:
                    pass
            if only is None or m is only:
                beam_measure(m, div, beats, bt)


SIGNS = {-2: "flat-flat", -1: "flat", 0: "natural", 1: "sharp", 2: "double-sharp"}


def accidental_measure(m, fifths):
    """Print a sharp, flat or natural wherever a note differs from the key or from earlier in the bar."""
    sharps = "FCGDAEB"
    key = {s: 1 for s in sharps[:fifths]} if fifths > 0 else {s: -1 for s in sharps[::-1][:-fifths]} if fifths < 0 else {}
    timed, pos, last = [], 0.0, 0.0
    for el in m:
        dur = float(el.findtext("duration") or 0) if el.tag in ("note", "backup", "forward") else 0
        if el.tag == "backup":
            pos -= dur
        elif el.tag == "forward":
            pos += dur
        elif el.tag == "note":
            chord = el.find("chord") is not None
            at = last if chord else pos
            if not chord:
                last = pos
                if el.find("grace") is None:
                    pos += dur
            if el.find("pitch") is not None:
                timed.append((at, len(timed), el))
    now = {}
    for _, _, el in sorted(timed, key=lambda t: t[:2]):
        p = el.find("pitch")
        step, octave, alter = p.findtext("step"), p.findtext("octave"), int(float(p.findtext("alter") or 0))
        place = (el.findtext("staff"), step, octave)
        for old in el.findall("accidental"):
            el.remove(old)
        if any(t.get("type") == "stop" for t in el.findall("tie")):
            continue
        if now.get(place, key.get(step, 0)) != alter:
            a = etree.Element("accidental")
            a.text = SIGNS.get(alter, "natural")
            for tag in ("time-modification", "dot", "type", "voice", "duration", "pitch"):
                spots = el.findall(tag)
                if spots:
                    spots[-1].addnext(a)
                    break
        now[place] = alter


def accidentals(root, only=None):
    """For scores that arrive without printed signs, or one bar after a correction."""
    if only is None and root.find(".//accidental") is not None:
        return
    for part in root.findall("part"):
        fifths = 0
        for m in part.findall("measure"):
            for f in m.findall("attributes/key/fifths"):
                fifths = int(f.text or 0)
            if only is None or m is only:
                accidental_measure(m, fifths)


def titles(root):
    t = root.findtext("work/work-title") or root.findtext("movement-title") or ""
    by = ""
    for c in root.findall("identification/creator"):
        if c.get("type") in ("composer", None):
            by = (c.text or "").strip()
            break
    return " ".join(t.split())[:120], " ".join(by.split())[:80]


# ------------------------------------------------------------------ MIDI files
GRID = [(Fraction(4), "whole", 0), (Fraction(3), "half", 1), (Fraction(2), "half", 0), (Fraction(3, 2), "quarter", 1),
        (Fraction(1), "quarter", 0), (Fraction(3, 4), "eighth", 1), (Fraction(1, 2), "eighth", 0),
        (Fraction(1, 4), "16th", 0), (Fraction(1, 8), "32nd", 0)]
SHARP = [("C", 0), ("C", 1), ("D", 0), ("D", 1), ("E", 0), ("F", 0), ("F", 1), ("G", 0), ("G", 1), ("A", 0), ("A", 1), ("B", 0)]
FLAT = [("C", 0), ("D", -1), ("D", 0), ("E", -1), ("E", 0), ("F", 0), ("G", -1), ("G", 0), ("A", -1), ("A", 0), ("B", -1), ("B", 0)]
KEYS = {"C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7, "F": -1, "Bb": -2, "Eb": -3, "Ab": -4,
        "Db": -5, "Gb": -6, "Cb": -7, "Am": 0, "Em": 1, "Bm": 2, "F#m": 3, "C#m": 4, "G#m": 5, "D#m": 6, "A#m": 7,
        "Dm": -1, "Gm": -2, "Cm": -3, "Fm": -4, "Bbm": -5, "Ebm": -6, "Abm": -7}
DRUM_STAFF = {35: ("F", 4), 36: ("F", 4), 37: ("C", 5), 38: ("C", 5), 40: ("C", 5), 41: ("A", 4), 43: ("A", 4),
              45: ("D", 5), 47: ("D", 5), 48: ("E", 5), 50: ("E", 5), 42: ("G", 5), 46: ("G", 5), 44: ("D", 4),
              49: ("A", 5), 57: ("A", 5), 51: ("F", 5), 59: ("F", 5), 53: ("F", 5)}


def pieces(length):
    """Split a length into writable note values, longest first."""
    out = []
    while length >= Fraction(1, 8):
        for size, name, dots in GRID:
            if size <= length:
                out.append((size, name, dots))
                length -= size
                break
    return out


def midi_to_score(data):
    """Return (MusicXML root, exact timing by note id). The exact list keeps the real performance."""
    try:
        mid = mido.MidiFile(file=io.BytesIO(data), clip=True)
    except Exception as e:
        raise ImportError_("This MIDI file could not be read.") from e
    if mid.type == 2 or mid.ticks_per_beat <= 0:
        raise ImportError_("This unusual kind of MIDI file isn't supported.")
    tpq = mid.ticks_per_beat
    tempos, sigs, fifths, tracks = [], [], 0, {}
    for ti, track in enumerate(mid.tracks):
        now, name, prog, open_ = 0, "", {}, {}
        for msg in track:
            now += msg.time
            q = now / tpq
            if msg.type == "track_name":
                name = msg.name.strip()
            elif msg.type == "set_tempo":
                tempos.append((q, mido.tempo2bpm(msg.tempo)))
            elif msg.type == "time_signature":
                sigs.append((q, msg.numerator, msg.denominator))
            elif msg.type == "key_signature":
                fifths = KEYS.get(msg.key, 0)
            elif msg.type == "program_change":
                prog[msg.channel] = msg.program
            elif msg.type in ("note_on", "note_off"):
                key = (msg.channel, msg.note)
                tr = tracks.setdefault((ti, msg.channel), {"name": name, "notes": [], "pedal": []})
                tr["name"] = tr["name"] or name
                tr["program"] = prog.get(msg.channel, 0)
                if msg.type == "note_on" and msg.velocity:
                    open_.setdefault(key, []).append((q, msg.velocity))
                elif open_.get(key):
                    s, v = open_[key].pop(0)
                    tr["notes"].append((s, max(.03, q - s), msg.note, v))
            elif msg.type == "control_change" and msg.control == 64:
                tr = tracks.setdefault((ti, msg.channel), {"name": name, "notes": [], "pedal": [], "program": 0})
                tr["pedal"].append((q, msg.value >= 64))
    tracks = {k: t for k, t in tracks.items() if t["notes"]}
    if not tracks:
        raise ImportError_("There are no notes in this MIDI file.")
    end = max(s + d for t in tracks.values() for s, d, _, _ in t["notes"])
    if end > 8000:
        raise ImportError_("This MIDI file is too long to lay out as sheet music.")
    sigs = sorted(sigs) or [(0, 4, 4)]
    bars, pos, si = [], Fraction(0), 0
    while pos < Fraction(end).limit_denominator(64) or not bars:
        while si + 1 < len(sigs) and sigs[si + 1][0] <= float(pos) + .01:
            si += 1
        bars.append((pos, sigs[si][1], sigs[si][2]))
        pos += Fraction(sigs[si][1] * 4, sigs[si][2])

    root = etree.Element("score-partwise", version="4.0")
    plist = etree.SubElement(root, "part-list")
    exact, count = {}, 0
    for pi, ((ti, ch), tr) in enumerate(sorted(tracks.items())):
        pid, drums = f"P{pi + 1}", ch == 9
        two = not drums and tr["program"] < 8 and min(n[2] for n in tr["notes"]) < 55 < max(n[2] for n in tr["notes"])
        sp = etree.SubElement(plist, "score-part", id=pid)
        etree.SubElement(sp, "part-name").text = re.sub(r"[^\w \-.&']", "", tr["name"]) or ("Drum kit" if drums else f"Part {pi + 1}")
        si_ = etree.SubElement(sp, "score-instrument", id=pid + "-I1")
        etree.SubElement(si_, "instrument-name").text = "Instrument"
        mi = etree.SubElement(sp, "midi-instrument", id=pid + "-I1")
        etree.SubElement(mi, "midi-channel").text = "10" if drums else str(ch + 1)
        etree.SubElement(mi, "midi-program").text = str(tr["program"] + 1)
        part = etree.SubElement(root, "part", id=pid)
        snap = lambda x: Fraction(round(x * 8), 8) if drums else Fraction(round(x * 4), 4)
        staffs = {1: {}, 2: {}}
        for s, d, p, v in sorted(tr["notes"]):
            st = 2 if two and p < 60 else 1
            on = snap(s)
            staffs[st].setdefault(on, {})[p] = (s, d, v, max(Fraction(1, 4), snap(s + d) - on))
        for bi, (b0, beats, bt) in enumerate(bars):
            length = Fraction(beats * 4, bt)
            b1 = b0 + length
            m = etree.SubElement(part, "measure", number=str(bi + 1))
            if bi == 0 or bars[bi - 1][1:] != (beats, bt):
                at = etree.SubElement(m, "attributes")
                if bi == 0:
                    etree.SubElement(at, "divisions").text = "8"
                    etree.SubElement(etree.SubElement(at, "key"), "fifths").text = str(fifths)
                t = etree.SubElement(at, "time")
                etree.SubElement(t, "beats").text, etree.SubElement(t, "beat-type").text = str(beats), str(bt)
                if bi == 0:
                    if two:
                        etree.SubElement(at, "staves").text = "2"
                    low = not two and not drums and sum(n[2] for n in tr["notes"]) / len(tr["notes"]) < 57
                    clefs = [("percussion", None)] if drums else [("F", 4)] if low else [("G", 2)]
                    for ci, (sign, line) in enumerate(clefs + ([("F", 4)] if two else [])):
                        c = etree.SubElement(at, "clef", number=str(ci + 1))
                        etree.SubElement(c, "sign").text = sign
                        if line:
                            etree.SubElement(c, "line").text = str(line)
            if pi == 0:
                for q, bpm in tempos or ([(0, 120)] if bi == 0 else []):
                    if b0 <= q < b1:
                        d = etree.SubElement(m, "direction", placement="above")
                        met = etree.SubElement(etree.SubElement(d, "direction-type"), "metronome")
                        if len(tempos) > 12 and q > 0:      # performances drift: don't clutter the page
                            m.remove(d)
                            d = None
                        else:
                            etree.SubElement(met, "beat-unit").text = "quarter"
                            etree.SubElement(met, "per-minute").text = f"{bpm:.0f}"
                            off = int((Fraction(q).limit_denominator(64) - b0) * 8)
                            if off:
                                etree.SubElement(d, "offset").text = str(off)
                        s = etree.SubElement(m if d is None else d, "sound", tempo=f"{bpm:.3f}")
            for q, down in tr["pedal"]:
                if b0 <= q < b1:
                    etree.SubElement(m, "sound", {"damper-pedal": "yes" if down else "no"})
            for st in ([1, 2] if two else [1]):
                if st == 2:
                    etree.SubElement(etree.SubElement(m, "backup"), "duration").text = str(int(length * 8))
                group = staffs[st]
                onsets = sorted(o for o in group if b0 <= o < b1)
                carry = getattr_carry(tr, st, b0)
                cursor = b0
                todo = [(None, carry)] if carry else []
                todo += [(o, {p: g for p, g in group[o].items()}) for o in onsets]
                for j, (on, chord) in enumerate(todo):
                    at_ = b0 if on is None else on
                    if at_ < cursor:
                        continue
                    if at_ > cursor:
                        write(m, None, at_ - cursor, st, two, fifths, drums, pid, False, False, None, exact)
                        cursor = at_
                    nxt = todo[j + 1][0] if j + 1 < len(todo) else b1
                    space = nxt - at_
                    if space <= 0:
                        continue
                    want = max(g[3] for g in chord.values())
                    size = min(space, want)
                    over = want > space and nxt == b1 and any(g[3] > space for g in chord.values())
                    last = write(m, sorted(chord), size, st, two, fifths, drums, pid, on is None, over, chord, exact)
                    cursor += size
                    if over:
                        tr.setdefault("carry", {})[st, b1] = {
                            p: (None, 0, 0, g[3] - size) for p, g in chord.items()}
                if cursor < b1:
                    write(m, None, b1 - cursor, st, two, fifths, drums, pid, False, False, None, exact)
    return root, exact


def getattr_carry(tr, st, b0):
    return tr.get("carry", {}).get((st, b0))


def write(m, pitches, length, st, two, fifths, drums, pid, tied_in, tied_out, chord, exact):
    parts = pieces(length)
    for k, (size, name, dots) in enumerate(parts):
        for c, p in enumerate(pitches or [None]):
            n = etree.SubElement(m, "note")
            if c:
                etree.SubElement(n, "chord")
            if p is None:
                etree.SubElement(n, "rest")
            elif drums:
                u = etree.SubElement(n, "unpitched")
                step, octv = DRUM_STAFF.get(p, ("E", 5))
                etree.SubElement(u, "display-step").text, etree.SubElement(u, "display-octave").text = step, str(octv)
            else:
                step, alter = (FLAT if fifths < 0 else SHARP)[p % 12]
                pe = etree.SubElement(n, "pitch")
                etree.SubElement(pe, "step").text = step
                if alter:
                    etree.SubElement(pe, "alter").text = str(alter)
                etree.SubElement(pe, "octave").text = str(p // 12 - 1)
            etree.SubElement(n, "duration").text = str(int(size * 8))
            stop, start = tied_in or k > 0, tied_out or k < len(parts) - 1
            if p is not None:
                if stop:
                    etree.SubElement(n, "tie", type="stop")
                if start:
                    etree.SubElement(n, "tie", type="start")
                if not stop and chord[p][0] is not None:      # remember the real timing (and drum)
                    n.set("exact", f"{chord[p][0]:.5f},{chord[p][1]:.5f},{chord[p][2]}")
                if drums:
                    n.set("drum", str(p))
            etree.SubElement(n, "voice").text = "5" if st == 2 else "1"
            etree.SubElement(n, "type").text = name
            for _ in range(dots):
                etree.SubElement(n, "dot")
            if drums and p in (42, 44, 46, 49, 51, 53, 57, 59):
                etree.SubElement(n, "notehead").text = "x"
            if two:
                etree.SubElement(n, "staff").text = str(st)
            if p is not None and (stop or start):
                nt = etree.SubElement(n, "notations")
                if stop:
                    etree.SubElement(nt, "tied", type="stop")
                if start:
                    etree.SubElement(nt, "tied", type="start")


def collect_exact(root):
    """After ids are given out, pull the remembered MIDI timing into a plain dictionary."""
    exact = {}
    for n in root.iter("note"):
        if n.get("exact"):
            a = n.attrib.pop("exact").split(",")
            exact[n.get("id")] = [float(a[0]), float(a[1]), int(a[2])]
        if n.get("drum"):
            exact.setdefault("drums", {})[n.get("id")] = int(n.attrib.pop("drum"))
    return exact


def load(filename, data):
    """Returns (normalised MusicXML root, exact timing)."""
    low = filename.lower()
    if low.endswith(".mxl"):
        return normalise(parse(unzip_mxl(data))), {}
    if low.endswith((".mid", ".midi")):
        root, _ = midi_to_score(data)
        root = normalise(root)
        return root, collect_exact(root)
    if low.endswith((".musicxml", ".xml")):
        return normalise(parse(data)), {}
    if low.endswith((".mscz", ".mscx")):
        raise ImportError_("MuseScore's own files can't be opened directly. In MuseScore choose File → Export → MusicXML.")
    raise ImportError_("That kind of file isn't supported. Try PDF, a photo, MusicXML (.mxl, .musicxml) or MIDI.")


def layout(root):
    """Where every note and bar sits on the original pages, for the page view."""
    notes, bars = {}, []
    for n in root.iter("note"):
        if n.get("at"):
            notes[n.get("id")] = [float(v) for v in n.get("at").split(",")] + [1 if n.get("doubt") else 0]
    for part in root.findall("part"):
        for i, m in enumerate(part.findall("measure")):
            while len(bars) <= i:
                bars.append(None)
            if m.get("box"):
                b = [float(v) for v in m.get("box").split(",")]
                a = bars[i]
                bars[i] = b if a is None or a[0] != b[0] else [a[0], min(a[1], b[1]), min(a[2], b[2]), max(a[3], b[3]), max(a[4], b[4])]
    return {"notes": notes, "bars": bars} if notes and any(bars) else None


def plain(root):
    """The score without our own extra attributes, for drawing and for saving a copy."""
    for el in root.iter("note", "measure"):
        for k in ("at", "box", "doubt", "high", "lift", "off", "oct", "ink", "spare", "ai", "hint"):
            el.attrib.pop(k, None)
    return dump(root)
