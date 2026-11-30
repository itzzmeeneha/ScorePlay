"""Every example must build, play, and really sound different with the mark."""
import sys; sys.path.insert(0, ".")
from reader.examples import E, example
from reader.knowledge import K
bad = 0
for n in E:
    x = example(n); a, b = x["plain"], x["marked"]
    k = lambda s: [(round(e["t"], 2), round(e["d"], 2), e["p"], e["v"]) for e in s["events"]] + [len(s["pedals"])]
    if k(a) == k(b) or not a["events"]: bad += 1; print("SOUNDS THE SAME:", n)
miss = {e["example"] for e in K if e["example"]} - set(E)
print(len(E), "examples,", bad, "bad; knowledge points to missing:", miss)
