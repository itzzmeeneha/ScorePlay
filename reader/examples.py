"""A tiny playable example for every mark: the same music without it and with it."""
from functools import lru_cache

from . import importer
from .notation import score
from .performer import perform

P = "c5:4 d5:4 e5:4 g5:4"
TUNE = "e5:8 f5:8 g5:8 e5:8 c5:4 d5:4"
LONG = "c5:8 d5:8 e5:8 f5:8 g5:8 a5:8 b5:8 c6:8"


def dyn(d):
    return (f"{{mf}} {P}", f"{{{d}}} {P}")


# name: (sign on the page, meaning, what to do, without, with)  Each "without/with" is a list of bars.
E = {
    "ppp": ("ppp", "As soft as you can.", "Touch the keys as if you don't want to wake anyone.", *dyn("ppp")),
    "pp": ("pp", "Very soft.", "Keep your arm light and play close to the keys.", *dyn("pp")),
    "p": ("p", "Soft.", "Quiet, but every note still clear.", *dyn("p")),
    "mp": ("mp", "Medium soft.", "A shade under normal speaking volume.", *dyn("mp")),
    "mf": ("mf", "Medium loud.", "Normal speaking volume.", f"{{p}} {P}", f"{{mf}} {P}"),
    "f": ("f", "Loud.", "Use arm weight instead of hitting.", *dyn("f")),
    "ff": ("ff", "Very loud.", "Full arm weight, with a relaxed wrist.", *dyn("ff")),
    "fff": ("fff", "As loud as you can.", "Big, but never banged.", *dyn("fff")),
    "sfz": ("sfz", "A sudden strong hit on one note.", "Surprise the listener, then go straight back.", f"{{p}} {P}", "{p} c5:4 d5:4 {sfz} e5:4 g5:4"),
    "fp": ("fp", "Loud, then at once soft.", "Strike, then drop away immediately.", f"{{f}} {P}", f"{{fp}} {P}"),
    "crescendo": ("cresc. or an opening hairpin", "Get gradually louder.", "Start softer than you think, so you have room to grow.", f"{{p}} {LONG}", "{p} {<} c5:8 d5:8 e5:8 f5:8 g5:8 a5:8 b5:8 {!} {f} c6:8"),
    "diminuendo": ("dim. or a closing hairpin", "Get gradually softer.", "Don't slow down as you get quieter.", "{f} c6:8 b5:8 a5:8 g5:8 f5:8 e5:8 d5:8 c5:8", "{f} {>} c6:8 b5:8 a5:8 g5:8 f5:8 e5:8 d5:8 {!} {p} c5:8"),
    "staccato": ("a dot above or below the note", "Short and detached, about half its length.", "Bounce off the key as if it were hot.", P, "c5:4. d5:4. e5:4. g5:4."),
    "staccatissimo": ("a small wedge", "As short as you can.", "Pluck the key.", "c5:4. d5:4. e5:4. g5:4.", "c5:4! d5:4! e5:4! g5:4!"),
    "accent": ("a sideways V (>)", "Stronger than the notes around it.", "Give that one note more weight.", TUNE, "e5:8> f5:8 g5:8 e5:8 c5:4> d5:4"),
    "strong-accent": ("an upright V (^)", "A very strong accent.", "Firm and short-tempered.", TUNE, "e5:8A f5:8 g5:8 e5:8 c5:4A d5:4"),
    "tenuto": ("a short line over the note", "Hold its full length, with a little weight.", "Lean in and don't let go early.", P, "c5:4- d5:4- e5:4- g5:4-"),
    "slur": ("a curved line over different notes", "Join the notes smoothly (legato).", "Let each note go only when the next begins, and lift at the end.", P, "c5:4( d5:4 e5:4 g5:4)"),
    "legato": ("legato", "Smooth and joined.", "No gaps between notes.", "c5:4. d5:4. e5:4. g5:4.", "{w:legato} c5:4( d5:4 e5:4 g5:4)"),
    "tie": ("a curve joining the same note", "Hold on. Don't play the second note.", "Count both lengths while holding.", "g5:2 g5:4 e5:4", "g5:2t g5:4T e5:4"),
    "fermata": ("a dot under an arc", "Pause: hold longer than written.", "Wait until it feels right, then go on.", ["c5:4 e5:4 g5:4 e5:4", "c5:1"], ["c5:4 e5:4 g5:4^ e5:4", "c5:1"]),
    "pedal": ("Ped. and a star", "Press the right pedal at Ped., lift it at the star.", "Foot down just after the notes, up at the star.", "c4:8. e4:8. g4:8. c5:8. e5:8. c5:8. g4:8. e4:8.", "{ped} c4:8. e4:8. g4:8. c5:8. e5:8. c5:8. g4:8. e4:8. {*}"),
    "trill-mark": ("tr", "Alternate quickly with the note above.", "Stay relaxed. Even is better than fast.", "g5:2 f5:4 e5:4", "g5:2~ f5:4 e5:4"),
    "mordent": ("a zigzag with a stroke", "The note, the one below, the note. Quick.", "Play it on the beat.", P, "c5:4% d5:4 e5:4% g5:4"),
    "inverted-mordent": ("a short zigzag", "The note, the one above, the note. Quick.", "Play it on the beat.", P, "c5:4? d5:4 e5:4? g5:4"),
    "turn": ("a sideways S", "Circle it: above, note, below, note.", "Four quick, even notes.", "c5:2 e5:2", "c5:2$ e5:2"),
    "grace": ("a tiny note before a note", "Crush it in just before the main note.", "Almost together, as if slipping off it.", P, "'b4:16 c5:4 d5:4 'd5:16 e5:4 g5:4"),
    "arpeggiate": ("a wavy line before a chord", "Roll it from the bottom up.", "Quick, and land on the top note.", "[c4,e4,g4,c5]:2 [f4,a4,c5]:2", "[c4,e4,g4,c5]:2@ [f4,a4,c5]:2@"),
    "triplet": ("a 3 over three notes", "Three notes in the time of two.", "Say 'tri-po-let'.", "c5:8 d5:8 e5:4 c5:8 d5:8 e5:4", None),
    "rit": ("rit. or rall.", "Slow down gradually.", "Let each beat be a little longer than the last.", [LONG, "c6:8 b5:8 a5:8 g5:8 f5:8 e5:8 d5:8 c5:8"], ["{w:rit.} " + LONG, "c6:8 b5:8 a5:8 g5:8 f5:8 e5:8 d5:8 c5:8"]),
    "accel": ("accel.", "Speed up gradually.", "Push on, but stay in control.", [LONG, "c6:8 b5:8 a5:8 g5:8 f5:8 e5:8 d5:8 c5:8"], ["{w:accel.} " + LONG, "c6:8 b5:8 a5:8 g5:8 f5:8 e5:8 d5:8 c5:8"]),
    "a tempo": ("a tempo", "Go back to the earlier speed.", "After slowing down, return at once.", ["{w:rit.} " + LONG, "c5:4 e5:4 g5:2"], ["{w:rit.} " + LONG, "{w:a_tempo} c5:4 e5:4 g5:2"]),
    "dolce": ("dolce", "Sweetly.", "Usually soft and smooth, like this. The character is up to you.", f"{{mf}} {P}", "{w:dolce} {p} c5:4( d5:4 e5:4 g5:4)"),
    "cantabile": ("cantabile", "In a singing style.", "Often a smooth line that swells, like this. The character is up to you.", P, "{w:cantabile} {mp} {<} c5:4( d5:4 e5:4 {!} {mf} g5:4)"),
    "espressivo": ("espressivo", "With expression.", "Shape the line. One way is to swell and fade, like this.", TUNE, "{w:espress.} {p} {<} e5:8( f5:8 g5:8 e5:8 {!} {mf} {>} c5:4 d5:4) {!}"),
    "una corda": ("una corda", "Press the left, soft pedal.", "The tone is softer and gentler. Here it is imitated with pp.", f"{{mf}} {P}", f"{{w:una_corda}} {{pp}} {P}"),
    "tre corde": ("tre corde", "Release the soft pedal.", "The normal tone returns.", f"{{pp}} {P}", f"{{w:tre_corde}} {{mf}} {P}"),
    "swing": ("Swing", "Off-beat quavers come late: long, short.", "Say 'doo-ba doo-ba'.", LONG, "{w:Swing} " + LONG),
}
for word, bpm, text, tip in (("grave", 40, "Very slow and serious.", "Heavy and unhurried."), ("largo", 50, "Very slow and broad.", "Fill every beat."),
                             ("lento", 54, "Slow.", "Keep it moving between the beats."), ("adagio", 66, "Slow and at ease.", "Calm, not dragging."),
                             ("andante", 78, "Walking pace.", "Walk round the room to find it."), ("andantino", 88, "A little quicker than walking.", "Light steps."),
                             ("moderato", 108, "Medium speed.", "Comfortable."), ("allegretto", 108, "Fairly quick.", "Light and cheerful."),
                             ("allegro", 132, "Quick and bright.", "Practise slowly first."), ("vivace", 156, "Lively.", "Small, close finger movements."),
                             ("presto", 176, "Very fast.", "Only after it is secure at half speed.")):
    E[word] = (word.capitalize(), text, tip, TUNE, f"@{bpm} {TUNE}")


