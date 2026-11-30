"""
Music theory, Grade 1 to Grade 8, written as rules a computer can follow.

Nothing here is guessed or learned: each function is a rule from ordinary music theory.
Pitches are (step, alter) such as ("F", 1) for F sharp, or MIDI numbers when only sound matters.
testing/theory_exam.py checks these rules against answers worked out by hand.
"""
from collections import Counter

STEPS = "CDEFGAB"
SEMI = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
FIFTHS = "FCGDAEB"                     # order of sharps; flats are the same backwards
SIGN = {-2: "bb", -1: "b", 0: "", 1: "#", 2: "x"}


# ------------------------------------------------------- Grade 1-2: notes, keys, time
def name(note):
    return note[0] + SIGN[note[1]]


def parse(text):
    """'F#' -> ('F', 1),  'Bb' -> ('B', -1)"""
    return text[0], {"": 0, "#": 1, "b": -1, "x": 2, "##": 2, "bb": -2}[text[1:]]


def pc(note):
    return (SEMI[note[0]] + note[1]) % 12


def key_signature(fifths):
    """Which letters are sharp or flat:  2 -> {'F': 1, 'C': 1}"""
    if fifths >= 0:
        return {s: 1 for s in FIFTHS[:fifths]}
    return {s: -1 for s in FIFTHS[::-1][:-fifths]}


def key_of(fifths, minor=False):
    """2 -> D (major) or B (minor)"""
    place = (FIFTHS.index("C") + fifths + (3 if minor else 0))
    letter, alter = FIFTHS[place % 7], place // 7
    return letter, alter


def fifths_of(tonic, minor=False):
    return FIFTHS.index(tonic[0]) + 7 * tonic[1] - 1 - (3 if minor else 0)


def scale(tonic, kind="major"):
    """major, natural, harmonic, melodic (going up)"""
    minor = kind != "major"
    sig = key_signature(fifths_of(tonic, minor)) if abs(fifths_of(tonic, minor)) <= 7 else {}
    start = STEPS.index(tonic[0])
    out = []
    for i in range(7):
        s = STEPS[(start + i) % 7]
        out.append((s, sig.get(s, 0)))
    if kind in ("harmonic", "melodic"):
        out[6] = (out[6][0], out[6][1] + 1)
    if kind == "melodic":
        out[5] = (out[5][0], out[5][1] + 1)
    return out


DEGREES = ["tonic", "supertonic", "mediant", "subdominant", "dominant", "submediant", "leading note"]
VALUES = {"breve": 8, "semibreve": 4, "minim": 2, "crotchet": 1, "quaver": .5, "semiquaver": .25, "demisemiquaver": .125}
AMERICAN = {"whole": "semibreve", "half": "minim", "quarter": "crotchet", "eighth": "quaver", "16th": "semiquaver",
            "32nd": "demisemiquaver"}


def bar_length(beats, kind):
    """In crotchets."""
    return beats * 4 / kind


