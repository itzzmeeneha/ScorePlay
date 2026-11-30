"""Does a vote of three readings help? Run on the pieces given."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import measure as M
from reader import second, scanner, importer, placer, rules
import time

def voted(d, log=None):
    good = []; stats = {"changed": 0, "split": 0, "bars": 0}
    for xml in sorted((x for x in d.glob("page-*.musicxml") if ".view-" not in x.name), key=lambda p: int(p.stem.split("-")[1])):
        root = importer.parse(xml.read_bytes())
        if root.find(".//note") is None: continue
        png = xml.with_suffix(".png")
        others = [second.read(png, v) for v in second.VIEWS]
        second.prepare(root)
        for o in others:
            if o is not None: second.prepare(o)
        s = second.vote(root, others)
        stats["changed"] += len(s["changed"]); stats["split"] += len(s["split"]); stats["bars"] += sum(len(p.findall("measure")) for p in root.findall("part"))
        scanner.finish_page(root, png, int(xml.stem.split("-")[1]))
        good.append(root)
    r = importer.normalise(scanner.join(good)); scanner.neutral_names(r); rules.apply(r)
    return r, stats

if __name__ == "__main__":
    for pid in sys.argv[1:]:
        d = M.HERE / "scores" / pid; t = M.truth(d / "truth.mid"); t0 = time.time()
        a = M.grade(M.scanned(d, True), t); r, st = voted(d); b = M.grade(r, t)
        hint = {n.get("id") for n in r.iter("note") if n.get("hint")}; doubt = {n.get("id") for n in r.iter("note") if n.get("doubt")}
        pi = dict(b["pairs"]); tab = {}
        for i, (q, c) in enumerate(b["cols"]):
            tr = t[pi[i]][1] if i in pi else set()
            for pitch, n in c.items():
                k = ("split" if n.id in hint else "agreed") + ("+doubt" if n.id in doubt else ""); x = tab.setdefault(k, [0, 0]); x[0] += 1; x[1] += pitch not in tr
        print("     notes/wrong by flag", tab)
        print(f"{pid[:44]:45} {a['wrong']:3} wrong {a['missing']:3} missing -> {b['wrong']:3} wrong {b['missing']:3} missing  rhythm {a['rhythm']:.2f}->{b['rhythm']:.2f}  {st} {time.time()-t0:.0f}s", flush=True)
