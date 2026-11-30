"""Compares what we read from a page with the true notes in a MIDI file."""
import io
import sys
from collections import defaultdict
from pathlib import Path

import mido
import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
from reader import importer, placer, repair, scanner  # noqa: E402
from reader.performer import Performer  # noqa: E402


def truth(path):
    """[(onset in quarters, {pitch, ...}), ...]"""
    mid = mido.MidiFile(file=io.BytesIO(Path(path).read_bytes()), clip=True)
    cols = defaultdict(set)
    for tr in mid.tracks:
        now = 0
        for m in tr:
            now += m.time
            if m.type == "note_on" and m.velocity:
                cols[round(now / mid.ticks_per_beat, 3)].add(m.note)
    return sorted(cols.items())


def heard(root):
    """The same shape from a score: once in written order, once following the repeats. Also which note is which."""
    p = Performer(root, {}, None, True)
    p.merge_ties()
    per_bar = defaultdict(list)
    for n in p.sounding:
        per_bar[n.m].append(n)

    def lay(order):
        cols, q = defaultdict(dict), 0.0
        for i in order:
            graces = defaultdict(list)
            for n in per_bar[i]:
                if n.grace:                      # grace notes sound just before their main note
                    graces[n.part, n.staff, n.voice, n.on].append(n)
                else:
                    cols[round(q + n.on - p.measures[i].start, 3)].setdefault(n.midi, n)
            for (_, _, _, on), g in graces.items():
                for k, n in enumerate(g):
                    cols[round(q + on - p.measures[i].start - .06 * (len(g) - k), 3)].setdefault(n.midi, n)
            q += p.measures[i].length
        return sorted(cols.items())
    return lay(range(len(p.measures))), lay(p.play_order())


def align(a, b):
    """Best in-order matching of columns. Cost = notes missing + notes extra."""
    n, m = len(a), len(b)
    sa, sb = [set(x[1]) for x in a], [set(x[1]) for x in b]
    la, lb = np.array([len(x) for x in sa]), np.array([len(x) for x in sb])
    M = np.zeros((128, m), np.int16)
    for j, s in enumerate(sb):
        for p in s:
            M[p, j] = 1
    D = np.zeros((n + 1, m + 1), np.int32)
    D[0, 1:] = np.cumsum(lb)
    D[1:, 0] = np.cumsum(la)
    band = abs(n - m) + 400
    for i in range(1, n + 1):
        hit = M[list(sa[i - 1])].sum(0) if sa[i - 1] else np.zeros(m, int)
        diag = D[i - 1, :-1] + la[i - 1] + lb - 2 * hit
        # different pitches may still be the same event read wrongly: allow pairing at that cost
        up = D[i - 1, 1:] + la[i - 1]
        best = np.minimum(diag, up)
        row, left = D[i], D[i, 0]
        for j in range(m):
            left = min(best[j], left + lb[j])
            row[j + 1] = left
    pairs, i, j = [], n, m
    while i and j:
        h = len(sa[i - 1] & sb[j - 1])
        if D[i, j] == D[i - 1, j - 1] + la[i - 1] + lb[j - 1] - 2 * h:
            pairs.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif D[i, j] == D[i - 1, j] + la[i - 1]:
            i -= 1
        else:
            j -= 1
    return pairs[::-1]


def grade(root, true):
    """Precision, recall and F1 for notes, plus how often the gap to the next note is right."""
    best = None
    for cols in heard(root):
        pairs = align(cols, true)
        hit = sum(len(set(cols[i][1]) & true[j][1]) for i, j in pairs)
        got, want = sum(len(c[1]) for c in cols), sum(len(c[1]) for c in true)
        prec, rec = hit / max(1, got), hit / max(1, want)
        f1 = 2 * prec * rec / max(1e-9, prec + rec)
        ok = n = 0
        for (i, j), (k, q) in zip(pairs, pairs[1:]):
            if q == j + 1:
                n += 1
                ok += k == i + 1 and (cols[k][0] - cols[i][0] < .13 or true[q][0] - true[j][0] < .13 or abs((cols[k][0] - cols[i][0]) - (true[q][0] - true[j][0])) < .13)
        r = {"f1": f1, "precision": prec, "recall": rec, "rhythm": ok / max(1, n), "got": got, "want": want,
             "wrong": got - hit, "missing": want - hit, "cols": cols, "pairs": pairs}
        if best is None or r["f1"] > best["f1"]:
            best = r
    return best


def scanned(folder, rules=False):
    """Build the score from a stored scan, exactly as the app does, without the checker."""
    good = []
    for xml in sorted((x for x in Path(folder).glob("page-*.musicxml") if ".view-" not in x.name), key=lambda p: int(p.stem.split("-")[1])):
        root = importer.parse(xml.read_bytes())
        if root.find(".//note") is None:
            continue
        scanner.finish_page(root, xml.with_suffix(".png"), int(xml.stem.split("-")[1]))
        good.append(root)
    root = importer.normalise(scanner.join(good))
    scanner.neutral_names(root)
    if rules:
        from reader import rules as R
        R.apply(root)
    return root
