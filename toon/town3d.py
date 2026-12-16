"""toon/town3d.py - ASLI 3D TOWN (software renderer, sirf numpy + cv2 + PIL, koi nayi dependency nahi).

Kya hai:
  * Poori gali: textured ghar / dukaanen / apartments (brick, siding, stucco, roshan khidkiyan), road + lane markings + crosswalk,
    footpath, ghaas, plaza + fountain, ped, lamp posts, parked + chalti gaadiyan, chalte-phirte NPC log, aasman (taare/chaand/suraj/badal/parinde),
    door ki pahariyan, clock tower, fog.
  * Camera ASLI 3D mein hilta hai (dolly / orbit / pan / handheld) -> parallax asli, 2D warp nahi.
  * SCALE sahi: 1 unit = 1 meter. Insaan 1.95m, ghar 6-10m, ped 6-7m. Characters ki screen-size = F * height / depth, isliye
    koi character kabhi ghar / ped se bada nahi lagta (jab tak camera unke bilkul paas na ho).
  * Painter's algorithm: character / NPC / gaadi / ped / ghar sab door se paas ki taraf ek hi list mein draw hote hain (sahi occlusion).

API (cinema.py istemal karta hai):
    rig = Rig(bg, scene, chars, shot, cam_name, t, dur, beats, shake)
    rig.place(char_dict, u) -> (cx, foot_y, height_px, wx, wz)
    draw(base, rig, t, actors, crowd, pre_hook) -> [(x, y, r, color, gain), ...]  (screen lights: lamps / headlights)
Band karne ke liye: env TOWN3D=0.
"""
import math
import os
import random
import zlib

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from toon.flat2d import W, H

BGS = ("town", "street", "square")
ENABLED = os.environ.get("TOWN3D", "1") != "0"
NEAR = 0.25
HFOV = 62.0
F = (W / 2) / math.tan(math.radians(HFOV) / 2)
SHOT = {"close": 0.50, "mid": 0.31, "far": 0.21, "wide": 0.145}
YF = {"close": 0.78, "mid": 0.665, "far": 0.62, "wide": 0.60}          # foot ki screen height (H ka hissa)
EYE = {"close": 1.30, "mid": 1.30, "far": 1.75, "wide": 1.9}          # camera ki unchai (meter)
CHAR_H = 1.95                                            # avatar ki asli unchai (meter)
HEIGHT_K = {"kid": 0.78, "host": 1.9}
FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fonts", "Poppins-Bold.ttf")
PLAZA_Z, PLAZA_R = 60.0, 14.0

PAL = {
    "dusk": dict(top=(34, 32, 92), bot=(226, 112, 118), fog=(150, 96, 128), fogd=(9, 110), amb=(0.66, 0.54, 0.76), sunc=(0.66, 0.38, 0.34),
                 sun_az=0.18, sun_el=0.12, moon=False, stars=False, sun=(255, 150, 100), lit_p=0.52, lamps=True, sh=0.44,
                 asphalt=(68, 58, 76), grass=(58, 82, 66), paver=(142, 118, 132), leaf=[(58, 104, 72), (120, 72, 72), (140, 96, 60)],
                 hill=((82, 56, 108), (56, 38, 84)), cloud=(212, 118, 142)),
    "town": dict(top=(8, 8, 34), bot=(58, 42, 104), fog=(58, 42, 104), fogd=(8, 105), amb=(0.50, 0.54, 0.88), sunc=(0.30, 0.34, 0.56),
                 sun_az=0.35, sun_el=0.62, moon=True, stars=True, sun=None, lit_p=0.62, lamps=True, sh=0.28,
                 asphalt=(58, 58, 74), grass=(30, 66, 58), paver=(120, 114, 142), leaf=[(34, 112, 86), (40, 98, 96)],
                 hill=((38, 30, 78), (26, 22, 58)), cloud=(78, 62, 128)),
    "street": dict(top=(58, 66, 148), bot=(255, 158, 96), fog=(232, 150, 116), fogd=(10, 118), amb=(0.86, 0.68, 0.64), sunc=(0.98, 0.64, 0.34),
                   sun_az=0.18, sun_el=0.10, moon=False, stars=False, sun=(255, 206, 128), lit_p=0.38, lamps=True, sh=0.50,
                   asphalt=(80, 72, 80), grass=(92, 124, 64), paver=(178, 152, 136), leaf=[(98, 134, 52), (178, 104, 42), (204, 140, 46)],
                   hill=((130, 88, 116), (96, 64, 98)), cloud=(255, 176, 140)),
    "square": dict(top=(64, 134, 226), bot=(206, 230, 252), fog=(194, 218, 240), fogd=(18, 135), amb=(0.74, 0.80, 0.94), sunc=(0.84, 0.76, 0.60),
                   sun_az=-0.5, sun_el=0.95, moon=False, stars=False, sun=(255, 246, 206), lit_p=0.0, lamps=False, sh=0.42,
                   asphalt=(84, 84, 92), grass=(88, 150, 70), paver=(196, 186, 170), leaf=[(70, 150, 70), (86, 164, 66), (60, 136, 78)],
                   hill=((122, 156, 196), (92, 130, 168)), cloud=(255, 255, 255)),
}
for _k, _p in PAL.items():
    _a, _e = _p["sun_az"], _p["sun_el"]
    _p["L"] = np.array([math.cos(_e) * math.sin(_a), math.sin(_e), math.cos(_e) * math.cos(_a)])
SIGNS = ["CAFE", "BAKERY", "PIZZA", "MARKET", "TOYS", "BOOKS", "DINER", "PHARMACY", "BURGERS", "FLOWERS"]


def _clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def _ease(x):
    x = _clamp(x)
    return x * x * (3 - 2 * x)


def _eo(x):
    x = _clamp(x)
    return 1 - (1 - x) ** 3


def _rng(seed):
    return np.random.RandomState(int(seed) & 0x7FFFFFFF)


def _sh(c, k):
    return tuple(int(max(0, min(255, v * k))) for v in c)


def _fbm(h, w, seed, octs=4, base=6):
    r = _rng(seed)
    out = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octs):
        n = base * (2 ** o)
        g = r.rand(n, max(2, int(n * w / h))).astype(np.float32)
        out += cv2.resize(g, (w, h), interpolation=cv2.INTER_CUBIC) * amp
        tot += amp
        amp *= 0.5
    return out / tot


# ============================================================================================ textures
class Tex:
    def __init__(s, rgb, emis=None):
        s.l = [rgb]
        s.e = [emis] if emis is not None else None
        s.h, s.w = rgb.shape[:2]

    def get(s, lv):
        while len(s.l) <= lv and min(s.l[-1].shape[:2]) > 16:
            s.l.append(cv2.pyrDown(s.l[-1]))
            if s.e is not None:
                s.e.append(cv2.pyrDown(s.e[-1]))
        lv = min(lv, len(s.l) - 1)
        return s.l[lv], (s.e[lv] if s.e is not None else None)


class Spr:
    def __init__(s, rgba):
        s.rgb = np.ascontiguousarray(rgba[..., :3])
        s.a = np.ascontiguousarray(rgba[..., 3])
        s.h, s.w = s.a.shape


def _pil_to_np(im, size=None):
    if size:
        im = im.resize(size, Image.LANCZOS)
    return np.array(im)


