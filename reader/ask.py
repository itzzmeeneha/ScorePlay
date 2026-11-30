"""
Answers questions about music and about the piece on the screen.

Order of trust: (1) facts worked out from the piece, (2) theory worked out by rule, (3) knowledge
written by hand, (4) the language model built into macOS, if the user has it switched on. Answers of
kinds 1-3 are marked "exact"; a model's answer is marked "ai" because it can be wrong.
"""
import re
from collections import Counter

from . import ondevice, theory as T, tutor
from .knowledge import K
from .performer import Performer

NOTE = r"([a-g](?:##|#|bb|b|x)?)"
KEY = NOTE + r"\s+(major|minor)"
STOP = set("a an the is are was what whats does do did how of in on to this that these those it its for and or i me my can you "
           "please tell explain mean means meaning called call with at by from be there here which when why about music musical "
           "note notes play played sign symbol mark word term piece song when if have has would should could will use used dont don't get understand know u bit confused again just there's isnt thing called any what's who's does doesn't al sound sounds next between look looks like".split())


def tidy(q):
    q = " " + q.lower().replace("♯", "#").replace("♭", "b").replace("’", "'").replace("“", '"').replace("”", '"') + " "
    q = re.sub(r"\b([b-g])[\s-]+sharp\b", r"\1#", q)
    q = re.sub(r"\b([b-g])[\s-]+flat\b", r"\1b", q)
    # "a sharp" is usually the article: only a note when the words around it say so
    q = re.sub(r"\ba[\s-]+(sharp|flat)(?=\s+(major|minor|harmonic|melodic|natural|scale|chord|to|and|diminished|augmented|dominant)\b)", lambda m: "a#" if m[1] == "sharp" else "ab", q)
    q = re.sub(r"(?<=\b(?:to|of) )a[\s-]+(sharp|flat)\b", lambda m: "a#" if m[1] == "sharp" else "ab", q)
    q = re.sub(r"\b(maj)\b", "major", q)
    q = re.sub(r"\bmin\b", "minor", q)
    q = re.sub(r"(?<=\s)'|'(?=[\s?!.,])", " ", q).replace('"', " ")
    q = re.sub(r"[?!,;]+", " ", q)
    q = re.sub(r"\.(?=\s|$)", " ", q)
    return re.sub(r"\s+", " ", q)


def note(text):
    return T.parse(text[0].upper() + text[1:].replace("##", "x"))


def names(notes):
    return " ".join(T.name(n) for n in notes)


def result(text, kind="exact", **more):
    return {"answer": text, "source": kind, "bars": [], "example": None, **more}


# ------------------------------------------------------------------ theory worked out by rule
NUMBERS = {"unison": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4, "fifth": 5, "5th": 5, "sixth": 6,
           "6th": 6, "seventh": 7, "7th": 7, "octave": 8}
NUMERALS = {"i": 0, "ii": 1, "iii": 2, "iv": 3, "v": 4, "vi": 5, "vii": 6, "1": 0, "2": 1, "3": 2, "4": 3, "5": 4, "6": 5, "7": 6}
ORDINAL = {2: "2nd", 3: "3rd", 4: "4th", 5: "5th", 6: "6th", 7: "7th", 8: "octave"}


def spell_chord(root, kind):
    """Letters of a chord, spelled properly in thirds."""
    steps = {"sus2": (0, 1, 4), "sus4": (0, 3, 4), "power": (0, 4), "added 6th": (0, 2, 4, 5), "added 4th": (0, 2, 3, 4),
             "added 9th": (0, 1, 2, 4)}.get(kind, (0, 2, 4, 6))
    out = []
    for d, semi in zip(steps, T.CHORDS[kind]):
        s = T.STEPS[(T.STEPS.index(root[0]) + d) % 7]
        want = (T.pc(root) + semi) % 12
        alter = (want - T.SEMI[s] + 6) % 12 - 6
        out.append((s, alter))
    return out


def signature_text(f):
    if f == 0:
        return "no sharps or flats"
    if abs(f) > 7:
        return f"a key signature that isn't used in practice ({abs(f)} {'sharps' if f > 0 else 'flats'})"
    letters = (T.FIFTHS[:f] if f > 0 else T.FIFTHS[::-1][:-f])
    sign = "#" if f > 0 else "b"
    word = "sharp" if f > 0 else "flat"
    return f"{abs(f)} {word}{'s' if abs(f) > 1 else ''}: " + " ".join(x + sign for x in letters)


LOUD = ["ppp", "pp", "p", "mp", "mf", "f", "ff", "fff"]
VALUE_WORDS = {"semibreve": 4, "minim": 2, "crotchet": 1, "quaver": .5, "semiquaver": .25, "demisemiquaver": .125, "breve": 8,
               "whole note": 4, "half note": 2, "quarter note": 1, "eighth note": .5, "sixteenth note": .25, "16th note": .25}
VALUE_RE = r"(dotted |double dotted )?\b(demisemiquaver|semiquaver|quaver|crotchet|minim|semibreve|breve|whole note|half note|quarter note|eighth note|sixteenth note|16th note)\b"


