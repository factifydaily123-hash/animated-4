"""toon/town_actors.py - flat-2D full-body people for the town: smooth walk cycle (leg IK + arm swing + bob + foot lift, phase driven by
DISTANCE walked so feet do not slide), turning, gestures, expressions (reuses flat2d._face, so faces match your existing style), and crowd."""
import math
import random

import cv2
import numpy as np

from toon import flat2d as F
from toon.flat2d import OUT, CREAM, circ, ell, poly, rrect, lerp, clamp, ease, mix, WHO, _hair_back, _face, _shade
from toon.town_env import LS, GYL, limb, shadow, W, H, S

SPECS = dict(WHO)
SPECS.update(
    mayor=dict(hair=(190, 190, 196), hood=(120, 52, 70), style="none", hoodie=False),
    baker=dict(hair=(110, 80, 56), hood=(250, 244, 232), style="tuft", hoodie=False),
    artist=dict(hair=(60, 40, 90), hood=(226, 150, 60), style="long", hoodie=False),
    farmer=dict(hair=(130, 104, 70), hood=(96, 140, 90), style="tuft", hoodie=False),
)
EXPR = {"happy": "smile", "surprised": "shock", "excited": "smile", "confused": "worry", "proud": "smile", "smug": "smile",
        "thinking": "neutral", "gasp": "shock", "awe": "shock", "fear": "scared"}
BASE_H = 150.0                                     # hero height in units (house ~250, tree ~215 -> people stay smaller)
SHOE = (60, 44, 52)


# ------------------------------------------------------------------ paths
def _lin(pts, t):
    if t <= pts[0][0]:
        return pts[0][1], pts[0][2]
    for a, b in zip(pts, pts[1:]):
        if t <= b[0]:
            u = (t - a[0]) / max(1e-6, b[0] - a[0])
            return lerp(a[1], b[1], u), lerp(a[2], b[2], u)
    return pts[-1][1], pts[-1][2]


def _pos(pts, t, win=.28):
    xs = ys = 0.0
    for o in (-1, -.5, 0, .5, 1):                    # smoothing: no sudden start/stop/corners
        x, y = _lin(pts, t + o * win)
        xs += x
        ys += y
    return xs / 5, ys / 5


def prep_actor(a, dur):
    lane = float(a.get("lane", .75))
    if a.get("path"):
        pts = [[float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else lane] for p in a["path"]]
    else:
        pts = [[0.0, float(a.get("x", 1400)), lane]]
    a["_pts"] = pts
    n = int((dur + 1.5) * 30) + 3
    ph, tab, px = 0.0, [0.0], _pos(pts, 0)[0]
    for i in range(1, n):
        x, d = _pos(pts, i / 30.0)
        ph += abs(x - px) / (.25 * BASE_H * LS(d))
        px = x
        tab.append(ph)
    a["_ph"] = tab


def _phase(a, t):
    tab = a["_ph"]
    f = clamp(t * 30, 0, len(tab) - 1.001)
    i = int(f)
    return lerp(tab[i], tab[i + 1], f - i)


def _timeline(a, key, t, default):
    cur = default
    for row in a.get(key) or []:
        if t >= row[0]:
            cur = row[1]
    return cur


def _act(a, t):
    for row in a.get("acts") or []:
        if row[0] <= t < row[1]:
            return row[2], row[0]
    return a.get("act", "auto"), 0.0


# ------------------------------------------------------------------ figure
def _arm_pose(act, s, sf, ph, amp, t, seed):
    near = (s == sf)
    lp = ph if near else ph + math.pi
    sw = -math.sin(lp) * amp * math.radians(40)
    t1 = sw + math.radians(6 + 2 * math.sin(t * 1.7 + seed))
    t2 = t1 + math.radians(12 + 14 * amp)
    sym = False
    if act == "wave" and near:
        t1 = math.radians(125); t2 = t1 + math.radians(38 * math.sin(t * 10))
    elif act == "point" and near:
        t1 = t2 = math.radians(86)
    elif act == "cheer":
        t1 = t2 = math.radians(155 + 12 * math.sin(t * 9 + s * 2)); sym = True
    elif act == "shock":
        t1 = math.radians(125); t2 = math.radians(135 + 8 * math.sin(t * 38 + s)); sym = True
    elif act == "think" and near:
        t1 = math.radians(35); t2 = math.radians(165)
    elif act == "facepalm" and near:
        t1 = math.radians(40); t2 = math.radians(176)
    elif act == "laugh":                             # one hand points, the other holds the belly
        if near:
            t1 = math.radians(78 + 6 * math.sin(t * 14 + seed)); t2 = t1
        else:
            t1 = math.radians(28); t2 = math.radians(-70)
    elif act == "cast" and near:                     # using the power: arm straight out
        t1 = t2 = math.radians(100 + 2 * math.sin(t * 30))
    elif act == "grab":                              # both arms reaching forward (hanging on to the cart)
        t1 = math.radians(80 if near else 66); t2 = math.radians(92)
    elif act == "clap":
        t1 = math.radians(62); t2 = math.radians(100 + 30 * math.sin(t * 12))
    elif act == "talk" and near:
        t1 = math.radians(40 + 25 * math.sin(t * 4.5 + seed)); t2 = t1 + math.radians(40)
    return t1, t2, sym