def _tile(kind, pal, seed=1, n=256):
    r = _rng(seed)
    if kind == "asphalt":
        base = np.array(pal["asphalt"], np.float32)
        img = base * (0.74 + 0.5 * _fbm(n, n, seed, 4, 6))[..., None]
        sp = r.rand(n, n)
        img += (sp > 0.985)[..., None] * 38 - (sp < 0.012)[..., None] * 28
        im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(im)
        for _ in range(3):
            x, y = int(r.randint(0, n)), int(r.randint(0, n))
            pts = [(x, y)]
            for _k in range(10):
                x += int(r.randint(-12, 12))
                y += int(r.randint(4, 16))
                pts.append((x, y))
            d.line(pts, fill=_sh(pal["asphalt"], 0.55), width=1)
        out = np.array(im)
    elif kind == "grass":
        base = np.array(pal["grass"], np.float32)
        img = base * (0.70 + 0.62 * _fbm(n, n, seed, 4, 5))[..., None]
        im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(im)
        rr = random.Random(seed)
        for _ in range(2600):
            x, y = rr.randint(0, n - 1), rr.randint(0, n - 1)
            a = rr.uniform(-0.5, 0.5)
            L = rr.randint(4, 9)
            k = rr.choice((0.72, 0.85, 1.15, 1.3))
            d.line([(x, y), (x + math.sin(a) * L, y - math.cos(a) * L)], fill=_sh(pal["grass"], k), width=1)
        for _ in range(14):
            x, y = rr.randint(0, n - 1), rr.randint(0, n - 1)
            d.ellipse([x - 1, y - 1, x + 1, y + 1], fill=rr.choice(((255, 240, 120), (255, 255, 255), (250, 170, 200))))
        out = np.array(im)
    elif kind == "paver":
        base = np.array(pal["paver"], np.float32)
        ys, xs = np.mgrid[0:n, 0:n]
        cell = 64
        cid = (ys // cell) * 7 + (xs // cell) * 13
        jit = _rng(seed + 3).rand(97).astype(np.float32)[cid % 97]
        img = base * (0.86 + 0.26 * jit)[..., None] * (0.94 + 0.12 * _fbm(n, n, seed + 1, 3, 8))[..., None]
        mort = ((ys % cell) < 3) | ((xs % cell) < 3)
        img = np.where(mort[..., None], base * 0.55, img)
        out = np.clip(img, 0, 255).astype(np.uint8)
    else:                                                 # cobble (plaza)
        base = np.array(pal["paver"], np.float32) * 0.92
        im = Image.fromarray(np.clip(base * (0.7 + 0.3 * _fbm(n, n, seed, 3, 8))[..., None], 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(im)
        rr = random.Random(seed)
        for j in range(0, n, 32):
            for i in range(0, n, 32):
                ox = i + (16 if (j // 32) % 2 else 0)
                k = rr.uniform(0.82, 1.22)
                d.ellipse([ox + 2, j + 2, ox + 30, j + 30], fill=_sh(pal["paver"], k), outline=_sh(pal["paver"], 0.5))
        out = np.array(im)
    return np.pad(out, ((0, 2), (0, 2), (0, 0)), mode="wrap")


def _brick(h, w, base, seed, bh=11, bw=28):
    jit = _rng(seed).rand(257).astype(np.float32)
    ys, xs = np.mgrid[0:h, 0:w]
    row = ys // bh
    off = (row % 2) * (bw // 2)
    col = (xs + off) // bw
    j = jit[(row * 131 + col * 17) % 257]
    img = np.array(base, np.float32)[None, None, :] * (0.80 + 0.34 * j[..., None])
    mort = ((ys % bh) < 2) | (((xs + off) % bw) < 2)
    img = np.where(mort[..., None], np.array((176, 168, 152), np.float32) * 0.78, img)
    img *= (0.93 + 0.14 * _fbm(h, w, seed + 5, 3, 6))[..., None]
    return img


def _siding(h, w, base, seed):
    ys, _ = np.mgrid[0:h, 0:w]
    b = (ys % 13).astype(np.float32)
    img = np.array(base, np.float32)[None, None, :] * (1.06 - 0.12 * (b / 13.0))[..., None]
    img = np.where((b < 2)[..., None], img * 0.62, img)
    img *= (0.95 + 0.10 * _fbm(h, w, seed + 7, 3, 6))[..., None]
    return img


def _stucco(h, w, base, seed):
    return np.array(base, np.float32)[None, None, :] * (0.88 + 0.24 * _fbm(h, w, seed, 5, 5))[..., None]


def _wall(kind, h, w, col, seed):
    f = _brick if kind == "brick" else (_siding if kind == "siding" else _stucco)
    img = f(h, w, col, seed)
    g = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    img = img * (1 - 0.30 * np.clip((g - 0.86) / 0.14, 0, 1))            # neeche gandagi
    return np.clip(img, 0, 255).astype(np.uint8)


def _glass(img, em, x, y, w, h, lit, rr, night):
    gy = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    if lit:
        g = np.array((255, 232, 152), np.float32) * (1 - gy) + np.array((255, 166, 82), np.float32) * gy
        g = np.repeat(g, w, 1)
        cw = max(3, int(w * 0.22))
        g[:, :cw] *= np.array((0.72, 0.40, 0.36), np.float32)
        g[:, w - cw:] *= np.array((0.72, 0.40, 0.36), np.float32)
        g = np.clip(g, 0, 255).astype(np.uint8)
        if rr.random() < 0.35:
            c = (int(w * 0.5), int(h * 0.62))
            cv2.circle(g, (c[0], c[1] - int(h * 0.13)), max(3, int(w * 0.11)), (70, 44, 40), -1)
            cv2.rectangle(g, (c[0] - int(w * 0.18), c[1]), (c[0] + int(w * 0.18), h), (70, 44, 40), -1)
        em[y:y + h, x:x + w] = (g * 0.92).astype(np.uint8)
    else:
        top = np.array((40, 44, 90) if night else (96, 130, 182), np.float32)
        bot = np.array((14, 14, 34) if night else (36, 48, 76), np.float32)
        g = np.repeat(top * (1 - gy) + bot * gy, w, 1)
        g = np.clip(g, 0, 255).astype(np.uint8)
        cv2.line(g, (int(w * 0.15), h), (int(w * 0.7), 0), tuple(min(255, int(v * 1.6)) for v in g[h // 2, w // 2]), max(2, w // 9))
    img[y:y + h, x:x + w] = g


def _window(img, em, x, y, w, h, lit, rr, night, frame=(236, 232, 222), shutter=None, flowers=False):
    _glass(img, em, x, y, w, h, lit, rr, night)
    t = max(2, int(w * 0.07))
    cv2.rectangle(img, (x - t, y - t), (x + w + t, y + h + t), frame, t)
    for im_, col in ((img, frame), (em, (0, 0, 0))):
        cv2.line(im_, (x + w // 2, y), (x + w // 2, y + h), col, max(2, t // 2))
        cv2.line(im_, (x, y + int(h * 0.46)), (x + w, y + int(h * 0.46)), col, max(2, t // 2))
    cv2.rectangle(img, (x - t * 2, y + h + t), (x + w + t * 2, y + h + t * 3), _sh(frame, 0.92), -1)
    cv2.line(img, (x - t * 2, y + h + t * 3 + 1), (x + w + t * 2, y + h + t * 3 + 1), (46, 40, 44), 1)
    if shutter:
        sw = max(6, int(w * 0.34))
        for s in (-1, 1):
            xx = x - t - sw if s < 0 else x + w + t
            cv2.rectangle(img, (xx, y - t), (xx + sw, y + h + t), shutter, -1)
            for k in range(y, y + h, 7):
                cv2.line(img, (xx + 1, k), (xx + sw - 1, k), _sh(shutter, 0.7), 1)
    if flowers:
        by = y + h + t * 3
        cv2.rectangle(img, (x - t, by), (x + w + t, by + 12), (110, 70, 48), -1)
        rr2 = random.Random(x * 7 + y)
        for k in range(10):
            cv2.circle(img, (x - t + 4 + k * ((w + 2 * t) // 10), by - 2 - rr2.randint(0, 3)), 4, rr2.choice(((240, 90, 110), (250, 220, 90), (250, 250, 250), (200, 120, 230))), -1)
            cv2.circle(img, (x - t + 4 + k * ((w + 2 * t) // 10), by + 2), 3, (50, 120, 56), -1)


def _door(img, em, x, y, w, h, col, night, lit):
    cv2.rectangle(img, (x - 6, y - 6), (x + w + 6, y + h), (232, 228, 218), -1)
    cv2.rectangle(img, (x, y), (x + w, y + h), col, -1)
    for (a, b, c, d) in ((0.12, 0.08, 0.88, 0.42), (0.12, 0.50, 0.88, 0.92)):
        cv2.rectangle(img, (x + int(w * a), y + int(h * b)), (x + int(w * c), y + int(h * d)), _sh(col, 0.72), 2)
    cv2.circle(img, (x + int(w * 0.82), y + int(h * 0.55)), 4, (232, 190, 70), -1)
    cv2.rectangle(img, (x - 14, y + h), (x + w + 14, y + h + 10), (176, 170, 164), -1)
    if lit:
        lx = x + w + 30
        cv2.circle(img, (lx, y + int(h * 0.25)), 7, (255, 236, 170), -1)
        cv2.circle(em, (lx, y + int(h * 0.25)), 7, (255, 224, 150), -1)
        cv2.circle(em, (lx, y + int(h * 0.25)), 15, (120, 96, 56), -1)
        cv2.circle(em, (lx, y + int(h * 0.25)), 7, (255, 224, 150), -1)


def _text(img, em, txt, cx, cy, size, col, lit):
    pil = Image.fromarray(img)
    d = ImageDraw.Draw(pil)
    try:
        f = ImageFont.truetype(FONT, size)
    except Exception:
        f = ImageFont.load_default()
    d.text((cx, cy), txt, font=f, fill=col, anchor="mm", stroke_width=2, stroke_fill=(30, 20, 20))
    img[:] = np.array(pil)
    if lit:
        pe = Image.fromarray(em)
        ImageDraw.Draw(pe).text((cx, cy), txt, font=f, fill=_sh(col, 0.9), anchor="mm")
        em[:] = np.array(pe)


def _facade(kind, seed, pal):
    """-> (Tex, Tex side, width_m, height_m)."""
    rr = random.Random(seed)
    night = pal["lit_p"] > 0.5
    lit_p = pal["lit_p"]
    wall_kind = {"h_brick": "brick", "h_siding": "siding", "h_stucco": "stucco", "shop": rr.choice(("brick", "stucco")), "apt": rr.choice(("brick", "stucco"))}[kind]
    cols = {"brick": [(150, 62, 48), (132, 70, 52), (160, 96, 64), (118, 58, 58)],
            "siding": [(112, 152, 196), (226, 196, 120), (150, 190, 160), (214, 150, 140), (236, 232, 220), (130, 130, 170)],
            "stucco": [(232, 214, 176), (224, 170, 150), (188, 206, 170), (206, 190, 220)]}[wall_kind]
    col = rr.choice(cols)
    w = 512
    h = {"shop": 400, "apt": 614}.get(kind, 410)
    img = _wall(wall_kind, h, w, col, seed)
    em = np.zeros_like(img)
    trim = (238, 232, 220)
    cv2.rectangle(img, (0, 0), (w, 12), trim, -1)
    sh = np.linspace(0.62, 1.0, 26, dtype=np.float32)[:, None, None]
    img[12:38] = (img[12:38] * sh).astype(np.uint8)
    cv2.rectangle(img, (0, h - 14), (w, h), (88, 84, 90), -1)
    shut = rr.choice((None, (70, 110, 80), (60, 80, 130), (140, 50, 50)))
    L = lambda: rr.random() < lit_p
    if kind.startswith("h_"):
        for x in (50, 228, 406):
            _window(img, em, x, 64, 56, 84, L(), rr, night, shutter=shut)
        for x in (50, 406):
            _window(img, em, x, h - 190, 56, 84, L(), rr, night, shutter=shut, flowers=rr.random() < 0.6)
        _door(img, em, 224, h - 132, 64, 118, rr.choice(((120, 52, 44), (50, 80, 120), (50, 110, 80), (90, 60, 40))), night, lit_p > 0.3)
    elif kind == "apt":
        xs = [56, 168, 288, 400]
        for k in range(3):
            for x in xs:
                _window(img, em, x, 36 + 130 * k, 56, 84, L(), rr, night, flowers=(rr.random() < 0.25))
        for x in (xs[0], xs[3]):
            _window(img, em, x, h - 176, 56, 84, L(), rr, night)
        cv2.rectangle(img, (190, h - 156), (322, h - 14), (40, 44, 56), -1)
        cv2.rectangle(img, (196, h - 150), (252, h - 14), (110, 150, 190), -1)
        cv2.rectangle(img, (260, h - 150), (316, h - 14), (110, 150, 190), -1)
        if lit_p > 0.3:
            em[h - 150:h - 14, 196:316] = (150, 120, 70)
        cv2.rectangle(img, (176, h - 176), (336, h - 158), (150, 40, 44), -1)
    else:                                                  # shop
        for x in (60, 228, 396):
            _window(img, em, x, 30, 56, 80, L(), rr, night)
        cv2.rectangle(img, (0, 128), (w, 176), (48, 34, 30), -1)
        for k in range(0, w, 32):                                                    # awning stripes
            cv2.rectangle(img, (k, 176), (k + 16, 208), (200, 46, 52), -1)
            cv2.rectangle(img, (k + 16, 176), (k + 32, 208), (244, 240, 232), -1)
        for k in range(0, w, 32):
            cv2.circle(img, (k + 8, 208), 8, (200, 46, 52), -1)
            cv2.circle(img, (k + 24, 208), 8, (244, 240, 232), -1)
        cv2.rectangle(img, (24, 220), (332, 366), (40, 30, 30), -1)
        glass = np.linspace(0, 1, 146, dtype=np.float32)[:, None, None]
        gl = (np.array((255, 214, 140), np.float32) * (1 - glass) + np.array((230, 150, 80), np.float32) * glass) if lit_p > 0.3 else \
             (np.array((110, 140, 180), np.float32) * (1 - glass) + np.array((50, 62, 90), np.float32) * glass)
        gl = np.repeat(gl, 300, 1).astype(np.uint8)
        for k in range(7):                                                           # dukaan ka saaman
            x0 = 12 + k * 40
            cv2.rectangle(gl, (x0, 100), (x0 + 28, 140), rr.choice(((210, 90, 90), (90, 150, 210), (230, 200, 90), (110, 190, 120))), -1)
            cv2.circle(gl, (x0 + 14, 84), 14, rr.choice(((240, 170, 90), (220, 100, 120), (150, 200, 120))), -1)
        img[226:372, 30:330] = gl[:146, :300]
        if lit_p > 0.3:
            em[226:372, 30:330] = (gl * 0.85).astype(np.uint8)
        _door(img, em, 356, 232, 96, 156, (60, 44, 40), night, False)
        cv2.rectangle(img, (362, 240), (446, 330), (120, 150, 180), -1)
        _text(img, em, SIGNS[seed % len(SIGNS)], w // 2, 152, 38, (255, 226, 150), lit_p > 0.3)
    # side wall
    sw_h = h
    side = _wall(wall_kind, sw_h, 576, col, seed + 11)
    sem = np.zeros_like(side)
    for x in (120, 380):
        for y in ((64, sw_h - 190) if kind != "apt" else (60, 220, 380)):
            _window(side, sem, x, y, 52, 80, rr.random() < lit_p * 0.7, rr, night)
    cv2.rectangle(side, (0, 0), (576, 12), trim, -1)
    cv2.rectangle(side, (0, sw_h - 14), (576, sw_h), (88, 84, 90), -1)
    mh = {"shop": 6.25, "apt": 9.6}.get(kind, 6.4)
    use_em = lit_p > 0.0
    return Tex(img, em if use_em else None), Tex(side, sem if use_em else None), mh, col


def _roof_tex(col, seed):
    h, w = 256, 512
    jit = _rng(seed).rand(257).astype(np.float32)
    ys, xs = np.mgrid[0:h, 0:w]
    bh, bw = 16, 28
    row = ys // bh
    off = (row % 2) * (bw // 2)
    j = jit[(row * 97 + ((xs + off) // bw) * 29) % 257]
    img = np.array(col, np.float32)[None, None, :] * (0.78 + 0.36 * j[..., None])
    edge = (ys % bh).astype(np.float32) / bh
    img *= (0.72 + 0.34 * (1 - edge))[..., None]
    img = np.where((((xs + off) % bw) < 2)[..., None], img * 0.7, img)
    return Tex(np.clip(img, 0, 255).astype(np.uint8))


def _car_set(color, seed):
    r = random.Random(seed)

    def grad(w, h, c1, c2):
        g = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
        return np.repeat(np.array(c1, np.float32) * (1 - g) + np.array(c2, np.float32) * g, w, 1).astype(np.uint8)
    c_hi, c_lo = _sh(color, 1.18), _sh(color, 0.72)
    side = grad(420, 90, c_hi, c_lo)
    cv2.rectangle(side, (0, 66), (419, 89), (30, 30, 36), -1)
    for cx in (80, 340):
        cv2.circle(side, (cx, 60), 32, (22, 22, 26), -1)
        cv2.circle(side, (cx, 60), 25, (12, 12, 14), -1)
        cv2.circle(side, (cx, 60), 12, (170, 172, 180), -1)
    for x in (150, 290):
        cv2.line(side, (x, 6), (x, 50), _sh(color, 0.55), 2)
        cv2.rectangle(side, (x + 8, 24), (x + 22, 29), (210, 210, 214), -1)
    cv2.line(side, (0, 30), (419, 30), _sh(color, 0.8), 1)
    cab = grad(230, 60, (92, 120, 160), (30, 40, 62))
    for x in (0, 112, 226):
        cv2.rectangle(cab, (x, 0), (x + 6, 59), c_lo, -1)
    cv2.rectangle(cab, (0, 0), (229, 7), c_hi, -1)
    cv2.line(cab, (30, 58), (110, 8), (190, 214, 238), 5)
    rear = grad(180, 90, c_hi, c_lo)
    cv2.rectangle(rear, (6, 18), (38, 40), (230, 40, 40), -1)
    cv2.rectangle(rear, (142, 18), (174, 40), (230, 40, 40), -1)
    cv2.rectangle(rear, (62, 44), (118, 64), (240, 240, 236), -1)
    cv2.rectangle(rear, (0, 70), (179, 89), (24, 24, 28), -1)
    front = grad(180, 90, c_hi, c_lo)
    cv2.rectangle(front, (6, 20), (42, 40), (255, 244, 200), -1)
    cv2.rectangle(front, (138, 20), (174, 40), (255, 244, 200), -1)
    cv2.rectangle(front, (54, 38), (126, 58), (24, 24, 28), -1)
    cv2.rectangle(front, (0, 70), (179, 89), (24, 24, 28), -1)
    cabf = grad(160, 60, (100, 132, 170), (36, 46, 70))
    cv2.rectangle(cabf, (0, 0), (159, 7), c_hi, -1)
    cabr = grad(160, 60, (80, 106, 144), (26, 34, 56))
    cv2.rectangle(cabr, (0, 0), (159, 7), c_hi, -1)
    top = grad(200, 200, c_hi, c_hi)
    return dict(side=Tex(side), cab=Tex(cab), rear=Tex(rear), front=Tex(front), cabf=Tex(cabf), cabr=Tex(cabr), top=Tex(top))


# ============================================================================================ sprites
def _spr_tree(leaf, seed, pine=False):
    r = random.Random(seed)
    SS = 2
    w, h = 340 * SS, 470 * SS
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = w // 2
    bark = (94, 66, 46)
    d.polygon([(cx - 22 * SS, h), (cx - 12 * SS, int(h * 0.42)), (cx + 12 * SS, int(h * 0.42)), (cx + 22 * SS, h)], fill=bark + (255,))
    for _ in range(26):
        x = cx + r.randint(-14, 14) * SS
        d.line([(x, h - 4), (x + r.randint(-3, 3) * SS, int(h * 0.46))], fill=_sh(bark, r.choice((0.7, 1.2))) + (255,), width=SS)
    dark, mid, light = _sh(leaf, 0.50), _sh(leaf, 0.82), _sh(leaf, 1.22)
    if pine:
        for i in range(8):
            y = h * (0.06 + i * 0.095)
            half = w * (0.10 + i * 0.030)
            d.polygon([(cx, y - h * 0.07), (cx - half, y + h * 0.09), (cx + half, y + h * 0.09)], fill=_sh(leaf, 0.62 + 0.03 * i) + (255,))
            d.polygon([(cx, y - h * 0.07), (cx - half, y + h * 0.09), (cx - half * 0.2, y + h * 0.09)], fill=_sh(leaf, 0.95 + 0.02 * i) + (255,))
    else:
        cy, rx, ry = h * 0.33, w * 0.30, h * 0.26

        def blob(col, n, rmin, rmax, ox=0.0, oy=0.0, spread=1.0):
            for _ in range(n):
                a = r.random() * 6.283
                q = math.sqrt(r.random())
                x = cx + ox + math.cos(a) * rx * q * spread
                y = cy + oy + math.sin(a) * ry * q * spread
                rad = r.uniform(rmin, rmax) * SS
                d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=col + (255,))
        blob(_sh(leaf, 0.36), 40, 30, 46, 14 * SS, 22 * SS)
        blob(dark, 46, 26, 44)
        blob(mid, 60, 22, 38, -8 * SS, -10 * SS, 0.9)
        blob(light, 70, 12, 24, -18 * SS, -22 * SS, 0.8)
        blob(_sh(leaf, 1.5), 40, 3, 7, -20 * SS, -26 * SS, 0.85)
    return Spr(_pil_to_np(im, (340, 470)))


def _spr_bush(leaf, seed):
    r = random.Random(seed)
    SS = 2
    w, h = 180 * SS, 120 * SS
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for col, n, ox, oy in ((_sh(leaf, 0.5), 22, 4, 6), (_sh(leaf, 0.85), 26, -2, -3), (_sh(leaf, 1.2), 22, -8, -10)):
        for _ in range(n):
            x = w * (0.5 + r.uniform(-0.38, 0.38)) + ox * SS
            y = h * (0.62 + r.uniform(-0.28, 0.22)) + oy * SS
            rad = r.uniform(14, 26) * SS
            d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=col + (255,))
    for _ in range(14):
        x, y = w * r.uniform(0.15, 0.85), h * r.uniform(0.3, 0.8)
        d.ellipse([x - 5 * SS, y - 5 * SS, x + 5 * SS, y + 5 * SS], fill=r.choice(((240, 90, 110), (250, 220, 90), (250, 250, 250))) + (255,))
    return Spr(_pil_to_np(im, (180, 120)))


def _spr_lamp(seed):
    SS = 2
    w, h = 240 * SS, 420 * SS
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = w // 2
    pole = (36, 38, 46)
    d.rectangle([cx - 6 * SS, 36 * SS, cx + 6 * SS, h], fill=pole + (255,))
    d.rectangle([cx - 14 * SS, h - 26 * SS, cx + 14 * SS, h], fill=_sh(pole, 1.3) + (255,))
    d.line([(cx, 52 * SS), (cx + 40 * SS, 26 * SS), (cx + 90 * SS, 22 * SS)], fill=pole + (255,), width=5 * SS)
    d.polygon([(cx + 76 * SS, 14 * SS), (cx + 112 * SS, 14 * SS), (cx + 118 * SS, 24 * SS), (cx + 70 * SS, 24 * SS)], fill=_sh(pole, 1.4) + (255,))
    d.rectangle([cx + 76 * SS, 24 * SS, cx + 112 * SS, 40 * SS], fill=(255, 238, 176, 255))
    return Spr(_pil_to_np(im, (240, 420)))


def _spr_tower(seed):
    SS = 2
    w, h = 140 * SS, 700 * SS
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = w // 2
    d.rectangle([cx - 46 * SS, 190 * SS, cx + 46 * SS, h], fill=(150, 138, 128, 255))
    d.rectangle([cx - 46 * SS, 190 * SS, cx - 30 * SS, h], fill=(120, 110, 104, 255))
    d.polygon([(cx - 56 * SS, 190 * SS), (cx + 56 * SS, 190 * SS), (cx, 20 * SS)], fill=(96, 52, 60, 255))
    d.ellipse([cx - 30 * SS, 230 * SS, cx + 30 * SS, 290 * SS], fill=(246, 240, 220, 255), outline=(60, 50, 50, 255), width=3 * SS)
    d.line([(cx, 260 * SS), (cx, 238 * SS)], fill=(30, 30, 30, 255), width=3 * SS)
    d.line([(cx, 260 * SS), (cx + 16 * SS, 266 * SS)], fill=(30, 30, 30, 255), width=3 * SS)
    for y in (340, 440, 540):
        d.rectangle([cx - 10 * SS, y * SS, cx + 10 * SS, (y + 50) * SS], fill=(255, 220, 140, 255))
    return Spr(_pil_to_np(im, (140, 700)))


def _spr_cloud(seed):
    r = random.Random(seed)
    w, h = 320, 120
    a = np.zeros((h, w), np.uint8)
    for _ in range(9):
        cv2.ellipse(a, (r.randint(60, 260), r.randint(50, 85)), (r.randint(36, 70), r.randint(16, 30)), 0, 0, 360, 255, -1)
    a = cv2.GaussianBlur(a, (0, 0), 9)
    rgba = np.zeros((h, w, 4), np.uint8)
    rgba[..., :3] = 255
    rgba[..., 3] = a
    return Spr(rgba)


# ============================================================================================ world
_TEX = {}
_WORLDS = {}


def _lib(bg):
    if bg in _TEX:
        return _TEX[bg]
    pal = PAL[bg]
    L = dict(asphalt=_tile("asphalt", pal, 1), grass=_tile("grass", pal, 2), paver=_tile("paver", pal, 3), cobble=_tile("cobble", pal, 4))
    L["houses"], L["shops"], L["apts"] = [], [], []
    for i, k in enumerate(("h_brick", "h_siding", "h_stucco", "h_siding", "h_brick", "h_stucco")):
        f, s, mh, col = _facade(k, 100 + i * 17, pal)
        L["houses"].append(dict(front=f, side=s, h=mh, col=col, roof=_roof_tex(rr_pick(i), 300 + i), wall=col))
    for i, sd_ in enumerate((501, 500, 523, 545)):                    # signs: BAKERY, CAFE, MARKET, BOOKS
        f, s, mh, col = _facade("shop", sd_, pal)
        L["shops"].append(dict(front=f, side=s, h=mh, col=col, wall=col))
    for i in range(2):
        f, s, mh, col = _facade("apt", 700 + i * 31, pal)
        L["apts"].append(dict(front=f, side=s, h=mh, col=col, wall=col))
    L["trees"] = [_spr_tree(c, 40 + i) for i, c in enumerate(pal["leaf"])] + [_spr_tree((40, 96, 66), 77, pine=True), _spr_tree(pal["leaf"][0], 91)]
    L["bushes"] = [_spr_bush(c, 5 + i) for i, c in enumerate(pal["leaf"])]
    L["lamp"] = _spr_lamp(1)
    L["tower"] = _spr_tower(1)
    L["clouds"] = [_spr_cloud(s) for s in (3, 8, 13)]
    L["cars"] = [_car_set(c, i) for i, c in enumerate(((196, 52, 56), (58, 110, 190), (236, 200, 70), (236, 236, 240), (70, 70, 80), (60, 150, 110)))]
    L["bench"] = Tex(_wall("siding", 64, 256, (150, 100, 60), 3))
    L["stone"] = Tex(_wall("stucco", 128, 256, (190, 184, 176), 9))
    _TEX[bg] = L
    return L


def rr_pick(i):
    return [(86, 52, 58), (60, 70, 92), (92, 72, 50), (70, 84, 70), (110, 60, 52), (64, 60, 86)][i % 6]


def _world(bg):
    if bg in _WORLDS:
        return _WORLDS[bg]
    pal = PAL[bg]
    L = _lib(bg)
    rr = random.Random(zlib.crc32(b"w-town"))          # ONE layout for all lights: same buildings in every scene
    units, sprites, boxes, lamps = [], [], [], []
    for side in (-1, 1):
        z = -46.0 + (4.0 if side > 0 else 0.0)
        while z < 178:
            if z + 8 > PLAZA_Z - PLAZA_R + 1 and z < PLAZA_Z + PLAZA_R - 1:
                z = PLAZA_Z + PLAZA_R
                continue
            r = rr.random()
            if r < 0.52:
                ent, kind = rr.choice(L["houses"]), "house"
            elif r < 0.80:
                ent, kind = rr.choice(L["shops"]), "shop"
            else:
                ent, kind = rr.choice(L["apts"]), "apt"
            depth = 10.0 if kind == "apt" else 9.0
            xf = side * (9.4 if kind == "house" else 6.8)
            xb = xf + side * depth
            units.append(dict(side=side, x0=min(xf, xb), x1=max(xf, xb), z0=z, z1=z + 8.0, h=ent["h"], kind=kind, ent=ent, xf=xf, xb=xb,
                              rise=3.4 if kind == "house" else 0.0))
            if kind == "house":
                for _ in range(rr.randint(2, 3)):
                    sprites.append(dict(k="bush", x=side * rr.uniform(7.3, 8.4), z=z + rr.uniform(0.6, 7.4), h=rr.uniform(0.9, 1.3), v=rr.randint(0, 9)))
                gap = rr.uniform(1.2, 3.2)
                if rr.random() < 0.7:
                    sprites.append(dict(k="tree", x=side * rr.uniform(10.5, 13.5), z=z + 8.0 + gap * 0.5, h=rr.uniform(6.2, 8.0), v=rr.randint(0, 9)))
                z += 8.0 + gap
            else:
                z += 8.0 + rr.choice((0.0, 0.0, 1.0))
        zz = -44.0
        while zz < 178:                                                    # footpath ke kinare ped
            if abs(zz - PLAZA_Z) < PLAZA_R:
                zz += 13
                continue
            sprites.append(dict(k="tree", x=side * 5.35, z=zz + rr.uniform(-2, 2), h=rr.uniform(5.6, 7.0), v=rr.randint(0, 9)))
            zz += 13 + rr.uniform(-1.5, 2.0)
        zz = -30.0 + (9 if side > 0 else 0)
        while zz < 176:                                                    # lamp posts
            if abs(zz - PLAZA_Z) > PLAZA_R:
                lamps.append(dict(x=side * 4.75, z=zz, flip=1 if side > 0 else -1))
            zz += 19
        zz = -28.0
        while zz < 176:                                                    # parked cars
            if abs(zz - PLAZA_Z) > PLAZA_R + 2 and rr.random() < 0.42:
                boxes.append(dict(k="car", x=side * 2.9, z=zz, head=rr.choice((-1, 1)), v=rr.randint(0, 5)))
            zz += 17 + rr.uniform(0, 9)
        zz = -40.0
        while zz < 176:                                                    # peeche ka doosra ped-patta
            sprites.append(dict(k="tree", x=side * (21 + rr.uniform(0, 5)), z=zz, h=rr.uniform(7.5, 10.0), v=rr.randint(0, 9)))
            zz += 8 + rr.uniform(0, 4)
    for sx in (-1, 1):                                                      # plaza: ped, benches, lamps
        for dz in (-9, 0, 9):
            sprites.append(dict(k="tree", x=sx * 11.0, z=PLAZA_Z + dz, h=6.6, v=2 + dz))
        for dz in (-6, 6):
            boxes.append(dict(k="bench", x=sx * 7.0, z=PLAZA_Z + dz, head=1))
        lamps.append(dict(x=sx * 8.5, z=PLAZA_Z - 8, flip=sx))
        lamps.append(dict(x=sx * 8.5, z=PLAZA_Z + 8, flip=sx))
    sprites.append(dict(k="tower", x=0.0, z=192.0, h=24.0, v=0))
    sprites.append(dict(k="tower", x=0.0, z=-62.0, h=24.0, v=0))
    w = dict(units=units, sprites=sprites, boxes=boxes, lamps=lamps)
    _WORLDS[bg] = w
    return w


# ============================================================================================ camera rig
class Rig:
    def __init__(s, bg, scene, chars, shot, cam_name, t, dur, beats, shake, zf=None, dirn=None, yaw0=0.0):
        s.bg = bg if bg in PAL else "town"
        s.pal = PAL[s.bg]
        s.shot = shot if shot in SHOT else "mid"
        key = zlib.crc32((str(scene.get("narration", "")) + str(scene.get("idx", "")) + str(scene.get("hud", "")) + s.bg).encode())
        rr = random.Random(key)
        if s.bg == "square":
            s.dirn, s.zf = rr.choice(((1, PLAZA_Z - 17.0), (-1, PLAZA_Z + 17.0)))
        else:
            s.dirn = 1 if rr.random() < 0.55 else -1
            s.zf = rr.choice((8, 20, 33, 86, 100, 114, 128)) + rr.uniform(-2, 2)
        if zf is not None:                                               # caller fixes the place (same street / plaza for the same location)
            s.zf, s.dirn = float(zf), (dirn or 1)
        n = max(1, min(len(chars), 4))
        s.frac = SHOT[s.shot] * (0.85 if n >= 3 else 1.0)
        d0 = F * CHAR_H / (H * s.frac)
        s.d0 = d0
        u = _clamp(t / max(dur, 0.1))
        e = _ease(u)
        d, th, lat, yaw_off, roll, ph, eye = d0, 0.0, 0.0, 0.0, 0.0, 0.0, EYE[s.shot]
        seed = (key % 7) * 1.3
        c = cam_name or "float"
        if c == "push_in":
            d *= 1.0 - 0.30 * e
        elif c == "pull_out":
            d *= 0.72 + 0.28 * e
            th = 0.10 * (e - 0.5)
        elif c in ("pan_left", "pan_right"):
            sg = 1 if c == "pan_left" else -1
            th = sg * 0.30 * (e - 0.5)
            lat = -sg * 1.3 * (e - 0.5)
        elif c == "orbit":
            th = 0.30 * math.sin((u - 0.5) * math.pi)
            d *= 0.94 + 0.06 * e
        elif c == "steady":                                              # locked-off, very slow push only
            d *= 1.0 - 0.05 * e
        elif c == "handheld":
            th = 0.012 * math.sin(t * 1.1 + seed)
            lat = 0.03 * math.sin(t * 1.7 + seed)
            ph = 0.004 * math.sin(t * 1.9 + seed * 2)
            d *= 0.97 + 0.04 * e
        elif c == "crash_in":
            d *= 1.0 - 0.38 * _eo(t / 0.40) - 0.03 * u
        elif c == "punch_out":
            d *= 0.66 + 0.34 * _eo(t / 0.55)
        elif c == "tilt_up":
            ph, eye = 0.12 * (e - 0.5), eye - 0.35 * (e - 0.5)
        elif c == "tilt_down":
            ph, eye = -0.12 * (e - 0.5), eye + 0.35 * (e - 0.5)
        else:
            lat = 0.18 * math.sin(t * 0.8 + seed)
            d *= 1.0 + 0.02 * math.sin(t * 0.9 + seed)
            th = 0.03 * math.sin(t * 0.5 + seed)
        for b in beats or []:
            dt = t - b
            if dt >= 0:
                k = math.exp(-dt / 0.16)
                d *= 1 - 0.035 * k
                roll += (1 if int(b * 10) % 2 else -1) * 0.9 * k
        if shake:                                                        # ONE short decaying hit at the impact moment (amp, t_impact) - never constant jitter
            amp, t0 = shake if isinstance(shake, (tuple, list)) else (1.0, 0.0)
            dt = t - t0
            if 0 <= dt < 0.55:
                k = math.exp(-dt * 7.5) * min(1.0, dt / 0.03) * amp
                lat += 0.035 * math.sin(dt * 46) * k
                ph += 0.008 * math.sin(dt * 39) * k
        th += yaw0
        d = max(d, 0.9)
        s.yawb = 0.0 if s.dirn > 0 else math.pi
        yawc = s.yawb + th
        s.pos = np.array([-d * math.sin(yawc) + lat * math.cos(yawc), eye, s.zf - d * math.cos(yawc) - lat * math.sin(yawc)])
        a = math.atan2(-eye, d)
        ee = math.atan((H / 2 - YF[s.shot] * H) / F)
        s.pitch = a - ee + ph
        yaw = yawc + yaw_off
        sy, cy, sp, cp = math.sin(yaw), math.cos(yaw), math.sin(s.pitch), math.cos(s.pitch)
        s.yaw = yaw
        s.M = np.stack([np.array([cy, 0, -sy]), np.array([-sy * sp, cp, -cy * sp]), np.array([sy * cp, sp, cy * cp])])
        s.roll = roll
        s.eye = eye
        s.shadow = None

    def blend(s, prev_bg, k):
        """Ease colours and light from the previous palette into this one (textures stay those of the target)."""
        a, b = PAL.get(prev_bg), s.pal
        if a is None or a is b or k >= 1:
            return
        mix = dict(b)
        for key in ("top", "bot", "fog", "fogd", "amb", "sunc", "sun_el", "sun_az", "sh", "cloud", "L"):
            v = np.array(a[key], np.float64) * (1 - k) + np.array(b[key], np.float64) * k
            mix[key] = v if key == "L" else (float(v) if v.ndim == 0 else tuple(v.tolist()))
        mix["hill"] = tuple(tuple((np.array(x) * (1 - k) + np.array(y) * k).tolist()) for x, y in zip(a["hill"], b["hill"]))
        mix["lamp_k"] = (1 - k) * bool(a["lamps"]) + k * bool(b["lamps"])
        s.pal = mix

    def cam(s, P):
        return (np.atleast_2d(np.asarray(P, float)) - s.pos) @ s.M.T

    def proj(s, P):
        pc = s.cam(P)
        z = np.maximum(pc[:, 2:3], 1e-4)
        return np.hstack([W / 2 + F * pc[:, 0:1] / z, H / 2 - F * pc[:, 1:2] / z]), pc[:, 2]

    def local_to_world(s, lx, lz):
        c, sn = math.cos(s.yawb), math.sin(s.yawb)
        return lx * c + lz * sn, s.zf - lx * sn + lz * c

    def place(s, ch, u=0.0, spring=1.0):
        zc = _clamp(float(ch.get("z", 0.5)))
        x = float(ch.get("x", 0.0))
        lx = x * 0.36 * W * s.d0 / F
        lz = (0.5 - zc) * 1.3
        act = ch.get("action")
        if act in ("walk", "run") and ch.get("move"):
            lx += (u - 0.5) * 0.3 * W * s.d0 / F * float(ch["move"])
        wx, wz = s.local_to_world(lx, lz)
        return wx, wz

    def screen(s, wx, wz, hk=1.0, spring=1.0, wy=0.0):
        pc = s.cam([wx, wy, wz])[0]
        z = max(pc[2], 0.05)
        cx, fy = W / 2 + F * pc[0] / z, H / 2 - F * pc[1] / z
        return cx, fy, F * CHAR_H * hk * spring / z, pc[2]

    def light(s, n):
        d = max(0.0, float(np.dot(n, s.pal["L"])))
        return np.array(s.pal["amb"]) + np.array(s.pal["sunc"]) * d

    def fogf(s, dist):
        a, b = s.pal["fogd"]
        return _clamp((dist - a) / (b - a)) ** 1.35


# ============================================================================================ primitives
def _quad(img, rig, tex, P4, uv, dist, mult):
    pc = rig.cam(P4)
    z = pc[:, 2]
    if (z < NEAR).any():
        return
    xy = np.stack([W / 2 + F * pc[:, 0] / z, H / 2 - F * pc[:, 1] / z], 1)
    x0, y0 = int(math.floor(xy[:, 0].min())), int(math.floor(xy[:, 1].min()))
    x1, y1 = int(math.ceil(xy[:, 0].max())), int(math.ceil(xy[:, 1].max()))
    if x1 <= 0 or y1 <= 0 or x0 >= W or y0 >= H or x1 - x0 < 1 or y1 - y0 < 1:
        return
    if (x1 - x0) > W * 5 or (y1 - y0) > H * 5:
        return
    cx0, cy0, cx1, cy1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
    u0, u1, v0, v1 = uv
    wpx = max(np.linalg.norm(xy[1] - xy[0]), np.linalg.norm(xy[2] - xy[3]), 1.0)
    hpx = max(np.linalg.norm(xy[3] - xy[0]), np.linalg.norm(xy[2] - xy[1]), 1.0)
    ratio = max((u1 - u0) * tex.w / wpx, (v1 - v0) * tex.h / hpx, 1.0)
    lv = int(math.log2(ratio))
    t, em = tex.get(lv)
    th, tw = t.shape[:2]
    src = np.float32([[u0 * tw, v0 * th], [u1 * tw, v0 * th], [u1 * tw, v1 * th], [u0 * tw, v1 * th]])
    ctr = xy.mean(0)
    vec = xy - ctr
    nv = np.maximum(np.linalg.norm(vec, axis=1, keepdims=True), 1e-3)
    dst = (xy + vec / nv * 0.8 - [cx0, cy0]).astype(np.float32)
    Mx = cv2.getPerspectiveTransform(src, dst)
    bw, bh = cx1 - cx0, cy1 - cy0
    warped = cv2.warpPerspective(t, Mx, (bw, bh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    mask = np.zeros((bh, bw), np.uint8)
    cv2.fillConvexPoly(mask, np.round(dst).astype(np.int32), 255)
    f = rig.fogf(dist)
    a = np.asarray(mult) * (1 - f)
    fog = np.array(rig.pal["fog"], np.float32) * f
    ar = np.arange(256, dtype=np.float32)[:, None]
    lut = np.clip(ar * a[None, :] + fog[None, :], 0, 255).astype(np.uint8).reshape(256, 1, 3)
    out = cv2.LUT(warped, lut)
    if em is not None:
        ew = cv2.warpPerspective(em, Mx, (bw, bh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        elut = np.clip(ar * (1 - f), 0, 255).astype(np.uint8).repeat(3, 1).reshape(256, 1, 3)
        out = cv2.add(out, cv2.LUT(ew, elut))
    roi = img[cy0:cy1, cx0:cx1]
    np.copyto(roi, out, where=mask[..., None] > 0)


def _face(img, rig, tex, P, n, cull=True):
    P = np.asarray(P, float)
    ctr = P.mean(0)
    if cull and float(np.dot(n, rig.pos - ctr)) <= 0:
        return
    pc = rig.cam(P)
    if (pc[:, 2] < NEAR).all():
        return
    mn = float(pc[:, 2].min())
    mult = rig.light(n)
    if mn >= 1.6:
        _quad(img, rig, tex, P, (0, 1, 0, 1), float(np.linalg.norm(rig.pos - ctr)), mult)
        return
    g = int(min(8, max(2, 6.0 / max(mn, 0.35))))
    TL, TR, BR, BL = P

    def at(u, v):
        top = TL + (TR - TL) * u
        bot = BL + (BR - BL) * u
        return top + (bot - top) * v
    for i in range(g):
        for j in range(g):
            ua, ub, va, vb = i / g, (i + 1) / g, j / g, (j + 1) / g
            Q = np.array([at(ua, va), at(ub, va), at(ub, vb), at(ua, vb)])
            _quad(img, rig, tex, Q, (ua, ub, va, vb), float(np.linalg.norm(rig.pos - Q.mean(0))), mult)


def _box_faces(x0, x1, y0, y1, z0, z1):
    return {
        "+x": ([(x1, y1, z0), (x1, y1, z1), (x1, y0, z1), (x1, y0, z0)], (1, 0, 0)),
        "-x": ([(x0, y1, z1), (x0, y1, z0), (x0, y0, z0), (x0, y0, z1)], (-1, 0, 0)),
        "-z": ([(x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0)], (0, 0, -1)),
        "+z": ([(x1, y1, z1), (x0, y1, z1), (x0, y0, z1), (x1, y0, z1)], (0, 0, 1)),
        "+y": ([(x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0)], (0, 1, 0)),
    }


def _sprite(img, rig, spr, wx, wz, hm, dist_override=None, sway=0.0, flip=False, tint=1.0, wy=0.0):
    pc = rig.cam([wx, wy, wz])[0]
    z = pc[2]
    if z < NEAR * 2:
        return None
    sx, sy = W / 2 + F * pc[0] / z, H / 2 - F * pc[1] / z
    hp = F * hm / z
    wp = hp * spr.w / spr.h
    if hp < 3 or sx + wp / 2 < 0 or sx - wp / 2 > W or sy < 0 or sy - hp > H:
        return None
    wi, hi = max(2, int(wp)), max(2, int(hp))
    if wi * hi > W * H * 4:
        return None
    interp = cv2.INTER_AREA if wi < spr.w else cv2.INTER_LINEAR
    rgb = cv2.resize(spr.rgb, (wi, hi), interpolation=interp)
    al = cv2.resize(spr.a, (wi, hi), interpolation=interp)
    if flip:
        rgb, al = rgb[:, ::-1], al[:, ::-1]
    if sway:
        off = sway * wi
        Mx = np.float32([[1, -off / hi, off * 0.5], [0, 1, 0]])
        rgb = cv2.warpAffine(np.ascontiguousarray(rgb), Mx, (wi, hi), flags=cv2.INTER_LINEAR)
        al = cv2.warpAffine(np.ascontiguousarray(al), Mx, (wi, hi), flags=cv2.INTER_LINEAR)
    x0, y0 = int(sx - wi / 2), int(sy - hi)
    cx0, cy0, cx1, cy1 = max(x0, 0), max(y0, 0), min(x0 + wi, W), min(y0 + hi, H)
    if cx1 <= cx0 or cy1 <= cy0:
        return None
    rgb = rgb[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0].astype(np.float32)
    a = al[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0].astype(np.float32)[..., None] / 255.0
    dist = dist_override if dist_override is not None else float(np.linalg.norm(rig.pos - [wx, wy, wz]))
    f = rig.fogf(dist)
    mult = np.array(rig.pal["amb"]) * 0.9 + np.array(rig.pal["sunc"]) * 0.35
    col = rgb * (mult * (1 - f) * tint) + np.array(rig.pal["fog"], np.float32) * f
    roi = img[cy0:cy1, cx0:cx1]
    roi[:] = np.clip(roi * (1 - a) + col * a, 0, 255).astype(np.uint8)
    return sx, sy, hp, wp


def _glow(img, x, y, r, col, gain):
    r = max(2.0, r)
    x0, y0, x1, y1 = int(max(0, x - r)), int(max(0, y - r)), int(min(W, x + r)), int(min(H, y + r))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    g = np.exp(-(((xx - x) ** 2 + (yy - y) ** 2) / (r * r)) * 3.0)[..., None] * gain
    roi = img[y0:y1, x0:x1].astype(np.float32)
    roi += g * np.array(col, np.float32)
    img[y0:y1, x0:x1] = np.clip(roi, 0, 255).astype(np.uint8)


# ============================================================================================ sky + hills
def _dir_px(rig, az, el):
    v = np.array([math.cos(el) * math.sin(az), math.sin(el), math.cos(el) * math.cos(az)])
    pc = rig.M @ v
    if pc[2] < 0.05:
        return None
    return W / 2 + F * pc[0] / pc[2], H / 2 - F * pc[1] / pc[2]


def _sky(img, rig, t, lib):
    pal = rig.pal
    yh = H / 2 + F * math.tan(rig.pitch)
    rows = np.arange(H, dtype=np.float32)
    el = np.arctan((yh - rows) / F)
    g = (np.clip(el / 0.95, 0, 1) ** 0.7)[:, None]
    col = np.array(pal["bot"], np.float32)[None] * (1 - g) + np.array(pal["top"], np.float32)[None] * g
    img[:] = np.clip(col, 0, 255).astype(np.uint8)[:, None, :]
    if pal.get("stars"):
        rr = random.Random(11)
        for i in range(130):
            az, e = rr.uniform(-3.14, 3.14), rr.uniform(0.04, 1.2)
            p = _dir_px(rig, az, e)
            if p and 0 <= p[0] < W and 0 <= p[1] < yh - 4:
                k = 0.55 + 0.45 * math.sin(t * rr.uniform(1.5, 4) + i)
                c = int(150 + 105 * k)
                cv2.circle(img, (int(p[0]), int(p[1])), 1 if i % 4 else 2, (c, c, min(255, c + 20)), -1, cv2.LINE_AA)
    sun = pal.get("sun")
    p = _dir_px(rig, pal["sun_az"], pal["sun_el"])
    if sun and p:
        _glow(img, p[0], p[1], F * 0.55, sun, 0.55)
        _glow(img, p[0], p[1], F * 0.14, (255, 240, 200), 0.9)
        cv2.circle(img, (int(p[0]), int(p[1])), int(F * 0.05), (255, 250, 230), -1, cv2.LINE_AA)
    p = _dir_px(rig, 0.16, 0.24) if pal.get("moon") else None          # full moon low enough to stay in frame
    if pal.get("moon") and p:
        _glow(img, p[0], p[1], F * 0.42, (140, 150, 230), 0.5)
        cv2.circle(img, (int(p[0]), int(p[1])), int(F * 0.075), (236, 238, 250), -1, cv2.LINE_AA)
        for dx, dy, rr_ in ((-0.02, -0.01, 0.014), (0.025, 0.018, 0.011), (0.0, 0.03, 0.008)):
            cv2.circle(img, (int(p[0] + F * dx), int(p[1] + F * dy)), int(F * rr_), (206, 208, 228), -1, cv2.LINE_AA)
    cl = lib["clouds"]
    for i in range(7):
        az = (i * 0.95 + t * 0.006 * (1 + i % 3) + 0.4) % 6.283 - 3.14
        q = _dir_px(rig, az, 0.20 + 0.11 * (i % 3))
        if not q:
            continue
        sp = cl[i % 3]
        wpx = F * (0.55 + 0.18 * (i % 3))
        hpx = wpx * sp.h / sp.w
        wi, hi = int(wpx), int(hpx)
        x0, y0 = int(q[0] - wi / 2), int(q[1] - hi / 2)
        if wi < 8 or x0 + wi < 0 or x0 > W or y0 + hi < 0 or y0 > yh:
            continue
        a = cv2.resize(sp.a, (wi, hi), interpolation=cv2.INTER_LINEAR)
        cx0, cy0, cx1, cy1 = max(x0, 0), max(y0, 0), min(x0 + wi, W), min(y0 + hi, int(yh))
        if cx1 <= cx0 or cy1 <= cy0:
            continue
        a = a[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0].astype(np.float32)[..., None] / 255.0 * (0.55 if pal.get("stars") else 0.8)
        roi = img[cy0:cy1, cx0:cx1].astype(np.float32)
        img[cy0:cy1, cx0:cx1] = np.clip(roi * (1 - a) + np.array(pal["cloud"], np.float32) * a, 0, 255).astype(np.uint8)
    if not pal.get("stars"):                                              # parinde
        for i in range(5):
            az = (0.3 + i * 0.22 + t * 0.03) % 6.283 - 3.14
            q = _dir_px(rig, az, 0.16 + 0.03 * math.sin(t * 0.6 + i))
            if q and 0 <= q[0] < W and q[1] < yh:
                fl = 5 * math.sin(t * 9 + i * 2)
                s_ = F * 0.012
                cv2.polylines(img, [np.int32([[q[0] - 2 * s_, q[1] - fl], [q[0], q[1]], [q[0] + 2 * s_, q[1] - fl]])], False, (36, 34, 44), 2, cv2.LINE_AA)
    xs = np.arange(0, W + 8, 8, dtype=np.float32)
    for layer, (e0, amp) in enumerate(((0.075, 0.055), (0.035, 0.03))):
        rx = (xs - W / 2) / F
        dvec = rig.M[2][None, :] + rx[:, None] * rig.M[0][None, :]
        az = np.arctan2(dvec[:, 0], dvec[:, 2])
        e = e0 + amp * (0.5 + 0.35 * np.sin(az * 2.3 + 1.1 + layer) + 0.15 * np.sin(az * 6.1 + 0.3 * layer))
        ys = yh - F * np.tan(e)
        poly = np.concatenate([np.stack([xs, ys], 1), [[W + 8, yh + 3], [0, yh + 3]]]).astype(np.int32)
        c = pal["hill"][layer]
        fogc = np.array(pal["fog"], np.float32)
        c = tuple(int(v) for v in (np.array(c, np.float32) * 0.8 + fogc * 0.2 * (1 - layer)))
        cv2.fillPoly(img, [poly], c, cv2.LINE_AA)
    return yh


# ============================================================================================ ground
def _ground(img, rig, t, lib, shmask, lamps_on):
    pal = rig.pal
    yh = H / 2 + F * math.tan(rig.pitch)
    y0 = int(max(0, math.floor(yh) + 1))
    Y0 = (y0 // 2) * 2
    if Y0 >= H - 2:
        return
    n = (H - Y0) // 2
    vs = (np.arange(n) * 2 + Y0 + 1.0).astype(np.float32)
    us = (np.arange(W // 2) * 2 + 1.0).astype(np.float32)
    uu, vv = np.meshgrid(us, vs)
    rx, ry = (uu - W / 2) / F, -(vv - H / 2) / F
    M = rig.M
    dy = M[2, 1] + rx * M[0, 1] + ry * M[1, 1]
    dx = M[2, 0] + rx * M[0, 0] + ry * M[1, 0]
    dz = M[2, 2] + rx * M[0, 2] + ry * M[1, 2]
    s_ = np.minimum(-rig.pos[1] / np.minimum(dy, -1e-4), 400.0)
    wx = rig.pos[0] + s_ * dx
    wz = rig.pos[2] + s_ * dz
    R = H - Y0
    wxF = cv2.resize(wx.astype(np.float32), (W, R), interpolation=cv2.INTER_LINEAR)
    wzF = cv2.resize(wz.astype(np.float32), (W, R), interpolation=cv2.INTER_LINEAR)
    sF = cv2.resize(s_.astype(np.float32), (W, R), interpolation=cv2.INTER_LINEAR)
    ax = np.abs(wxF)
    plaza = (np.abs(wzF - PLAZA_Z) < PLAZA_R) & (ax < 17)
    road = (ax < 4.0) & ~plaza
    curb = (ax >= 4.0) & (ax < 4.2) & ~plaza
    walk = (ax >= 4.2) & (ax < 6.3) & ~plaza
    grass = ~(road | curb | walk | plaza)
    col = np.zeros((R, W, 3), np.float32)

    def samp(name, size, mask):
        if not mask.any():
            return
        tile = lib[name]
        nn = tile.shape[0] - 2
        mu = (np.mod(wxF / size, 1.0) * nn).astype(np.float32)
        mv = (np.mod(wzF / size, 1.0) * nn).astype(np.float32)
        c = cv2.remap(tile, mu, mv, cv2.INTER_LINEAR).astype(np.float32)
        np.copyto(col, c, where=mask[..., None])
    samp("asphalt", 2.5, road)
    samp("paver", 1.1, curb | walk)
    samp("grass", 3.0, grass)
    samp("cobble", 0.8, plaza)
    col[curb] *= 1.22
    mz = np.mod(wzF, 8.0)
    dash = road & (ax < 0.09) & (mz < 4.2)
    edge = road & (ax > 3.55) & (ax < 3.68)
    cw = road & (ax < 3.6) & (np.mod(wzF, 70.0) > 12) & (np.mod(wzF, 70.0) < 14.6) & (np.mod(wxF, 0.9) < 0.45)
    np.copyto(col, np.float32([236, 206, 84]), where=dash[..., None])
    np.copyto(col, np.float32([224, 224, 224]), where=(edge | cw)[..., None])
    wf = np.clip((sF - 7.0) / 18.0, 0, 1)[..., None]                                   # door ka detail -> average
    small = cv2.resize(col, (max(2, W // 8), max(2, R // 8)), interpolation=cv2.INTER_AREA)
    col = col * (1 - wf) + cv2.resize(small, (W, R), interpolation=cv2.INTER_LINEAR) * wf
    col *= rig.light(np.array([0, 1.0, 0]))[None, None, :]
    if shmask is not None:
        col *= (1 - shmask[Y0:H][..., None] * pal["sh"])
    if lamps_on:
        for lm in lamps_on:
            pc0, zc0 = rig.proj([[lm["x"], 0, lm["z"]]])
            if zc0[0] < 1.0 or zc0[0] > 60:
                continue
            ra = F * 3.2 / zc0[0]
            pz, zz = rig.proj([[lm["x"], 0, lm["z"] - 3.2], [lm["x"], 0, lm["z"] + 3.2]])
            if (zz < NEAR).any():
                continue
            rya = max(4.0, abs(pz[0, 1] - pz[1, 1]) / 2)
            cx_, cy_ = pc0[0]
            bx0, by0, bx1, by1 = int(max(0, cx_ - ra)), int(max(Y0, cy_ - rya)), int(min(W, cx_ + ra)), int(min(H, cy_ + rya))
            if bx1 <= bx0 or by1 <= by0:
                continue
            yy, xx = np.mgrid[by0:by1, bx0:bx1].astype(np.float32)
            gg = np.exp(-(((xx - cx_) / ra) ** 2 + ((yy - cy_) / rya) ** 2) * 2.2)[..., None] * 95.0 * (0.92 + 0.08 * math.sin(t * 9 + lm["z"]))
            col[by0 - Y0:by1 - Y0, bx0:bx1] += gg * np.float32([1.0, 0.82, 0.5])
    f = np.clip((sF - pal["fogd"][0]) / (pal["fogd"][1] - pal["fogd"][0]), 0, 1)[..., None] ** 1.35
    col = col * (1 - f) + np.array(pal["fog"], np.float32) * f
    img[Y0:H] = np.clip(col, 0, 255).astype(np.uint8)


def _shadow_layer(rig, w, units_vis, trees_vis, cars_vis):
    pal = rig.pal
    lay = np.zeros((H // 4, W // 4), np.uint8)
    Lh = np.array([pal["L"][0], pal["L"][2]])
    nl = np.linalg.norm(Lh)
    if nl < 1e-3:
        return None
    sdir = -Lh / nl
    ln = min(1.0 / max(math.tan(pal["sun_el"]), 0.12), 9.0)

    def fill(pts3):
        xy, z = rig.proj(pts3)
        if (z < NEAR).any():
            return
        hull = cv2.convexHull(np.round(xy / 4.0).astype(np.int32))
        cv2.fillConvexPoly(lay, hull, 255)
    for u in units_vis:
        a = [(u["x0"], 0, u["z0"]), (u["x1"], 0, u["z0"]), (u["x1"], 0, u["z1"]), (u["x0"], 0, u["z1"])]
        k = min(u["h"] * ln * 0.45, 11.0)
        fill(a + [(x + sdir[0] * k, 0, z + sdir[1] * k) for x, _, z in a])
    for sp in trees_vis:
        r_ = 1.5
        k = sp["h"] * 0.25 * ln
        pts = []
        for i in range(10):
            ang = i * 0.628
            pts.append((sp["x"] + math.cos(ang) * r_ + sdir[0] * k, 0, sp["z"] + math.sin(ang) * r_ + sdir[1] * k))
            pts.append((sp["x"] + math.cos(ang) * 0.5, 0, sp["z"] + math.sin(ang) * 0.5))
        fill(pts)
    for c in cars_vis:
        x, z = c["x"], c["z"]
        a = [(x - 1.0, 0, z - 2.2), (x + 1.0, 0, z - 2.2), (x + 1.0, 0, z + 2.2), (x - 1.0, 0, z + 2.2)]
        fill(a + [(px + sdir[0] * 0.9, 0, pz + sdir[1] * 0.9) for px, _, pz in a])
    lay = cv2.GaussianBlur(lay, (0, 0), 1.6)
    return cv2.resize(lay, (W, H), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255.0


# ============================================================================================ drawing of objects
def _draw_unit(img, rig, u, lib):
    ent, side = u["ent"], u["side"]
    x0, x1, z0, z1, h = u["x0"], u["x1"], u["z0"], u["z1"], u["h"]
    fc = _box_faces(x0, x1, 0.0, h, z0, z1)
    fkey = "+x" if side < 0 else "-x"
    pts, n = fc[fkey]
    _face(img, rig, ent["front"], pts, n)
    for key in ("-z", "+z"):
        pts, n = fc[key]
        _face(img, rig, ent["side"], pts, n)
    if u["kind"] == "house":
        rise, xe, xm = u["rise"], u["xf"], (u["xf"] + u["xb"]) / 2
        sx = -side
        TLp = [(xm, h + rise, z0), (xm, h + rise, z1), (xe, h, z1), (xe, h, z0)]
        nrm = np.array([sx * rise, abs(u["xb"] - u["xf"]) / 2, 0.0])
        nrm /= np.linalg.norm(nrm)
        _face(img, rig, ent["roof"], TLp, nrm)
        tri_col = np.array(ent["wall"], np.float32)
        for zz, nz in ((z0, -1), (z1, 1)):
            if nz * (rig.pos[2] - zz) <= 0:
                continue
            pts3 = [(u["xf"], h, zz), (u["xb"], h, zz), (xm, h + rise, zz)]
            xy, zc = rig.proj(pts3)
            if (zc < NEAR).any():
                continue
            m = rig.light(np.array([0, 0, nz]))
            f = rig.fogf(float(np.linalg.norm(rig.pos - np.array([xm, h, zz]))))
            c = np.clip(tri_col * m * (1 - f) + np.array(rig.pal["fog"], np.float32) * f, 0, 255)
            cv2.fillConvexPoly(img, np.round(xy).astype(np.int32), tuple(int(v) for v in c), cv2.LINE_AA)


def _draw_car(img, rig, c, lib, t_extra=0.0):
    cs = lib["cars"][c["v"] % len(lib["cars"])]
    x, z, hd = c["x"], c["z"], c["head"]
    zl, zh = z - 2.1, z + 2.1
    fr, rr_ = ("+z", "-z") if hd > 0 else ("-z", "+z")
    parts = (((x - 0.9, x + 0.9, 0.08, 0.98, zl, zh), dict(side=cs["side"], front=cs["front"], rear=cs["rear"], top=cs["top"])),
             ((x - 0.8, x + 0.8, 0.98, 1.5, z - (0.2 if hd > 0 else -0.2) - 1.0, z - (0.2 if hd > 0 else -0.2) + 1.0), dict(side=cs["cab"], front=cs["cabf"], rear=cs["cabr"], top=cs["top"])))
    for (bx0, bx1, by0, by1, bz0, bz1), tx in parts:
        fcs = _box_faces(bx0, bx1, by0, by1, bz0, bz1)
        for key, (pts, nrm) in fcs.items():
            if key in ("+x", "-x"):
                tex = tx["side"]
                P = pts if hd > 0 else [pts[1], pts[0], pts[3], pts[2]]
                if key == "-x":
                    P = pts if hd > 0 else [pts[1], pts[0], pts[3], pts[2]]
            elif key == fr:
                tex = tx["front"]
                P = pts
            elif key == rr_:
                tex = tx["rear"]
                P = pts
            else:
                tex = tx["top"]
                P = pts
            _face(img, rig, tex, P, nrm)


def _draw_bench(img, rig, c, lib):
    x, z = c["x"], c["z"]
    for (bx0, bx1, by0, by1, bz0, bz1) in ((x - 0.3, x + 0.3, 0.42, 0.48, z - 0.9, z + 0.9), (x - 0.34 * (1 if x < 0 else -1) - 0.05, x - 0.34 * (1 if x < 0 else -1) + 0.05, 0.48, 0.95, z - 0.9, z + 0.9)):
        for key, (pts, nrm) in _box_faces(bx0, bx1, by0, by1, bz0, bz1).items():
            _face(img, rig, lib["bench"], pts, nrm)


def _fountain(img, rig, t, lib):
    cx, cz = 0.0, PLAZA_Z
    N = 14
    stone = lib["stone"]

    def ring(r, y0, y1):
        for i in range(N):
            a0, a1 = i / N * 6.2832, (i + 1) / N * 6.2832
            p0, p1 = (cx + r * math.cos(a0), cz + r * math.sin(a0)), (cx + r * math.cos(a1), cz + r * math.sin(a1))
            am = (a0 + a1) / 2
            nrm = (math.cos(am), 0, math.sin(am))
            _face(img, rig, stone, [(p0[0], y1, p0[1]), (p1[0], y1, p1[1]), (p1[0], y0, p1[1]), (p0[0], y0, p0[1])], nrm)

    def water(r, y, col):
        pts = [(cx + r * math.cos(i / 24 * 6.2832), y, cz + r * math.sin(i / 24 * 6.2832)) for i in range(24)]
        xy, z = rig.proj(pts)
        if (z < NEAR).any():
            return None
        cv2.fillPoly(img, [np.round(xy).astype(np.int32)], col, cv2.LINE_AA)
        return xy
    f = rig.fogf(float(np.linalg.norm(rig.pos - np.array([cx, 0, cz]))))
    wc = tuple(int(v) for v in (np.array((70, 150, 210), np.float32) * (1 - f) + np.array(rig.pal["fog"], np.float32) * f))
    ring(3.4, 0.0, 0.7)
    ring(3.5, 0.62, 0.74)
    water(3.3, 0.60, wc)
    for k in range(4):                                                   # lehren
        rr_ = 0.6 + ((t * 0.5 + k * 0.25) % 1.0) * 2.6
        pts = [(cx + rr_ * math.cos(i / 20 * 6.2832), 0.61, cz + rr_ * math.sin(i / 20 * 6.2832)) for i in range(20)]
        xy, z = rig.proj(pts)
        if (z >= NEAR).all():
            cv2.polylines(img, [np.round(xy).astype(np.int32)], True, (200, 232, 250), 1, cv2.LINE_AA)
    ring(0.5, 0.0, 1.6)
    ring(1.3, 1.5, 1.8)
    water(1.2, 1.78, wc)
    for k in range(12):                                                  # fuwara
        ang = k / 12 * 6.2832
        pts = []
        for j in range(14):
            s_ = j / 13.0
            r_ = 2.7 * s_
            y = 1.8 + 1.6 * 4 * s_ * (1 - s_) * (1.0 if s_ < 0.5 else 1.0) - 1.2 * s_
            pts.append((cx + r_ * math.cos(ang), max(0.62, y), cz + r_ * math.sin(ang)))
        xy, z = rig.proj(pts)
        if (z >= NEAR).all():
            cv2.polylines(img, [np.round(xy).astype(np.int32)], False, (225, 242, 252), max(1, int(F * 0.004 / max(z.mean() / 10, 1))), cv2.LINE_AA)
            ph = (t * 0.9 + k / 12.0) % 1.0
            q = xy[int(ph * 13)]
            cv2.circle(img, (int(q[0]), int(q[1])), 2, (255, 255, 255), -1, cv2.LINE_AA)


# ============================================================================================ NPC + traffic
def _npcs(rig, mode, t):
    from toon import roblox as RB
    names = list(RB.NPCS)
    out = []
    if mode == "none":
        return out
    rr = random.Random(int(rig.zf * 10))
    cnt = 3 if rig.shot == "close" else 8
    for i in range(cnt):
        side = 1 if i % 2 else -1
        lane = side * rr.choice((4.8, 5.4, 5.9))
        z0 = rr.uniform(3.5, 32.0)
        who = names[(i + int(rig.zf)) % len(names)]
        ph = i * 1.9 + 0.7
        sp = rr.choice((-1, 1)) * rr.uniform(0.9, 1.4)
        act, expr, back = "idle", "smile", False
        lz = z0
        if mode == "ambient":
            if i % 3 != 2:
                act = "walk"
                lz = 2.5 + ((z0 - 2.5 + sp * t) % 36.0)
                back = sp > 0
        elif mode == "gawk":
            act, expr = "gawk", "shock"
        elif mode == "gasp":
            act, expr = "scared", "shock"
        elif mode == "cheer":
            act = "cheer"
        elif mode == "panic":
            act, expr = "panic", "shock"
            lane += math.sin(t * 9 + ph) * 0.05
        elif mode == "run":
            act, expr, back = "run", "shock", True
            lz = z0 + 4.8 * t
        wx, wz = rig.local_to_world(0, 0)
        wz = rig.zf + rig.dirn * lz
        wx = lane
        out.append(dict(x=wx, z=wz, who=who, act=act, expr=expr, back=back, ph=ph, h=0.93 + 0.05 * (i % 3)))
    return out


def _traffic(rig, t):
    cars = []
    seed = int(rig.zf)
    for i in range(2):
        lane = 1.9 * rig.dirn if i == 0 else -1.9 * rig.dirn
        away = i == 0
        zl = 11.0 + 9.0 * i + 7.5 * t if away else 11.0 + 30.0 + 7.5 * t + 14.0
        if not away:
            zl = 60.0 - ((7.5 * t + 6 * i) % 52.0) + 6.0                     # paas aati hui gaadi
            if zl < 13.0:
                continue
        cars.append(dict(k="car", x=lane, z=rig.zf + rig.dirn * zl, head=(rig.dirn if away else -rig.dirn), v=(seed + i * 2) % 6, moving=True))
    return cars


# ============================================================================================ main draw
def draw(base, rig, t, actors, crowd="ambient", pre_hook=None):
    """base: RGB uint8 (H,W,3) par poori 3D duniya + actors (characters / NPC) draw karta hai. -> screen lights."""
    from toon import roblox as RB
    bg = rig.bg
    lib = _lib(bg)
    world = _world(bg)
    pal = rig.pal
    _sky(base, rig, t, lib)
    cp = rig.pos
    maxd = pal["fogd"][1] + 12
    units, sprites, boxes, lamps = [], [], [], []
    for u in world["units"]:
        dxn = max(u["x0"] - cp[0], 0, cp[0] - u["x1"])
        dzn = max(u["z0"] - cp[2], 0, cp[2] - u["z1"])
        if math.hypot(dxn, dzn) < maxd:
            units.append(u)
    for sp in world["sprites"]:
        if math.hypot(sp["x"] - cp[0], sp["z"] - cp[2]) < maxd + 40:
            sprites.append(sp)
    clr = getattr(rig, "clear_r", 0.0)
    for b in world["boxes"]:
        if clr and b["k"] == "car" and abs(b["z"] - rig.zf) < clr:      # no parked car in the shot's own stretch of street (never blocks the subject)
            continue
        if math.hypot(b["x"] - cp[0], b["z"] - cp[2]) < maxd:
            boxes.append(b)
    for lm in world["lamps"]:
        if math.hypot(lm["x"] - cp[0], lm["z"] - cp[2]) < maxd:
            lamps.append(lm)
    moving = _traffic(rig, t) if crowd != "none" and rig.shot != "close" else []
    lamps_on = lamps if pal["lamps"] else []
    near_l = [lm for lm in lamps_on if (lm["z"] - cp[2]) * math.cos(rig.yaw) + (lm["x"] - cp[0]) * math.sin(rig.yaw) > 0]
    shm = _shadow_layer(rig, world, [u for u in units if u["kind"] != "house" or True][:30], [s for s in sprites if s["k"] == "tree"][:24], boxes + moving)
    _ground(base, rig, t, lib, shm, near_l[:12])
    items = []
    for u in units:
        fx, fz = u["xf"], (u["z0"] + u["z1"]) / 2
        items.append((math.hypot(fx - cp[0], fz - cp[2]) + 0.1, "unit", u))
    for sp in sprites:
        items.append((math.hypot(sp["x"] - cp[0], sp["z"] - cp[2]), "spr", sp))
    for b in boxes + moving:
        items.append((math.hypot(b["x"] - cp[0], b["z"] - cp[2]), b["k"], b))
    for lm in lamps:
        items.append((math.hypot(lm["x"] - cp[0], lm["z"] - cp[2]), "lamp", lm))
    if abs(rig.zf - PLAZA_Z) < 45:
        items.append((math.hypot(cp[0], PLAZA_Z - cp[2]), "fountain", None))
    for n in _npcs(rig, crowd, t):
        items.append((math.hypot(n["x"] - cp[0], n["z"] - cp[2]), "npc", n))
    for a in actors:
        items.append((math.hypot(a["wx"] - cp[0], a["wz"] - cp[2]), "actor", a))
    items.sort(key=lambda a: -a[0])
    lights = []
    called = False
    sway_amp = 0.012
    subs = [q for q in getattr(rig, "subjects", []) if q[1] > 0]
    for dist, kind, d in items:
        if subs and kind in ("spr", "lamp", "bench", "car", "fountain"):   # nothing in front of a named person
            q = rig.screen(0.0 if d is None else d["x"], PLAZA_Z if d is None else d["z"], 1.0)
            if any(0 < q[3] < zc - .3 and abs(q[0] - cx) < W * .32 for cx, zc in subs):
                continue
        try:
            if kind == "actor":
                if not called and pre_hook:
                    pre_hook()
                    called = True
                d["fn"]()
            elif kind == "unit":
                _draw_unit(base, rig, d, lib)
            elif kind == "spr":
                if d["k"] == "tree":
                    tr = lib["trees"]
                    spr = tr[d["v"] % len(tr)]
                    _sprite(base, rig, spr, d["x"], d["z"], d["h"], sway=sway_amp * math.sin(t * 1.3 + d["z"] * 0.7))
                elif d["k"] == "bush":
                    _sprite(base, rig, lib["bushes"][d["v"] % len(lib["bushes"])], d["x"], d["z"], d["h"])
                else:
                    _sprite(base, rig, lib["tower"], d["x"], d["z"], d["h"])
            elif kind == "lamp":
                r_ = _sprite(base, rig, lib["lamp"], d["x"], d["z"], 5.0, flip=d["flip"] < 0)
                if r_ and pal["lamps"]:
                    sx, sy, hp, wp = r_
                    hx = sx + (0.875 - 0.5) * wp * (1 if d["flip"] > 0 else -1)
                    lights.append((hx, sy - hp * (1 - 0.075), hp * 0.55, (255, 214, 140), 0.95 * pal.get("lamp_k", 1.0)))
            elif kind == "car":
                if d.get("moving"):
                    _draw_car(base, rig, d, lib)
                    if pal["lamps"]:
                        for sgn in (-1, 1):
                            q, zq = rig.proj([[d["x"] + sgn * 0.6, 0.6, d["z"] + d["head"] * 2.15]])
                            if zq[0] > 1:
                                lights.append((q[0, 0], q[0, 1], F * 0.5 / zq[0], (255, 236, 190) if d["head"] * rig.dirn < 0 else (255, 60, 50), 0.7))
                else:
                    _draw_car(base, rig, d, lib)
            elif kind == "bench":
                _draw_bench(base, rig, d, lib)
            elif kind == "fountain":
                _fountain(base, rig, t, lib)
            elif kind == "npc":
                cx, fy, hh, zc = rig.screen(d["x"], d["z"], d["h"])
                if zc > 0.8 and hh > 14 and -hh < cx < W + hh:
                    RB.draw_avatar(base, cx, fy, hh, d["who"], t + d["ph"], d["act"], d["expr"], 1, "none", "gold", d["ph"], back=d["back"])
        except Exception:
            if not getattr(draw, "_w", False):
                draw._w = True
                import traceback
                traceback.print_exc()
    if pre_hook and not called:
        pre_hook()
    return lights


def enabled(bg):
    return ENABLED and bg in BGS
