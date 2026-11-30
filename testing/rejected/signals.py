"""For tuning pieces only: how well does each clue separate right notes from wrong ones?"""
import json, sys, pickle
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import measure as M
from reader.theory import key_signature
T = defaultdict(lambda: [0, 0])
rows = []
for p in json.loads((M.HERE / "pieces.json").read_text()):
    if p["split"] != "tune": continue
    for suf in ("", "--photo"):
        d = M.HERE / "scores" / (p["id"] + suf)
        if not (d / "scan.json").exists(): continue
        try:
            root = M.scanned(d); true = M.truth(d / "truth.mid"); r = M.grade(root, true)
        except Exception as e:
            print(d.name, "ERR", repr(e)[:150]); continue
        els = {n.get("id"): n for n in root.iter("note")}
        pi = dict(r["pairs"])
        print(f"{d.name[:44]:45} F1 {r['f1']:.3f} wrong {r['wrong']} missing {r['missing']} of {r['want']} rhythm {r['rhythm']:.2f}", flush=True)
        for i, (q, c) in enumerate(r["cols"]):
            t = true[pi[i]][1] if i in pi else set()
            for pitch, n in c.items():
                e = els[n.id]; ok = pitch in t
                sig = key_signature(n.fifths).get(n.step, 0) if n.step else 0
                rows.append(dict(piece=d.name, id=n.id, ok=ok, off=float(e.get("off") or 0), doubt=bool(e.get("doubt")), ink=float(e.get("ink") or -1), alter=n.alter, sig=sig, chord=e.find("chord") is not None, m=n.m, label=n.label + str(n.octave), lost=sorted(t - set(c)), step=n.step, oct=n.octave, voice=n.voice, staff=n.staff))
pickle.dump(rows, open("testing/rejected/cache/rows.pkl", "wb"))
def rate(name, f):
    s = [x for x in rows if f(x)]; bad = [x for x in s if not x["ok"]]
    print(f"{name:40} {len(s):5} notes, {len(bad):4} wrong = {len(bad)/max(1,len(s)):.2f}")
rate("all", lambda x: True); rate("doubt", lambda x: x["doubt"]); rate("doubt in chord", lambda x: x["doubt"] and x["chord"])
for lo, hi in ((.5, .8), (.8, 1.25), (1.25, 1.7), (1.7, 2.3), (2.3, 9)): rate(f"head off by {lo}-{hi}", lambda x: lo <= abs(x["off"]) < hi)
rate("altered from key", lambda x: x["alter"] != x["sig"])
for lo, hi in ((-2, .02), (.02, .06), (.06, .12), (.12, .2), (.2, 1)): rate(f"altered, ink {lo}-{hi}", lambda x: x["alter"] != x["sig"] and lo <= x["ink"] < hi and not x["doubt"])
for lo, hi in ((-2, .06), (.06, .12), (.12, .2), (.2, .3), (.3, 1)): rate(f"in key, ink {lo}-{hi}", lambda x: x["alter"] == x["sig"] and lo <= x["ink"] < hi and not x["doubt"])
