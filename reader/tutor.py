"""Explains the theory of each bar in plain words, using the rules in theory.py."""
from collections import Counter

from . import theory
from .performer import Performer

ROMAN_WORDS = {"I": "tonic", "II": "supertonic", "III": "mediant", "IV": "subdominant", "V": "dominant",
               "VI": "submediant", "VII": "leading-note chord", "V7": "dominant seventh", "vii dim7": "diminished seventh",
               "II7": "supertonic seventh"}


def groups(m):
    """Where the harmony is likely to change inside a bar, in quarter notes."""
    kind, _ = theory.time_kind(m.beats, m.beat_type)
    if kind == "compound":
        step = 1.5 if m.beat_type == 8 else 3
    elif m.length >= 3.9:
        step = 2
    else:
        step = m.length
    out, p = [], 0.0
    while p < m.length - .01:
        out.append((p, min(m.length, p + step)))
        p += step
    return out


def explain(root, overrides=None, scanned=False):
    p = Performer(root, overrides, None, scanned)
    drums = {x["id"] for x in p.parts if x["drums"]}
    p.merge_ties()
    bars = [[] for _ in p.measures]
    sig = 0
    sigs = []
    for m in root.find("part").findall("measure"):
        for f in m.findall("attributes/key/fifths"):
            sig = int(f.text or 0)
        sigs.append(sig)
    for n in p.sounding:
        if n.part in drums or n.grace:
            continue
        a, b = n.on, n.on + n.dur                      # tied notes belong to every bar they sound in
        for i in range(n.m, len(p.measures)):
            m = p.measures[i]
            if m.start >= b - .01:
                break
            bars[i].append((n.midi, min(b, m.start + m.length) - max(a, m.start), max(a, m.start) - m.start))
    out, last = [], None
    for i, m in enumerate(p.measures):
        around = [x for j in range(max(0, i - 2), min(len(bars), i + 3)) for x in bars[j]]
        kind, size = theory.time_kind(m.beats, m.beat_type)
        item = {"time": f"{m.beats}/{m.beat_type}: {kind}" + (f" {size}" if size else ""), "chords": [], "key": None}
        if bars[i] and around:
            w = Counter()
            for q, d, _ in around:
                w[q % 12] += d
            tonic, minor, sure = theory.find_key([w[k] for k in range(12)], sigs[min(i, len(sigs) - 1)])
            item["key"] = f"{theory.name(tonic)} {'minor' if minor else 'major'}"
            item["sure"] = round(sure, 2)
            for a, b in groups(m):
                inside = [(q, min(on + d, b) - max(on, a), on) for q, d, on in bars[i] if on < b - .01 and on + d > a + .01]
                got = theory.describe_bar(inside, sigs[min(i, len(sigs) - 1)], around)
                if got and got["chord"]:
                    c = {"name": got["chord"], "roman": got["numeral"], "word": ROMAN_WORDS.get(got["numeral"]) or ROMAN_WORDS.get(got["numeral"].rstrip("7"), "")}
                    if last:
                        cad = theory.cadence(last, got["numeral"])
                        if cad in ("perfect", "plagal", "interrupted"):
                            c["cadence"] = cad
                    if not item["chords"] or item["chords"][-1]["roman"] != c["roman"]:
                        item["chords"].append(c)
                    last = got["numeral"]
                elif inside:
                    last = None
            home = theory.key_signature(sigs[min(i, len(sigs) - 1)])
            names = sorted({n.label for n in p.notes if n.m == i and n.step and n.alter != home.get(n.step, 0)})
            item["altered"] = names
        out.append(item)
    return out
