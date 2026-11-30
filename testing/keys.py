"""Does the tutor name the right home key? Keys of these pieces are well known."""
import json, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import measure as M
from reader import tutor
KNOWN = {"g1-czerny": "C major", "g1-diabelli": "C major", "g1-schumann": "C major", "g2-burgmull-la-c": "C major", "g2-schumann": "A minor", "g3-burgmull": "A minor", "g3-schumann": "F major", "g3-tchaikov": "G minor", "g4-burgmull-ballade": "C minor", "g4-burgmull-progres": "C major", "g4-schumann": "G major", "g5-kuhlau": "C major", "g5-bachjs-invention-1": "C major", "g5-satie": "D major", "g5-bachjs-invention-13": "A minor", "g6-bachjs": "F major", "g6-chopin": "E minor", "g6-haydn": "G major", "g7-schubert": "F minor", "g7-beethove": "Ab major", "g7-schumann": "F major", "g8-mozart": "A minor", "g8-debussy": "Db major", "g8-beethove": "F minor"}
good = n = 0
for p in json.loads((M.HERE / "pieces.json").read_text()):
    if p["split"] != sys.argv[1]: continue
    want = KNOWN[max((k for k in KNOWN if p["id"].startswith(k)), key=len)]
    th = tutor.explain(M.scanned(M.HERE / "scores" / p["id"], True), {}, True)
    ks = [t["key"] for t in th if t["key"]]
    start = Counter(ks[:4]).most_common(1)[0][0]; end = Counter(ks[-4:]).most_common(1)[0][0]; most = Counter(ks).most_common(1)[0][0]
    ok = want in (start, most); good += ok; n += 1
    print(("ok  " if ok else "NO  "), p["id"][:40], "is", want, "| start", start, "| most", most, "| end", end)
print(good, "of", n)
