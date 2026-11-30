"""Lists every mistake in a tuning piece, with what the true notes were."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import measure as M
for pid in sys.argv[1:]:
    d = next((M.HERE / "scores").glob(pid + "*"))
    r = M.grade(M.scanned(d, True), M.truth(d / "truth.mid")); true = M.truth(d / "truth.mid")
    pi = {i: j for i, j in r["pairs"]}; used = set(pi.values())
    print("##", d.name, round(r["f1"], 4))
    for i, (q, c) in enumerate(r["cols"]):
        t = true[pi[i]][1] if i in pi else set()
        extra, lost = set(c) - t, t - set(c)
        if extra or lost:
            print(f" bar {min(n.m for n in c.values())+1} q{q}: extra", [(c[p].label+str(c[p].octave), "st%d" % c[p].staff, "grace" if c[p].grace else "", "tie" if c[p].tie_start or c[p].tie_stop else "", "doubt" if 0 else "") for p in extra], "lost", [M.np.array(["C","C#","D","Eb","E","F","F#","G","Ab","A","Bb","B"])[p % 12] + str(p // 12 - 1) for p in lost], "with", sorted(set(c) & t))
    for j, (q, s) in enumerate(true):
        if j not in used: print("  never read: true q", q, sorted(s))
