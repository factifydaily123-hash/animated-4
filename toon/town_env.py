"""toon/town_env.py - flat-2D TOWN environment (NO 3D): moods, world layout, parallax backdrop, houses/trees/props, weather fx.
Same look as flat2d.py: cream/pastel flat colours + thick dark outline. Camera is a plain 2D pan/zoom (Cam class).
World: x in 'units' (720-px reference). Depth lanes d: 0 = back row (houses), 1 = front of the path. Lane scale LS(d) keeps people
smaller than houses/trees (person ~150 units, house ~250, tree ~215)."""
import math
import random

import cv2
import numpy as np
from PIL import Image, ImageDraw

from toon import flat2d as F
from toon.flat2d import W, H, S, OUT, CREAM, circ, ell, poly, rrect, lerp, clamp, ease, mix

HORZ = (.585, .80)
ZONES = {"home": 360, "street": 640, "fountain": 1150, "square": 1400, "stage": 1620, "shops": 2300, "cart": 2250}


def LS(d): return lerp(.62, 1.0, d)
def GYL(d): return H * lerp(HORZ[0], HORZ[1], d)


class Cam:
    def __init__(s, x=1400, z=1.4, ty=.10, shx=0.0, shy=0.0):
        s.x, s.z, s.ty, s.shx, s.shy = x, z, ty, shx, shy

    def X(s, wx, p=1.0): return W / 2 + (wx - s.x) * s.z * S * p + s.shx
    def Y(s, y): return H * .66 + (y - H * .66) * s.z - s.ty * H + s.shy
    def k(s, ls): return S * s.z * ls


# ------------------------------------------------------------------ moods (lighting shifts)
MOODS = {
    "day": dict(sky=((112, 176, 236), (176, 214, 244), (226, 238, 246)), amb=(1, 1, 1), lit=0., lamp=0., stars=0., sun=(.80, .16, (255, 246, 206), 1.), moon=0., cloud=(255, 255, 255)),
    "golden": dict(sky=((120, 142, 198), (236, 178, 142), (252, 216, 152)), amb=(1.02, .93, .82), lit=.2, lamp=.2, stars=0., sun=(.24, .40, (255, 212, 132), 1.), moon=0., cloud=(255, 206, 170)),
    "dusk": dict(sky=((48, 52, 112), (172, 102, 142), (248, 152, 112)), amb=(.82, .74, .90), lit=.75, lamp=.7, stars=.2, sun=(.70, .43, (255, 150, 100), 1.), moon=0., cloud=(214, 130, 150)),
    "night": dict(sky=((8, 10, 34), (24, 28, 70), (42, 48, 100)), amb=(.48, .54, .84), lit=.9, lamp=1., stars=1., sun=(.5, .3, (255, 255, 255), 0.), moon=1., cloud=(60, 66, 122)),
    "gloomy": dict(sky=((104, 112, 128), (150, 158, 170), (182, 188, 196)), amb=(.84, .88, .94), lit=.25, lamp=.25, stars=0., sun=(.5, .3, (255, 255, 255), 0.), moon=0., cloud=(150, 156, 166)),
}


def _li(a, b, k):
    if isinstance(a, (tuple, list)):
        return tuple(_li(x, y, k) for x, y in zip(a, b))
    return a + (b - a) * k


def pal_at(mood, u):
    if isinstance(mood, str):
        return MOODS.get(mood, MOODS["day"])
    a, b = MOODS.get(mood[0], MOODS["day"]), MOODS.get(mood[1], MOODS["day"])
    k = ease(u)
    return {key: _li(a[key], b[key], k) for key in a}


_skyc, _grc = {}, {}


def sky_img(pal):
    key = tuple(int(round(v)) for s in pal["sky"] for v in s)
    if key not in _skyc:
        if len(_skyc) > 80:
            _skyc.clear()
        ys = np.linspace(0, 1, H)
        _skyc[key] = np.stack([np.interp(ys, [0, .55, 1], [pal["sky"][i][c] for i in range(3)]) for c in range(3)], 1).astype(np.uint8)
    img = np.empty((H, W, 3), np.uint8)
    img[:] = _skyc[key][:, None, :]
    return img


def _grass_col():
    if "g" not in _grc:
        ys = np.linspace(0, 1, H)
        a, b = (136, 182, 106), (96, 146, 82)
        _grc["g"] = np.stack([np.interp(ys, [.4, 1], [a[c], b[c]]) for c in range(3)], 1).astype(np.uint8)
    return _grc["g"]


# ------------------------------------------------------------------ small helpers
def glow(img, cx, cy, r, col, a, add=True):
    r = max(2, int(r))
    xa, xb, ya, yb = max(0, int(cx - r)), min(W, int(cx + r)), max(0, int(cy - r)), min(H, int(cy + r))
    if xb <= xa or yb <= ya:
        return
    yy, xx = np.mgrid[ya:yb, xa:xb].astype(np.float32)
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / r
    al = (np.clip(1 - d, 0, 1) ** 2 * a)[..., None]
    roi = img[ya:yb, xa:xb].astype(np.float32)
    roi = roi + np.array(col, np.float32) * al if add else roi * (1 - al) + np.array(col, np.float32) * al
    img[ya:yb, xa:xb] = np.clip(roi, 0, 255).astype(np.uint8)


