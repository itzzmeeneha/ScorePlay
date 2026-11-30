import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import measure as M
split = sys.argv[1]
for p in json.loads((M.HERE / "pieces.json").read_text()):
    d = M.HERE / "scores" / p["id"]
    if p["split"] != split or not (d / "scan.json").exists():
        continue
    try:
        r = M.grade(M.scanned(d), M.truth(d / "truth.mid"))
        print(f"{p['id'][:34]:35} F1 {r['f1']:.3f}  wrong {r['wrong']:3} missing {r['missing']:3} of {r['want']:4}  rhythm {r['rhythm']:.2f}", flush=True)
    except Exception as e:
        print(p["id"], "ERR", repr(e)[:200], flush=True)
