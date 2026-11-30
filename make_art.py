"""Draws all the collage artwork in static/art/ from scratch: halftone cut-outs, torn paper, scratches.
Run it again only to change the pictures:  .venv/bin/python make_art.py"""
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

OUT = Path(__file__).parent / "static" / "art"
OUT.mkdir(parents=True, exist_ok=True)
INK, CREAM = np.array([59, 41, 20]), np.array([236, 233, 221])
R = np.random.default_rng(7)


def noise(h, w, size, seed=0):
    r = np.random.default_rng(seed)
    g = r.random((max(2, int(h / size) + 2), max(2, int(w / size) + 2))).astype(np.float32)
    return cv2.resize(g, (w, h), interpolation=cv2.INTER_CUBIC)


def halftone(tone, cell=7, angle=35):
    """tone 0 = ink, 1 = paper. Returns a hard black/white mask (True = ink) like a photocopied print."""
    h, w = tone.shape
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    a = np.deg2rad(angle)
    u, v = (x * np.cos(a) + y * np.sin(a)) / cell, (-x * np.sin(a) + y * np.cos(a)) / cell
    screen = (np.cos(2 * np.pi * u) + np.cos(2 * np.pi * v)) / 4 + .5
    t = np.clip((tone - .5) * 1.45 + .5, 0, 1)
    return t + (noise(h, w, 2.2, 5) - .5) * .12 < screen * .86 + .07