def simple_rules(q):
    """Short factual questions with one right answer."""
    if re.search(r"\bfinger", q):
        if re.search(r"\b[cgdae] major scale", q) and not re.search(r"[cgdae][#b] major", q):
            return result("Standard one-octave fingering for that scale, going up: right hand 1 2 3 1 2 3 4 5, left hand 5 4 3 2 1 3 2 1.")
        if re.search(r"scale|bar|this|here|chord", q):
            return result("I can't tell the best fingering: it depends on your hand and the notes around it. Follow any printed fingering, or ask your teacher.", "none")
    m = re.search(r"(?:is|which is).*?\b(p{1,3}|f{1,3}|m[pf])\b.*?\b(louder|softer|quieter|loud)\b.*?\b(p{1,3}|f{1,3}|m[pf])\b", q)
    if m and m[1] != m[3]:
        a, b = LOUD.index(m[1]), LOUD.index(m[3])
        return result(f"{'Yes' if (a > b) == (m[2] in ('louder', 'loud')) else 'No'}: {LOUD[max(a, b)]} is louder than {LOUD[min(a, b)]}. From soft to loud: {' '.join(LOUD)}.")
    m = re.search(r"(?:comes|is|one) (after|before|above|below) (p{1,3}|f{1,3}|m[pf])\b|what(?:'s| is) (louder|softer|quieter) than (p{1,3}|f{1,3}|m[pf])\b", q)
    if m:
        i = LOUD.index(m[2] or m[4])
        j = i + (1 if (m[1] or m[3]) in ("after", "above", "louder") else -1)
        if 0 <= j < len(LOUD):
            return result(f"{LOUD[j]}. From soft to loud: {' '.join(LOUD)}.")
    m = re.search(r"how many semitones.*?\b(perfect|major|minor|augmented|diminished)\s+(second|third|fourth|fifth|sixth|seventh|2nd|3rd|4th|5th|6th|7th)\b", q)
    if m:
        n = NUMBERS[m[2]]
        perfect = n in (4, 5)
        if perfect == (m[1] in ("major", "minor")):
            return result(f"There is no {m[1]} {m[2]}.")
        s = T.BASE[n - 1] + ({"perfect": 0, "augmented": 1, "diminished": -1} if perfect else {"major": 0, "minor": -1, "augmented": 1, "diminished": -2})[m[1]]
        return result(f"A {m[1]} {m[2]} is {s} semitones.".replace("A augmented", "An augmented"))
    if re.search(r"how many semitones.*\boctave|how many (notes|keys).*\boctave", q):
        return result("An octave is 12 semitones.")
    if re.search(r"how many semitones.*\btones?\b", q):
        return result("A tone is 2 semitones.")
    m = re.search(r"(?:how (?:long|many (?:crotchet )?beats)|worth|last|length|value|count).*?" + VALUE_RE, q)
    if m and not re.search(r"how many (?:\w*quavers|crotchets|minims)", q):
        v = VALUE_WORDS[m[2]] * (1.75 if (m[1] or "").startswith("double") else 1.5 if m[1] else 1)
        return result(f"A {m[1] or ''}{m[2]} lasts {v:g} crotchet beat{'s' if v != 1 else ''}. (If the beat is not a crotchet, count it against that beat.)")
    speeds = {"grave": 1, "largo": 2, "lento": 3, "adagio": 4, "andante": 5, "andantino": 6, "moderato": 7, "allegretto": 8, "allegro": 9, "vivace": 10, "presto": 11, "prestissimo": 12}
    two = [w for w in re.findall(r"[a-z]+", q) if w in speeds]
    if len(two) == 2 and re.search(r"faster|slower|quicker", q):
        hi, lo = sorted(two, key=speeds.get, reverse=True)
        yes = re.search(rf"\bis {two[0]} (faster|quicker|slower) than", q)
        say = "" if not yes else ("Yes: " if (two[0] == hi) == (yes[1] != "slower") else "No: ")
        return result(f"{say}{hi} is faster than {lo}.")
    m = re.search(r"how many\s+((?:demisemi|semi)?quavers?|crotchets?|minims?|(?:quarter|half|eighth|sixteenth|16th) notes?)\b.*?\bbars? of\s+(\d+)\s*/\s*(\d+)", q)
    if m:
        n = T.bar_length(int(m[2]), int(m[3])) / VALUE_WORDS[m[1].rstrip("s")]
        return result(f"{n:g} {m[1].rstrip('s')}s fill a bar of {m[2]}/{m[3]}.")
    m = re.search(r"\bwhat(?:'s| is) an? (perfect|major|minor|augmented|diminished) (second|third|fourth|fifth|sixth|seventh|2nd|3rd|4th|5th|6th|7th)\s*$", q)
    if m:
        a = simple_rules(f" how many semitones in a {m[1]} {m[2]} ")
        if "no " in a["answer"][:12]:
            return a
        x = T.transpose(("C", 0), 4, m[1], NUMBERS[m[2]])[0]
        return result(a["answer"].rstrip(".") + f", for example C up to {T.name(x)}.")
    m = re.search(r"\b(1st|2nd|3rd|4th|5th|6th|7th|first|second|third|fourth|fifth|sixth|seventh)\s+(?:note|degree)\s+(?:of|in)\s+(?:the\s+)?" + KEY, q)
    if m:
        i = {"first": 0, "1st": 0}.get(m[1], NUMBERS.get(m[1], 1) - 1)
        tonic = note(m[2])
        if abs(T.fifths_of(tonic, m[3] == "minor")) <= 7:
            return result(f"The {m[1]} note of {T.name(tonic)} {m[3]} is {T.name(T.scale(tonic, 'major' if m[3] == 'major' else 'natural')[i])}.")
    m = re.search(r"\b(?:notes?|letters?) (?:do|should|must) (?:i|you|we) (sharpen|flatten)\b.*?" + KEY, q)
    if m:
        return by_rule(f" key signature of {m[2]} {m[3]} ")
    m = re.search(r"\b(?:difference between|compare)\s+(?:an? )?(.+?)\s+(?:and|vs|versus|or|with)\s+(?:an? )?(.+?)\s*$", q)
    if m:
        pair = []
        for part in (m[1], m[2]):
            e, cov = look_up(f" what does {tidy(part).strip()} mean ")
            pair.append(e if e and cov == 1 else None)
        both = look_up(q)
        if both[0] and " and " in " ".join(both[0]["names"]) and both[1] >= .5:
            return None
        if all(pair) and pair[0] is not pair[1]:
            return result(pair[0]["text"] + " " + pair[1]["text"], example=pair[0]["example"])
    return None


