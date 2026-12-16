"""toon/town_blocky.py - flat-2D BLOCKY look (NO 3D) for town people: square heads, box bodies, straight block limbs."""
import math

import cv2

from toon.flat2d import OUT, CREAM, circ, poly, rrect


def limb(img, pts, w, col, ow):
    """Each bone = one rectangle (same joints as before, so the walk cycle stays)."""
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        d = max(1e-3, math.hypot(x1 - x0, y1 - y0))
        ux, uy = (x1 - x0) / d, (y1 - y0) / d
        px, py, e = -uy * w / 2, ux * w / 2, w * .18
        a, b = (x0 - ux * e, y0 - uy * e), (x1 + ux * e, y1 + uy * e)
        poly(img, [(a[0] + px, a[1] + py), (b[0] + px, b[1] + py), (b[0] - px, b[1] - py), (a[0] - px, a[1] - py)], col, ow)


def block(img, cx, cy, hw, hh, col, ow=0):
    rrect(img, cx - hw, cy - hh, cx + hw, cy + hh, max(1, int(min(hw, hh) * .18)), col, ow)


def head(img, c, r, spec, expr, talk, t, seed, turn=0.0):
    x, y = c
    ow = max(1, int(r * .06))
    hair, st = spec["hair"], spec.get("style")
    s = r * .94
    if st == "long":
        block(img, x, y + r * .35, s * 1.18, r * 1.2, hair, ow)
    block(img, x, y, s, s, CREAM, ow)
    if st != "none":
        block(img, x, y - r * .72, s * 1.05, r * .30, hair, ow)
        for k in ((-1, 1) if st == "long" else (-1,)):
            block(img, x + k * s * .88, y - r * .38, r * .16, r * .32, hair, 0)
        if st == "tuft":
            block(img, x + r * .2, y - r * 1.08, r * .24, r * .14, hair, ow)
    fx = x + turn * r * .10
    lw = max(1, int(r * .08))
    blink = (t + seed * .31) % (3.4 + (seed % 5) * .4) < .12

    def line(x0, y0, x1, y1):
        cv2.line(img, (int(x0), int(y0)), (int(x1), int(y1)), OUT, lw, cv2.LINE_AA)

    for k in (-1, 1):
        ex, ey = fx + k * r * .38, y + r * .08
        if expr == "laugh":                                          # ^ ^
            line(ex - r * .17, ey + r * .08, ex, ey - r * .10)
            line(ex, ey - r * .10, ex + r * .17, ey + r * .08)
        elif expr in ("shock", "scared"):
            block(img, ex, ey, r * .20, r * .22, (255, 255, 255), ow)
            block(img, ex, ey, r * .07, r * .08, OUT)
        elif blink:
            line(ex - r * .13, ey, ex + r * .13, ey)
        else:
            block(img, ex, ey, r * .11, r * .15, OUT)
        by = y - r * .24
        if expr == "angry":
            line(ex - k * r * .18, by + r * .09, ex + k * r * .18, by - r * .09)
        elif expr in ("worry", "sad", "cry", "scared"):
            line(ex - k * r * .18, by - r * .09, ex + k * r * .18, by + r * .05)
        elif expr == "shock":
            line(ex - r * .18, by - r * .12, ex + r * .18, by - r * .12)
        if expr in ("smile", "laugh"):
            block(img, fx + k * r * .65, y + r * .40, r * .13, r * .07, (240, 172, 172))
    my = y + r * .55
    mouth = (116, 34, 46)
    if expr == "laugh":
        hh = r * (.17 + .07 * abs(math.sin(t * 14 + seed)))
        block(img, fx, my + r * .04, r * .34, hh, mouth, ow)
        block(img, fx, my + r * .04 - hh * .62, r * .28, hh * .28, (255, 255, 255))
    elif expr in ("shock", "scared"):
        block(img, fx, my + r * .04, r * .17, r * .22, mouth, ow)
    elif talk > .25:
        block(img, fx, my, r * .18, r * (.07 + .13 * talk), mouth, ow)
    elif expr == "smile":
        line(fx - r * .24, my - r * .08, fx - r * .12, my + r * .04)
        line(fx - r * .12, my + r * .04, fx + r * .12, my + r * .04)
        line(fx + r * .12, my + r * .04, fx + r * .24, my - r * .08)
    elif expr in ("worry", "sad", "cry"):
        line(fx - r * .20, my + r * .08, fx - r * .08, my - r * .02)
        line(fx - r * .08, my - r * .02, fx + r * .08, my - r * .02)
        line(fx + r * .08, my - r * .02, fx + r * .20, my + r * .08)
    else:
        line(fx - r * .16, my, fx + r * .16, my)