def shadow(img, x, y, rx, ry, a=.28):
    xa, xb, ya, yb = max(0, int(x - rx - 2)), min(W, int(x + rx + 2)), max(0, int(y - ry - 2)), min(H, int(y + ry + 2))
    if xb <= xa or yb <= ya:
        return
    m = np.zeros((yb - ya, xb - xa), np.uint8)
    cv2.ellipse(m, (int(x - xa), int(y - ya)), (max(1, int(rx)), max(1, int(ry))), 0, 0, 360, 255, -1, cv2.LINE_AA)
    al = (m.astype(np.float32) / 255 * a)[..., None]
    roi = img[ya:yb, xa:xb].astype(np.float32)
    img[ya:yb, xa:xb] = (roi * (1 - al) + np.array((20, 16, 30), np.float32) * al).astype(np.uint8)


_txt = {}


def text_sprite(text, px, fill=(255, 255, 255), stroke=(44, 36, 48), sw=3):
    key = (text, int(px), fill)
    if key not in _txt:
        if len(_txt) > 200:
            _txt.clear()
        f = F.font(max(8, int(px)), True)
        d0 = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
        tw = int(d0.textlength(text, font=f)) + 2 * sw + 8
        th = int(px * 1.5) + 2 * sw + 4
        im = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((tw / 2, th / 2), text, font=f, fill=fill + (255,), anchor="mm", stroke_width=sw, stroke_fill=stroke + (255,))
        _txt[key] = np.asarray(im).copy()
    return _txt[key]


def blit(img, spr, cx, cy, alpha=1.0):
    h, w = spr.shape[:2]
    x0, y0 = int(cx - w / 2), int(cy - h / 2)
    xa, ya, xb, yb = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    if xb <= xa or yb <= ya:
        return
    s = spr[ya - y0:yb - y0, xa - x0:xb - x0]
    a = (s[..., 3:4].astype(np.float32) / 255.0) * alpha
    reg = img[ya:yb, xa:xb].astype(np.float32)
    img[ya:yb, xa:xb] = (reg * (1 - a) + s[..., :3].astype(np.float32) * a).astype(np.uint8)


def limb(img, pts, w, col, ow):
    """Thick outlined limb (polyline + round joints)."""
    p = np.array([(int(x), int(y)) for x, y in pts], np.int32).reshape(-1, 1, 2)
    w = max(2, int(w))
    cv2.polylines(img, [p], False, OUT, w + 2 * ow, cv2.LINE_AA)
    for x, y in pts:
        cv2.circle(img, (int(x), int(y)), int(w / 2 + ow), OUT, -1, cv2.LINE_AA)
    cv2.polylines(img, [p], False, col, w, cv2.LINE_AA)
    for x, y in pts:
        cv2.circle(img, (int(x), int(y)), int(w / 2), col, -1, cv2.LINE_AA)


# ------------------------------------------------------------------ world layout (deterministic)
_WORLD = []
WALLS = [(238, 232, 222), (236, 214, 176), (206, 226, 214), (232, 196, 190), (204, 214, 236), (240, 226, 196)]
ROOFS = [(170, 98, 86), (98, 112, 150), (120, 140, 98), (176, 128, 84), (150, 92, 120)]
AWN = [((214, 70, 64), (250, 244, 232)), ((70, 120, 190), (250, 244, 232)), ((70, 160, 110), (250, 244, 232))]
SHOPS = ["CAFE", "BAKERY", "BOOKS", "FLOWERS", "MARKET", "TOYS"]


