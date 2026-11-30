"""
The performer: turns a written score (MusicXML) into a performance.

It reads every note plus the instructions around it (dynamics, hairpins, tempo
words, staccato, slurs, pedal, repeats, trills ...) and works out exactly when each
note should sound, for how long, and how loudly. The browser then plays that list.

All musical positions are in quarter notes ("q"). Seconds are worked out at the end.
"""
import bisect
import re
from dataclasses import dataclass, field

from lxml import etree

STEP = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
LEVEL = {"pppppp": 8, "ppppp": 10, "pppp": 14, "ppp": 24, "pp": 36, "p": 50, "mp": 64,
         "mf": 78, "f": 94, "ff": 110, "fff": 120, "ffff": 126, "fffff": 127, "n": 4}
ACCENT_DYN = {"sf", "sfz", "sffz", "fz", "rf", "rfz", "sfp", "sfpp", "fp", "pf", "sfzp"}
TYPE_Q = {"maxima": 32, "long": 16, "breve": 8, "whole": 4, "half": 2, "quarter": 1,
          "eighth": .5, "16th": .25, "32nd": .125, "64th": .0625, "128th": .03125}
TEMPO_WORDS = [
    ("prestissimo", 190), ("presto", 176), ("vivacissimo", 168), ("vivace", 156),
    ("allegro moderato", 116), ("allegro con brio", 144), ("allegretto", 108),
    ("allegro", 132), ("moderato", 108), ("andantino", 88), ("andante", 78),
    ("adagietto", 70), ("adagio", 66), ("larghetto", 62), ("larghissimo", 24),
    ("largo", 50), ("lento", 54), ("grave", 40),
]
# Where drum-kit notes sit on a five-line percussion staff -> General MIDI drum.
DRUM_POS = {("E", 4): 36, ("D", 4): 44, ("F", 4): 36, ("G", 4): 43, ("A", 4): 43, ("B", 4): 47,
            ("C", 5): 38, ("D", 5): 47, ("E", 5): 48, ("F", 5): 51, ("G", 5): 42, ("A", 5): 49,
            ("B", 5): 57, ("C", 6): 55}
DRUM_POS_X = {**DRUM_POS, ("C", 5): 37, ("D", 5): 53, ("F", 4): 44}
DRUM_NAME = {35: "Kick", 36: "Kick", 37: "Rim", 38: "Snare", 39: "Clap", 40: "Snare", 41: "Lo tom",
             42: "Hat", 43: "Lo tom", 44: "Pedal hat", 45: "Tom", 46: "Open hat", 47: "Tom",
             48: "Hi tom", 49: "Crash", 50: "Hi tom", 51: "Ride", 52: "China", 53: "Bell",
             54: "Tamb", 55: "Splash", 56: "Cowbell", 57: "Crash", 59: "Ride"}
NAME_PROGRAM = [  # (word in the part name, General MIDI program 0-127)
    ("electric piano", 4), ("harpsichord", 6), ("celesta", 8), ("glockenspiel", 9), ("vibraphone", 11),
    ("marimba", 12), ("xylophone", 13), ("organ", 19), ("accordion", 21), ("harmonica", 22),
    ("electric guitar", 27), ("e-guitar", 27), ("electric bass", 33), ("bass guitar", 33),
    ("guitar", 24), ("ukulele", 24), ("contrabass", 43), ("double bass", 43), ("violin", 40),
    ("viola", 41), ("cello", 42), ("harp", 46), ("timpani", 47), ("strings", 48), ("choir", 52),
    ("soprano sax", 64), ("alto sax", 65), ("tenor sax", 66), ("baritone sax", 67), ("sax", 65),
    ("soprano", 52), ("alto", 52), ("tenor", 52), ("voice", 52), ("vocal", 52), ("bass clarinet", 71),
    ("clarinet", 71), ("bassoon", 70), ("english horn", 69), ("oboe", 68), ("piccolo", 72),
    ("flute", 73), ("recorder", 74), ("trumpet", 56), ("trombone", 57), ("tuba", 58), ("horn", 60),
    ("banjo", 105), ("sitar", 104), ("piano", 0), ("keyboard", 0), ("bass", 33),
]
SOUND_PROGRAM = [("drum", -1), ("percussion", -1), ("pluck.guitar.electric", 27), ("pluck.guitar", 24),
                 ("pluck.bass", 33), ("strings.violin", 40), ("strings.viola", 41), ("strings.cello", 42),
                 ("strings.contrabass", 43), ("wind.flutes", 73), ("voice", 52), ("keyboard.organ", 19)]


def num(el, path, default=None):
    """Read a number from a child element, or fall back to the default."""
    text = el.findtext(path)
    try:
        return float(text)
    except (TypeError, ValueError):
        return default