def time_kind(beats, kind):
    """(simple/compound/irregular, duple/triple/...)"""
    words = {1: "single", 2: "duple", 3: "triple", 4: "quadruple"}
    if beats % 3 == 0 and beats > 3 and kind >= 8 or beats in (6, 9, 12):
        return "compound", words.get(beats // 3, "")
    if beats in (1, 2, 3, 4):
        return "simple", words[beats]
    return "irregular", ""


def dotted(value, dots):
    return value * (2 - .5 ** dots)


def tuplet(value, actual, normal):
    """Length of one note when `actual` notes are played in the time of `normal`."""
    return value * normal / actual


# --------------------------------------------------- Grade 3-5: intervals, chords, clefs
PERFECT = {0, 3, 4}
BASE = [0, 2, 4, 5, 7, 9, 11]


def interval(low, low_oct, high, high_oct):
    """('perfect', 5) style name of the interval between two written notes."""
    a, b = STEPS.index(low[0]) + 7 * low_oct, STEPS.index(high[0]) + 7 * high_oct
    sa, sb = SEMI[low[0]] + low[1] + 12 * low_oct, SEMI[high[0]] + high[1] + 12 * high_oct
    if b < a or b == a and sb < sa:
        a, b, sa, sb = b, a, sb, sa
    steps = b - a
    diff = sb - sa - (BASE[steps % 7] + 12 * (steps // 7))
    if steps % 7 in PERFECT:
        q = {0: "perfect", 1: "augmented", -1: "diminished", 2: "doubly augmented", -2: "doubly diminished"}
    else:
        q = {0: "major", -1: "minor", 1: "augmented", -2: "diminished", 2: "doubly augmented", -3: "doubly diminished"}
    return q.get(diff, "?"), steps + 1


def invert(quality, number):
    flip = {"perfect": "perfect", "major": "minor", "minor": "major", "augmented": "diminished", "diminished": "augmented"}
    return flip[quality], 9 - number


CHORDS = {                                   # semitones above the root
    "major": (0, 4, 7), "minor": (0, 3, 7), "diminished": (0, 3, 6), "augmented": (0, 4, 8),
    "dominant 7th": (0, 4, 7, 10), "major 7th": (0, 4, 7, 11), "minor 7th": (0, 3, 7, 10),
    "half-diminished 7th": (0, 3, 6, 10), "diminished 7th": (0, 3, 6, 9),
    "sus2": (0, 2, 7), "sus4": (0, 5, 7), "power": (0, 7), "added 4th": (0, 4, 5, 7), "added 6th": (0, 4, 7, 9),
    "added 9th": (0, 2, 4, 7),
}
SYMBOLS = {"": "major", "m": "minor", "min": "minor", "maj7": "major 7th", "m7": "minor 7th", "7": "dominant 7th",
           "dim": "diminished", "dim7": "diminished 7th", "aug": "augmented", "+": "augmented", "sus": "sus4",
           "sus4": "sus4", "sus2": "sus2", "5": "power", "add4": "added 4th", "add9": "added 9th", "add2": "added 9th",
           "6": "added 6th", "m7b5": "half-diminished 7th", "maj": "major"}


def chord_symbol(text):
    """'Gm7' or 'F(add4)' -> set of pitch classes, or None if it is not a chord name."""
    t = text.strip().replace("♭", "b").replace("♯", "#").replace("(", "").replace(")", "").split("/")[0]
    if not t or t[0] not in SEMI:
        return None
    n = 2 if len(t) > 1 and t[1] in "#b" else 1
    kind = SYMBOLS.get(t[n:])
    if kind is None:
        return None
    root = pc(parse(t[:n]))
    return {(root + s) % 12 for s in CHORDS[kind]}


def name_chord(pcs):
    """Best chord name for some pitch classes: (root pc, kind, how many notes fit, how many don't)."""
    best = None
    pcs = set(pcs)
    for kind, shape in CHORDS.items():
        if kind in ("power", "added 4th", "added 9th", "added 6th", "sus2", "sus4"):
            continue
        for root in range(12):
            tones = {(root + s) % 12 for s in shape}
            inside, outside, missing = len(pcs & tones), len(pcs - tones), len(tones - pcs)
            score = inside * 2 - outside * 2 - missing - (len(shape) - 3) * .3 + (.4 if root in pcs else -1)
            if best is None or score > best[0]:
                best = (score, root, kind, inside, outside)
    return best[1:] if best else None


CLEFS = {"treble": ("G", 2), "bass": ("F", 4), "alto": ("C", 3), "tenor": ("C", 4)}
TRANSPOSING = {"clarinet in Bb": ("major", 2), "trumpet in Bb": ("major", 2), "clarinet in A": ("minor", 3),
               "horn in F": ("perfect", 5), "alto saxophone": ("major", 6), "tenor saxophone": ("major", 9),
               "cor anglais": ("perfect", 5)}          # sounds this far BELOW what is written


def transpose(note, octave, quality, number, up=True):
    steps = number - 1
    semis = BASE[steps % 7] + 12 * (steps // 7)
    if steps % 7 in PERFECT:
        semis += {"perfect": 0, "augmented": 1, "diminished": -1}[quality]
    else:
        semis += {"major": 0, "minor": -1, "augmented": 1, "diminished": -2}[quality]
    sign = 1 if up else -1
    d = STEPS.index(note[0]) + 7 * octave + sign * steps
    letter, o = STEPS[d % 7], d // 7
    want = SEMI[note[0]] + note[1] + 12 * octave + sign * semis
    return (letter, want - SEMI[letter] - 12 * o), o


# ----------------------------------------- Grade 5-6: degrees, roman numerals, cadences
ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII"]


def key_chords(tonic, minor):
    """The seven triads of a key as {numeral: pitch classes}. Minor uses the harmonic form."""
    sc = [pc(n) for n in scale(tonic, "harmonic" if minor else "major")]
    return {ROMAN[i]: {sc[i], sc[(i + 2) % 7], sc[(i + 4) % 7]} for i in range(7)}


def numeral(pcs, tonic, minor):
    """Roman numeral of the best fitting chord in this key, with secondary and chromatic chords (Grade 7-8)."""
    pcs = set(pcs)
    chords = dict(key_chords(tonic, minor))
    t = pc(tonic)
    sc = [pc(n) for n in scale(tonic, "harmonic" if minor else "major")]
    chords["V7"] = {sc[4], sc[6], sc[1], sc[3]}
    chords["vii dim7"] = {(t + s) % 12 for s in (11, 2, 5, 8)}
    chords["II7"] = {sc[1], sc[3], sc[5], sc[0]}
    for i in (1, 3, 4, 5):                                   # dominant of another degree
        r = (sc[i] + 7) % 12
        chords[f"V7 of {ROMAN[i]}"] = {(r + s) % 12 for s in CHORDS["dominant 7th"]}
    chords["Neapolitan"] = {(t + s) % 12 for s in (1, 5, 8)}
    chords["Italian 6th"] = {(t + s) % 12 for s in (8, 0, 6)}
    chords["German 6th"] = {(t + s) % 12 for s in (8, 0, 3, 6)}
    chords["French 6th"] = {(t + s) % 12 for s in (8, 0, 2, 6)}
    rank = []
    for i, (k, c) in enumerate(chords.items()):
        rank.append((-2 * len(pcs & c) + 2 * len(pcs - c) + len(c - pcs), i, k))
    return min(rank)[2]


def cadence(first, second):
    """Name of a cadence from two roman numerals."""
    a, b = first.replace("7", ""), second.replace("7", "")
    if a == "V" and b == "I":
        return "perfect"
    if a == "IV" and b == "I":
        return "plagal"
    if b == "V":
        return "imperfect"
    if a == "V" and b == "VI":
        return "interrupted"
    return None


def figured_bass(figures):
    """Intervals above the bass meant by some figures."""
    table = {"": (3, 5), "5/3": (3, 5), "6": (3, 6), "6/3": (3, 6), "6/4": (4, 6), "7": (3, 5, 7), "6/5": (3, 5, 6),
             "4/3": (3, 4, 6), "4/2": (2, 4, 6), "2": (2, 4, 6), "4": (4, 5)}
    return table.get(figures)


# ------------------------------------------------- Grade 6-8: keys of a passage, decoration
MAJOR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
MINOR = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]


def find_key(weights, fifths=None):
    """Most likely key from how long each pitch class sounds. Returns (tonic, minor, how sure 0-1)."""
    def corr(profile, shift):
        x = [weights[(i + shift) % 12] for i in range(12)]
        mx, mp = sum(x) / 12, sum(profile) / 12
        num = sum((a - mx) * (b - mp) for a, b in zip(x, profile))
        den = (sum((a - mx) ** 2 for a in x) * sum((b - mp) ** 2 for b in profile)) ** .5
        return num / den if den else 0
    rank = []
    for f in range(-7, 8):
        for minor in (False, True):
            t = key_of(f, minor)
            bonus = 0
            if fifths is not None:            # the printed key signature is strong evidence
                bonus = .18 if f == fifths else .05 if abs(f - fifths) == 1 else -.02 * abs(f - fifths)
            rank.append((corr(MINOR if minor else MAJOR, pc(t)) + bonus, abs(f), t, minor))
    rank.sort(key=lambda r: (-r[0], r[1]))
    other = next((r[0] for r in rank if (pc(r[2]), r[3]) != (pc(rank[0][2]), rank[0][3])), 0)
    return rank[0][2], rank[0][3], max(0.0, min(1.0, (rank[0][0] - other) * 4))


def key_notes(tonic, minor):
    """Every pitch class at home in a key (minor keys include both 6ths and 7ths)."""
    if not minor:
        return {pc(n) for n in scale(tonic)}
    return {pc(n) for k in ("natural", "harmonic", "melodic") for n in scale(tonic, k)}


def decoration(before, note, after, chord):
    """What kind of non-harmony note this is, or None. Arguments are MIDI numbers; chord is pitch classes."""
    if note % 12 in chord:
        return "harmony note"
    if before is None or after is None:
        return None
    up, down = note - before, after - note
    if before == after and 1 <= abs(up) <= 2:
        return "auxiliary note"
    if 1 <= abs(up) <= 2 and 1 <= abs(down) <= 2 and (up > 0) == (down > 0):
        return "passing note"
    if up == 0 and -2 <= down <= -1:
        return "suspension"
    if abs(up) > 2 and 1 <= abs(down) <= 2:
        return "appoggiatura"
    if 1 <= abs(up) <= 2 and down == 0:
        return "anticipation"
    if 1 <= abs(up) <= 2 and abs(down) > 2:
        return "échappée"
    return None


ORNAMENTS = {"trill-mark": "trill", "inverted-mordent": "upper mordent", "mordent": "lower mordent", "turn": "turn",
             "grace": "acciaccatura or appoggiatura", "arpeggiate": "spread chord"}


def describe_bar(notes, fifths, around=None):
    """Plain-language theory for one bar. notes = [(midi, length, onset)]; around = wider passage for the key."""
    if not notes:
        return None
    weights = Counter()
    for p, d, _ in around or notes:
        weights[p % 12] += d
    tonic, minor, sure = find_key([weights[i] for i in range(12)], fifths)
    strong = Counter()
    for p, d, on in notes:
        strong[p % 12] += d * (1.5 if abs(on - round(on)) < .01 else 1)
    total = sum(strong.values())
    main = {p for p, w in strong.items() if w >= total * .12}
    num = numeral(main, tonic, minor)
    root, kind, inside, outside = name_chord(main)
    whole = {(root + s) % 12 for s in CHORDS[kind]}
    lacks = whole - main
    # Only name a chord that is really there: root and third sounding, nothing foreign, at most the fifth missing.
    sound = outside == 0 and inside >= 3 and lacks <= {(root + 7) % 12} and root in main and \
        sum(w for q, w in strong.items() if q not in whole) <= total * .1
    if sound:
        triads = dict(key_chords(tonic, minor))
        if len(whole) == 3 and whole not in triads.values() and num in ROMAN:
            sound = False                               # no honest numeral for it in this key
    if sound:                                           # a chord of the key is numbered by its root
        degrees = {pc(x): i for kind_ in (("natural", "harmonic") if minor else ("major",)) for i, x in enumerate(scale(tonic, kind_))}
        if root in degrees and whole <= key_notes(tonic, minor):
            num = ROMAN[degrees[root]] + ("7" if len(whole) == 4 else "")
    names = {pc(n): name(n) for n in scale(tonic, "natural" if minor else "major")}
    spell = names.get(root) or ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"][root]
    return {"key": f"{name(tonic)} {'minor' if minor else 'major'}", "sure": round(sure, 2), "numeral": num,
            "chord": f"{spell} {kind}" if sound else None, "outside": sorted(p for p in strong if p not in key_notes(tonic, minor))}