def by_rule(q):
    a = simple_rules(q)
    if a:
        return a
    # "dominant of D", "relative minor of Eb": the mode is understood
    m = re.search(r"\brelative (minor|major)\s+(?:of|for|to)\s+" + NOTE + r"(?![\w#])(?!\s+(?:major|minor))", q)
    if m:
        q = q.replace(m[0], f"relative of {m[2]} {'major' if m[1] == 'minor' else 'minor'}")
    m = re.search(r"\b(tonic|supertonic|mediant|subdominant|dominant|submediant|leading note|leading tone)\s+(?:of|in)\s+" + NOTE + r"(?![\w#])(?!\s+(?:major|minor))", q)
    if m:
        a = by_rule(q.replace(m[0], m[0] + " major"))
        return result(a["answer"] + " (taking it as a major key)") if a else None
    m = re.search(r"\b(?:is|what is|what's|the)\s+" + NOTE + r"\s*(?:to|and|-)\s*" + NOTE + r"\s+(?:an? )?interval", q)
    if m:
        q = f" interval from {m[1]} to {m[2]} "
    m = re.search(r"\b(vii|vi|iv|v|iii|ii) chord (?:of|in) " + NOTE + r"(?![\w#])(?!\s+(?:major|minor))", q)
    if m:
        a = by_rule(f" chord {m[1]} of {m[2]} major ")
        return result(a["answer"] + " (taking it as a major key)") if a else None
    m = re.search(r"\b(dominant|major|minor|diminished|half-diminished)\s+(?:7th|seventh|7)\s+(?:chord\s+)?(?:on|of|built on)\s+" + NOTE + r"(?![\w#])(?!\s+(?:major|minor))", q)
    if m and m[1] != "half-diminished":
        return result(f"{T.name(note(m[2]))} {m[1]} 7th is {names(spell_chord(note(m[2]), m[1] + ' 7th'))}.")
    m = re.search(r"\b(?:v7|chord v7)\s+(?:in|of)\s+" + KEY + r"\b", q)
    if m:
        sc = T.scale(note(m[1]), "harmonic" if m[2] == "minor" else "major")
        return result(f"V7 in {T.name(note(m[1]))} {m[2]} is {names(spell_chord(sc[4], 'dominant 7th'))}.")
    m = re.search(r"\b" + NOTE + r"\s+(?:equals|is equal to|is the same as)\s+(?:what|which)", q)
    if m:
        q = f" enharmonic of {m[1]} "
    m = re.search(r"(harmonic|melodic|natural)\s+minor.*?\b(?:of|on|in|for|from)\s+" + NOTE + r"(?![\w#])", q) or None
    kind_word = re.search(r"\b(harmonic|melodic|natural)\b", q)
    if re.search(r"\bscales?\b", q) or (kind_word and "minor" in q):
        k = re.search(r"\b" + NOTE + r"\s+(major|(?:(?:harmonic|melodic|natural)\s+)?minor)\b", q)
        tonic, kind = None, None
        if k:
            tonic = note(k[1])
            kind = "major" if k[2] == "major" else (kind_word[1] if kind_word else "natural")
        elif m:
            tonic, kind = note(m[2]), m[1]
        if tonic and abs(T.fifths_of(tonic, kind != "major")) > 7:
            return result(f"{T.name(tonic)} {'major' if kind == 'major' else 'minor'} would need more than seven sharps or flats, so it isn't used as a key. Try its enharmonic twin.")
        if tonic:
            sc = T.scale(tonic, kind)
            extra = ""
            if kind == "melodic":
                extra = " Coming down: " + names([tonic] + T.scale(tonic, "natural")[::-1]) + "."
            label = "major" if kind == "major" else f"{kind} minor"
            return result(f"{T.name(tonic)} {label}: {names(sc + [tonic])}.{extra}")
    k = re.search(r"\b" + KEY + r"\b", q)
    if k:
        tonic, minor = note(k[1]), k[2] == "minor"
        f = T.fifths_of(tonic, minor)
        me = f"{T.name(tonic)} {k[2]}"
        if re.search(r"key signature|how many (sharps|flats)|which (sharps|flats)|what (sharps|flats)|(sharps|flats) (are|in)", q):
            return result(f"{me} has {signature_text(f)}.")
        if "relative" in q and abs(f) <= 7:
            o = T.key_of(f, not minor)
            return result(f"The relative {'major' if minor else 'minor'} of {me} is {T.name(o)} {'major' if minor else 'minor'}. They share {signature_text(f)}.")
        if "parallel" in q or "tonic m" in q:
            return result(f"The parallel {'major' if minor else 'minor'} of {me} is {T.name(tonic)} {'major' if minor else 'minor'}.")
        if abs(f) <= 7:
            sc = T.scale(tonic, "harmonic" if minor else "major")
            d = re.search(r"\b(tonic|supertonic|mediant|subdominant|dominant|submediant|leading note|leading tone)\b(?!\s*(7|seventh))", q)
            if d and "chord" not in q and "triad" not in q:
                i = T.DEGREES.index(d[1].replace("tone", "note"))
                return result(f"The {d[1]} of {me} is {T.name(sc[i])}.")
            n = re.search(r"\bchord\s+(vii|vi|v|iv|iii|ii|i|[1-7])\b|\b(vii|vi|iv|iii|ii|v)\s+(?:chord|in|of)\b", q)
            word = d and ("chord" in q or "triad" in q)
            if n or word:
                i = T.DEGREES.index(d[1].replace("tone", "note")) if word and not n else NUMERALS[n[1] or n[2]]
                tri = [sc[i], sc[(i + 2) % 7], sc[(i + 4) % 7]]
                return result(f"Chord {T.ROMAN[i]} in {me} is {names(tri)} ({T.name_chord({T.pc(x) for x in tri})[1]}).")
            if re.search(r"dominant (7th|seventh)", q):
                return result(f"The dominant seventh of {me} is {names(spell_chord(sc[4], 'dominant 7th'))}.")
            if re.search(r"\b(all the )?chords\b|\btriads\b", q):
                rows = [f"{T.ROMAN[i]} {names([sc[i], sc[(i + 2) % 7], sc[(i + 4) % 7]])}" for i in range(7)]
                return result(f"The triads of {me}: " + "; ".join(rows) + "." + (" (using the harmonic minor)" if minor else ""))
            if re.search(r"cadence", q):
                def tri(i):
                    return names([sc[i], sc[(i + 2) % 7], sc[(i + 4) % 7]])
                for word_, a, b in (("perfect", 4, 0), ("plagal", 3, 0), ("interrupted", 4, 5)):
                    if word_ in q:
                        return result(f"A {word_} cadence in {me} is {T.ROMAN[a]} to {T.ROMAN[b]}: {tri(a)}, then {tri(b)}." if word_ != "interrupted"
                                      else f"An interrupted cadence in {me} is V to VI: {tri(a)}, then {tri(b)}.")
                if "imperfect" in q:
                    return result(f"An imperfect cadence in {me} ends on V: {tri(4)}. For example I to V: {tri(0)}, then {tri(4)}.")
    m = re.search(r"\b(?:key|major key|minor key)\b.*?\b(no|one|two|three|four|five|six|seven|[0-7])\s+(sharps?|flats?)", q)
    if m:
        n = ["no", "one", "two", "three", "four", "five", "six", "seven"].index(m[1]) if m[1].isalpha() else int(m[1])
        f = n if m[2].startswith("sharp") else -n
        return result(f"{n} {'sharp' if f >= 0 else 'flat'}{'s' if n != 1 else ''} is {T.name(T.key_of(f))} major or {T.name(T.key_of(f, True))} minor.")
    m = re.search(r"interval.*?\b" + NOTE + r"(?![\w#])\s*(?:to|and|up to|-)\s*" + NOTE + r"(?![\w#])", q) or \
        re.search(r"(?:distance|how far).*?\b" + NOTE + r"(?![\w#])\s*(?:to|and)\s*" + NOTE + r"(?![\w#])", q)
    if m:
        a, b = note(m[1]), note(m[2])
        up = 1 if T.STEPS.index(b[0]) < T.STEPS.index(a[0]) else 0
        ql, n = T.interval(a, 4, b, 4 + up)
        if a[0] == b[0] and a == b:
            return result(f"{T.name(a)} to the same {T.name(b)} is a perfect unison, or a perfect octave to the next one up.")
        semis = (T.pc(b) - T.pc(a)) % 12
        return result(f"{T.name(a)} up to {T.name(b)} is a {ql} {ORDINAL.get(n, n)}: {semis} semitone{'s' if semis != 1 else ''}.".replace("a augmented", "an augmented"))
    m = re.search(r"\b(perfect|major|minor|augmented|diminished)\s+(second|2nd|third|3rd|fourth|4th|fifth|5th|sixth|6th|seventh|7th|octave)\s+(above|below|up from|down from|from|over|under)\s+" + NOTE + r"(?![\w#])", q)
    if m:
        n = NUMBERS[m[2]]
        bad = (n in (4, 5, 8)) != (m[1] == "perfect") and m[1] in ("perfect", "major", "minor")
        if bad:
            return result(f"There is no {m[1]} {m[2]}. Seconds, thirds, sixths and sevenths are major or minor; fourths, fifths and octaves are perfect.")
        up = m[3] not in ("below", "down from", "under")
        (x, _) = T.transpose(note(m[4]), 4, m[1], n, up)
        return result(f"A {m[1]} {m[2]} {'above' if up else 'below'} {T.name(note(m[4]))} is {T.name(x)}.".replace("A augmented", "An augmented"))
    m = re.search(r"\b" + NOTE + r"\s+(major|minor|diminished|augmented)\s+(?:chord|triad)\b|(?:chord|triad)\s+(?:of\s+)?" + NOTE + r"\s+(major|minor|diminished|augmented)\b", q)
    if m:
        root, kind = note(m[1] or m[3]), m[2] or m[4]
        return result(f"{T.name(root)} {kind} is {names(spell_chord(root, kind))}.")
    m = re.search(r"\b" + NOTE + r"\s+(dominant|major|minor|diminished)\s+(?:7th|seventh|7)\b", q)
    if m:
        root, kind = note(m[1]), m[2] + " 7th"
        return result(f"{T.name(root)} {kind} is {names(spell_chord(root, kind))}.")
    m = re.search(r"(?<![a-z#])([a-g](?:#|b)?)((?:maj7|m7b5|m7|dim7|min7|7|dim|aug|sus2|sus4|sus|add9|add4|6|m))(?![a-z0-9])", q)
    if m and (len(m[2]) > 1 or "chord" in q or m[2] == "7"):
        kind = T.SYMBOLS.get(m[2].replace("min7", "m7"))
        if kind:
            root = note(m[1])
            return result(f"{m[1][0].upper() + m[1][1:]}{m[2]} is a {kind} chord: {names(spell_chord(root, kind))}.".replace("a added", "an added"))
    m = re.search(r"enharmonic\w*(?:\s+\w+)*?\s+(?:of|to|for|as)\s+" + NOTE + r"(?![\w#])|same as\s+" + NOTE + r"(?![\w#])", q)
    if m:
        n = note(m[1] or m[2])
        twins = [(s, a) for s in T.STEPS for a in (-2, -1, 0, 1, 2) if T.pc((s, a)) == T.pc(n) and (s, a) != n and abs(T.SEMI[s] + a - T.SEMI[n[0]] - n[1]) in (0, 12)]
        easy = sorted(twins, key=lambda x: abs(x[1]))
        return result(f"{T.name(n)} sounds the same as {T.name(easy[0])}" + (f" (also {T.name(easy[1])})" if len(easy) > 1 and abs(easy[1][1]) < 2 else "") + ".")
    m = re.search(r"transpose\s+" + NOTE + r"\s+(up|down)\s+(?:by\s+)?an?\s+(perfect|major|minor)\s+(second|third|fourth|fifth|sixth|seventh|2nd|3rd|4th|5th|6th|7th)", q)
    if m:
        (x, _) = T.transpose(note(m[1]), 4, m[3], NUMBERS[m[4]], m[2] == "up")
        return result(f"{T.name(note(m[1]))} transposed {m[2]} a {m[3]} {m[4]} is {T.name(x)}.")
    m = re.search(r"\b(\d{1,2})\s*/\s*(2|4|8|16)\b", q)
    if m:
        a, b = int(m[1]), int(m[2])
        beat = {2: "minim", 4: "crotchet", 8: "quaver", 16: "semiquaver"}[b]
        kind, size = T.time_kind(a, b)
        if kind == "compound":
            return result(f"{a}/{b} is compound {size} time: {a} {beat}s in a bar, felt as {a // 3} dotted beats that each divide into three.")
        return result(f"{a}/{b} is {kind}{' ' + size if size else ''} time: {a} {beat} beats in each bar.")
    values = {**T.VALUES, **{k + " note": T.VALUES[v] for k, v in T.AMERICAN.items()}, "sixteenth note": .25, "eighth note": .5}
    m = re.search(r"how many\s+((?:demisemi|semi)?quavers?|crotchets?|minims?|semibreves?|(?:quarter|half|whole|eighth|sixteenth|16th|32nd) notes?)\s+(?:are\s+)?(?:there\s+)?(?:in|make|equal|fit in|fit into)(?:\s+(?:up|an?|one))*\s+(dotted\s+)?((?:demisemi|semi)?quaver|crotchet|minim|semibreve|breve|(?:quarter|half|whole|eighth|sixteenth|16th|32nd) note)", q)
    if m:
        small, big = values[m[1].rstrip("s")], values[m[3]] * (1.5 if m[2] else 1)
        n = big / small
        return result(f"{n:g} {m[1].rstrip('s')}{'s' if n != 1 else ''} make one {m[2] or ''}{m[3]}.")
    return None


