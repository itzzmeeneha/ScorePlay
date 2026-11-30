"""Train the detective on the tuning pieces, checking it on pieces left out each time."""
import json, pickle, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import measure as M
from reader import detective as D
CACHE = Path("testing/rejected/cache")

def rows(split, fresh=False):
    f = CACHE / f"feat-{split}.pkl"
    if f.exists() and not fresh: return pickle.loads(f.read_bytes())
    out = []
    for p in json.loads((M.HERE / "pieces.json").read_text()):
        if p["split"] != split: continue
        for suf in ("", "--photo"):
            d = M.HERE / "scores" / (p["id"] + suf)
            if not (d / "scan.json").exists(): continue
            root = M.scanned(d, True); t = M.truth(d / "truth.mid"); r = M.grade(root, t); pi = dict(r["pairs"])
            right, lost = {}, {}
            for i, (q, c) in enumerate(r["cols"]):
                s = t[pi[i]][1] if i in pi else set()
                for pitch, n in c.items():
                    right[n.id] = pitch in s; lost[n.id] = sorted(s - set(c))
            for n in D.gather(root, None):
                if n["id"] in right:
                    text, op = D.propose(n)
                    out.append({"group": p["id"], "piece": d.name, "x": n["x"], "wrong": not right[n["id"]], "lost": lost[n["id"]], "op": op, "midi": n["midi"]})
    f.write_bytes(pickle.dumps(out)); return out

def fit(X, y, steps=1500, lam=1e-3):
    mean, std = X.mean(0), X.std(0) + 1e-6
    Z = (X - mean) / std; w = np.zeros(Z.shape[1]); b = np.log(y.mean() / (1 - y.mean()))
    m = v = np.zeros(len(w) + 1); m2 = np.zeros(len(w) + 1); mo = np.zeros(len(w) + 1)
    for k in range(1, steps + 1):
        p = 1 / (1 + np.exp(-(Z @ w + b))); g = np.append(Z.T @ (p - y) / len(y) + lam * w, (p - y).mean())
        mo = .9 * mo + .1 * g; m2 = .999 * m2 + .001 * g * g
        d = .03 * (mo / (1 - .9 ** k)) / (np.sqrt(m2 / (1 - .999 ** k)) + 1e-8)
        w, b = w - d[:-1], b - d[-1]
    return {"w": w.tolist(), "bias": float(b), "mean": mean.tolist(), "std": std.tolist()}

def pred(X, m): return 1 / (1 + np.exp(-((X - np.array(m["mean"])) / np.array(m["std"]) @ np.array(m["w"]) + m["bias"])))

def report(p, y, name):
    print(f"{name}: {len(y)} notes, {int(y.sum())} wrong")
    for th in (.1, .2, .3, .4, .5, .6, .7, .8):
        s = p >= th
        if s.sum(): print(f"  flag above {th}: {int(s.sum()):4} flagged, {int(y[s].sum()):4} really wrong ({y[s].mean():.0%}), catches {y[s].sum()/max(1,y.sum()):.0%} of mistakes")

def op_right(r):
    o = r["op"]
    if not o or not r["wrong"]: return False
    if o["kind"] in ("tie", "delete"): return True if not r["lost"] else False
    from reader.theory import SEMI
    if o["kind"] == "pitch": return 12 * (o["octave"] + 1) + SEMI[o["step"]] + o["alter"] in r["lost"]
    return any(abs(v - r["midi"]) <= 2 for v in r["lost"])

if __name__ == "__main__":
    R = rows("tune", "--fresh" in sys.argv); X = np.array([r["x"] for r in R]); y = np.array([r["wrong"] for r in R], float); g = np.array([r["group"] for r in R])
    out = np.zeros(len(y))
    for k in sorted(set(g)):
        out[g == k] = pred(X[g == k], fit(X[g != k], y[g != k]))
    report(out, y, "left-out tuning pieces")
    m = fit(X, y); order = np.argsort(-np.abs(m["w"]))
    print([(D.NAMES[i], round(m["w"][i], 2)) for i in order[:12]])
    for kind in ("tie", "pitch", "alter", "delete"):
        for lo, hi in ((.15, .4), (.4, .7), (.7, 1.01)):
            s = [r for r, p in zip(R, out) if r["op"] and r["op"]["kind"] == kind and lo <= p < hi]
            if s: print(f"  proposal {kind:7} at {lo}-{hi}: {len(s):4} made, {sum(map(op_right, s)):4} would be right")
    m["show"] = .3; D.MODEL.write_text(json.dumps(m)); np.save(CACHE / "x.npy", out)