def world():
    if _WORLD:
        return _WORLD
    rnd = random.Random(11)
    it = _WORLD
    x, n = 30, 0
    while x < 1000:                                            # residential: houses (back row) + trees + fences + mailboxes
        w = rnd.choice((170, 190, 210))
        it.append(dict(k="house", x=x + w / 2, lane=0., w=w, s=rnd.randint(0, 999), wall=WALLS[n % 6], roof=ROOFS[n % 5]))
        it.append(dict(k="fence", x=x + w / 2, lane=.30, w=w * .9))
        if n % 2 == 0:
            it.append(dict(k="mail", x=x + w * .85, lane=.38))
        x += w + 18
        it.append(dict(k="tree", x=x + 16, lane=rnd.choice((.02, .08)), r=rnd.randint(78, 96), s=rnd.randint(0, 99)))
        x += 52
        n += 1
    for x in (1010, 1180, 1330):                               # square: left shops, clock tower, right shops
        it.append(dict(k="shop", x=x + 80, lane=0., w=150, s=n, name=SHOPS[n % 6])); n += 1
    it.append(dict(k="clock", x=1450, lane=0., w=120))
    for x in (1560, 1720, 1880):
        it.append(dict(k="shop", x=x + 20, lane=0., w=150, s=n, name=SHOPS[n % 6])); n += 1
    x = 1960
    while x < 2960:                                            # shop street
        w = rnd.choice((190, 220, 240))
        it.append(dict(k="shop", x=x + w / 2, lane=0., w=w, s=n, name=SHOPS[n % 6])); n += 1
        x += w + 22
        if n % 3 == 0:
            it.append(dict(k="tree", x=x + 12, lane=.06, r=rnd.randint(70, 84), s=rnd.randint(0, 99)))
            x += 36
    for x in (1030, 1230, 1480, 1700, 1950):
        it.append(dict(k="tree", x=x, lane=.10, r=rnd.randint(66, 80), s=rnd.randint(0, 99)))
    it.append(dict(k="stage", x=1620, lane=.24, w=300))
    it.append(dict(k="fountain", x=1150, lane=.52, w=150))
    for x in (1010, 1330, 1920):
        it.append(dict(k="bench", x=x, lane=.68))
    for x in (120, 520, 920, 1050, 1450, 1850, 2000, 2400, 2800):
        it.append(dict(k="lamp", x=x, lane=.46))
    it.append(dict(k="cart", x=2250, lane=.52))
    it.append(dict(k="bunting", x=1000, lane=.03, x0=1000, x1=1900, h=250))                    # festival flags over the square
    it.append(dict(k="bunting", x=2000, lane=.03, x0=1990, x1=2900, h=235))
    for x, sd in ((1290, 1), (1850, 2)):                                                      # market stalls in the plaza
        it.append(dict(k="stall", x=x, lane=.36, s=sd))
    for x in (1090, 1510, 1790):
        it.append(dict(k="planter", x=x, lane=.44))
    for x in (200, 560, 880):                                                                 # flower planters on the home street too
        it.append(dict(k="planter", x=x, lane=.42))
    for x in (260, 700, 1090, 1790, 2120, 2640):
        it.append(dict(k="bush", x=x, lane=.40, w=46))
    for x in (60, 300, 760, 1260, 1480, 1880, 2160, 2560, 2900):   # foreground silhouettes (slower than ground = parallax)
        it.append(dict(k="fgbush", x=x, lane=1.45, w=90, p=1.22))
    it.sort(key=lambda a: a["lane"])
    return it


# ------------------------------------------------------------------ item drawers
def _lit(it, pal): return ((it["s"] * 37) % 100) / 100.0 < pal["lit"]


def _shade_side(img, x0, y0, x1, y1, ow):
    """Darken the right strip of a wall (cheap form shading)."""
    xa, xb, ya, yb = max(0, int(x0)), min(W, int(x1)), max(0, int(y0)), min(H, int(y1))
    if xb <= xa or yb <= ya:
        return
    roi = img[ya:yb, xa:xb].astype(np.float32)
    img[ya:yb, xa:xb] = (roi * .82 + np.array((30, 24, 60), np.float32) * .18).astype(np.uint8)


def d_house(img, c, it, t, em, pal):
    k = c.k(LS(it["lane"])); sx, gy = c.X(it["x"]), c.Y(GYL(it["lane"]))
    w = it["w"] * k
    if sx + w < -40 or sx - w > W + 40:
        return
    h, ow = w, max(2, int(2 * k))
    x0, x1 = sx - w / 2, sx + w / 2
    shadow(img, sx + w * .14, gy + 3 * k, w * .62, w * .075, .30)                       # contact shadow (sun from the left)
    rrect(img, x1 - .30 * w, gy - h * 1.55, x1 - .17 * w, gy - h * 1.2, 1, (150, 110, 100), ow)
    rrect(img, x0, gy - h, x1, gy, 2, it["wall"], ow)
    rrect(img, x0, gy - h * .2, x1, gy, 2, mix(it["wall"], it["roof"], .45), ow)
    _shade_side(img, x1 - .22 * w, gy - h, x1, gy, ow)                                   # shaded wall side = volume
    poly(img, [(x0 - .08 * w, gy - h), (x1 + .08 * w, gy - h), (x1 - .12 * w, gy - h * 1.40), (x0 + .12 * w, gy - h * 1.40)], it["roof"], ow)
    poly(img, [(x1 + .08 * w, gy - h), (x1 - .12 * w, gy - h * 1.40), (x1 - .30 * w, gy - h * 1.40), (x1 - .18 * w, gy - h)], mix(it["roof"], (40, 30, 60), .25), 0)   # darker roof plane
    rrect(img, sx - .07 * w, gy - h * .52, sx + .07 * w, gy, 2, (120, 84, 70), ow)
    lit = _lit(it, pal)
    for sd in (-1, 1):
        wx = sx + sd * .27 * w
        rect = (wx - .09 * w, gy - h * .84, wx + .09 * w, gy - h * .52)
        rrect(img, *rect, 1, (250, 218, 140) if lit else (150, 196, 232), max(2, int(1.6 * k)))
        cv2.line(img, (int(wx), int(rect[1])), (int(wx), int(rect[3])), OUT, max(1, int(k)), cv2.LINE_AA)
        if lit:
            em.append(("win", rect, pal["lit"]))