@dataclass
class Note:
    id: str
    part: str
    staff: int
    voice: str
    m: int
    on: float                 # written position inside the piece
    dur: float
    midi: int = None
    step: str = None
    alter: int = 0
    octave: int = None
    label: str = ""
    grace: bool = False
    chord: bool = False
    tie_start: bool = False
    tie_stop: bool = False
    marks: set = field(default_factory=set)
    slur: bool = False
    slur_end: bool = False
    tremolo: int = 0
    fifths: int = 0
    ids: list = None          # this note plus notes tied onto it


@dataclass
class Measure:
    i: int
    number: str
    start: float
    length: float
    beats: int
    beat_type: int
    fwd: bool = False
    back: int = 0             # 0 = no repeat, otherwise total times to play
    ending: set = None
    jump: dict = field(default_factory=dict)


def guess_program(sp, name):
    """Decide which instrument a part should sound like. -1 means drum kit."""
    channel = num(sp, ".//midi-channel")
    if channel == 10:
        return -1
    low = (name or "").lower()
    if re.search(r"drum|percussion|\bkit\b", low):
        return -1
    program = num(sp, ".//midi-program")
    if program:
        return int(min(127, max(0, program - 1)))
    sound = (sp.findtext(".//instrument-sound") or "").lower()
    for key, p in SOUND_PROGRAM:
        if key in sound:
            return p
    for key, p in NAME_PROGRAM:
        if key in low:
            return p
    return 0


class Terms(dict):
    """Remembers every place a mark is used, not just the first."""
    def __init__(self):
        super().__init__()
        self.places = {}

    def setdefault(self, name, q):
        self.places.setdefault(name, set()).add(q)
        return super().setdefault(name, q)