def cut(name, tone, mask, border=20, cell=7, flat=26, scale=.5, tilt=0):
    """Halftone the drawing, then cut it out of cream paper with slightly clumsy scissors."""
    pad = border * 3
    tone, mask = np.pad(tone, pad, constant_values=1), np.pad(mask.astype(np.uint8), pad)
    h, w = tone.shape
    ink = halftone(tone, cell) & (mask > 0)
    fat = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (border * 2 + 1,) * 2))
    shape = np.zeros_like(fat)
    for c in cv2.findContours(fat, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]:
        if len(c) > 40:
            c = cv2.approxPolyDP(c, flat * .22, True)      # straight scissor snips
            cv2.fillPoly(shape, [c], 255, cv2.LINE_AA)
    rgb = np.where(ink[..., None], INK, CREAM + (noise(h, w, 30, 3)[..., None] - .5) * 12)
    img = np.dstack([np.clip(rgb, 0, 255), shape]).astype(np.uint8)
    im = Image.fromarray(img, "RGBA").resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    if tilt:
        im = im.rotate(tilt, expand=True, resample=Image.BICUBIC)
    im = im.crop(im.getbbox())
    im.quantize(64, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).save(OUT / f"{name}.png", optimize=True)
    print(name, im.size, (OUT / f"{name}.png").stat().st_size // 1024, "KB")


def grid(h, w):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    return y, x


def tube(tone, mask, pts, radii, light=-.35, base=.45, shine=.75, n=1400):
    """A bent pipe: pts is its centre line, radii its thickness."""
    pts, radii = np.array(pts, float), np.array(radii, float)
    t = np.linspace(0, len(pts) - 1, n)
    k = np.arange(len(pts))

    def smooth(v):           # Catmull-Rom through the points
        i = np.clip(t.astype(int), 0, len(v) - 2)
        f = t - i
        p0, p1, p2, p3 = v[np.maximum(i - 1, 0)], v[i], v[i + 1], v[np.minimum(i + 2, len(v) - 1)]
        return .5 * (2 * p1 + (p2 - p0) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f ** 2 + (3 * p1 - p0 - 3 * p2 + p3) * f ** 3)

    cx, cy, rr = smooth(pts[:, 0]), smooth(pts[:, 1]), np.maximum(1, smooth(radii))
    dx, dy = np.gradient(cx), np.gradient(cy)
    ln = np.hypot(dx, dy) + 1e-6
    nx, ny = -dy / ln, dx / ln
    for off in np.linspace(-1, 1, 161):
        c = base + shine * np.exp(-((off - light) / .22) ** 2) - .5 * max(0, off - .1) + .12 * np.exp(-((off - .82) / .1) ** 2)
        px, py = cx + nx * rr * off, cy + ny * rr * off
        poly = np.stack([px, py], 1).astype(np.int32).reshape(-1, 1, 2)
        cv2.polylines(tone, [poly], False, float(np.clip(c, 0, 1)), max(2, int(rr.max() / 60) + 2))
        cv2.polylines(mask, [poly], False, 255, max(2, int(rr.max() / 60) + 2))


# ---------------------------------------------------------------- the record
def vinyl():
    S = 1800
    y, x = grid(S, S)
    dx, dy = x - S / 2, y - S / 2
    r, th = np.hypot(dx, dy), np.arctan2(dy, dx)
    grooves = .16 * (np.sin(r * 1.25) > .35) + .12 * (noise(S, S, 3, 1) - .5)
    streak = noise(1, 4096, 20, 2)[0]
    wedge = np.exp(-((np.angle(np.exp(1j * (th - 1.35)))) / .24) ** 2) + .8 * np.exp(-((np.angle(np.exp(1j * (th + 2.1)))) / .2) ** 2)
    fine = np.interp(th, np.linspace(-np.pi, np.pi, 4096), streak)
    wear = cv2.warpPolar(noise(S, S, 4, 9), (S, S), (S / 2, S / 2), S / 2, cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR)
    tone = .06 + grooves * .5 + wedge * (.75 + .6 * (fine - .5)) + (wear - .5) * .42
    for ring in (430, 560, 700, 790):
        tone += .35 * (np.abs(r - ring) < 4)
    tone = np.where(r < 300, .97, tone)
    tone = np.where(np.abs(r - 296) < 5, .25, tone)
    tone = np.where(np.abs(r - 190) < 3, .4, tone)
    for k in range(26):                                    # lettering-like ticks on the label
        a = k / 26 * 2 * np.pi
        if k % 13 not in (0, 6):
            cv2.ellipse(tone, (S // 2, S // 2), (244, 244), 0, np.degrees(a), np.degrees(a) + 8, .12, 16)
    tone = np.where(r < 24, 0, tone)
    cut("vinyl", tone.astype(np.float32), r < 860, 24, 7, 60, .5)


# ------------------------------------------------------------- the saxophone
def sax():
    H, W = 2000, 1150
    tone, mask = np.ones((H, W), np.float32), np.zeros((H, W), np.uint8)
    tube(tone, mask, [(120, 250), (170, 160), (300, 120), (420, 170), (470, 300)], [20, 26, 32, 38, 44])          # neck
    tube(tone, mask, [(470, 290), (452, 600), (430, 1000), (410, 1350), (430, 1560), (560, 1700), (720, 1660), (800, 1500), (850, 1250), (905, 1080), (985, 950)],
         [46, 58, 74, 92, 104, 112, 116, 120, 128, 152, 222], base=.36)
    cv2.ellipse(tone, (1000, 935), (222, 92), 34, 0, 360, .16, -1)                                             # the bell's mouth
    cv2.ellipse(mask, (1000, 935), (222, 92), 34, 0, 360, 255, -1)
    cv2.ellipse(tone, (1000, 935), (222, 92), 34, 0, 360, .95, 14)
    cv2.ellipse(tone, (990, 945), (150, 54), 34, 180, 350, .5, 16)
    tube(tone, mask, [(60, 262), (140, 262)], [34, 26], base=.1, shine=.3)                                        # mouthpiece
    for x0, y0, x1, y1 in ((560, 420, 515, 1480), (350, 520, 300, 1420), (600, 620, 575, 1350)):                  # rods
        cv2.line(tone, (x0, y0), (x1, y1), .92, 20)
        cv2.line(tone, (x0 + 7, y0), (x1 + 7, y1), .05, 8)
        cv2.line(mask, (x0, y0), (x1, y1), 255, 26)
    for i in range(11):                                                                                     # key cups
        yk = 440 + i * 104
        xk = 458 - i * 5 + (52 if i % 3 == 1 else -38 if i % 3 == 2 else 4)
        rad = 38 + i * 3
        cv2.circle(mask, (xk, yk), rad, 255, -1)
        cv2.circle(tone, (xk, yk), rad, .07, -1)
        cv2.circle(tone, (xk - 5, yk - 6), int(rad * .78), .82, -1)
        cv2.circle(tone, (xk, yk), int(rad * .5), .3, -1)
        cv2.circle(tone, (xk - 6, yk - 8), int(rad * .25), .98, -1)
    for xk, yk, rad in ((700, 1490, 62), (735, 1330, 56), (620, 1600, 48)):
        cv2.circle(mask, (xk, yk), rad, 255, -1)
        cv2.circle(tone, (xk, yk), rad, .06, -1)
        cv2.circle(tone, (xk - 6, yk - 8), int(rad * .74), .78, -1)
        cv2.circle(tone, (xk, yk), int(rad * .36), .22, -1)
    tone = cv2.GaussianBlur(tone, (0, 0), 2) + (noise(H, W, 5, 4) - .5) * .16
    cut("sax", tone, mask > 0, 26, 7, 60, .5)


# ------------------------------------------------------------- the accordion
def accordion():
    H, W = 1500, 1700
    tone, mask = np.ones((H, W), np.float32), np.zeros((H, W), np.uint8)
    n, cx, cy = 15, 760, 2300
    for i in range(n * 2):
        a0, a1 = np.deg2rad(-118 + i * 56 / (n * 2)), np.deg2rad(-118 + (i + 1) * 56 / (n * 2))
        r0, r1 = 1050, 2080 - (18 if i % 2 else 0)
        poly = np.array([[cx + r0 * np.cos(a0), cy + r0 * np.sin(a0)], [cx + r1 * np.cos(a0), cy + r1 * np.sin(a0)],
                         [cx + r1 * np.cos(a1), cy + r1 * np.sin(a1)], [cx + r0 * np.cos(a1), cy + r0 * np.sin(a1)]], np.int32)
        cv2.fillPoly(tone, [poly], .62 if i % 2 else .16)
        cv2.fillPoly(mask, [poly], 255)
        m = np.array([cx + r1 * np.cos(a0), cy + r1 * np.sin(a0)]).astype(int)
        cv2.circle(tone, tuple(int(v) for v in m), 12, .05, -1)
    y, x = grid(H, W)
    d = np.hypot(x - cx, y - cy)
    tone = np.where(mask > 0, np.clip(tone + .5 * np.exp(-((d - 1650) / 170) ** 2) - .3 * np.exp(-((d - 1080) / 180) ** 2), 0, 1), tone).astype(np.float32)

    def box(a, w, keys):
        ca, sa = np.cos(np.deg2rad(a)), np.sin(np.deg2rad(a))
        side = np.array([-sa, ca])
        o = np.array([cx, cy])
        e = np.array([ca, sa])
        p = np.array([o + e * 1010, o + e * 2120, o + e * 2090 + side * w, o + e * 1040 + side * w]).astype(np.int32)
        cv2.fillPoly(tone, [p], .07)
        cv2.fillPoly(mask, [p], 255)
        cv2.polylines(tone, [p], True, .55, 8)
        if keys:
            for k in range(17):
                q = o + e * (1080 + k * 58)
                s = np.array([q + side * w * .48, q + e * 48 + side * w * .48, q + e * 48 + side * w * 1.25, q + side * w * 1.25]).astype(np.int32)
                cv2.fillPoly(tone, [s], .93)
                cv2.fillPoly(mask, [s], 255)
                cv2.polylines(tone, [s], True, .05, 6)
                if k % 7 in (0, 1, 3, 4, 5):
                    s = np.array([q + e * 34 + side * w * .48, q + e * 70 + side * w * .48, q + e * 70 + side * w * .92, q + e * 34 + side * w * .92]).astype(np.int32)
                    cv2.fillPoly(tone, [s], .03)
            for k in range(4):
                for j in range(13):
                    q = o + e * (1180 + j * 64) + side * (w * .1 + k * 22)
                    cv2.circle(tone, tuple(int(v) for v in q), 8, .9, -1)
        else:
            for k in range(5):
                for j in range(17):
                    q = o + e * (1100 + j * 56) + side * (w * (.2 + k * .16))
                    cv2.circle(tone, tuple(int(v) for v in q), 15, .88, -1)
                    cv2.circle(tone, tuple(int(v) for v in q), 7, .4, -1)
    box(-62, 210, True)
    box(-118, -190, False)
    tone = cv2.GaussianBlur(tone, (0, 0), 1.6) + (noise(H, W, 5, 8) - .5) * .14
    cut("accordion", tone.astype(np.float32), mask > 0, 24, 7, 60, .5)


# ------------------------------------------------------------ the gramophone
def gramophone():
    H, W = 1800, 1500
    tone, mask = np.ones((H, W), np.float32), np.zeros((H, W), np.uint8)
    base = np.array([[330, 1390], [1120, 1390], [1180, 1700], [270, 1700]], np.int32)
    cv2.fillPoly(mask, [base], 255)
    cv2.fillPoly(tone, [base], .12)
    for k in range(5):
        cv2.line(tone, (300 + k * 4, 1450 + k * 52), (1150 - k * 4, 1450 + k * 52), .4 if k % 2 else .75, 6)
    cv2.rectangle(tone, (420, 1480), (1030, 1640), .5, 10)
    cv2.ellipse(mask, (720, 1380), (400, 66), 0, 0, 360, 255, -1)
    cv2.ellipse(tone, (720, 1380), (400, 66), 0, 0, 360, .08, -1)
    for rr in range(90, 390, 24):
        cv2.ellipse(tone, (720, 1380), (rr, int(rr * .165)), 0, 0, 360, .45, 3)
    cv2.ellipse(tone, (720, 1380), (90, 15), 0, 0, 360, .95, -1)
    tube(tone, mask, [(1010, 1340), (1120, 1250), (1130, 1100), (1010, 1010), (880, 960)], [26, 30, 38, 52, 74], base=.3)
    y, x = grid(H, W)
    cx, cy = 620, 560
    a = np.deg2rad(38)
    u = ((x - cx) * np.cos(a) + (y - cy) * np.sin(a)) / 455
    v = (-(x - cx) * np.sin(a) + (y - cy) * np.cos(a)) / 560
    th, r = np.arctan2(v, u), np.hypot(u, v)
    petal = 1 + .045 * np.cos(th * 11)
    bell = r < petal
    flute = np.cos(th * 11)
    throat = np.hypot(u - .28, v - .05)
    t = .5 + .3 * flute * np.clip(r, 0, 1) + .34 * np.cos(th + 2.3) - .75 * np.exp(-(throat / .36) ** 2) + .25 * np.exp(-((r - .93) / .06) ** 2)
    t = np.where(np.abs(r - petal) < .03, .95, t)
    t = np.where((np.abs(np.mod(th * 11 / np.pi + 1, 2) - 1) > .955) & (r > .25), .1, t)
    tone = np.where(bell, t, tone).astype(np.float32)
    mask[bell] = 255
    tone = cv2.GaussianBlur(tone, (0, 0), 1.6) + (noise(H, W, 5, 6) - .5) * .14
    cut("gramophone", tone.astype(np.float32), mask > 0, 26, 8, 60, .5)


# ---------------------------------------------------- covers: keys, guitar, drum, violin
def keys():
    H, W = 900, 1300
    tone, mask = np.ones((H, W), np.float32), np.zeros((H, W), np.uint8)
    n = 11
    for i in range(n):
        x0, x1 = 60 + i * 107, 60 + (i + 1) * 107
        cv2.rectangle(mask, (x0, 60), (x1, 820), 255, -1)
        cv2.rectangle(tone, (x0, 60), (x1, 820), .93, -1)
        cv2.line(tone, (x1, 60), (x1, 820), .03, 7)
    tone[760:822, 60:60 + n * 107] -= np.linspace(0, .6, 62)[:, None]
    tone[60:300, 60:60 + n * 107] -= np.linspace(.75, .0, 240)[:, None]
    for i in range(n - 1):
        if i % 7 in (0, 1, 3, 4, 5):
            x = 60 + (i + 1) * 107
            cv2.rectangle(tone, (x - 34, 60), (x + 34, 530), .04, -1)
            cv2.rectangle(tone, (x - 22, 70), (x - 6, 480), .42, -1)
            cv2.rectangle(tone, (x - 30, 505), (x + 30, 528), .55, -1)
    tone = cv2.GaussianBlur(tone, (0, 0), 1.2) + (noise(H, W, 5, 1) - .5) * .16
    M = cv2.getRotationMatrix2D((W / 2, H / 2), 0, 1)
    M[0, 1] = -.22
    M[0, 2] += 100
    tone = cv2.warpAffine(tone, M, (W, H), borderValue=1)
    mask = cv2.warpAffine(mask, M, (W, H))
    cut("keys", tone.astype(np.float32), mask > 127, 20, 7, 50, .45)


def strings(name, guitar):
    H, W = 1900, 900
    tone, mask = np.ones((H, W), np.float32), np.zeros((H, W), np.uint8)
    y, x = grid(H, W)
    c = 450
    k = (y - 800) / 980                                      # body outline, top to bottom
    if guitar:
        ks, ws = [0, .03, .10, .2, .32, .42, .52, .64, .78, .9, .965, 1], [0, 120, 205, 238, 205, 176, 205, 276, 322, 268, 160, 0]
    else:
        ks, ws = [0, .03, .1, .2, .33, .36, .48, .6, .63, .74, .86, .95, 1], [0, 92, 175, 206, 196, 168, 128, 168, 214, 262, 244, 150, 0]
    kk = np.linspace(0, 1, 981)
    prof = np.interp(kk, ks, ws)
    prof = cv2.GaussianBlur(prof.reshape(-1, 1).astype(np.float32), (0, 0), 13 if guitar else 7).ravel()
    half = np.interp(k, kk, prof)
    body = (np.abs(x - c) < half) & (k > 0) & (k < 1)
    rel = (x - c) / np.maximum(half, 1)
    grain = np.sin((x + 26 * noise(H, W, 260, 2)) * .16) * .06
    t = .64 - .34 * rel + grain + .16 * np.exp(-((rel + .45) / .18) ** 2) - .45 * np.exp(-((np.abs(rel) - .97) / .06) ** 2)
    tone = np.where(body, t, tone).astype(np.float32)
    mask[body] = 255
    if guitar:
        cv2.circle(tone, (c, 1150), 112, .05, -1)
        cv2.circle(tone, (c, 1150), 126, .9, 8)
        cv2.rectangle(tone, (c - 140, 1520), (c + 140, 1566), .05, -1)
    else:
        for s in (-1, 1):
            cv2.ellipse(tone, (c + s * 110, 1230), (26, 120), s * 10, 0, 300, .03, 14)
            cv2.circle(tone, (c + s * 88, 1120), 17, .03, -1)
            cv2.circle(tone, (c + s * 130, 1340), 17, .03, -1)
        cv2.rectangle(tone, (c - 80, 1285), (c + 80, 1304), .95, -1)
        cv2.fillPoly(tone, [np.array([[c - 40, 1700], [c + 40, 1700], [c + 26, 1400], [c - 26, 1400]], np.int32)], .05)
    w = 40 if guitar else 30
    cv2.rectangle(mask, (c - w, 210), (c + w, 1020), 255, -1)
    cv2.rectangle(tone, (c - w, 210), (c + w, 1020), .1, -1)
    if guitar:
        for i in range(17):
            cv2.line(tone, (c - w, int(1020 - 800 * (1 - .944 ** (i * 1.6)))), (c + w, int(1020 - 800 * (1 - .944 ** (i * 1.6)))), .8, 5)
        cv2.fillPoly(mask, [np.array([[c - 78, 40], [c + 78, 40], [c + 58, 230], [c - 58, 230]], np.int32)], 255)
        cv2.fillPoly(tone, [np.array([[c - 78, 40], [c + 78, 40], [c + 58, 230], [c - 58, 230]], np.int32)], .16)
    else:
        cv2.circle(mask, (c, 150), 74, 255, -1)
        cv2.circle(tone, (c, 150), 74, .2, -1)
        for rr in (56, 36, 16):
            cv2.circle(tone, (c, 150), rr, .8, 9)
    for s in (-1, 1):
        for i in range(3 if guitar else 2):
            p = (c + s * (92 if guitar else 78), (70 + i * 56) if guitar else (210 + i * 64))
            cv2.ellipse(mask, p, (40, 18), 0, 0, 360, 255, -1)
            cv2.ellipse(tone, p, (40, 18), 0, 0, 360, .3, -1)
    for i in range(6 if guitar else 4):
        xx = int(c - 26 + i * (52 / (5 if guitar else 3)))
        cv2.line(tone, (xx, 120), (xx, 1535 if guitar else 1410), .97, 4)
    tone = cv2.GaussianBlur(tone, (0, 0), 1.3) + (noise(H, W, 5, 3) - .5) * .14
    cut(name, tone.astype(np.float32), mask > 0, 22, 7, 50, .42, -24 if guitar else 20)


def drum():
    H, W = 1150, 1350
    tone, mask = np.ones((H, W), np.float32), np.zeros((H, W), np.uint8)
    cv2.rectangle(mask, (130, 360), (1220, 840), 255, -1)
    cv2.ellipse(mask, (675, 840), (545, 190), 0, 0, 360, 255, -1)
    cv2.ellipse(mask, (675, 360), (545, 190), 0, 0, 360, 255, -1)
    y, x = grid(H, W)
    shell = .12 + .85 * np.exp(-((x - 420) / 120) ** 2) + .4 * np.exp(-((x - 1050) / 60) ** 2)
    tone = np.where(mask > 0, shell, tone).astype(np.float32)
    for k in range(9):
        a = np.deg2rad(180 - k * 22.5)
        px, py = int(675 + 540 * np.cos(a)), int(190 * np.sin(a))
        cv2.line(tone, (px, 360 + py), (px, 840 + py), .03, 15)
        cv2.rectangle(tone, (px - 15, 560 + py), (px + 15, 650 + py), .95, -1)
    for oy in (360, 840):
        cv2.ellipse(tone, (675, oy), (545, 190), 0, 0, 180, .95, 30)
        cv2.ellipse(tone, (675, oy + 18), (545, 190), 0, 0, 180, .04, 8)
    cv2.ellipse(tone, (675, 360), (545, 190), 0, 0, 360, .04, 26)
    cv2.ellipse(tone, (675, 354), (525, 176), 0, 0, 360, .9, -1)
    d = np.hypot((x - 640) / 320, (y - 350) / 100)
    tone = np.where(np.hypot((x - 675) / 525, (y - 354) / 176) < 1, tone - .5 * np.exp(-d ** 2) * noise(H, W, 14, 4), tone).astype(np.float32)
    for x0, y0, x1, y1 in ((250, 60, 900, 300), (1180, 40, 560, 290)):
        cv2.line(mask, (x0, y0), (x1, y1), 255, 34)
        cv2.line(tone, (x0, y0), (x1, y1), .1, 30)
        cv2.line(tone, (x0, y0 - 6), (x1, y1 - 6), .85, 9)
        cv2.circle(tone, (x1, y1), 25, .15, -1)
    tone = cv2.GaussianBlur(tone, (0, 0), 1.4) + (noise(H, W, 5, 2) - .5) * .14
    cut("drum", tone.astype(np.float32), mask > 0, 24, 7, 50, .45)


# ----------------------------------------------------------------- paper
def scratched():
    """Seamless scuffed paper. Saved as dark marks on transparent, so any paper colour shows through."""
    S = 1500
    a = np.zeros((S, S), np.float32)

    def wrap(fn):
        for ox in (-S, 0, S):
            for oy in (-S, 0, S):
                fn(ox, oy)
    for _ in range(62):
        x, y, ang, ln = R.uniform(0, S), R.uniform(0, S), R.normal(1.45, .5), R.uniform(90, 900)
        if R.random() < .28:
            ang = R.normal(-.35, .18)
        pts = [(x, y)]
        for _ in range(int(ln / 14)):
            ang += R.normal(0, .012)
            x, y = x + 14 * np.cos(ang), y + 14 * np.sin(ang)
            pts.append((x, y))
        s, wide = R.uniform(.25, .7), 1 if R.random() < .8 else 2
        keep = R.random(len(pts)) < R.uniform(.55, .97)

        def draw(ox, oy):
            for (p, q, k) in zip(pts, pts[1:], keep):
                if k:
                    cv2.line(a, (int(p[0] + ox), int(p[1] + oy)), (int(q[0] + ox), int(q[1] + oy)), float(s), wide, cv2.LINE_AA)
        wrap(draw)
    for _ in range(950):
        x, y, rr, s = R.uniform(0, S), R.uniform(0, S), R.exponential(1.1) + .4, R.uniform(.2, .65)
        wrap(lambda ox, oy: cv2.circle(a, (int(x + ox), int(y + oy)), max(1, int(rr)), float(s), -1, cv2.LINE_AA))
    for _ in range(34):                                      # little scuffs
        x, y = R.uniform(0, S), R.uniform(0, S)
        for _ in range(int(R.integers(8, 34))):
            px, py, s = x + R.normal(0, 22), y + R.normal(0, 13), R.uniform(.2, .6)
            e = (px + R.normal(0, 9), py + R.normal(0, 4))
            wrap(lambda ox, oy: cv2.line(a, (int(px + ox), int(py + oy)), (int(e[0] + ox), int(e[1] + oy)), float(s), 1, cv2.LINE_AA))
    img = np.zeros((S, S, 4), np.uint8)
    img[..., :3] = (88, 76, 58)
    img[..., 3] = np.clip(a * 150, 0, 255)
    Image.fromarray(img, "RGBA").quantize(32, method=Image.Quantize.FASTOCTREE).save(OUT / "scratches.png", optimize=True)
    print("scratches", (OUT / "scratches.png").stat().st_size // 1024, "KB")


def fibre():
    S = 420
    n = R.normal(0, 1, (S, S)).astype(np.float32)
    n = cv2.GaussianBlur(np.tile(n, (3, 3)), (0, 0), .8)[S:2 * S, S:2 * S] * 17 + cv2.GaussianBlur(np.tile(n, (3, 3)), (0, 0), 3)[S:2 * S, S:2 * S] * 26
    g = np.clip(np.array([47, 41, 30]) + n[..., None], 0, 255).astype(np.uint8)
    Image.fromarray(g).quantize(24).save(OUT / "fibre.png", optimize=True)
    print("fibre", (OUT / "fibre.png").stat().st_size // 1024, "KB")


def torn(name, seed, W=2400, H=120):
    """A strip of torn edge: white fluffy fibres above, see-through where the sheet has been ripped away.
    Colour sits in two layers so the sheet itself can be any colour: this is only the pale rip."""
    edge = sum(noise(1, W, s, seed + k)[0] * amp for k, (s, amp) in enumerate(((340, 46), (90, 22), (24, 9), (6, 5), (2.2, 4))))
    edge[-200:] = edge[-200:] * np.linspace(1, 0, 200) + edge[:200] * np.linspace(0, 1, 200)
    edge = edge - edge.min() + 14
    inner = edge - (9 + 22 * np.clip(noise(1, W, 60, seed + 9)[0], 0, 1) + 5 * noise(1, W, 3, seed + 11)[0])
    y = np.arange(H)[:, None]
    body, rip = y < inner[None, :], (y >= inner[None, :]) & (y < edge[None, :])
    img = np.zeros((H, W, 4), np.uint8)
    f = 226 + (noise(H, W, 2, seed) - .5) * 46
    img[..., 0], img[..., 1], img[..., 2] = np.clip(f + 6, 0, 255), np.clip(f + 4, 0, 255), np.clip(f - 6, 0, 255)
    img[..., 3] = np.where(rip, 255, 0)
    Image.fromarray(img, "RGBA").quantize(32, method=Image.Quantize.FASTOCTREE).save(OUT / f"{name}-rip.png", optimize=True)
    m = np.zeros((H, W, 4), np.uint8)
    m[..., 3] = np.where(body | rip, 255, 0)
    Image.fromarray(m, "RGBA").quantize(4, method=Image.Quantize.FASTOCTREE).save(OUT / f"{name}-mask.png", optimize=True)


if __name__ == "__main__":
    for f in (vinyl, sax, accordion, gramophone, keys, drum, scratched, fibre):
        f()
    strings("guitar", True)
    strings("violin", False)
    torn("torn", 21)
    torn("torn2", 55)