def d_shop(img, c, it, t, em, pal):
    k = c.k(LS(it["lane"])); sx, gy = c.X(it["x"]), c.Y(GYL(it["lane"]))
    w = it["w"] * k
    if sx + w < -40 or sx - w > W + 40:
        return
    h, ow = w * .95, max(2, int(2 * k))
    x0, x1 = sx - w / 2, sx + w / 2
    wall = WALLS[(it["s"] + 2) % 6]
    shadow(img, sx + w * .12, gy + 3 * k, w * .60, w * .07, .28)
    rrect(img, x0, gy - h, x1, gy, 2, wall, ow)
    _shade_side(img, x1 - .16 * w, gy - h, x1, gy, ow)
    rrect(img, x0 - .03 * w, gy - h * 1.07, x1 + .03 * w, gy - h * .96, 2, mix(wall, (90, 80, 90), .5), ow)
    a, b = AWN[it["s"] % 3]
    n = 6
    for i in range(n):
        xa, xb = x0 + w * i / n, x0 + w * (i + 1) / n
        poly(img, [(xa, gy - h * .66), (xb, gy - h * .66), (xb + .01 * w, gy - h * .50), (xa - .01 * w, gy - h * .50)], a if i % 2 == 0 else b, max(1, int(1.4 * k)))
    lit = _lit(it, pal) or pal["lit"] > .6
    rect = (x0 + .08 * w, gy - h * .46, x1 - .30 * w, gy - h * .08)
    rrect(img, *rect, 2, (250, 220, 150) if lit else (170, 208, 232), ow)
    rrect(img, x1 - .24 * w, gy - h * .50, x1 - .08 * w, gy, 2, (122, 86, 72), ow)
    if lit:
        em.append(("win", rect, pal["lit"]))
    rrect(img, sx - .30 * w, gy - h * .93, sx + .30 * w, gy - h * .72, 3, (250, 244, 232), max(2, int(1.6 * k)))
    blit(img, text_sprite(it["name"], max(9, int(.095 * w)), (44, 36, 48), (250, 244, 232), 0), sx, gy - h * .825)


def d_tree(img, c, it, t, em, pal):
    k = c.k(LS(it["lane"])); sx, gy = c.X(it["x"]), c.Y(GYL(it["lane"]))
    r = it["r"] * k
    if sx + r * 1.4 < -40 or sx - r * 1.4 > W + 40:
        return
    shadow(img, sx + r * .30, gy + 2 * k, r * .85, r * .15, .30)
    F._tree(img, sx + math.sin(t * .9 + it["s"]) * r * .010, gy - 1.25 * r, r, it["s"])        # gentler sway (was fast = shimmer)


def d_fence(img, c, it, t, em, pal):
    k = c.k(LS(it["lane"])); sx, gy = c.X(it["x"]), c.Y(GYL(it["lane"]))
    w = it["w"] * k
    if sx + w < -20 or sx - w > W + 20:
        return
    ow = max(1, int(1.6 * k))
    cv2.line(img, (int(sx - w / 2), int(gy - 16 * k)), (int(sx + w / 2), int(gy - 16 * k)), OUT, ow + 2, cv2.LINE_AA)
    for i in range(8):
        px = sx - w / 2 + w * i / 7
        rrect(img, px - 3 * k, gy - 26 * k, px + 3 * k, gy, 1, (250, 244, 232), ow)


def d_mail(img, c, it, t, em, pal):
    k = c.k(LS(it["lane"])); sx, gy = c.X(it["x"]), c.Y(GYL(it["lane"]))
    if -30 < sx < W + 30:
        rrect(img, sx - 2 * k, gy - 30 * k, sx + 2 * k, gy, 1, (110, 84, 70), max(1, int(k)))
        rrect(img, sx - 9 * k, gy - 44 * k, sx + 9 * k, gy - 28 * k, 4, (70, 120, 190), max(2, int(1.5 * k)))


def d_bush(img, c, it, t, em, pal, dark=1.0):
    k = c.k(LS(it["lane"])) * (1.0 if "p" not in it else 1.0); sx, gy = c.X(it["x"], it.get("p", 1.0)), c.Y(GYL(it["lane"]))
    w = it["w"] * k
    if sx + w < -40 or sx - w > W + 40:
        return
    col = (int(80 * dark), int(136 * dark), int(72 * dark))
    for dx, r in ((-.5, .5), (0, .66), (.5, .5)):
        circ(img, (sx + dx * w * .5, gy - r * w * .42), r * w * .5, col, max(2, int(2 * k)))


def d_fgbush(img, c, it, t, em, pal):
    d_bush(img, c, it, t, em, pal, .8)


def d_lamp(img, c, it, t, em, pal):
    k = c.k(LS(it["lane"])); sx, gy = c.X(it["x"]), c.Y(GYL(it["lane"]))
    if not -30 < sx < W + 30:
        return
    top = gy - 190 * k
    cv2.line(img, (int(sx), int(gy)), (int(sx), int(top)), OUT, max(3, int(7 * k)), cv2.LINE_AA)
    cv2.line(img, (int(sx), int(gy)), (int(sx), int(top)), (70, 64, 82), max(2, int(4 * k)), cv2.LINE_AA)
    rrect(img, sx - 11 * k, top - 14 * k, sx + 11 * k, top + 4 * k, 3, (250, 226, 150) if pal["lamp"] > .3 else (226, 226, 214), max(2, int(1.6 * k)))
    if pal["lamp"] > .05:
        em.append(("lamp", (sx, top - 4 * k, 120 * k), pal["lamp"]))


