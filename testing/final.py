"""The final test on pieces never used for tuning. Writes final_results.json; safe to restart."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import measure as M
import votes
from reader import placer
OUT = M.HERE / "final_results.json"
res = json.loads(OUT.read_text()) if OUT.exists() else {}
real = placer.octave_lines
pieces = [p for p in json.loads((M.HERE / "pieces.json").read_text()) if p["split"] == "final"]
for suf in ("", "--photo"):
    for p in pieces:
        key = p["id"] + suf
        if key in res: continue
        d = M.HERE / "scores" / key; t = M.truth(d / "truth.mid"); t0 = time.time()
        def mark(r): return {k: round(r[k], 4) for k in ("f1", "precision", "recall", "rhythm", "wrong", "missing", "want", "got")}
        try:
            placer.octave_lines = lambda *a: 0
            old = mark(M.grade(M.scanned(d), t)); placer.octave_lines = real
            ruled = mark(M.grade(M.scanned(d, True), t))
            root, st = votes.voted(d); new = mark(M.grade(root, t))
            res[key] = {"grade": p["grade"], "old": old, "rules": ruled, "new": new, "vote": st, "seconds": round(time.time() - t0)}
        except Exception as e:
            placer.octave_lines = real; res[key] = {"grade": p["grade"], "error": repr(e)[:200]}
        OUT.write_text(json.dumps(res, indent=1)); print(key, res[key].get("error") or (old["wrong"] + old["missing"], ruled["wrong"] + ruled["missing"], new["wrong"] + new["missing"], old["want"]), flush=True)
