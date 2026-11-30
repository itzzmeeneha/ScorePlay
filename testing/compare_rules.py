import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import measure as M
split = sys.argv[1]; tot = [0] * 6
for p in json.loads((M.HERE / "pieces.json").read_text()):
    for suf in ("", "--photo"):
        d = M.HERE / "scores" / (p["id"] + suf)
        if p["split"] != split or not (d / "scan.json").exists(): continue
        t = M.truth(d / "truth.mid"); a = M.grade(M.scanned(d), t); b = M.grade(M.scanned(d, True), t)
        print(f"{d.name[:40]:41} before F1 {a['f1']:.3f} ({a['wrong']:3} wrong {a['missing']:3} missing)  after {b['f1']:.3f} ({b['wrong']:3} wrong {b['missing']:3} missing)", flush=True)
        for i, v in enumerate((a['wrong'], a['missing'], b['wrong'], b['missing'], a['want'])): tot[i] += v
print("TOTAL of", tot[4], "before wrong/missing", tot[:2], "after", tot[2:4])
