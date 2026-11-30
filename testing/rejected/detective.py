"""
The detective: looks at every note and asks "could this be misread?"

It gathers clues from the page (is a head printed there? is there ink for an accidental?) and from
theory (does it fit the key, the harmony, the shape of the line, the same bar elsewhere?). A small
model, trained in testing/train.py on pieces whose true notes are known, weighs the clues. It never
changes anything: it suggests, with reasons, and the player decides.
"""
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from . import rules, theory

MODEL = Path(__file__).with_name("detective.json")
NAMES = ["no printed head", "head on another line", "head far off", "altered without ink", "outside the key",
         "outside the harmony", "leap in", "leap out", "strange decoration", "differs from twin bar", "twin bar agrees",
         "sign differs from earlier in bar", "clashes by a semitone", "repeats a note that may be held", "doubtful bar",
         "unclaimed head nearby", "inner chord note", "grace note", "left hand", "short note", "many voices", "crowded chord",
         "doubtful page", "doubled elsewhere"]


def gather(root, show):
    """Clues for every sounding note. show is the performer's result for the same score."""
    els = {n.get("id"): n for n in root.iter("note") if n.find("pitch") is not None}
    info = []
    fifths_at, sig = {}, 0
    bars = len(root.find("part").findall("measure"))
    for i, m in enumerate(root.find("part").findall("measure")):
        for f in m.findall("attributes/key/fifths"):
            sig = int(f.text or 0)
        fifths_at[i] = sig
    for pi, part in enumerate(root.findall("part")):
        spares = {i: (m.get("spare") or "").split() for i, m in enumerate(part.findall("measure"))}
        for mi, on, length, staff, voice, notes in rules.events(part):
            for n in notes:
                if n.find("pitch") is None:
                    continue
                s, a, o = rules.pitch_of(n)
                info.append({"el": n, "id": n.get("id"), "part": pi, "m": mi, "on": on, "len": length, "staff": staff,
                             "voice": voice, "step": s, "alter": a, "oct": o, "midi": 12 * (o + 1) + theory.SEMI[s] + a,
                             "chord": len(notes), "grace": length == 0, "spare": spares.get(mi, [])})
    # wider views
    sounding = defaultdict(list)
    for n in info:
        sounding[n["m"]].append(n)
    keys = {}
    for m in range(bars):
        w = Counter()
        for k in range(m - 2, m + 3):
            for n in sounding.get(k, []):
                w[n["midi"] % 12] += n["len"] * (1 if k != m else 1.5)
        keys[m] = theory.find_key([w[i] for i in range(12)], fifths_at.get(m, 0)) if w else (("C", 0), False, 0)
    by_line = defaultdict(list)
    for n in info:
        by_line[n["part"], n["staff"], n["voice"]].append(n)
    prev, nxt = {}, {}
    for line in by_line.values():
        steps = defaultdict(list)
        for n in line:
            steps[n["on"]].append(n)
        times = sorted(steps)
        for i, t in enumerate(times):
            for n in steps[t]:
                if i:
                    prev[n["id"]] = min(steps[times[i - 1]], key=lambda x: abs(x["midi"] - n["midi"]))
                if i + 1 < len(times):
                    nxt[n["id"]] = min(steps[times[i + 1]], key=lambda x: abs(x["midi"] - n["midi"]))
    # twin bars: same staff, same rhythm, nearly the same notes
    shape = {}
    for (m, part, staff) in {(n["m"], n["part"], n["staff"]) for n in info}:
        group = sorted([n for n in sounding[m] if n["part"] == part and n["staff"] == staff], key=lambda n: (n["on"], n["midi"]))
        base = min(n["on"] for n in group)
        base -= base % 1e-9
        start = min(n["on"] for n in sounding[m])
        rhythm = tuple((round(n["on"] - start, 2), round(n["len"], 2)) for n in group)
        shape.setdefault((part, staff, rhythm), []).append((m, group))
    twin = {}
    for same in shape.values():
        if len(same) < 2 or len(same[0][1]) < 4:
            continue
        for m, g in same:
            for m2, h in same:
                if m2 == m:
                    continue
                diff = [i for i in range(len(g)) if g[i]["midi"] != h[i]["midi"]]
                if len(diff) <= max(1, len(g) // 6):
                    for i, n in enumerate(g):
                        t = twin.setdefault(n["id"], [0, Counter()])
                        if i in diff:
                            t[1][h[i]["id"]] += 1
                        else:
                            t[0] += 1
    ids = {n["id"]: n for n in info}
    page_doubt, page_all = Counter(), Counter()
    for n in info:
        pg = (n["el"].get("at") or "0").split(",")[0]
        page_all[pg] += 1
        page_doubt[pg] += bool(n["el"].get("doubt"))
    ends = defaultdict(list)
    for n in info:
        ends[n["part"], n["midi"], round(n["on"] + n["len"], 3)].append(n)
    at_once = defaultdict(list)
    for n in info:
        at_once[round(n["on"], 3)].append(n)
    for n in info:
        e = n["el"]
        tonic, minor, _ = keys[n["m"]]
        off = float(e.get("off") or 0)
        ink = float(e.get("ink") or 0)
        home = theory.key_signature(fifths_at.get(n["m"], 0)).get(n["step"], 0)
        beat = [x for x in sounding[n["m"]] if x["on"] < n["on"] + max(n["len"], .25) and x["on"] + x["len"] > n["on"] and x is not n]
        pcs = {x["midi"] % 12 for x in beat}
        chord = None
        if len(pcs) >= 2:
            root_pc, kind, _, _ = theory.name_chord(pcs)
            chord = {(root_pc + s) % 12 for s in theory.CHORDS[kind]}
        a, b = prev.get(n["id"]), nxt.get(n["id"])
        deco = theory.decoration(a["midi"] if a else None, n["midi"], b["midi"] if b else None, chord) if chord else "harmony note"
        earlier = [x for x in sounding[n["m"]] if x["part"] == n["part"] and x["staff"] == n["staff"] and x["step"] == n["step"]
                   and x["oct"] == n["oct"] and x["on"] < n["on"]]
        near = [x for x in sounding[n["m"]] if x["part"] == n["part"]]
        bar_doubt = sum(bool(x["el"].get("doubt")) for x in near if x is not n) / max(1, len(near) - 1)
        x0 = float(e.get("at").split(",")[1]) if e.get("at") else -1
        unit = float(e.get("at").split(",")[3]) if e.get("at") else 1
        spare = any(abs(float(s.split(":")[1]) - x0) < unit * 2.2 for s in n["spare"] if s.split(":")[0] == n["staff"])
        tw = twin.get(n["id"])
        held = [x for x in ends[n["part"], n["midi"], round(n["on"], 3)] if x is not n and not rules.tied(x["el"], "start")]
        n["held"] = held[0] if held and not rules.tied(e, "stop") else None
        n["twin"] = ids[tw[1].most_common(1)[0][0]] if tw and tw[1] else None
        n["key"] = keys[n["m"]]
        n["home"] = home
        n["earlier"] = earlier[-1] if earlier else None
        n["x"] = [
            float(bool(e.get("doubt"))), float(.6 <= abs(off) < 1.6), float(abs(off) >= 1.6),
            float(n["alter"] != home and not earlier and ink < .05 and not e.get("doubt")),
            float(n["midi"] % 12 not in theory.key_notes(tonic, minor)),
            float(chord is not None and n["midi"] % 12 not in chord),
            min(2.0, abs(n["midi"] - a["midi"]) / 12) if a else 0.0, min(2.0, abs(n["midi"] - b["midi"]) / 12) if b else 0.0,
            float(deco is None and n["len"] >= .25),
            min(3, sum(tw[1].values())) / 3 if tw else 0.0, min(3, tw[0]) / 3 if tw else 0.0,
            float(bool(earlier) and earlier[-1]["alter"] != n["alter"] and ink < .05),
            float(any(abs(x["midi"] - n["midi"]) in (1, 11, 13) and abs(x["on"] - n["on"]) < .01 for x in beat)),
            float(n["held"] is not None), min(1.0, bar_doubt * 2), float(spare),
            float(e.find("chord") is not None), float(n["grace"]), float(n["staff"] == "2"), float(0 < n["len"] < .3),
            min(4, len({x["voice"] for x in near})) / 4, min(6, n["chord"]) / 6,
            page_doubt[(e.get("at") or "0").split(",")[0]] / max(1, page_all[(e.get("at") or "0").split(",")[0]]) * 5,
            float(any(x["midi"] % 12 == n["midi"] % 12 and x is not n for x in at_once[round(n["on"], 3)])),
        ]
    return info


def weigh(x, model):
    z = model["bias"] + sum(w * (v - m) / s for w, v, m, s in zip(model["w"], x, model["mean"], model["std"]))
    return 1 / (1 + math.exp(-max(-30, min(30, z))))


def say(n):
    return f"{n['step']}{theory.SIGN[n['alter']]}{n['oct']}"


def propose(n):
    """What the note most likely should be: (sentence, operation) or (None, None)."""
    off = float(n["el"].get("off") or 0)
    if n["held"] is not None and not n["el"].get("doubt"):
        return "Hold it over from the note before instead of playing it again", {"kind": "tie", "id": n["id"]}
    t = n["twin"]
    if t is not None and (abs(t["midi"] - n["midi"]) <= 4 or abs(t["midi"] - n["midi"]) == 12):
        return f"Make it {say(t)}, as in bar {t['m'] + 1}", {"kind": "pitch", "id": n["id"], "step": t["step"], "alter": t["alter"], "octave": t["oct"]}
    if n["x"][3] or n["x"][11]:
        want = n["earlier"]["alter"] if n["x"][11] else n["home"]
        return f"Make it {n['step']}{theory.SIGN[want]}", {"kind": "alter", "id": n["id"], "value": want}
    if n["el"].get("doubt") and n["el"].find("chord") is not None:
        return "Remove it: no head is printed there", {"kind": "delete", "id": n["id"]}
    if abs(off) >= 1.6 and abs(off - round(off)) < .35:
        d = theory.STEPS.index(n["step"]) + 7 * n["oct"] + round(off)
        s, o = theory.STEPS[d % 7], d // 7
        return f"Make it {s}, where the head is printed", {"kind": "pitch", "id": n["id"], "step": s, "alter": 0, "octave": o}
    return None, None


def reasons(n):
    tonic, minor, _ = n["key"]
    key = f"{theory.name(tonic)} {'minor' if minor else 'major'}"
    x, out = n["x"], []
    if x[0]:
        out.append("no printed notehead was found here")
    if x[2]:
        out.append("the printed head is on a different line or space")
    if x[3]:
        out.append("it has a sharp, flat or natural, but none is printed")
    if x[13]:
        out.append("it repeats a note that may be tied")
    if n["twin"] is not None:
        out.append(f"bar {n['twin']['m'] + 1} is almost the same but has {say(n['twin'])}")
    if x[4]:
        out.append(f"it is outside {key}")
    elif x[5] and x[8]:
        out.append("it fits neither the chord nor a passing, auxiliary or suspended note")
    if x[12]:
        out.append("it clashes by a semitone with another note")
    if max(x[6], x[7]) > 1.1:
        out.append("it jumps more than an octave")
    return out


def investigate(root, show=None, model=None):
    """Suspicious notes, most likely first."""
    if model is None:
        if not MODEL.exists():
            return []
        model = json.loads(MODEL.read_text())
    out = []
    for n in gather(root, show):
        if n["el"].get("ok"):
            continue                                   # the player has said this one is right
        p = weigh(n["x"], model)
        if p >= model["show"]:
            text, op = propose(n)
            out.append({"id": n["id"], "m": n["m"], "label": say(n), "p": round(p, 3), "why": reasons(n)[:3], "fix": text, "op": op})
    return sorted(out, key=lambda f: -f["p"])
