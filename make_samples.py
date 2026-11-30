"""Writes the starter pieces in samples/. Run it again only if you change them. See reader/notation.py for the language."""
from pathlib import Path

from reader.notation import score

OUT = Path(__file__).parent / "samples"
OUT.mkdir(exist_ok=True)


def save(title, *args, **more):
    (OUT / f"{title}.musicxml").write_text(score(title, *args, **more))


# ---- Beethoven (public domain): the opening everyone knows, with a repeat and two endings
rh = ["{pp} e5:16( d#5:16", "e5:16 d#5:16 e5:16 b4:16 d5:16 c5:16", "a4:8) r:16 c4:16( e4:16 a4:16",
      "b4:8) r:16 e4:16( g#4:16 b4:16", "c5:8) r:16 e4:16( e5:16 d#5:16", "e5:16 d#5:16 e5:16 b4:16 d5:16 c5:16",
      "a4:8) r:16 c4:16( e4:16 a4:16", "b4:8) r:16 e4:16( c5:16 b4:16", "a4:4)", "a4:8 r:16 {<} b4:16( c5:16 d5:16",
      "{!} {mp} e5:8d g4:16 f5:16 e5:16", "d5:8d f4:16 e5:16 d5:16", "{>} c5:8d e4:16 d5:16 c5:16",
      "{!} {p} b4:8) r:8 r:8", "{w:rit.} {pp} c5:8( b4:8 g#4:8", "a4:4d^)"]
lh = ["r:8", "r:4d", "{ped} a2:16 e3:16 a3:16 {*} r:16 r:8", "{ped} e2:16 e3:16 g#3:16 {*} r:16 r:8",
      "{ped} a2:16 e3:16 a3:16 {*} r:16 r:8", "r:4d", "{ped} a2:16 e3:16 a3:16 {*} r:16 r:8",
      "{ped} e2:16 e3:16 g#3:16 {*} r:16 r:8", "a2:16 e3:16 a3:16 r:16", "a2:16 e3:16 a3:16 r:16 r:8",
      "{ped} c3:16 g3:16 c4:16 {*} r:16 r:8", "{ped} g2:16 g3:16 b3:16 {*} r:16 r:8",
      "{ped} a2:16 e3:16 a3:16 {*} r:16 r:8", "{ped} e2:16 e3:16 e4:16 {*} r:16 r:8", "e2:8 r:8 e3:8", "[a2,e3]:4d^"]
save("Für Elise, opening", "Ludwig van Beethoven", [dict(name="Piano", program=1, clefs=["G2", "F4"], staves=[rh, lh])],
      72, "Poco moto", 0, (3, 8), {
          (8, "left"): '<ending number="1" type="start"/>',
          (8, "right"): '<bar-style>light-heavy</bar-style><ending number="1" type="stop"/><repeat direction="backward"/>',
          (9, "left"): '<ending number="2" type="start"/>', (9, "right"): '<ending number="2" type="discontinue"/>'}, True)

# ---- A study written for this app: every loudness and touch in one page
rh = ["{p} c5:4( d5:4 e5:4 g5:4)", "a5:4( g5:4 e5:2)", "{<} d5:8. e5:8. f5:8. g5:8. a5:8. b5:8. c6:4>",
      "{!} {f} [e5,c6]:2> [d5,b5]:2>", "{>} c6:4( b5:4 a5:4 g5:4)", "{!} {mp} f5:4- e5:4- d5:4? c5:4",
      "{pp} 'b4:16 c5:8( e5:8 g5:8 e5:8) 'b4:16 c5:8( e5:8 g5:8 e5:8)", "{w:rit.} d5:2~ {sfz} [b4,f5]:4> r:4", "{p} [c5,e5]:1^"]
lh = ["{ped} c3:8 g3:8 e4:8 g3:8 c3:8 g3:8 e4:8 g3:8 {*}", "{ped} f3:8 a3:8 c4:8 a3:8 c3:8 g3:8 e4:8 g3:8 {*}",
      "g3:4. r:4 g3:4. r:4", "[c3,c4]:2> [g2,g3]:2>", "{ped} a2:8 e3:8 c4:8 e3:8 f2:8 c3:8 a3:8 c3:8 {*}",
      "[f3,a3]:2 [g3,b3]:2", "c3:4. g3:4. c3:4. g3:4.", "[g2,f3]:2 [g2,g3]:4> r:4", "[c2,g2]:1^"]