def d_bench(img, c, it, t, em, pal):
    k = c.k(LS(it["lane"])); sx, gy = c.X(it["x"]), c.Y(GYL(it["lane"]))
    if not -80 < sx < W + 80:
        return
    ow = max(2, int(1.8 * k))
    rrect(img, sx - 34 * k, gy - 34 * k, sx + 34 * k, gy - 24 * k, 3, (150, 104, 76), ow)
    rrect(img, sx - 34 * k, gy - 22 * k, sx + 34 * k, gy - 13 * k, 3, (176, 124, 90), ow)
    for dx in (-28, 28):
        rrect(img, sx + dx * k - 2 * k, gy - 14 * k, sx + dx * k + 2 * k, gy, 1, (70, 64, 82), ow)


def d_fountain(img, c, it, t, em, pal):
    k = c.k(LS(it["lane"])); sx, gy = c.X(it["x"]), c.Y(GYL(it["lane"]))
    if not -200 < sx < W + 200:
        return
    ow = max(2, int(2 * k))
    ell(img, (sx, gy), (80 * k, 24 * k), (210, 204, 196), ow)
    ell(img, (sx, gy - 6 * k), (70 * k, 19 * k), (132, 190, 226), ow)
    rrect(img, sx - 9 * k, gy - 78 * k, sx + 9 * k, gy - 8 * k, 3, (214, 208, 200), ow)
    ell(img, (sx, gy - 78 * k), (34 * k, 10 * k), (210, 204, 196), ow)
    ell(img, (sx, gy - 80 * k), (28 * k, 7 * k), (132, 190, 226), 0)
    for i in range(9):                                         # water arcs
        ph = (t * .9 + i / 9.0) % 1.0
        for sd in (-1, 1):
            px = sx + sd * ph * 44 * k
            py = gy - 86 * k - (4 * ph * (1 - ph)) * 64 * k + ph * ph * 20 * k
            circ(img, (px, py), max(2, 3.2 * k), (196, 228, 250), 0)
    for i in range(5):
        circ(img, (sx + (i - 2) * 6 * k, gy - 92 * k - ((t * 1.4 + i * .3) % 1) * 30 * k), max(1, 2.4 * k), (226, 244, 255), 0)


def d_stage(img, c, it, t, em, pal):
    k = c.k(LS(it["lane"])); sx, gy = c.X(it["x"]), c.Y(GYL(it["lane"]))
    w = it["w"] * k
    if sx + w < -40 or sx - w > W + 40:
        return
    ow = max(2, int(2 * k))
    rrect(img, sx - w / 2, gy - 150 * k, sx + w / 2, gy - 40 * k, 2, (150, 52, 60), ow)              # curtain backdrop
    for i in range(9):
        cv2.line(img, (int(sx - w / 2 + w * (i + .5) / 9), int(gy - 148 * k)), (int(sx - w / 2 + w * (i + .5) / 9), int(gy - 42 * k)), (122, 40, 48), max(1, int(1.4 * k)), cv2.LINE_AA)
    rrect(img, sx - w * .42, gy - 196 * k, sx + w * .42, gy - 156 * k, 6, (250, 226, 150), ow)       # banner
    blit(img, text_sprite(it.get("text", "TOWN FEST"), max(10, int(24 * k)), (150, 52, 60), (250, 226, 150), 0), sx, gy - 176 * k)
    rrect(img, sx - w / 2 - 8 * k, gy - 44 * k, sx + w / 2 + 8 * k, gy, 3, (176, 124, 90), ow)        # platform
    for i in range(7):
        rrect(img, sx - w / 2 + w * i / 7 - 1, gy - 44 * k, sx - w / 2 + w * i / 7 + 1, gy, 0, (130, 88, 64), 0)
    for sd in (-1, 1):
        em.append(("lamp", (sx + sd * w * .42, gy - 150 * k, 110 * k), max(.5, pal["lamp"])))
        circ(img, (sx + sd * w * .42, gy - 152 * k), max(3, 7 * k), (250, 236, 170), max(1, int(1.4 * k)))


def d_clock(img, c, it, t, em, pal):
    k = c.k(LS(it["lane"])); sx, gy = c.X(it["x"]), c.Y(GYL(it["lane"]))
    w = it["w"] * k
    if sx + w < -40 or sx - w > W + 40:
        return
    ow = max(2, int(2 * k))
    rrect(img, sx - w * .30, gy - 330 * k, sx + w * .30, gy, 2, (214, 196, 176), ow)
    poly(img, [(sx - w * .40, gy - 330 * k), (sx + w * .40, gy - 330 * k), (sx, gy - 410 * k)], (150, 98, 86), ow)
    fc = (sx, gy - 270 * k)
    circ(img, fc, w * .24, (250, 246, 236), ow)
    a1, a2 = (t * .4) * 6.283, (t * .4) / 12 * 6.283
    cv2.line(img, (int(fc[0]), int(fc[1])), (int(fc[0] + math.sin(a1) * w * .20), int(fc[1] - math.cos(a1) * w * .20)), OUT, max(1, int(1.6 * k)), cv2.LINE_AA)
    cv2.line(img, (int(fc[0]), int(fc[1])), (int(fc[0] + math.sin(a2) * w * .13), int(fc[1] - math.cos(a2) * w * .13)), OUT, max(2, int(2.2 * k)), cv2.LINE_AA)
    if pal["lamp"] > .3:
        em.append(("lamp", (fc[0], fc[1], w * .7), pal["lamp"] * .6))