class Performer:
    def __init__(self, root, overrides=None, exact=None, scanned=False):
        self.root = root
        self.overrides = overrides or {}   # instrument changes the user made
        self.exact = exact or {}           # unrounded timing for imported MIDI files
        self.scanned = scanned
        self.notes, self.measures, self.parts = [], [], []
        self.dyn, self.wedges, self.tempos, self.ramps, self.pedals = [], [], [], [], []
        self.warnings, self.terms, self.swing_at = [], Terms(), None
        self.read()

    # ---------------------------------------------------------------- reading
    def read(self):
        lengths = {}
        part_els = self.root.findall("part")
        for part in part_els:                      # first pass: how long is each bar?
            div, beats, bt = 1.0, 4, 4
            for i, m in enumerate(part.findall("measure")):
                pos = far = 0.0
                for el in m:
                    if el.tag == "attributes":
                        div = num(el, "divisions", div) or 1
                        if el.find("time/beats") is not None:
                            beats, bt = self.time_of(el, beats, bt)
                    elif el.tag == "note" and el.find("chord") is None and el.find("grace") is None:
                        pos += num(el, "duration", 0) / div
                    elif el.tag == "forward":
                        pos += num(el, "duration", 0) / div
                    elif el.tag == "backup":
                        pos -= num(el, "duration", 0) / div
                    far = max(far, pos)
                # an empty bar lasts as long as the time signature says
                cur = lengths.setdefault(i, [0.0, beats, bt])
                cur[0] = max(cur[0], far)
                if part is part_els[0]:
                    cur[1], cur[2] = beats, bt
        start = 0.0
        for i in sorted(lengths):
            length, beats, bt = lengths[i]
            length = length or beats * 4 / bt
            self.measures.append(Measure(i, str(i + 1), start, length, beats, bt))
            start += length
        self.total = start

        score_parts = {sp.get("id"): sp for sp in self.root.findall("part-list/score-part")}
        for part in part_els:
            pid = part.get("id")
            sp = score_parts.get(pid)
            name = (sp.findtext("part-name") if sp is not None else "") or ""
            program = guess_program(sp, name) if sp is not None else 0
            drums = program == -1
            if sp is not None and not drums and part.find(".//unpitched") is not None:
                drums = True
            over = self.overrides.get(pid)
            if over is not None:
                drums = over == -1
                program = over
            unp = {}
            if sp is not None:
                for mi in sp.findall("midi-instrument"):
                    val = num(mi, "midi-unpitched")
                    if val:
                        unp[mi.get("id")] = int(val) - 1
            staves = max([int(num(a, "staves", 1)) for a in part.iter("attributes")] or [1])
            clean = re.sub(r"\s+", " ", name).strip()
            self.parts.append({"id": pid, "name": clean or f"Part {len(self.parts) + 1}", "staves": staves,
                               "program": 0 if drums else max(0, program), "drums": drums})
            self.read_part(part, pid, drums, unp, staves)

    @staticmethod
    def time_of(attrs, beats, bt):
        try:
            total = sum(int(x) for x in re.split(r"\+", attrs.findtext("time/beats")))
            return total, int(attrs.findtext("time/beat-type"))
        except (TypeError, ValueError):
            return beats, bt

    def read_part(self, part, pid, drums, unp, staves):
        div, fifths, chroma = 1.0, 0, 0
        open_slurs, open_wedges = {}, {}
        ending = None
        tabs = set()
        for i, m in enumerate(part.findall("measure")):
            mm = self.measures[i]
            if m.get("number"):
                mm.number = m.get("number")
            pos, last_on = 0.0, 0.0
            expected = mm.length
            for el in m:
                if el.tag == "attributes":
                    div = num(el, "divisions", div) or 1
                    fifths = int(num(el, "key/fifths", fifths))
                    for clef in el.findall("clef"):
                        n = int(clef.get("number") or 1)
                        # Guitars and basses sound an octave below the page. Files already
                        # allow for that, but a picture only shows what is written.
                        if self.scanned and 24 <= self.overrides.get(pid, 0) <= 37:
                            chroma = -12 if not num(clef, "clef-octave-change", 0) else 0
                        (tabs.add if clef.findtext("sign") == "TAB" else tabs.discard)(n)
                    tr = el.find("transpose")
                    if tr is not None:
                        chroma = int(num(tr, "chromatic", 0) + 12 * num(tr, "octave-change", 0))
                elif el.tag == "note":
                    dur = num(el, "duration", 0) / div
                    chord, grace = el.find("chord") is not None, el.find("grace") is not None
                    on = last_on if chord else pos
                    if not chord:
                        last_on = pos
                        if not grace:
                            pos += dur
                    if el.find("rest") is not None or el.find("cue") is not None:
                        continue
                    n = self.read_note(el, pid, i, mm.start + on, dur, grace, chord, drums, unp, chroma)
                    n.fifths = fifths
                    self.read_notations(el, n, open_slurs)
                    self.notes.append(n)
                elif el.tag == "backup":
                    pos = max(0.0, pos - num(el, "duration", 0) / div)
                elif el.tag == "forward":
                    pos += num(el, "duration", 0) / div
                elif el.tag == "direction":
                    off = num(el, "offset", 0) / div
                    self.read_direction(el, pid, mm, mm.start + min(expected, max(0, pos + off)), open_wedges, part)
                elif el.tag == "sound":
                    self.read_sound(el, pid, mm, mm.start + pos)
                elif el.tag == "barline":
                    rep, end = el.find("repeat"), el.find("ending")
                    if rep is not None:
                        if rep.get("direction") == "forward":
                            mm.fwd = True
                        else:
                            mm.back = int(rep.get("times") or 2)
                    if end is not None:
                        if end.get("type") == "start":
                            ending = {int(x) for x in re.findall(r"\d+", end.get("number") or "1")} or {1}
                        mm.ending = ending or mm.ending
                        if end.get("type") in ("stop", "discontinue"):
                            ending = None
                            continue
            if ending:
                mm.ending = ending
        # A guitar part often shows the same music twice (notes + tab). Sound it once.
        if tabs and staves > len(tabs):
            for n in self.notes:
                if n.part == pid and n.staff in tabs:
                    n.midi = None

    def read_note(self, el, pid, i, on, dur, grace, chord, drums, unp, chroma):
        n = Note(el.get("id") or "", pid, int(num(el, "staff", 1)), el.findtext("voice") or "1", i, on, dur,
                 grace=grace, chord=chord)
        p, u = el.find("pitch"), el.find("unpitched")
        if p is not None:
            n.step, n.octave = p.findtext("step"), int(num(p, "octave", 4))
            n.alter = int(round(num(p, "alter", 0)))
        elif u is not None:
            n.step, n.octave = u.findtext("display-step") or "C", int(num(u, "display-octave", 5))
        if n.step not in STEP:
            return n
        if drums or u is not None:
            inst = el.find("instrument")
            key = inst.get("id") if inst is not None else None
            x_head = (el.findtext("notehead") or "") in ("x", "cross", "circle-x", "diamond")
            n.midi = unp.get(key) or (DRUM_POS_X if x_head else DRUM_POS).get((n.step, n.octave), 38)
            n.midi = self.exact.get("drums", {}).get(n.id, n.midi)
            n.label = DRUM_NAME.get(n.midi, "Perc")
            n.step = None
        else:
            n.midi = 12 * (n.octave + 1) + STEP[n.step] + n.alter + chroma
            n.midi = min(127, max(0, n.midi))
            sign = {-2: "bb", -1: "b", 0: "", 1: "#", 2: "x"}.get(n.alter, "")
            n.label = n.step + sign
        for t in el.findall("tie"):
            if t.get("type") == "start":
                n.tie_start = True
            elif t.get("type") == "stop":
                n.tie_stop = True
        return n

    def read_notations(self, el, n, open_slurs):
        key = (n.part, n.voice)
        for nt in el.findall("notations"):
            for tag in ("articulations", "ornaments", "technical"):
                for group in nt.findall(tag):
                    n.marks.update(c.tag for c in group if isinstance(c.tag, str))
                    trem = group.find("tremolo")
                    if trem is not None and trem.get("type", "single") == "single":
                        try:
                            n.tremolo = int(trem.text or 3)
                        except ValueError:
                            n.tremolo = 3
            for tag in ("fermata", "arpeggiate"):
                if nt.find(tag) is not None:
                    n.marks.add(tag)
            for s in nt.findall("slur"):
                k = key + (s.get("number") or "1",)
                if s.get("type") == "start":
                    open_slurs[k] = True
                elif s.get("type") == "stop":
                    open_slurs.pop(k, None)
                    n.slur_end = True
        n.slur = any(k[:2] == key for k in open_slurs)
        if "fermata" in n.marks:
            self.ramps.append(("fermata", n.on, n.on + n.dur))
        for mark in n.marks:
            self.terms.setdefault(mark, n.on)
        if n.grace:
            self.terms.setdefault("grace", n.on)
        if n.tie_start:
            self.terms.setdefault("tie", n.on)
        if n.slur:
            self.terms.setdefault("slur", n.on)

    def read_direction(self, el, pid, mm, q, open_wedges, part):
        staff = int(num(el, "staff", 0))
        for dt in el.findall("direction-type"):
            for d in dt.findall("dynamics"):
                for c in d:
                    name = c.text.strip() if c.tag == "other-dynamics" and c.text else c.tag
                    self.add_dynamic(pid, staff, q, name)
            for w in dt.findall("wedge"):
                k = w.get("number") or "1"
                if w.get("type") in ("crescendo", "diminuendo"):
                    open_wedges[k] = (w.get("type"), q)
                    self.terms.setdefault(w.get("type"), q)
                elif w.get("type") == "stop" and k in open_wedges:
                    kind, start = open_wedges.pop(k)
                    self.wedges.append((pid, kind, start, q))
            for p in dt.findall("pedal"):
                if p.get("type") in ("start", "stop", "change", "resume", "discontinue"):
                    self.pedals.append((pid, q, p.get("type")))
                    self.terms.setdefault("pedal", q)
            met = dt.find("metronome")
            if met is not None and met.find("per-minute") is not None:
                found = re.search(r"[\d.]+", met.findtext("per-minute") or "")
                unit = TYPE_Q.get(met.findtext("beat-unit"), 1)
                if met.find("beat-unit-dot") is not None:
                    unit *= 1.5
                if found and float(found.group()) > 0:
                    self.tempos.append((q, float(found.group()) * unit, 1))
            for w in dt.findall("words"):
                self.read_words((w.text or "").strip(), pid, staff, q, mm)
            if dt.find("segno") is not None:
                mm.jump["segno"] = True
            if dt.find("coda") is not None:
                mm.jump["coda"] = True
        for s in el.findall("sound"):
            self.read_sound(s, pid, mm, q)

    def add_dynamic(self, pid, staff, q, name):
        if name in LEVEL or name in ACCENT_DYN:
            self.dyn.append((pid, staff, q, name))
            self.terms.setdefault(name, q)

    def read_words(self, text, pid, staff, q, mm):
        low = text.lower()
        if not low:
            return
        for tok in re.findall(r"\b(?:p{1,4}|f{1,4}|mp|mf|sfz?)\b", text):
            if text.strip() == tok or len(text) < 12 and tok in text.split():
                self.add_dynamic(pid, staff, q, tok)
        if re.match(r"(poco )?(a poco )?cresc", low):
            self.wedges.append((pid, "crescendo", q, None))
            self.terms.setdefault("crescendo", q)
        elif re.match(r"(poco )?(a poco )?(dim|decresc|morendo)", low):
            self.wedges.append((pid, "diminuendo", q, None))
            self.terms.setdefault("diminuendo", q)
        for word in ("ritardando", "rit", "rall", "ritenuto", "allargando", "calando"):
            if re.search(rf"\b{word}", low):
                self.ramps.append(("slow", q, None))
                self.terms.setdefault("rit", q)
                break
        if re.search(r"\b(accel|stringendo)", low):
            self.ramps.append(("fast", q, None))
            self.terms.setdefault("accel", q)
        if re.search(r"a tempo|tempo primo|tempo i\b", low):
            self.tempos.append((q, None, 2))
            self.terms.setdefault("a tempo", q)
        else:
            for word, bpm in TEMPO_WORDS:
                if re.search(rf"\b{word}\b", low):
                    self.tempos.append((q, bpm, 0))
                    self.terms.setdefault(word, q)
                    break
        for word in ("dolce", "cantabile", "legato", "espressivo", "staccato", "una corda", "tre corde"):
            if word in low:
                self.terms.setdefault(word, q)
        if re.search(r"\bswing\b", low) and "no swing" not in low:
            self.swing_at = q if self.swing_at is None else min(q, self.swing_at)
            self.terms.setdefault("swing", q)
        if re.search(r"\bd\.?\s?c\.?|da capo", low):
            mm.jump["dacapo"] = True
        if re.search(r"\bd\.?\s?s\.?(\s|$)|dal segno", low):
            mm.jump["dalsegno"] = True
        if re.search(r"\bto coda", low):
            mm.jump["tocoda"] = True
        if low in ("fine", "fine."):
            mm.jump["fine"] = True

    def read_sound(self, s, pid, mm, q):
        try:
            if s.get("tempo"):
                bpm = float(s.get("tempo"))
                if bpm > 0:
                    self.tempos.append((q, bpm, 2))
        except ValueError:
            pass
        for k in ("dacapo", "dalsegno", "tocoda", "fine", "segno", "coda"):
            if s.get(k) and s.get(k) != "no":
                mm.jump[k] = True
        if s.find("swing") is not None and s.find("swing/straight") is None:
            self.swing_at = q if self.swing_at is None else min(q, self.swing_at)
        if s.get("damper-pedal") in ("yes", "no"):
            self.pedals.append((pid, q, "start" if s.get("damper-pedal") == "yes" else "stop"))

    # ------------------------------------------------------ order of the bars
    def play_order(self):
        """Follow repeats, 1st/2nd endings, D.C., D.S., Fine and Coda."""
        ms, order = self.measures, []
        i, start, jumped, ended, limit = 0, 0, False, False, len(self.measures) * 12 + 64
        passes, pass_no = {}, 1
        segno = next((m.i for m in ms if m.jump.get("segno")), 0)
        codas = [m.i for m in ms if m.jump.get("coda")]
        while i < len(ms) and len(order) < limit:
            m = ms[i]
            if m.fwd and i != start:
                start, pass_no = i, 1
            if m.ending and pass_no not in m.ending and not jumped:
                i += 1
                continue
            if jumped and m.ending and max(m.ending) == 1 and any(
                    x.ending and 2 in x.ending for x in ms[i + 1:i + 9]):
                i += 1          # after D.C./D.S. take the last ending
                continue
            order.append(i)
            if jumped and m.jump.get("fine"):
                break
            if jumped and m.jump.get("tocoda") and codas and codas[-1] > i:
                i = start = codas[-1]          # from the coda on, repeats count again
                jumped, ended, pass_no = False, True, 1
                continue
            if m.back and not jumped:
                done = passes.get(i, 1)
                last_pass = max(m.ending) if m.ending else m.back
                total = last_pass + 1 if m.ending else m.back
                if done < total and pass_no <= last_pass:
                    passes[i] = done + 1
                    pass_no += 1
                    i = start
                    continue
                if not (i + 1 < len(ms) and ms[i + 1].ending):
                    start, pass_no = i + 1, 1
            elif m.ending and not (i + 1 < len(ms) and ms[i + 1].ending):
                start, pass_no = i + 1, 1
            if not jumped and not ended and (m.jump.get("dacapo") or m.jump.get("dalsegno")):
                jumped = True
                i = segno if m.jump.get("dalsegno") else 0
                continue
            i += 1
        return order

    # --------------------------------------------------------------- loudness
    def build_dynamics(self):
        """For every part make a list of (position, level) the notes can look up."""
        self.curves = {}
        for p in self.parts:
            pid = p["id"]
            marks = sorted((d for d in self.dyn if d[0] == pid), key=lambda d: d[2])
            for staff in range(1, p["staves"] + 1):
                points, hits = [(0.0, 78)], {}
                for _, st, q, name in marks:
                    # A mark under one staff speaks for the whole part, unless the
                    # other staff has its own mark at the same moment.
                    if st and st != staff and any(o[1] == staff and o[2] == q for o in marks):
                        continue
                    if name in ACCENT_DYN:
                        hits[q] = name
                        if name in ("fp", "sfp", "sfpp", "sfzp"):
                            points.append((q + .05, 50))
                    else:
                        points.append((q, LEVEL[name]))
                points.sort(key=lambda x: x[0])
                ramps = []
                for _, kind, a, b in sorted((w for w in self.wedges if w[0] == pid), key=lambda w: w[2]):
                    nxt = next((x for x in points if x[0] > a + 1e-6), None)
                    if b is None:
                        b = min(nxt[0] if nxt else a + 8, a + 16)
                    if b <= a:
                        continue
                    base = self.level(points, ramps, a)
                    sign = 1 if kind == "crescendo" else -1
                    target = base + sign * 18
                    if nxt and nxt[0] <= b + 1.01 and (nxt[1] - base) * sign > 0:
                        target = nxt[1]
                    target = max(14, min(126, target))
                    ramps.append((a, b, base, target))
                    if not nxt or nxt[0] > b + 1e-6:
                        points.append((b, target))
                        points.sort(key=lambda x: x[0])
                self.curves[pid, staff] = (points, ramps, hits)

    @staticmethod
    def level(points, ramps, q):
        for a, b, v0, v1 in ramps:
            if a <= q < b:
                return v0 + (v1 - v0) * (q - a) / (b - a)
        i = bisect.bisect_right([p[0] for p in points], q + 1e-6) - 1
        return points[max(0, i)][1]

    def velocity(self, n):
        points, ramps, hits = self.curves.get((n.part, n.staff)) or self.curves.get((n.part, 1))
        v = self.level(points, ramps, n.on)
        if hits.get(n.on):
            v = max(v + 24, 96)
        if "strong-accent" in n.marks:
            v += 24
        elif "accent" in n.marks:
            v += 16
        # The natural lean on the first beat that players do without thinking.
        inside = n.on - self.measures[n.m].start
        v += 3 if inside < 1e-6 else (-2 if abs(inside - round(inside)) > 1e-6 else 0)
        if n.grace:
            v -= 8
        return int(max(8, min(127, round(v))))

    # ------------------------------------------------------------------ tempo
    def build_tempo(self):
        """Written tempo as a list of (position, beats-per-minute) steps."""
        best = {}
        for q, bpm, rank in self.tempos:          # an exact number beats a word
            if q not in best or rank >= best[q][1] and bpm is not None or best[q][0] is None:
                best[q] = (bpm, rank)
        steps, main, current = [], 100.0, 100.0
        if 0.0 not in best or best[0.0][0] is None:
            steps.append((0.0, 100.0))
        for q in sorted(best):
            bpm = best[q][0]
            if bpm is None:
                bpm = main
            else:
                main = bpm
            steps.append((q, float(min(400, max(15, bpm)))))
        out = list(steps)

        def at(q):
            return steps[max(0, bisect.bisect_right([s[0] for s in steps], q + 1e-6) - 1)][1]

        holds = {}
        for kind, a, b in self.ramps:
            if kind == "fermata":
                holds[a] = max(holds.get(a, 0), b)
                continue
            nxt = next((s[0] for s in steps if s[0] > a + 1e-6), None)
            end = min(nxt if nxt is not None else self.total, a + 8, self.total)
            base, goal = at(a), at(a) * (.72 if kind == "slow" else 1.25)
            k, count = a, max(2, int((end - a) * 2))
            out = [s for s in out if not a < s[0] < end]
            for j in range(count):
                out.append((a + (end - a) * j / count, base + (goal - base) * (j + 1) / count))
            if end < self.total - 1e-6 and nxt != end:
                out.append((end, base))
        out.sort(key=lambda s: s[0])
        for a, b in holds.items():                # fermata: linger on the note
            before = [s for s in out if s[0] <= a + 1e-6][-1][1]
            after = [s for s in out if s[0] <= b + 1e-6][-1][1]
            out = [s for s in out if not a - 1e-6 <= s[0] < b - 1e-6] + [(a, before * .55)]
            if not any(abs(s[0] - b) < 1e-6 for s in out):
                out.append((b, after))
            out.sort(key=lambda s: s[0])
        dedup = {}
        for q, bpm in out:
            dedup[round(q, 5)] = bpm
        self.tempo = sorted(dedup.items())

    # ------------------------------------------------------------ performance
    def merge_ties(self):
        """Two tied notes are one longer sound. Keep both ids so both light up."""
        self.notes.sort(key=lambda n: (n.on, n.midi or 0))
        waiting, kept = {}, []
        for n in self.notes:
            n.ids = [(n.id, n.on, n.dur)]
            if n.midi is None:
                continue
            key = (n.part, n.midi)
            prev = waiting.get(key)
            if n.tie_stop and prev is not None and abs(prev.on + prev.dur - n.on) < .02:
                prev.dur += n.dur
                prev.ids.append((n.id, n.on, n.dur))
                prev.marks |= n.marks & {"fermata"}
                if not n.tie_start:
                    waiting.pop(key)
                continue
            kept.append(n)
            if n.tie_start:
                waiting[key] = n
        self.sounding = kept

    def neighbour(self, n, direction):
        """The next note up or down inside the current key."""
        if n.step is None:
            return n.midi + 2 * direction
        order = "CDEFGAB"
        j = order.index(n.step) + direction
        step, octave = order[j % 7], n.octave + (j // 7)
        sharps, f = "FCGDAEB", n.fifths
        alter = 1 if f > 0 and step in sharps[:f] else (-1 if f < 0 and step in sharps[::-1][:-f] else 0)
        shift = n.midi - (12 * (n.octave + 1) + STEP[n.step] + n.alter)
        return 12 * (octave + 1) + STEP[step] + alter + shift

    def perform(self):
        self.build_dynamics()
        self.build_tempo()
        self.merge_ties()
        groups = {}
        for n in self.sounding:
            groups.setdefault((n.part, n.staff, n.voice, n.on), []).append(n)
        written = []      # events on the written (unrepeated) timeline
        for (part, staff, voice, on), chord in sorted(groups.items(), key=lambda g: g[0][3]):
            graces = [n for n in chord if n.grace]
            mains = [n for n in chord if not n.grace]
            runs = []
            for g in graces:
                if g.chord and runs:
                    runs[-1].append(g)
                else:
                    runs.append([g])
            lead, shift = .11 * len(runs), 0.0
            m_start = self.measures[chord[0].m].start
            if runs and on - m_start < lead:
                shift = lead - (on - m_start)      # no room before the bar: borrow from the note
            for k, run in enumerate(runs):
                for g in run:
                    t = on + shift - lead + .11 * k
                    written.append(self.event(g, t, .12, self.velocity(g)))
            mains.sort(key=lambda n: n.midi)
            touch = {"accent", "strong-accent", "staccato", "staccatissimo", "tenuto", "detached-legato"}
            shared = set().union(*[n.marks & touch for n in mains]) if mains else set()
            for n in mains:                        # a touch mark belongs to the whole chord
                n.marks |= shared
                n.slur = any(x.slur for x in mains)
            roll = any("arpeggiate" in n.marks for n in mains)
            for k, n in enumerate(mains):
                t = on + shift + (.07 * k if roll else 0)
                written.extend(self.realise(n, t, max(.05, n.dur - (t - on))))
        self.check_bars()
        return self.unroll(written)

    def realise(self, n, t, dur):
        v, marks = self.velocity(n), n.marks
        if n.id in self.exact:
            e = self.exact[n.id]
            return [self.event(n, e[0], e[1], e[2])]
        drums = n.step is None
        trill = marks & {"trill-mark", "wavy-line"}
        if trill and dur >= .4 and not drums:
            up, out, k = self.neighbour(n, 1), [], 0
            unit, pos = dur / max(4, round(dur * 8)), 0.0
            while pos < dur - 1e-6:
                out.append(self.event(n, t + pos, unit * .98, v - (k % 2) * 4, up if k % 2 else n.midi))
                pos, k = pos + unit, k + 1
            return out
        if marks & {"mordent", "inverted-mordent"} and dur >= .25 and not drums:
            other = self.neighbour(n, -1 if "mordent" in marks else 1)
            u = min(.125, dur / 4)
            return [self.event(n, t, u, v), self.event(n, t + u, u, v - 4, other),
                    self.event(n, t + 2 * u, dur - 2 * u, v)]
        if marks & {"turn", "inverted-turn"} and dur >= .25 and not drums:
            a, b = self.neighbour(n, 1), self.neighbour(n, -1)
            if "inverted-turn" in marks:
                a, b = b, a
            u = min(.25, dur / 4)
            seq = [a, n.midi, b, n.midi]
            return [self.event(n, t + u * k, u if k < 3 else dur - 3 * u, v, p) for k, p in enumerate(seq)]
        if n.tremolo:
            unit = 1 / 2 ** n.tremolo
            count = max(1, round(dur / unit))
            return [self.event(n, t + k * dur / count, dur / count * .95, v) for k in range(count)]
        factor = .93
        if "staccatissimo" in marks or "spiccato" in marks:
            factor = .3
        elif "staccato" in marks:
            factor = .75 if "tenuto" in marks else .5
        elif "detached-legato" in marks:
            factor = .75
        elif "tenuto" in marks:
            factor = 1.0
        elif n.slur:
            factor = 1.02
        elif n.slur_end:
            factor = .88
        return [self.event(n, t, dur * factor, v)]

    def event(self, n, t, dur, vel, midi=None):
        return {"n": n, "t": t, "d": max(.03, dur), "v": int(max(6, min(127, vel))), "p": midi or n.midi}

    def check_bars(self):
        """Point out bars that do not add up, so scanning mistakes are easy to find."""
        for idx, m in enumerate(self.measures):
            want = m.beats * 4 / m.beat_type
            first = idx == 0
            last = idx == len(self.measures) - 1
            if m.length > want + .01 or (m.length < want - .01 and not first and not last
                                         and not m.back and not (m.ending or m.fwd)):
                nxt = self.measures[idx + 1] if not last else None
                if nxt and abs(m.length + nxt.length - want) < .01:
                    continue        # a bar split in two by a repeat or pickup
                if idx and abs(m.length + self.measures[idx - 1].length - want) < .01:
                    continue
                self.warnings.append({"m": idx, "text": f"Bar {m.number} has {m.length:g} quarter-beats, expected {want:g}"})

    def unroll(self, written):
        order = self.play_order()
        by_m = {}
        for e in written:
            by_m.setdefault(e["n"].m, []).append(e)
        starts, timeline, q = [], [], 0.0
        for i in order:
            m = self.measures[i]
            timeline.append((q, m))
            q += m.length
        total = q
        # tempo on the played timeline, then positions -> seconds
        tempo = []
        tq = [t[0] for t in self.tempo]
        for q0, m in timeline:
            here = self.tempo[max(0, bisect.bisect_right(tq, m.start + 1e-6) - 1)][1]
            tempo.append((q0, here))
            for tqv, bpm in self.tempo:
                if m.start + 1e-6 < tqv < m.start + m.length - 1e-6:
                    tempo.append((q0 + tqv - m.start, bpm))
        qs, secs, bpms = [], [], []
        s = 0.0
        for k, (tq0, bpm) in enumerate(tempo):
            if k:
                s += (tq0 - qs[-1]) * 60 / bpms[-1]
            qs.append(tq0)
            secs.append(s)
            bpms.append(bpm)

        def sec(x):
            if x <= 0 or not qs:
                return max(0.0, x * .6)
            k = max(0, bisect.bisect_right(qs, x) - 1)
            return secs[k] + (x - qs[k]) * 60 / bpms[k]

        def swing(x):
            if self.swing_at is None:
                return x
            f = x - int(x)
            return x - f + 2 / 3 if abs(f - .5) < 1e-3 else x

        events, bars, beats, ped = [], [], [], []
        for q0, m in timeline:
            bars.append({"m": m.i, "t": round(sec(q0), 4), "e": round(sec(q0 + m.length), 4)})
            unit = 4 / m.beat_type
            if m.beat_type == 8 and m.beats % 3 == 0 and m.beats > 3:
                unit = 1.5                        # 6/8, 9/8, 12/8 are counted in threes
            b, full = 0.0, m.beats * 4 / m.beat_type
            pickup = full - m.length if q0 == 0 and m.length < full - .01 else 0
            while b < m.length - 1e-6:
                beats.append({"t": round(sec(q0 + b), 4), "n": 1 if b + pickup < 1e-6 else 0,
                              "k": round((b + pickup) / unit) + 1})
                b += unit
            for e in by_m.get(m.i, []):
                n = e["n"]
                rel = e["t"] - m.start
                t0 = sec(q0 + swing(rel) if rel >= 0 else q0 + rel)
                t1 = max(t0 + .04, sec(q0 + rel + e["d"]))
                marks = [(sid, round(sec(q0 + o - m.start), 4), round(sec(q0 + o - m.start + d), 4))
                         for sid, o, d in n.ids if sid]
                events.append({"t": round(t0, 4), "d": round(t1 - t0, 4), "p": e["p"], "v": e["v"],
                               "part": n.part, "staff": n.staff, "m": m.i, "ids": marks, "label": n.label,
                               "q": round(q0 + n.on - m.start, 4)})
            for pid, pq, kind in self.pedals:
                if m.start - 1e-6 <= pq < m.start + m.length - 1e-6 or (
                        m is self.measures[-1] and abs(pq - m.start - m.length) < 1e-6):
                    t = round(sec(q0 + pq - m.start), 4)
                    if kind in ("change", "stop", "discontinue"):
                        ped.append({"t": t, "part": pid, "on": 0})
                    if kind in ("change", "start", "resume"):
                        ped.append({"t": round(t + (.06 if kind == "change" else 0), 4), "part": pid, "on": 1})
        events.sort(key=lambda e: e["t"])
        levels = []
        for q0, m in timeline:                    # what the "now" line shows
            for pid, st, dq, name in self.dyn:
                if m.start - 1e-6 <= dq < m.start + m.length - 1e-6:
                    levels.append({"t": round(sec(q0 + dq - m.start), 4), "name": name})
        info = {}
        for n in self.notes:
            if n.id and n.midi is not None:
                info[n.id] = {"label": n.label, "oct": n.octave, "p": n.midi, "part": n.part, "staff": n.staff,
                              "m": n.m, "step": n.step, "alter": n.alter, "grace": n.grace}
        return {
            "parts": self.parts, "events": events, "bars": bars, "beats": beats,
            "pedals": sorted(ped, key=lambda p: p["t"]), "levels": sorted(levels, key=lambda x: x["t"]),
            "tempo": [{"t": round(a, 4), "bpm": round(b, 2)} for a, b in zip(secs, bpms)],
            "length": round(sec(total), 4), "info": info, "warnings": self.warnings,
            "places": {k: sorted({max(0, bisect.bisect_right([m.start for m in self.measures], q + 1e-6) - 1) for q in v})[:12]
                       for k, v in self.terms.places.items()},
            "terms": [k for k, _ in sorted(self.terms.items(), key=lambda kv: kv[1])],
            "measures": [{"number": m.number, "beats": m.beats, "type": m.beat_type} for m in self.measures],
        }


def perform(xml_bytes, overrides=None, exact=None, scanned=False):
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)
    root = etree.fromstring(xml_bytes, parser)
    return Performer(root, overrides, exact, scanned).perform()