def draw_figure(img, X, FY, h, spec, f, ph, amp, act, t, expr, talk, seed, detail=True, lean=0.0, hop=0.0):
    """Full-body person. X = centre x, FY = ground y (feet), h = height px. Returns head (x, y, r)."""
    fe = clamp(f * 3, -1, 1)
    sf = 1 if fe >= 0 else -1
    ow = max(2, int(h * .014))
    lw = h * .085
    FY2 = FY - hop
    drop = (1 - abs(math.cos(ph))) * .03 * h * amp + math.sin(t * 2.2 + seed) * .004 * h
    hipY = FY2 - .30 * h + drop
    shY = hipY - .27 * h
    r = .20 * h
    hdY = shY - .235 * h + (.015 * h if expr in ("sad", "cry") else 0)
    lx = fe * lean * h
    shirt = spec["hood"]
    pants = tuple(int(v) for v in mix(shirt, (44, 48, 70), .72))
    who = spec.get("who", "")
    if detail and spec.get("style") == "long":
        _hair_back(img, (X + lx * 1.3, hdY), r, who, spec)
    a_ = .155 * h
    for s in (-sf, sf):                              # legs (far first): 2-bone IK -> knee bends, foot lifts only while swinging
        lp = ph if s == sf else ph + math.pi
        hx = X + s * .06 * h
        fx = hx + fe * math.sin(lp) * .25 * h * amp
        fy = FY2 - max(0.0, math.cos(lp)) * .07 * h * amp
        dx, dy = fx - hx, fy - hipY
        d = max(1e-3, math.hypot(dx, dy))
        if d > 2 * a_ * .998:
            fx, fy, d = hx + dx / d * 2 * a_ * .998, hipY + dy / d * 2 * a_ * .998, 2 * a_ * .998
        ux, uy = dx / d, dy / d
        hh = math.sqrt(max(0.0, a_ * a_ - (d / 2) ** 2))
        px_, py_ = -uy, ux
        if px_ * sf < 0:
            px_, py_ = -px_, -py_
        knee = ((hx + fx) / 2 + px_ * hh, (hipY + fy) / 2 + py_ * hh)
        limb(img, [(hx, hipY), knee, (fx, fy - h * .02)], lw, pants, ow)
        ell(img, (fx + fe * .035 * h, fy - .012 * h), (.075 * h, .04 * h), SHOE, ow)
    def arm(s, front):
        t1, t2, sym = _arm_pose(act, s, sf, ph, amp, t, seed)
        sx_, sy_ = X + lx + s * .125 * h, shY + .035 * h
        dirx = (s if sym else fe)
        L = .125 * h
        el = (sx_ + math.sin(t1) * L * dirx, sy_ + math.cos(t1) * L)
        hd = (el[0] + math.sin(t2) * L * dirx, el[1] + math.cos(t2) * L)
        limb(img, [(sx_, sy_), el, hd], h * .07, shirt, ow)
        circ(img, hd, h * .052, CREAM, ow)
    arm(-sf, False)
    top = [(X + lx - .15 * h, shY + .02 * h), (X + lx - .10 * h, shY - .015 * h), (X + lx + .10 * h, shY - .015 * h), (X + lx + .15 * h, shY + .02 * h),
           (X + .13 * h, hipY + .03 * h), (X - .13 * h, hipY + .03 * h)]
    poly(img, top, shirt, ow)
    cv2.line(img, (int(X - .13 * h), int(hipY + .005 * h)), (int(X + .13 * h), int(hipY + .005 * h)), _shade(pants, .8), max(1, ow), cv2.LINE_AA)
    hx_ = X + lx * 1.4 + fe * .035 * r
    if detail:
        _face(img, (hx_, hdY), r, spec, "neutral" if expr == "laugh" else expr, 0 if expr == "laugh" else talk, t, seed, who)
        if expr == "laugh":
            _laugh_face(img, (hx_, hdY), r, t, seed)
    else:
        _mini_face(img, (hx_, hdY), r, spec, expr, talk, fe)
    arm(sf, True)
    return hx_, hdY, r