# ------------------------------------------------------------------ facts about the piece
def ranges(nums):
    out, nums = [], sorted(set(nums))
    i = 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(str(nums[i]) if i == j else f"{nums[i]}-{nums[j]}")
        i = j + 1
    return ", ".join(out)


class Piece:
    def __init__(self, root, meta, bar):
        self.p = Performer(root, meta.get("instruments"), None, meta.get("scanned", False))
        self.show = self.p.perform()
        self.meta, self.root, self.bar = meta, root, bar if bar is not None and bar < len(self.p.measures) else 0
        self.theory = tutor.explain(root, meta.get("instruments"), meta.get("scanned", False))
        self.sig = next((int(f.text) for f in root.iter("fifths")), 0)
        self.prefix = "Read by AI from your page, so check: " if meta.get("scanned") else ""

    def number(self, i):
        return self.p.measures[i].number

    def index(self, n):
        return next((i for i, m in enumerate(self.p.measures) if m.number == str(n)), None)

    def home(self):
        w = Counter()
        for n in self.p.sounding:
            if n.step:
                w[n.midi % 12] += n.dur
        return T.find_key([w[i] for i in range(12)], self.sig)

    def notes_in(self, i):
        rows = []
        for part in self.p.parts:
            for st in range(1, part["staves"] + 1):
                seq = {}
                for n in self.p.notes:
                    if n.m == i and n.part == part["id"] and n.staff == st and n.midi is not None:
                        seq.setdefault(round(n.on, 3), []).append(n)
                if seq:
                    who = ("Right hand" if st == 1 else "Left hand") if part["staves"] == 2 else part["name"]
                    cells = []
                    for t in sorted(seq):
                        g = sorted(seq[t], key=lambda n: n.midi)
                        c = "+".join(dict.fromkeys(n.label for n in g))
                        cells.append(c + (" (held)" if all(n.tie_stop for n in g) else ""))
                    rows.append(f"{who}: {', '.join(cells)}")
        return rows

    def hardest(self, count=5):
        """Busy and jumpy bars: notes per second, leaps, black-key changes, hands together."""
        scores = []
        spans = {b["m"]: b for b in self.show["bars"]}
        for i in range(len(self.p.measures)):
            ns = [n for n in self.p.sounding if n.m == i and not any(d["id"] == n.part and d["drums"] for d in self.p.parts)]
            if not ns or i not in spans:
                continue
            secs = max(.3, spans[i]["e"] - spans[i]["t"])
            leaps = 0
            for key in {(n.part, n.staff) for n in ns}:
                line = sorted([n for n in ns if (n.part, n.staff) == key], key=lambda n: n.on)
                leaps += sum(abs(a.midi - b.midi) > 7 for a, b in zip(line, line[1:]) if b.on > a.on)
            chords = sum(1 for t in Counter((n.part, n.staff, n.on) for n in ns).values() if t >= 3)
            alt = sum(n.alter != T.key_signature(n.fifths).get(n.step, 0) for n in ns if n.step)
            scores.append((len({(n.on, n.staff) for n in ns}) / secs + leaps * .5 + chords * .25 + alt * .4, i))
        return [i for _, i in sorted(scores, reverse=True)[:count]]

    def facts(self):
        t = self.theory[self.bar]
        tonic, minor, _ = self.home()
        m = self.p.measures[self.bar]
        out = [f"Piece: {self.meta['title']}" + (f" by {self.meta['composer']}" if self.meta.get("composer") else ""),
               f"Home key (estimate): {T.name(tonic)} {'minor' if minor else 'major'}; key signature: {signature_text(self.sig)}",
               f"Bars: {len(self.p.measures)}; time signature {m.beats}/{m.beat_type}; starting tempo {self.show['tempo'][0]['bpm']:.0f} crotchets a minute",
               f"The user is at bar {m.number}. Key around it: {t['key']}. Harmony (estimate): " + (", ".join(c["name"] + " = " + c["roman"] for c in t["chords"]) or "no complete chord"),
               "Notes in that bar: " + "; ".join(self.notes_in(self.bar))]
        return out