def d_cart(img, c, it, t, em, pal):
    k = c.k(LS(it["lane"])); sx, gy = c.X(it["x"]), c.Y(GYL(it["lane"]))
    if not -120 < sx < W + 120:
        return
    ow = max(2, int(2 * k))
    rrect(img, sx - 46 * k, gy - 60 * k, sx + 46 * k, gy - 16 * k, 4, (206, 130, 70), ow)
    for dx in (-30, 30):
        circ(img, (sx + dx * k, gy - 10 * k), 12 * k, (70, 64, 82), ow)
    cv2.line(img, (int(sx), int(gy - 60 * k)), (int(sx), int(gy - 128 * k)), OUT, max(2, int(3 * k)), cv2.LINE_AA)
    for i in range(6):
        xa, xb = sx - 56 * k + 112 * k * i / 6, sx - 56 * k + 112 * k * (i + 1) / 6
        poly(img, [(xa, gy - 96 * k), (xb, gy - 96 * k), (sx + (xb - sx) * .1, gy - 130 * k), (sx + (xa - sx) * .1, gy - 130 * k)], (214, 70, 64) if i % 2 == 0 else (250, 244, 232), max(1, int(k)))


def d_bunting(img, c, it, t, em, pal):
    """Festival flags strung across the square, gently swaying; bulbs glow at dusk/night."""
    k = c.k(LS(it["lane"])); y0 = c.Y(GYL(it["lane"])) - it["h"] * k
    xa, xb = c.X(it["x0"]), c.X(it["x1"])
    if xb < -40 or xa > W + 40:
        return
    cols = ((226, 70, 70), (244, 190, 72), (74, 140, 220), (96, 190, 110), (232, 120, 170))
    n = int((it["x1"] - it["x0"]) / 46)
    pts = []
    for i in range(n + 1):
        u = i / n
        pts.append((lerp(xa, xb, u), y0 + 26 * k * math.sin(u * math.pi) + math.sin(t * 1.2 + i) * 1.2 * k))
    cv2.polylines(img, [np.array(pts, np.int32).reshape(-1, 1, 2)], False, OUT, max(1, int(2 * k)), cv2.LINE_AA)
    for i, (px, py) in enumerate(pts[:-1]):
        if -30 < px < W + 30:
            sw = math.sin(t * 1.6 + i * .8) * 2.5 * k
            poly(img, [(px, py), (px + 22 * k, py + 2 * k), (px + 11 * k + sw, py + 26 * k)], cols[i % 5], max(1, int(1.4 * k)))
            if pal["lamp"] > .3 and i % 3 == 0:
                em.append(("lamp", (px, py, 38 * k), pal["lamp"] * .7))


def d_planter(img, c, it, t, em, pal):
    k = c.k(LS(it["lane"])); sx, gy = c.X(it["x"]), c.Y(GYL(it["lane"]))
    if not -80 < sx < W + 80:
        return
    ow = max(2, int(1.8 * k))
    shadow(img, sx + 6 * k, gy + 2 * k, 40 * k, 7 * k, .25)
    rrect(img, sx - 34 * k, gy - 24 * k, sx + 34 * k, gy, 3, (176, 112, 84), ow)
    for i, col in enumerate(((236, 96, 120), (250, 214, 90), (250, 244, 232), (236, 130, 60), (190, 120, 220))):
        fx = sx - 26 * k + i * 13 * k
        cv2.line(img, (int(fx), int(gy - 22 * k)), (int(fx), int(gy - 40 * k)), (72, 128, 70), max(1, int(1.6 * k)), cv2.LINE_AA)
        circ(img, (fx, gy - 42 * k + math.sin(t * 1.5 + i) * .8 * k), 7 * k, col, max(1, int(1.3 * k)))


def d_stall(img, c, it, t, em, pal):
    k = c.k(LS(it["lane"])); sx, gy = c.X(it["x"]), c.Y(GYL(it["lane"]))
    if not -120 < sx < W + 120:
        return
    ow = max(2, int(2 * k))
    shadow(img, sx + 8 * k, gy + 2 * k, 66 * k, 9 * k, .26)
    for dx in (-52, 52):
        rrect(img, sx + dx * k - 3 * k, gy - 118 * k, sx + dx * k + 3 * k, gy, 1, (130, 88, 64), ow)
    rrect(img, sx - 56 * k, gy - 56 * k, sx + 56 * k, gy - 8 * k, 3, (190, 138, 96), ow)           # counter
    for i, col in enumerate(((226, 70, 70), (250, 190, 70), (110, 190, 100), (226, 70, 70), (250, 190, 70), (110, 190, 100))):   # fruit / goods
        circ(img, (sx - 42 * k + i * 17 * k, gy - 62 * k), 7 * k, col, max(1, int(1.3 * k)))
    a, b = AWN[it["s"] % 3]
    for i in range(6):
        xa, xb = sx - 64 * k + 128 * k * i / 6, sx - 64 * k + 128 * k * (i + 1) / 6
        poly(img, [(xa, gy - 112 * k), (xb, gy - 112 * k), (xb + 2 * k, gy - 90 * k), (xa - 2 * k, gy - 90 * k)], a if i % 2 == 0 else b, max(1, int(1.4 * k)))


