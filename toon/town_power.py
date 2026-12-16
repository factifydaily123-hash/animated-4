"""toon/town_power.py - flat-2D story props for the "pause one thing for 3 seconds" episode (NO 3D): apple, apple cart / toy wagon,
fountain splash, and the freeze effect (ring + 3-2-1). All sizes are in the same units as people (adult = ~150), so nothing gets giant.

scene["props"] items (times are in the scene's design seconds):
  {"k":"apple", "path":[[t,x,height],...], "lane":.86, "freeze":[t0,t1]}
  {"k":"cart",  "path":[[t,x,lane,tilt_deg],...], "size":1.0, "freeze_wheel":[t0,t1]}
  {"k":"splash","x":1150, "lane":.53, "t0":1.0}
The path itself decides where things are (hold the same value to keep a paused thing still); "freeze"/"freeze_wheel" draws the effect."""
import math

import cv2
import numpy as np

from toon.flat2d import OUT, circ, ell, poly, clamp, lerp, S
from toon import town_env as E

ICE = (120, 225, 255)
RED = (214, 62, 58)


def _at(path, t):
    """Linear keyframes: [t, v1, v2, ...] -> [v1, v2, ...]."""
    if t <= path[0][0]:
        return list(path[0][1:])
    for a, b in zip(path, path[1:]):
        if t <= b[0]:
            u = (t - a[0]) / max(1e-6, b[0] - a[0])
            return [lerp(p, q, u) for p, q in zip(a[1:], b[1:])]
    return list(path[-1][1:])


def _apple(img, x, y, r):
    ow = max(1, int(r * .14))
    circ(img, (x, y), r, RED, ow)
    cv2.line(img, (int(x), int(y - r * .8)), (int(x + r * .2), int(y - r * 1.45)), OUT, ow + 1, cv2.LINE_AA)
    ell(img, (x + r * .55, y - r * 1.2), (r * .42, r * .2), (100, 160, 80), ow, ang=-25)
    circ(img, (x - r * .35, y - r * .3), r * .2, (250, 170, 160), 0)


def _freeze_fx(img, x, y, r, t, window):
    """Ice-blue ring, sparks and a 3-2-1 counter while the thing is paused."""
    t0, t1 = window
    if not t0 <= t < t1:
        return
    u = (t - t0) / max(1e-6, t1 - t0)
    r *= 1 + .35 * max(0.0, 1 - (t - t0) / .18)                      # snap-in pop
    E.glow(img, x, y, r * 2.0, (40, 130, 190), .8)
    for i in range(10):
        a = i * 36 + t * 70
        ell(img, (x, y), (r, r), None, max(3, int(3 * S)), oc=ICE, a0=a, a1=a + 22)
    for i in range(6):
        a = i * 1.047 - t * 2
        px, py = x + math.cos(a) * r * 1.35, y + math.sin(a) * r * 1.35
        circ(img, (px, py), max(2, 3.5 * S), (235, 252, 255), 0)
    n = str(max(1, 3 - int(u * 3)))
    spr = E.text_sprite(n, int(34 * S), (235, 252, 255), (30, 60, 100), 4)
    E.blit(img, spr, x, y - r - 30 * S)


def _wheel(img, x, y, r, ang, col):
    ow = max(2, int(r * .14))
    circ(img, (x, y), r, (88, 70, 72), ow)
    circ(img, (x, y), r * .70, col, ow)
    for i in range(3):
        a = ang + i * math.pi / 3
        dx, dy = math.cos(a) * r * .68, math.sin(a) * r * .68
        cv2.line(img, (int(x - dx), int(y - dy)), (int(x + dx), int(y + dy)), OUT, ow, cv2.LINE_AA)
    circ(img, (x, y), r * .18, OUT, 0)


def prop_item(p, t, cam, overlays):
    """-> (lane, draw_fn). overlays gets the freeze effect so it is drawn after the lighting grade (stays bright)."""
    kind = p["k"]
    if kind == "apple":
        x, up = _at(p["path"], t)
        lane = float(p.get("lane", .86))
        k = cam.k(E.LS(lane))
        X, Y = cam.X(x), cam.Y(E.GYL(lane)) - up * k

        def fn(img):
            _apple(img, X, Y, 11 * k)
        if p.get("freeze"):
            overlays.append(lambda img: _freeze_fx(img, X, Y, 25 * k, t, p["freeze"]))
        return lane + .001, fn

    if kind == "splash":
        lane, t0 = float(p.get("lane", .53)), float(p.get("t0", 0))
        k = cam.k(E.LS(lane))
        X, Y = cam.X(float(p["x"])), cam.Y(E.GYL(lane)) - 20 * k

        def fn(img):
            tt = t - t0
            if not 0 <= tt < 1.3:
                return
            for i in range(34):
                a = math.pi * (1.08 + .84 * (i / 33.0))
                v = 120 + (i * 47 % 90)
                px = X + math.cos(a) * v * tt * k
                py = Y + (math.sin(a) * v * 1.6 * tt + 190 * tt * tt) * k
                circ(img, (px, py), max(2, (5.5 - 3 * tt) * k), (196, 228, 250), max(1, int(k)), oc=(90, 140, 190))
        return lane + .02, fn

    # cart (size < 1 = Mia's toy wagon)
    x, lane, tilt = _at(p["path"], t)
    sz = float(p.get("size", 1.0))
    k = cam.k(E.LS(lane)) * sz
    X, G = cam.X(x), cam.Y(E.GYL(lane))
    win = p.get("freeze_wheel")
    r = 20 * k
    ca, sa = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))

    def rot(dx, dy):                                                 # dx/dy in units around the axle centre
        return X + (dx * ca - dy * sa) * k, G - r + (dx * sa + dy * ca) * k

    def fn(img):
        E.shadow(img, X, G, 66 * k, 10 * k)
        ow = max(2, int(2.2 * k))
        cv2.line(img, *[tuple(int(v) for v in rot(*q)) for q in ((-52, -28), (-84, -44))], OUT, max(3, int(6 * k)), cv2.LINE_AA)
        if p.get("apples", True):
            for i, (dx, dy) in enumerate(((-32, -52), (-10, -54), (13, -52), (35, -54), (-21, -68), (2, -70), (25, -68), (-8, -83), (14, -82))):
                _apple(img, *rot(dx, dy), 12 * k)
        poly(img, [rot(-55, -50), rot(55, -50), rot(47, -6), rot(-47, -6)], (186, 122, 74), ow)
        for yy in (-35, -20):
            cv2.line(img, *[tuple(int(v) for v in rot(*q)) for q in ((-51, yy), (51, yy))], (130, 84, 56), max(1, int(2 * k)), cv2.LINE_AA)
        for side in (-1, 1):
            stuck = side == 1 and win and win[0] <= t < win[1]
            wx = _at(p["path"], win[0])[0] if stuck else x
            wp = rot(side * 36, 0)
            _wheel(img, wp[0], wp[1], r, wx / (20.0 * sz), ICE if stuck else (196, 150, 100))
    if win:
        wp = rot(36, 0)
        overlays.append(lambda img: _freeze_fx(img, wp[0], wp[1], r * 1.6, t, win))
    return lane, fn