def _laugh_face(img, c, r, t, seed):
    """Closed happy eyes + big open shaking mouth, painted over the neutral face."""
    ow = max(2, int(r * .06))
    for k in (-1, 1):
        ex, ey = c[0] + k * r * .36, c[1] + r * .16
        circ(img, (ex, ey), r * .23, CREAM, 0)
        ell(img, (ex, ey + r * .08), (r * .17, r * .15), None, ow, a0=200, a1=340)
        ell(img, (c[0] + k * r * .62, c[1] + r * .46), (r * .16, r * .09), (240, 172, 172), 0)
    my = c[1] + r * .55
    ell(img, (c[0], my + r * .09), (r * .22, r * .12), CREAM, 0)
    open_ = r * (.24 + .09 * abs(math.sin(t * 14 + seed)))
    ell(img, (c[0], my), (r * .30, open_), (116, 34, 46), max(2, int(r * .035)), a0=0, a1=180)
    cv2.line(img, (int(c[0] - r * .30), int(my)), (int(c[0] + r * .30), int(my)), OUT, max(2, int(r * .035)), cv2.LINE_AA)


def _mini_face(img, c, r, spec, expr, talk, fe):
    ow = max(1, int(r * .05))
    circ(img, c, r, CREAM, ow)
    if spec.get("style") != "none":
        F._hair_front(img, c, r, spec)
    for k in (-1, 1):
        ex, ey = c[0] + k * r * .36 + fe * r * .08, c[1] + r * .14
        if expr == "laugh":
            ell(img, (ex, ey + r * .07), (r * .17, r * .15), None, max(2, ow), a0=200, a1=340)
        elif expr in ("shock", "scared"):
            circ(img, (ex, ey), r * .20, (255, 255, 255), ow)
            circ(img, (ex, ey), max(1, r * .08), OUT)
        else:
            circ(img, (ex, ey), max(1, r * .11), OUT)
    my = c[1] + r * .6
    if expr == "laugh":
        ell(img, (c[0] + fe * r * .08, my - r * .06), (r * .26, r * .24), (116, 34, 46), ow, a0=0, a1=180)
    elif expr in ("shock", "scared") or talk > .25:
        ell(img, (c[0] + fe * r * .08, my), (r * .13, r * (.16 if talk <= .25 else .10 + .12 * talk)), (116, 34, 46), 0)
    elif expr == "smile":
        ell(img, (c[0] + fe * r * .08, my - r * .05), (r * .16, r * .09), None, ow, a0=20, a1=160)
    elif expr in ("worry", "sad", "cry"):
        ell(img, (c[0] + fe * r * .08, my + r * .08), (r * .14, r * .06), None, ow, a0=200, a1=340)


# ------------------------------------------------------------------ actor (hero / named people)
def actor_item(a, t, dur, cam, bubbles):
    if "_pts" not in a:
        prep_actor(a, dur)
    pts = a["_pts"]
    x, d = _pos(pts, t)
    x2, _ = _pos(pts, t + .06)
    x1, _ = _pos(pts, t - .06)
    vx = (x2 - x1) / .12
    face0 = float(a.get("face", 1))
    if a.get("face2_t") is not None:
        face0 = lerp(face0, float(a.get("face2", -face0)), ease((t - float(a["face2_t"])) / .3))
    w = 0.0 if a.get("lock") else clamp(abs(vx) / 14.0)      # "lock": true = keep facing while walking (backing away)
    f = lerp(face0, clamp(vx / 25.0, -1, 1), w)
    hw = BASE_H * LS(d)
    act, a0 = _act(a, t)
    run = act == "run"
    amp = clamp(abs(vx) / (.30 * hw)) * (1.15 if run else 1.0)
    ph = _phase(a, t)
    hop = 0.0
    sz = float(a.get("size", 1.0))
    h = BASE_H * sz * cam.k(LS(d))
    if act == "cheer":
        hop = abs(math.sin(t * 7 + a.get("seed", 1))) * .10 * h
    elif act == "laugh":
        hop = abs(math.sin(t * 11 + a.get("seed", 1))) * .035 * h
    elif act == "shock":
        hop = math.sin(math.pi * clamp((t - a0) / .35)) * .12 * h
    expr = _timeline(a, "exprs", t, a.get("expr", "neutral"))
    if a.get("expr2") and t >= float(a.get("expr2_t", 1e9)):
        expr = a["expr2"]
    expr = EXPR.get(expr, expr)
    talk = 0.0
    tk = a.get("talk") or []
    if tk and not isinstance(tk[0], (list, tuple)):
        tk = [tk]
    if any(r0 <= t < r1 for r0, r1 in tk):
        talk = .35 + .65 * abs(math.sin(t * 13 + a.get("seed", 1)))
    spec = dict(SPECS.get(a.get("who", "hero"), SPECS["hero"]))
    spec["who"] = a.get("who", "hero")
    if a.get("hood"):
        spec["hood"] = tuple(a["hood"])
    if a.get("hair"):
        spec["hair"] = tuple(a["hair"])
    lean = (.05 if run else .018) * amp
    bub = a.get("bubble")

    def fn(img):
        X, FY = cam.X(x), cam.Y(GYL(d))
        if X < -h or X > W + h:
            return
        shadow(img, X, FY, h * .24, h * .055)
        hx, hy, r = draw_figure(img, X, FY, h, spec, f, ph, amp, act if act != "run" else "auto", t, expr, talk, int(a.get("seed", 1)), True, lean, hop)
        if bub and bub["t0"] <= t < bub["t1"]:
            bubbles.append((hx, hy, r, bub["text"], clamp((t - bub["t0"]) / .15) * clamp((bub["t1"] - t) / .15)))
    return d, fn


