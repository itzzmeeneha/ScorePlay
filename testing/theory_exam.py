"""A theory exam for the rules in reader/theory.py. Answers were worked out by hand, not by the code."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from reader import theory as T  # noqa: E402

marks = {}


def ask(grade, question, got, want):
    ok = got == want
    r = marks.setdefault(grade, [0, 0])
    r[0] += ok
    r[1] += 1
    if not ok:
        print(f"  Grade {grade}  {question}: said {got}, should be {want}")


n = T.parse
names = lambda notes: " ".join(T.name(x) for x in notes)  # noqa: E731

# Grade 1
ask(1, "C major scale", names(T.scale(n("C"))), "C D E F G A B")
ask(1, "G major scale", names(T.scale(n("G"))), "G A B C D E F#")
ask(1, "D major signature", T.key_signature(2), {"F": 1, "C": 1})
ask(1, "F major signature", T.key_signature(-1), {"B": -1})
ask(1, "crotchets in 4/4", T.bar_length(4, 4), 4)
ask(1, "crotchets in 3/4", T.bar_length(3, 4), 3)
ask(1, "dotted minim", T.dotted(2, 1), 3)
ask(1, "quavers in a minim", T.VALUES["minim"] / T.VALUES["quaver"], 4)
ask(1, "C to G", T.interval(n("C"), 4, n("G"), 4)[1], 5)
ask(1, "F major tonic triad", T.key_chords(n("F"), False)["I"], {5, 9, 0})
# Grade 2
ask(2, "A major scale", names(T.scale(n("A"))), "A B C# D E F# G#")
ask(2, "Bb major scale", names(T.scale(n("Bb"))), "Bb C D Eb F G A")
ask(2, "Eb major scale", names(T.scale(n("Eb"))), "Eb F G Ab Bb C D")
ask(2, "A harmonic minor", names(T.scale(n("A"), "harmonic")), "A B C D E F G#")
ask(2, "E natural minor", names(T.scale(n("E"), "natural")), "E F# G A B C D")
ask(2, "relative minor of C", T.name(T.key_of(0, True)), "A")
ask(2, "relative minor of F", T.name(T.key_of(-1, True)), "D")
ask(2, "3/8 in crotchets", T.bar_length(3, 8), 1.5)
ask(2, "triplet quaver", round(T.tuplet(.5, 3, 2), 4), .3333)
ask(2, "2/2 kind", T.time_kind(2, 2), ("simple", "duple"))
# Grade 3
ask(3, "E major scale", names(T.scale(n("E"))), "E F# G# A B C# D#")
ask(3, "Ab major scale", names(T.scale(n("Ab"))), "Ab Bb C Db Eb F G")
ask(3, "F# harmonic minor", names(T.scale(n("F#"), "harmonic")), "F# G# A B C# D E#")
ask(3, "C melodic minor up", names(T.scale(n("C"), "melodic")), "C D Eb F G A B")
ask(3, "6/8 kind", T.time_kind(6, 8), ("compound", "duple"))
ask(3, "9/8 kind", T.time_kind(9, 8), ("compound", "triple"))
ask(3, "12/8 length", T.bar_length(12, 8), 6)
ask(3, "C to E", T.interval(n("C"), 4, n("E"), 4), ("major", 3))
ask(3, "D to F", T.interval(n("D"), 4, n("F"), 4), ("minor", 3))
ask(3, "G to C", T.interval(n("G"), 4, n("C"), 5), ("perfect", 4))
# Grade 4
ask(4, "B major signature", T.fifths_of(n("B")), 5)
ask(4, "Db major signature", T.fifths_of(n("Db")), -5)
ask(4, "G# minor signature", T.fifths_of(n("G#"), True), 5)
ask(4, "F to B", T.interval(n("F"), 4, n("B"), 4), ("augmented", 4))
ask(4, "B to F", T.interval(n("B"), 4, n("F"), 5), ("diminished", 5))
ask(4, "F to G#", T.interval(n("F"), 4, n("G#"), 4), ("augmented", 2))
ask(4, "C# to Bb", T.interval(n("C#"), 4, n("Bb"), 4), ("diminished", 7))
ask(4, "alto clef", T.CLEFS["alto"], ("C", 3))
ask(4, "chord V in D", T.key_chords(n("D"), False)["V"], {9, 1, 4})
ask(4, "chord IV in C minor", T.key_chords(n("C"), True)["IV"], {5, 8, 0})
ask(4, "double sharp name", T.name(("F", 2)), "Fx")
ask(4, "degree 5", T.DEGREES[4], "dominant")
# Grade 5
ask(5, "5/4 kind", T.time_kind(5, 4)[0], "irregular")
ask(5, "7/8 kind", T.time_kind(7, 8)[0], "irregular")
ask(5, "F# major signature", T.fifths_of(n("F#")), 6)
ask(5, "Eb minor signature", T.fifths_of(n("Eb"), True), -6)
ask(5, "C to E a tenth", T.interval(n("C"), 4, n("E"), 5), ("major", 10))
ask(5, "inversion of major 6th", T.invert("major", 6), ("minor", 3))
ask(5, "inversion of augmented 4th", T.invert("augmented", 4), ("diminished", 5))
ask(5, "clarinet in Bb plays C5", T.transpose(n("C"), 5, *T.TRANSPOSING["clarinet in Bb"], up=False), (n("Bb"), 4))
ask(5, "horn in F plays C5", T.transpose(n("C"), 5, *T.TRANSPOSING["horn in F"], up=False), (n("F"), 4))
ask(5, "clarinet in A plays E5", T.transpose(n("E"), 5, *T.TRANSPOSING["clarinet in A"], up=False), (n("C#"), 5))
ask(5, "perfect cadence", T.cadence("V", "I"), "perfect")
ask(5, "plagal cadence", T.cadence("IV", "I"), "plagal")
ask(5, "imperfect cadence", T.cadence("II", "V"), "imperfect")
ask(5, "interrupted cadence", T.cadence("V7", "VI"), "interrupted")
ask(5, "lower mordent sign", T.ORNAMENTS["mordent"], "lower mordent")
# Grade 6
ask(6, "figure 6", T.figured_bass("6"), (3, 6))
ask(6, "figure 6/4", T.figured_bass("6/4"), (4, 6))
ask(6, "figure 6/5", T.figured_bass("6/5"), (3, 5, 6))
ask(6, "G7 notes", T.chord_symbol("G7"), {7, 11, 2, 5})
ask(6, "Bbsus2 notes", T.chord_symbol("Bbsus2"), {10, 0, 5})
ask(6, "F(add4) notes", T.chord_symbol("F(add4)"), {5, 9, 10, 0})
ask(6, "not a chord", T.chord_symbol("Anne"), None)
ask(6, "name of D F# A C", T.name_chord({2, 6, 9, 0})[:2], (2, "dominant 7th"))
ask(6, "G B D F in C", T.numeral({7, 11, 2, 5}, n("C"), False), "V7")
ask(6, "D F A C in C", T.numeral({2, 5, 9, 0}, n("C"), False), "II7")
ask(6, "passing note", T.decoration(60, 62, 64, {0, 4, 7}), "passing note")
ask(6, "auxiliary note", T.decoration(64, 65, 64, {0, 4, 7}), "auxiliary note")
# Grade 7
ask(7, "V7 of V in C", T.numeral({2, 6, 9, 0}, n("C"), False), "V7 of V")
ask(7, "V7 of IV in C", T.numeral({0, 4, 7, 10}, n("C"), False), "V7 of IV")
ask(7, "diminished 7th in A minor", T.numeral({8, 11, 2, 5}, n("A"), True), "vii dim7")
ask(7, "suspension", T.decoration(65, 65, 64, {0, 4, 7}), "suspension")
ask(7, "appoggiatura", T.decoration(60, 65, 64, {0, 4, 7}), "appoggiatura")
ask(7, "anticipation", T.decoration(59, 60, 60, {7, 11, 2}), "anticipation")
ask(7, "half-diminished", T.name_chord({11, 2, 5, 9})[:2], (11, "half-diminished 7th"))
ask(7, "augmented triad", T.name_chord({0, 4, 8})[1], "augmented")
# Grade 8
ask(8, "Neapolitan in C minor", T.numeral({1, 5, 8}, n("C"), True), "Neapolitan")
ask(8, "German 6th in C minor", T.numeral({8, 0, 3, 6}, n("C"), True), "German 6th")
ask(8, "French 6th in C", T.numeral({8, 0, 2, 6}, n("C"), False), "French 6th")
ask(8, "Italian 6th in C", T.numeral({8, 0, 6}, n("C"), False), "Italian 6th")


def weigh(text):
    w = [0] * 12
    for x in text.split():
        w[T.pc(n(x))] += 1
    return w


ask(8, "key of a G major passage", T.find_key(weigh("G B D G A B C D E F# G G D B"))[:2], (n("G"), False))
ask(8, "key of an E minor passage", T.find_key(weigh("E G B E F# G A B D# E E B G C"))[:2], (n("E"), True))
ask(8, "key of an Ab major passage", T.find_key(weigh("Ab C Eb Ab Bb C Db Eb F G Ab Ab Eb"))[:2], (n("Ab"), False))
ask(8, "key of a C# minor passage", T.find_key(weigh("C# E G# C# D# E F# G# A B# C# C# G# E"))[:2], (n("C#"), True))
ask(8, "modulation to the dominant shows", T.find_key(weigh("G B D F# A D G F# G A B D G D"), 0)[:2], (n("G"), False))

ask(6, "Gm7 in Bb major", T.describe_bar([(55, 2, 0), (58, 2, 0), (62, 2, 0), (65, 2, 0)], -2, [(58, 4, 0), (62, 2, 0), (65, 3, 0), (60, 1, 0), (63, 1, 0), (67, 2, 0), (69, 1, 0)])["numeral"], "VI7")
ask(5, "melody alone is not a chord", T.describe_bar([(76, 1, 0), (75, 1, 1)], 0)["chord"], None)
ask(6, "V7 in C", T.describe_bar([(55, 2, 0), (59, 2, 0), (62, 2, 0), (65, 2, 0)], 0, [(60, 4, 0), (64, 2, 0), (67, 3, 0), (62, 1, 0), (65, 1, 0)])["numeral"], "V7")
total = [sum(v[k] for v in marks.values()) for k in (0, 1)]
for g in sorted(marks):
    print(f"Grade {g}: {marks[g][0]}/{marks[g][1]}")
print(f"Total: {total[0]}/{total[1]}")
sys.exit(total[0] != total[1])