save("Shades of Loud and Soft", "Starter study", [dict(name="Piano", program=1, clefs=["G2", "F4"], staves=[rh, lh])], 96, "Andante")

# ---- Drums
g = "[f4,g5x]:8 g5x:8 [c5,g5x]:8> g5x:8 [f4,g5x]:8 [f4,g5x]:8 [c5,g5x]:8> g5x:8"
staff = ["{mf} [f4,a5x]:8> g5x:8 [c5,g5x]:8> g5x:8 [f4,g5x]:8 [f4,g5x]:8 [c5,g5x]:8> g5x:8", g, g,
         "{<} c5:16 c5:16 c5:16 c5:16 e5:16 e5:16 e5:16 e5:16 b4:16 b4:16 b4:16 b4:16 a4:16 a4:16 a4:16 a4:16",
         "{!} {f} [f4,a5x]:8> f5x:8 [c5,f5x]:8> f5x:8 [f4,f5x]:8 [f4,f5x]:8 [c5,f5x]:8> f5x:8",
         "[f4,f5x]:8 f5x:8 [c5,f5x]:8> f5x:8 [f4,f5x]:8 [f4,f5x]:8 [c5,f5x]:8> f5x:8",
         "{>} c5:8 c5:8 e5:8 e5:8 b4:8 b4:8 a4:8 a4:8", "{!} [f4,a5x]:1>"]
save("Backbeat Basics", "Starter study", [dict(name="Drum kit", program=1, drums=True, clefs=["percussion2"], staves=[staff])], 92, "Steady")

# ---- Guitar
staff = ["{p} e3:8 b3:8 e4:8 g4:8 b4:8 g4:8 e4:8 b3:8", "c3:8 g3:8 c4:8 e4:8 g4:8 e4:8 c4:8 g3:8",
         "{<} g2:8 d3:8 g3:8 b3:8 d4:8 b3:8 g3:8 d3:8", "d3:8 a3:8 d4:8 f#4:8 a4:8 f#4:8 d4:8 a3:8",
         "{!} {mf} e3:8 b3:8 e4:8 g4:8 b4:8> g4:8 e4:8 b3:8", "a2:8 e3:8 a3:8 c4:8 e4:8> c4:8 a3:8 e3:8",
         "{>} b2:8 f#3:8 b3:8 d4:8 f#4:8 d4:8 b3:8 f#3:8", "{!} {pp} [e2,b2,e3,g3,b3,e4]:1^"]
save("Evening Arpeggios", "Starter study", [dict(name="Acoustic guitar", program=26, clefs=["G8"], staves=[staff])], 88, "Gently", 1)

# ---- Two instruments together (Beethoven, public domain)
v = ["{mp} f#5:4 f#5:4 g5:4 a5:4", "a5:4 g5:4 f#5:4 e5:4", "d5:4 d5:4 e5:4 f#5:4", "f#5:4d e5:8 e5:2",
     "{<} f#5:4( f#5:4 g5:4 a5:4)", "a5:4( g5:4 f#5:4 e5:4)", "{!} {f} d5:4 d5:4 e5:4 f#5:4", "{w:rit.} e5:4d d5:8 d5:2^"]
c = ["{mp} d3:2 a3:2", "f#3:2 a3:2", "b2:2 a2:2", "d3:2 a2:2", "d3:4( f#3:4 e3:4 d3:4)", "f#3:4( e3:4 d3:4 c#3:4)", "{f} b2:2 g2:2", "a2:2 d3:2^"]
save("Ode to Joy, duet", "Ludwig van Beethoven", [dict(name="Violin", program=41, clefs=["G2"], staves=[v]),
      dict(name="Cello", program=43, clefs=["F4"], staves=[c])], 112, "Moderato", 2)