DRAW = {"house": d_house, "shop": d_shop, "tree": d_tree, "fence": d_fence, "mail": d_mail, "bush": d_bush, "fgbush": d_fgbush, "lamp": d_lamp,
        "bench": d_bench, "fountain": d_fountain, "stage": d_stage, "clock": d_clock, "cart": d_cart,
        "bunting": d_bunting, "planter": d_planter, "stall": d_stall}


# ------------------------------------------------------------------ backdrop + ground + emissive + fx
def backdrop(img, c, pal, t):
    hy = c.Y(GYL(0))
    sx_, sy_, scol, svis = pal["sun"]
    if svis > .02:
        glow(img, sx_ * W, sy_ * H, 330 * S, scol, .55 * svis)
        circ(img, (sx_ * W, sy_ * H), 46 * S, tuple(int(v) for v in scol), 0)
    if pal["moon"] > .02:
        mx, my = .78 * W, .13 * H
        glow(img, mx, my, 260 * S, (170, 190, 255), .45 * pal["moon"])
        circ(img, (mx, my), 40 * S, (244, 244, 232), 0)
        circ(img, (mx + 14 * S, my - 6 * S), 36 * S, tuple(int(v) for v in pal["sky"][0]), 0)
    if pal["stars"] > .05:
        rnd = random.Random(5)
        for i in range(70):
            x, y = rnd.random() * W, rnd.random() * hy * .9
            b = (.5 + .5 * math.sin(t * 2 + i)) * pal["stars"]
            if b > .25:
                circ(img, (x, y), max(1, (1 + (i % 3)) * S * .8), (int(255 * b), int(255 * b), int(235 * b)), 0)
    for i in range(6):                                          # drifting clouds
        sp = 6 + (i % 3) * 3
        x = ((i * 310 + t * sp * S - c.x * .05 * S) % (W + 500)) - 250
        y = hy * (.18 + .13 * (i % 4)) - c.ty * H * .0
        r = (34 + 12 * (i % 3)) * S
        for dx, dr in ((-1.1, .7), (0, 1.0), (1.2, .75)):
            circ(img, (x + dx * r, y + (1 - dr) * r * .3), r * dr, pal["cloud"] if isinstance(pal["cloud"], tuple) and all(isinstance(v, int) for v in pal["cloud"]) else tuple(int(v) for v in pal["cloud"]), 0)
    for par, base, amp, col in ((.25, 150, 60, mix(pal["sky"][2], (120, 150, 190), .45)), (.45, 90, 36, mix(pal["sky"][2], (96, 150, 120), .55))):   # hills
        col = tuple(int(v) for v in col)
        pts = [(0, hy + 4)]
        for px in range(-20, W + 40, 24):
            wx = c.x + (px - W / 2) / (c.z * S * par)
            pts.append((px, hy - (base + amp * math.sin(wx * .004) + amp * .5 * math.sin(wx * .011 + 1)) * c.z * S * .5))
        pts.append((W + 40, hy + 4))
        poly(img, pts, col, max(2, int(2 * S)))
    rnd = random.Random(9)                                      # far skyline silhouettes
    col = tuple(int(v) for v in mix(pal["sky"][2], (150, 140, 160), .5))
    for i in range(-2, 90):
        wx = i * 46
        sx = c.X(wx, .55)
        if -60 < sx < W + 60:
            bh = 28 + (i * 37 % 60)
            rrect(img, sx, hy - bh * c.z * S * .55, sx + 38 * c.z * S * .55, hy + 4, 1, col, 0)