def build(bars, word):
    bars = [bars] if isinstance(bars, str) else bars
    tempo, label = 96, ""
    if bars[0].startswith("@"):
        tempo = int(bars[0].split()[0][1:])
        bars, label = [bars[0].split(" ", 1)[1]], word.capitalize()
    low = any(x in bars[0] for x in ("c4", "[c4"))
    xml = score("", "", [dict(name="", program=1, clefs=["G2"], staves=[bars])], tempo, label or " ")
    root = importer.normalise(importer.parse(xml.encode()))
    for part in root.iter("part-name"):
        part.text = ""
    for d in list(root.iter("direction")):
        if d.find("direction-type/metronome") is not None and not label:
            for t in d.findall("direction-type"):      # keep the speed, hide the writing
                d.remove(t)
            s = d.find("sound")
            d.getparent().replace(d, s)
    return root


@lru_cache(maxsize=None)
def example(name):
    """{'sign','text','tip','plain':{xml,show},'marked':{xml,show}} or None"""
    if name not in E:
        return None
    sign, text, tip, plain, marked = E[name]
    out = {"sign": sign, "text": text, "tip": tip}
    for key, bars in (("plain", plain), ("marked", marked)):
        if bars is None and name == "triplet":
            root = triplet()
        else:
            root = build(bars, name)
        for n in root.iter("note"):
            n.set("id", f"x{key}{n.get('id')}")
        xml = importer.dump(root)
        show = perform(xml)
        out[key] = {"xml": xml.decode(), "events": [{k: e[k] for k in ("t", "d", "p", "v", "ids")} for e in show["events"]],
                    "pedals": show["pedals"], "length": show["length"]}
    return out


def triplet():
    note = ('<note><pitch><step>{0}</step><octave>5</octave></pitch><duration>{1}</duration><voice>1</voice><type>{2}</type>{3}</note>')
    tm = "<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification>"
    def three():
        out = ""
        for i, s in enumerate("CDE"):
            b = ["begin", "continue", "end"][i]
            t = f'<notations><tuplet type="{"start" if i == 0 else "stop"}"/></notations>' if i != 1 else ""
            out += note.format(s, 2, "eighth", f'{tm}<beam number="1">{b}</beam>{t}')
        return out
    xml = ('<score-partwise version="4.0"><part-list><score-part id="P1"><part-name></part-name></score-part></part-list><part id="P1"><measure number="1">'
           '<attributes><divisions>6</divisions><key><fifths>0</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes><sound tempo="96"/>'
           + three() + note.format("E", 6, "quarter", "") + three() + note.format("E", 6, "quarter", "") + "</measure></part></score-partwise>")
    return importer.normalise(importer.parse(xml.encode()))