def about_piece(q, pc):
    """Questions about the piece itself."""
    m = re.search(r"\b(?:bar|measure)s?\s*(?:number\s*)?(\d+)", q)
    here = bool(re.search(r"\bthis (bar|measure)\b|\bhere\b|\bcurrent bar\b", q))
    i = pc.bar
    if m:
        i = pc.index(m[1])
        if i is None:
            return result(f"There is no bar {m[1]}. This piece has bars {pc.number(0)} to {pc.number(len(pc.p.measures) - 1)}.")
    at_bar = bool(m) or here
    whole = bool(re.search(r"\bthis (piece|song|music|score)\b|\bthe (piece|song|score)\b|\bit in\b|\bthis in\b|\bmy (piece|song|sheet|score)\b", q))
    t, me = pc.theory[i], f"Bar {pc.number(i)}"
    bars = [i] if at_bar else []
    if re.search(r"key change|change key|changes key|modulat", q) and (whole or re.search(r"where|does it", q)):
        runs, last = [], None
        for k, x in enumerate(pc.theory):
            if x["key"] and x["key"] != last and [y["key"] for y in pc.theory[k:k + 3]].count(x["key"]) >= min(3, len(pc.theory) - k):
                runs.append((k, x["key"]))
                last = x["key"]
        if len(runs) < 2:
            return result("I can't hear a lasting change of key (estimate). It stays in " + (runs[0][1] if runs else "one key") + ".")
        return result("Keys I hear (estimate): " + ", ".join(f"{key} from bar {pc.number(k)}" for k, key in runs[:8]) + ".", bars=[k for k, _ in runs[:8]])
    if whole and re.search(r"\b(tonic|dominant|subdominant)\b", q):
        tonic, minor, _ = pc.home()
        return by_rule(f" {re.search(r'(tonic|subdominant|dominant)', q)[1]} of {T.name(tonic).lower()} {'minor' if minor else 'major'} ")
    if re.search(r"\bwho (wrote|composed|made|is the composer)|\bcomposer\b", q) and whole | bool(re.search(r"(wrote|composed|composer of) (this|it)\b", q)):
        by = pc.meta.get("composer")
        return result(f"The page names {by}." if by and by != "Starter study" else "No composer is written in this file.")
    if re.search(r"loudest|softest|quietest", q):
        by = {}
        for e in pc.show["events"]:
            by.setdefault(e["m"], []).append(e["v"])
        pick = (max if "loud" in q else min)(by, key=lambda k: sum(by[k]) / len(by[k]))
        return result(f"The {'loudest' if 'loud' in q else 'softest'} bar, from the written marks, is bar {pc.number(pick)}.", bars=[pick])
    if re.search(r"\brhythm\b", q) and at_bar:
        word = {4: "semibreve", 3: "dotted minim", 2: "minim", 1.5: "dotted crotchet", 1: "crotchet", .75: "dotted quaver", .5: "quaver", .25: "semiquaver", .125: "demisemiquaver"}
        rows = []
        for part in pc.p.parts:
            for st in range(1, part["staves"] + 1):
                seq = {round(n.on, 3): n.dur0 if hasattr(n, "dur0") else n.ids[0][2] for n in pc.p.notes if n.m == i and n.part == part["id"] and n.staff == st and n.midi is not None and not n.grace}
                if seq:
                    who = ("Right hand" if st == 1 else "Left hand") if part["staves"] == 2 else part["name"]
                    rows.append(who + ": " + ", ".join(word.get(round(d, 3), f"{d:.2g} beats") for _, d in sorted(seq.items())))
        return result(pc.prefix + f"{me}. " + (". ".join(rows) or "All rests") + ".", bars=bars)
    if re.search(r"\b(repeat|repeats|repeated)\b", q) and (whole or re.search(r"do i|is there|are there|how many", q)) and not re.search(r"sign|symbol|mean", q):
        n = Counter(b["m"] for b in pc.show["bars"])
        again = [k for k, v in n.items() if v > 1]
        return result("Nothing repeats." if not again else f"Bars {ranges([int(pc.number(k)) for k in again if pc.number(k).isdigit()])} are played more than once, following the repeats and jumps.", bars=again[:1])
    m2 = re.search(r"\bwhere\b.*\b(pedal|slur|accent|staccato|trill|mordent|fermata|crescendo|diminuendo|tenuto|rit)\w*\b", q)
    if m2 and whole:
        name = {"trill": "trill-mark"}.get(m2[1], m2[1])
        got = pc.show["places"].get(name, [])
        return result((f"{m2[1].capitalize()} is marked in bar{'s' if len(got) > 1 else ''} " + ", ".join(pc.number(k) for k in got) + (" and maybe more." if len(got) >= 12 else ".")) if got else f"I find no {m2[1]} marked in this piece." + (" The scanner can't see pedal or hairpins, so check your page." if pc.meta.get("scanned") and m2[1] in ("pedal", "crescendo", "diminuendo") else ""), bars=got)
    m2 = re.search(r"\b(?:is|are) there (?:any |an? )?(pedal|slurs?|accents?|staccato|trills?|mordents?|fermatas?|crescendos?|grace notes?|ornaments?)\b", q)
    if m2:
        w = m2[1].rstrip("s")
        have = {"trill": "trill-mark", "ornament": "", "grace note": ""}.get(w, w)
        if w == "ornament":
            found = [t_ for t_ in ("trill-mark", "mordent", "inverted-mordent", "turn") if t_ in pc.show["terms"]] + (["grace"] if any(n.grace for n in pc.p.notes) else [])
        elif w == "grace note":
            found = [n for n in pc.p.notes if n.grace]
        else:
            found = have in pc.show["terms"]
        caution = " The scanner can't see pedal or hairpins, so check your page." if pc.meta.get("scanned") and w in ("pedal", "crescendo") else ""
        return result(("Yes" if found else "No") + f", {'there is' if found else 'I find no'} {w}{' marked' if found else ' marking'} in this piece.".replace("grace note marking", "grace note") + caution)
    if re.search(r"hardest|most difficult|trickiest|difficult (bars|parts)|hard (bars|parts)|tricky (bars|parts)|what should i practi[sc]e|where should i (start|practi[sc]e)", q):
        hard = pc.hardest()
        return result("The busiest and most awkward bars look like " + ", ".join(pc.number(h) for h in sorted(hard)) +
                      ". That is judged from speed, leaps, big chords and accidentals. Try looping them slowly, hands separately.", bars=sorted(hard))
    if at_bar and re.search(r"explain|what('s| is)? happening|analy[sz]e|tell me about|describe", q):
        parts = [f"{me}: {t['time']}."]
        if t["key"]:
            parts.append(f"The key around here is {t['key']}.")
        parts.append("Harmony (estimate): " + ", then ".join(f"{c['name']} ({c['roman']})" for c in t["chords"]) + "." if t["chords"] else "No complete chord sounds, so I won't name one.")
        if t.get("altered"):
            parts.append("Outside the key signature: " + ", ".join(t["altered"]) + ".")
        return result(pc.prefix + " ".join(parts) + " " + ". ".join(pc.notes_in(i)) + ".", bars=bars)
    if re.search(r"how many notes", q) and (at_bar or whole):
        ns = [n for n in pc.p.sounding if not at_bar or n.m == i]
        return result(pc.prefix + (me if at_bar else "The piece") + f" has {len(ns)} notes to play (tied notes counted once, repeats not counted).", bars=bars)
    if re.search(r"\bnotes?\b|\bplay(ed)?\b", q) and at_bar and not re.search(r"highest|lowest|how many", q):
        rows = pc.notes_in(i)
        return result(pc.prefix + f"{me}. " + (". ".join(rows) + "." if rows else "It is all rests."), bars=bars)
    if re.search(r"\b(chord|chords|harmony)\b", q) and at_bar:
        if not t["chords"]:
            return result(f"{me} has no complete chord sounding, so I won't guess one.", bars=bars)
        return result(pc.prefix + f"{me}: " + ", then ".join(f"{c['name']} (chord {c['roman']})" for c in t["chords"]) + ". This is an estimate.", bars=bars)
    if re.search(r"\bkey\b", q) and at_bar and "signature" not in q:
        return result(f"Around {me.lower()} the key looks like {t['key']}." if t["key"] else f"{me} has no notes to judge a key from.", bars=bars)
    if re.search(r"\bis (this|it) (piece |song )?(in )?(a )?(major|minor)\b", q) and not re.search(KEY, q):
        tonic, minor, _ = pc.home()
        return result(f"It fits {T.name(tonic)} {'minor' if minor else 'major'} best (estimate).")
    if (whole or re.search(r"what('s| is) (the|its) key\b", q)) and re.search(r"\bkey\b", q) and not re.search(KEY, q):
        tonic, minor, _ = pc.home()
        return result(f"The key signature has {signature_text(pc.sig)}, and the notes fit {T.name(tonic)} {'minor' if minor else 'major'} best.")
    if re.search(r"why .*(sharp|flat|natural|accidental)", q) and at_bar:
        if not t.get("altered"):
            return result(f"{me} has no notes outside the key signature ({signature_text(pc.sig)}).", bars=bars)
        tonic, minor = (t["key"] or "C major").split()[0], "minor" in (t["key"] or "")
        why = []
        for a in t["altered"]:
            n = T.parse(a)
            if minor and n == T.scale(T.parse(tonic), "harmonic")[6]:
                why.append(f"{a} is the raised 7th (leading note) of {tonic} minor")
            elif minor and n == T.scale(T.parse(tonic), "melodic")[5]:
                why.append(f"{a} is the raised 6th of {tonic} melodic minor")
            elif T.pc(n) in T.key_notes(T.parse(tonic), minor):
                why.append(f"{a} belongs to {t['key']}, the key around here")
            else:
                up = T.name(next((x for x in T.scale(T.parse(tonic), "natural" if minor else "major") if T.pc(x) == (T.pc(n) + 1) % 12), n))
                why.append(f"{a} is a chromatic note outside {t['key']}" + (f", a semitone below {up}, which it leans into" if up != a and "#" in a or "x" in a else ""))
        return result(pc.prefix + "; ".join(why) + ".", bars=bars)
    if re.search(r"time signature|how many beats", q) and (whole or at_bar or re.search(r"what('s| is) the time", q)):
        b = pc.p.measures[i]
        return result(f"{me} is in {b.beats}/{b.beat_type}. " + by_rule(f" {b.beats}/{b.beat_type} ")["answer"], bars=bars)
    if re.search(r"how do i count|count this|how to count", q) and (whole or at_bar or "this" in q):
        b = pc.p.measures[i]
        kind, _ = T.time_kind(b.beats, b.beat_type)
        n = b.beats // 3 if kind == "compound" else b.beats
        short = min([x.dur for x in pc.p.notes if x.m == i and x.dur > 0] or [1])
        say = " ".join(str(k + 1) + (" la li" if kind == "compound" else " e and a" if short <= .26 else " and" if short <= .51 else "") for k in range(n))
        return result(f"{me} is in {b.beats}/{b.beat_type}. Count: {say}.", bars=bars)
    if re.search(r"\b(tempo|how fast|what speed|bpm)\b", q) and (whole or at_bar or re.search(r"how fast", q)) and not re.search(r"change|slower|slow down", q):
        when = next((b["t"] for b in pc.show["bars"] if b["m"] == i), 0)
        bpm = [x for x in pc.show["tempo"] if x["t"] <= when + .01][-1]["bpm"] if at_bar else pc.show["tempo"][0]["bpm"]
        written = bool(pc.root.xpath(".//sound[@tempo]|.//metronome"))
        return result(f"{me + ' is' if at_bar else 'It starts'} at about {bpm:.0f} crotchets a minute." + ("" if written else " No tempo is written, so that is only a default."), bars=bars)
    if re.search(r"how many bars", q) or (re.search(r"how long is", q) and whole):
        s = pc.show["length"]
        return result(f"It has {len(pc.p.measures)} written bars and lasts about {int(s // 60)} min {int(s % 60)} s at full speed, with repeats.")
    if re.search(r"\b(highest|lowest)\b.*\bnote\b", q):
        ns = [n for n in pc.p.notes if n.step and (not at_bar or n.m == i)]
        if ns:
            n = (max if "highest" in q else min)(ns, key=lambda n: n.midi)
            return result(pc.prefix + f"The {'highest' if 'highest' in q else 'lowest'} note is {n.label}{n.octave}, in bar {pc.number(n.m)}.", bars=[n.m])
    if re.search(r"how loud|what dynamic|\bdynamics?\b", q) and at_bar:
        when = next((b["t"] for b in pc.show["bars"] if b["m"] == i), 0)
        lv = [x for x in pc.show["levels"] if x["t"] <= when + .05]
        return result(f"{me} is marked {lv[-1]['name']}." if lv else f"No loudness has been marked by {me.lower()}.", bars=bars)
    if re.search(r"cadences?\b", q) and (whole or at_bar or re.search(r"where", q)):
        found = [(k, c["cadence"]) for k, x in enumerate(pc.theory) for c in x["chords"] if c.get("cadence")]
        if at_bar:
            found = [f for f in found if f[0] == i]
        if not found:
            return result("I can't find a clear cadence " + ("in that bar." if at_bar else "from complete chords in this piece."), bars=bars)
        return result("Shaped like cadences (estimate): " + ", ".join(f"bar {pc.number(k)} {c}" for k, c in found[:8]) + ".", bars=[k for k, _ in found[:8]])
    if re.search(r"key change|change key|modulat", q) and (whole or re.search(r"where|does it", q)):
        runs, last = [], None
        for k, x in enumerate(pc.theory):
            if x["key"] and x["key"] != last and [y["key"] for y in pc.theory[k:k + 3]].count(x["key"]) >= min(3, len(pc.theory) - k):
                runs.append((k, x["key"]))
                last = x["key"]
        return result("Keys I hear (estimate): " + ", ".join(f"{key} from bar {pc.number(k)}" for k, key in runs[:8]) + ".", bars=[k for k, _ in runs[:8]])
    if re.search(r"(what|which) marks|what (symbols|signs)", q) and whole:
        return result("Marks in this piece: " + (", ".join(pc.show["terms"]) or "none") + ". Open Marks to hear each one.")
    if re.search(r"(accurate|reliable|mistakes?|errors?|wrong)\b", q) and (whole or "reading" in q or "scan" in q):
        if not pc.meta.get("scanned"):
            return result("This piece came from a music file, so its notes are exact.")
        d = len(pc.root.findall(".//note[@doubt]"))
        return result(f"{d} notes could not be matched to a printed note, so those are the ones to compare with your page." +
                      (f" {len(pc.show['warnings'])} bars don't add up." if pc.show["warnings"] else " Every bar adds up."))
    return None