def ground(img, c, pal, t):
    hy = int(c.Y(GYL(0)))
    if hy < H:
        img[max(0, hy):H] = _grass_col()[max(0, hy):H, None, :]
    cv2.line(img, (0, hy), (W, hy), (84, 124, 74), max(2, int(2 * S)), cv2.LINE_AA)
    y1, y2 = c.Y(GYL(.50)), c.Y(GYL(1.2))
    rrect(img, -20, y1, W + 20, y2, 0, (214, 196, 164), 0)
    cv2.line(img, (0, int(y1)), (W, int(y1)), (170, 150, 128), max(2, int(3 * S * c.z)), cv2.LINE_AA)
    for j in range(5):                                          # paving seams (path)
        yy = lerp(y1, y2, (j + 1) / 6.0)
        cv2.line(img, (0, int(yy)), (W, int(yy)), (200, 182, 150), 1, cv2.LINE_AA)
    px0, px1 = c.X(1000), c.X(1900)
    if px1 > 0 and px0 < W:                                    # plaza tiles
        py1 = c.Y(GYL(.26))
        rrect(img, px0, py1, px1, y2, 0, (226, 214, 196), 0)
        cv2.line(img, (int(px0), int(py1)), (int(px1), int(py1)), (170, 150, 128), max(2, int(3 * S * c.z)), cv2.LINE_AA)
        for j in range(8):
            yy = lerp(py1, y2, (j + 1) / 9.0)
            cv2.line(img, (int(px0), int(yy)), (int(px1), int(yy)), (206, 194, 174), 1, cv2.LINE_AA)
        for wx in range(1000, 1901, 60):
            sx = c.X(wx)
            if 0 <= sx <= W:
                cv2.line(img, (int(sx), int(py1)), (int(sx), int(y2)), (206, 194, 174), 1, cv2.LINE_AA)
    rnd = random.Random(21)                                     # grass tufts + flowers
    for i in range(160):
        wx, d = rnd.uniform(0, 3000), rnd.uniform(0, .46)
        sx, gy, k = c.X(wx), c.Y(GYL(d)), c.k(LS(d))
        if 0 < sx < W:
            if i % 5 == 0:
                circ(img, (sx, gy), max(2, 3 * k), [(250, 244, 232), (250, 214, 90), (236, 130, 160)][i % 3], 0)
            else:
                cv2.line(img, (int(sx), int(gy)), (int(sx - 3 * k), int(gy - 8 * k)), (92, 140, 76), max(1, int(k)), cv2.LINE_AA)


def grade(img, pal):
    a = np.array(pal["amb"], np.float32)                         # RGB canvas
    f = img.astype(np.float32) * a
    f = (f - 128.0) * 1.07 + 128.0                               # a little contrast so it is not flat
    img[:] = np.clip(f, 0, 255).astype(np.uint8)


def emissive(img, em, pal):
    for kind, geo, st in em:
        if kind == "win":
            x0, y0, x1, y1 = geo
            if x1 < 0 or x0 > W or y1 < 0 or y0 > H:
                continue
            cv2.rectangle(img, (int(x0), int(y0)), (int(x1), int(y1)), (255, 222, 140), -1, cv2.LINE_AA)
            if st > .3:
                glow(img, (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) * 2.2, (255, 190, 90), .35 * min(1, st))
        else:
            cx, cy, r = geo
            if -r < cx < W + r:
                glow(img, cx, cy, r, (255, 214, 130), .55 * min(1, st))


def fx(img, kind, t, seed=1, t0=0.0):
    tt = t - t0
    if tt < 0:
        return
    rnd = random.Random(seed * 7 + len(kind))
    if kind == "confetti":
        cols = [(244, 190, 72), (226, 70, 70), (74, 140, 220), (96, 190, 110), (232, 120, 170)]
        for i in range(90):
            x0, sp, ph, sw = rnd.random(), rnd.uniform(.35, .8), rnd.random(), rnd.uniform(2, 6)
            y = ((tt * sp + ph) % 1.15 - .08) * H if tt * sp + ph < 1.15 else -50
            x = (x0 + math.sin(tt * sw + i) * .02) * W
            a = tt * sw * 2 + i
            pts = [(x + math.cos(a + q) * 7 * S, y + math.sin(a + q) * 4 * S) for q in (0, 1.6, 3.1, 4.7)]
            poly(img, pts, cols[i % 5], 0)
    elif kind == "rain":
        for i in range(110):
            x0, sp, ph = rnd.random(), rnd.uniform(1.4, 2.2), rnd.random()
            y = ((tt * sp + ph) % 1.0) * H
            x = (x0 * W + y * .18) % W
            cv2.line(img, (int(x), int(y)), (int(x - 5 * S), int(y + 24 * S)), (190, 206, 230), max(1, int(S)), cv2.LINE_AA)
    elif kind == "fireflies":
        for i in range(26):
            x = (rnd.random() + math.sin(tt * .4 + i) * .05) * W
            y = (.45 + rnd.random() * .4 + math.cos(tt * .5 + i * 2) * .03) * H
            b = .5 + .5 * math.sin(tt * 2.4 + i * 1.7)
            glow(img, x, y, 20 * S, (200, 255, 130), .8 * b)
    elif kind == "leaves":
        for i in range(24):
            x0, sp, ph = rnd.random(), rnd.uniform(.12, .3), rnd.random()
            y = ((tt * sp + ph) % 1.1 - .05) * H
            x = (x0 + math.sin(tt * 1.3 + i) * .06 + tt * .02) % 1.0 * W
            ell(img, (x, y), (8 * S, 4 * S), [(214, 140, 52), (186, 98, 46), (150, 160, 64)][i % 3], 0, ang=int(tt * 90 + i * 40))
    elif kind == "dust":
        for i in range(30):
            x = (rnd.random() + tt * .01 * (1 + i % 3)) % 1.0 * W
            y = (rnd.random() + math.sin(tt * .5 + i) * .02) * H
            circ(img, (x, y), max(1, 2 * S), (255, 246, 214), 0)
