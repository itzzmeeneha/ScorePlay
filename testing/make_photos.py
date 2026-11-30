"""Make a believable phone photo of every test page: tilt, perspective, curl, shadow, warm light, blur, noise, JPEG."""
import json
import sys
import zlib
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
from reader import scanner  # noqa: E402

for p in json.loads((HERE / "pieces.json").read_text()):
    src, out = HERE / "scores" / p["id"], HERE / "scores" / (p["id"] + "--photo")
    out.mkdir(exist_ok=True)
    (out / "truth.mid").write_bytes((src / "truth.mid").read_bytes())
    for png in scanner.make_pages(src / "score.pdf", out):
        rng = np.random.default_rng(zlib.crc32((p["id"] + png.name).encode()))
        im = cv2.imread(str(png))
        s = 2300 / max(im.shape[:2])
        im = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        h, w = im.shape[:2]
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        curl = np.float32(rng.uniform(4, 11)) * np.sin(xx / w * np.pi + np.float32(rng.uniform(0, 1)))
        im = cv2.remap(im, xx, yy + curl, cv2.INTER_LINEAR, borderValue=(255, 255, 255))
        d = lambda: rng.uniform(10, 95)
        a, b = np.float32([[0, 0], [w, 0], [w, h], [0, h]]), np.float32([[d(), d()], [w + 100 - d(), d()], [w + 100 - d(), h + 100 - d()], [d(), h + 100 - d()]])
        im = cv2.warpPerspective(im, cv2.getPerspectiveTransform(a, b), (w + 100, h + 100), borderValue=(60, 80, 95)).astype(np.float32)
        H, W = im.shape[:2]
        gx = np.linspace(1, rng.uniform(.55, .8), W)[None, :, None]
        gy = np.linspace(rng.uniform(.8, 1), rng.uniform(.75, 1), H)[:, None, None]
        im = im * (gx if rng.random() < .5 else gx[:, ::-1]) * gy * np.array([rng.uniform(.8, .92), .95, 1.0])
        im = cv2.GaussianBlur(im, (0, 0), rng.uniform(.6, 1.15)) + rng.normal(0, rng.uniform(4, 9), im.shape)
        ok, buf = cv2.imencode(".jpg", np.clip(im, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 72])
        cv2.imwrite(str(png), cv2.imdecode(buf, 1))
    print(p["id"], flush=True)