# ------------------------------------------------------------------ knowledge
def words_of(text):
    out = []
    for w in re.findall(r"[a-z0-9#é']+", text):
        if w in STOP:
            continue
        out.append(w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w)
    return out


def look_up(q):
    qw = words_of(q)
    if not qw:
        return None, 0
    best = (0, None)
    for e in K:
        for n in e["names"]:
            phrase = tidy(n).strip()
            nw = words_of(phrase) or phrase.split()
            if f" {phrase} " in q and (len(phrase) > 2 or re.search(rf"(what|mean|explain|marking|dynamic|\").*\b{re.escape(phrase)}\b", q)):
                score = 2 + len(phrase) / 10
            else:
                hit = sum(w in qw for w in nw)
                if hit < len(nw) or len(nw) < 2:
                    continue
                score = 1 + hit * .3
            # how much of the question does this explain?
            score += .8 * len(set(nw) & set(qw)) / len(set(qw))
            if score > best[0]:
                best = (score, e)
    e = best[1]
    if e is None:
        return None, 0
    covered = max(len(set(words_of(tidy(n))) & set(qw)) for n in e["names"]) / len(set(qw))
    return e, covered


WHY = re.compile(r"^ (why|how come|should i|would|could|compare|recommend|suggest|who|when did|write|compose|is it (ok|good|bad)|give me|help me)\b")
MUSIC = re.compile(r"music|note|chord|scale|key|bar|piano|tempo|rhythm|beat|clef|sharp|flat|major|minor|compos|bach|mozart|beethoven|chopin|song|play|practi|finger|hand|harmon|melod|guitar|drum|pedal|sing|sound|interval|octave|score|sheet|sonata|grade|abrsm|trinity|exam")


def answer(question, root=None, meta=None, bar=None, history=()):
    q = tidy(question[:400])
    if len(q.strip()) < 2:
        return result("Ask me anything about music theory, a mark, or this piece.", "none")
    pc = Piece(root, meta, bar) if root is not None else None
    if pc:
        a = about_piece(q, pc)
        if a:
            return a
    a = by_rule(q)
    if a:
        return a
    e, covered = look_up(q)
    if e and covered > .6 and not (WHY.search(q) and covered < 1):
        return result(e["text"], example=e["example"])
    state = ondevice.state()
    if state == "ready" and MUSIC.search(q):
        facts = pc.facts() if pc else []
        if e:
            facts.append("From the app's own notes: " + e["text"])
        text = ondevice.ask(question[:400], facts, history)
        if text:
            return result(text, "ai", example=e["example"] if e else None)
    if e and covered >= .34:
        return result("I'm not sure I understood, but this may help: " + e["text"], "near", example=e["example"])
    if state == "ready" and not MUSIC.search(q):
        return result("I only answer questions about music and this app.", "none")
    return result("I don't know that one, so I won't guess." + (" " + ondevice.hint(state) if MUSIC.search(q) else " I answer questions about music and this app."), "none")
