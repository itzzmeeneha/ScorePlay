"""Scan every test score once with the normal pipeline (no checker yet). Safe to stop and restart."""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
from reader import scanner  # noqa: E402

import itertools
PIECES = json.loads((HERE / "pieces.json").read_text())
for piece in itertools.chain(PIECES, [{"id": x["id"] + "--photo"} for x in sorted(PIECES, key=lambda x: x["split"] != "tune")]):
    folder = HERE / "scores" / piece["id"]
    done = folder / "scan.json"
    if done.exists():
        continue
    t = time.time()
    pages = sorted(folder.glob("page-*.png"), key=lambda p: int(p.stem.split("-")[1])) or scanner.make_pages(folder / "score.pdf", folder)
    for png in pages:
        if not png.with_suffix(".musicxml").exists():
            scanner.read_page(png)
        scanner.look_at_page(png)
    done.write_text(json.dumps({"pages": len(pages), "seconds": round(time.time() - t)}))
    print(piece["id"], len(pages), "pages", round(time.time() - t), "s", flush=True)