# ------------------------------------------------------------------ crowd
def make_crowd(c, seed):
    rnd = random.Random(seed)
    x0, x1 = float(c.get("x0", 1100)), float(c.get("x1", 1900))
    l0, l1 = c.get("lanes", [.30, .95])
    focus = c.get("focus")
    people = []
    whos = list(SPECS.values())
    for i in range(int(c.get("n", 20))):
        sp = dict(rnd.choice(whos))
        sp["hood"] = rnd.choice(F._PEOPLE_COLS)
        sp["hair"] = rnd.choice(F._HAIR_COLS)
        x = rnd.uniform(x0, x1)
        people.append(dict(x=x, lane=rnd.uniform(l0, l1), h=rnd.uniform(112, 138), spec=sp, s=i + seed * 13, dir=rnd.choice((-1, 1)),
                           sp=rnd.uniform(26, 46), ph0=rnd.random() * 6.28, face=rnd.choice((-1, 1)),
                           delay=(abs(x - focus) / 900.0 if focus else 0) + rnd.uniform(0, .35)))
    people.sort(key=lambda p: p["lane"])
    return people


def crowd_items(c, people, t, cam, out):
    x0, x1 = float(c.get("x0", 1100)), float(c.get("x1", 1900))
    span = max(200.0, x1 - x0)
    focus = c.get("focus")
    for p in people:
        mode = c.get("mode", "idle")
        t_react = float(c.get("react_t", 1e9)) + p["delay"]
        if c.get("react") and t >= t_react:
            mode = c["react"]
        h_u = p["h"]
        x, ph, amp, act, expr, talk, hop, f = p["x"], p["ph0"], 0.0, "auto", "neutral", 0.0, 0.0, p["face"]
        if c.get("mode") in ("walk", "run") and mode not in ("walk", "run"):      # keep the spot reached while walking
            x = x0 + ((p["x"] - x0 + p["dir"] * p["sp"] * (2.3 if c["mode"] == "run" else 1.0) * t_react) % span)
        if focus is not None and mode != "walk" and mode != "run":
            f = 1 if focus > x else -1
        if mode in ("walk", "run"):
            sp = p["sp"] * (2.3 if mode == "run" else 1.0)
            x = x0 + ((p["x"] - x0 + p["dir"] * sp * t) % span)
            f = p["dir"]
            ph = p["ph0"] + p["dir"] * 0 + (sp * t) / (.25 * h_u * LS(p["lane"]))
            amp = 1.0
        elif mode == "cheer":
            act, expr, talk, hop = "cheer", "smile", .5 + .5 * math.sin(t * 9 + p["s"]), abs(math.sin(t * 6 + p["s"])) * .09 * h_u
        elif mode == "laugh":
            act, expr, hop = "laugh", "laugh", abs(math.sin(t * 11 + p["s"])) * .045 * h_u
        elif mode == "gasp":
            act, expr, hop = "shock", "shock", max(0.0, math.sin(math.pi * clamp((t - float(c.get("react_t", 0)) - p["delay"]) / .35))) * .10 * h_u
        elif mode == "clap":
            act, expr = "clap", "smile"
        elif mode == "point":
            act, expr = "point", "worry"
        elif mode == "worry":
            expr = "worry"
        elif mode == "sad":
            expr = "sad"
        lane = p["lane"]
        k = cam.k(LS(lane))
        spec = p["spec"]
        out.append((lane, _crowd_fn(cam, x, lane, h_u * k, spec, f, ph, amp, act, t, expr, talk, p["s"], hop)))


def _crowd_fn(cam, x, lane, hpx, spec, f, ph, amp, act, t, expr, talk, seed, hop):
    def fn(img):
        X, FY = cam.X(x), cam.Y(GYL(lane))
        if X < -hpx or X > W + hpx:
            return
        shadow(img, X, FY, hpx * .24, hpx * .05, .22)
        draw_figure(img, X, FY, hpx, spec, f, ph, amp, act, t, expr, talk, int(seed), False, .01 * amp, hop)
    return fn
