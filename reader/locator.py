"""
Finds where things are printed on a page: staff lines, noteheads, bar lines and words.

Runs as its own short-lived program, one page at a time, so the AI's memory is
given back afterwards:   python -m reader.locator page-1.png page-1.places.json
"""
import contextlib
import io
import json
import logging
import sys


def look(png):
    logging.disable(logging.INFO)
    import cv2
    from homr.main import ProcessingConfig, detect_staffs_in_image

    cfg = ProcessingConfig(False, False, False, False, -1, False, False, False, False)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        systems, _, _, _, _, back = detect_staffs_in_image(png, cfg)
    staffs = []
    for group in systems:
        for st in group.staffs:
            many = len(st.grid[0].y) // 5                  # a grand staff has ten lines
            for k in range(many):
                grid = []
                for g in st.grid[::max(1, len(st.grid) // 40)] + [st.grid[-1]]:
                    pts = [back((float(g.x), float(y))) for y in g.y[k * 5:k * 5 + 5]]
                    grid.append([pts[0][0]] + [p[1] for p in pts])
                staffs.append({"grid": grid, "heads": [], "bars": []})
            mine = staffs[-many:]

            def nearest(x, y):
                return min(mine, key=lambda s: abs(sum(line_at(s["grid"], x)) / 5 - y))

            for n in st.get_notes():
                x, y = back((float(n.center[0]), float(n.center[1])))
                w = float(n.box.size[0])
                nearest(x, y)["heads"].append([x, y, w])
            for b in st.get_bar_lines():
                x, y = back((float(b.center[0]), float(b.center[1])))
                for s in mine:
                    s["bars"].append(x)
    for s in staffs:
        s["grid"] = [[round(v, 1) for v in g] for g in s["grid"]]
        s["heads"] = [[round(v, 1) for v in h] for h in s["heads"]]
        s["bars"] = sorted(round(b, 1) for b in s["bars"])
    words = []
    try:
        from rapidocr import RapidOCR
        r = RapidOCR()(png)
        for text, box, sure in zip(r.txts or [], r.boxes if r.boxes is not None else [], r.scores or []):
            if sure > .75:
                xs, ys = [float(p[0]) for p in box], [float(p[1]) for p in box]
                words.append({"text": text, "x0": min(xs), "x1": max(xs), "y0": min(ys), "y1": max(ys)})
    except Exception as e:                                # words are a bonus, never a reason to fail
        print("no words:", repr(e), file=sys.stderr)
    h, w = cv2.imread(png).shape[:2]
    return {"w": w, "h": h, "staffs": sorted(staffs, key=lambda s: s["grid"][0][1]), "words": words}


def line_at(grid, x):
    """The five staff-line heights at position x."""
    g = min(grid, key=lambda p: abs(p[0] - x))
    return g[1:]


if __name__ == "__main__":
    out = look(sys.argv[1])
    with open(sys.argv[2], "w") as f:
        json.dump(out, f)
