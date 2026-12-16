"""toon/town_actors.py - town people: paths, walk phase from DISTANCE walked (no foot sliding), turning, gestures, expressions and crowd.
The figure itself is drawn by toon/town_blocky.py."""
import math
import random

from toon import flat2d as F
from toon.flat2d import lerp, clamp, ease, WHO
from toon.town_env import LS, GYL, shadow, W, H, S
from toon import town_blocky as B

SPECS = dict(WHO)
SPECS.update(
    mayor=dict(hair=(190, 190, 196), hood=(120, 52, 70), style="none", hoodie=False),
    baker=dict(hair=(110, 80, 56), hood=(250, 244, 232), style="tuft", hoodie=False),
    artist=dict(hair=(60, 40, 90), hood=(226, 150, 60), style="long", hoodie=False),
    farmer=dict(hair=(130, 104, 70), hood=(96, 140, 90), style="tuft", hoodie=False),
    mailman=dict(hair=(70, 60, 54), hood=(52, 92, 168), style="tuft", hoodie=False),
)
EXPR = {"happy": "smile", "surprised": "shock", "excited": "smile", "confused": "worry", "proud": "smile", "smug": "smile",
        "thinking": "neutral", "gasp": "shock", "awe": "shock", "fear": "scared"}
DEPTHK = 450.0                                     # world units per depth lane (walking towards the camera counts as distance walked)
BASE_H = 150.0                                     # hero height in units (house ~250, tree ~215 -> people stay smaller)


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
    ph, tab = 0.0, [0.0]
    px, pd = _pos(pts, 0)
    for i in range(1, n):
        x, d = _pos(pts, i / 30.0)
        ph += math.hypot(x - px, (d - pd) * DEPTHK) / (.25 * BASE_H * LS(d))      # depth steps count too -> feet move when walking towards the camera
        px, pd = x, d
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
def draw_figure(img, X, FY, h, spec, f, ph, amp, act, t, expr, talk, seed, detail=True, lean=0.0, hop=0.0, age=9.0):
    """Full-body block person (see toon/town_blocky.py). Returns head (x, y, r). age = seconds since the current act began (pose blends in, no snap)."""
    return B.figure(img, X, FY, h, spec, f, ph, amp, act, t, expr, talk, seed, detail, lean, hop, age)


# ------------------------------------------------------------------ actor (hero / named people)
# ------------------------------------------------------------------ vanish ("poof"): a person disappears in a puff of smoke + sparkles
POOF_T = .65


def _poof(img, X, FY, h, age):
    """Smoke puff + sparkles at the spot where a person stood. age = seconds since the vanish moment (0..POOF_T)."""
    import cv2
    u = clamp(age / POOF_T)
    al = (1 - u) ** 1.4
    ov = img.copy()
    rnd = random.Random(7)
    for k in range(9):
        a = rnd.uniform(0, 6.283)
        rr = h * (.10 + .42 * u) * rnd.uniform(.5, 1.0)
        cx = X + math.cos(a) * rr * 1.1
        cy = FY - h * (.50 + .12 * math.sin(a * 2)) + math.sin(a) * rr * .8 - u * h * .12
        cv2.circle(ov, (int(cx), int(cy)), int(h * (.14 + .12 * u) * rnd.uniform(.7, 1.1)), (236, 236, 244), -1, cv2.LINE_AA)
    cv2.addWeighted(ov, .85 * al, img, 1 - .85 * al, 0, img)
    for k in range(6):                                              # sparkles rising up
        a = k * 1.047 + .4
        cx = X + math.cos(a) * h * (.12 + .38 * u)
        cy = FY - h * (.55 + .5 * u) + math.sin(a) * h * .18
        r = max(1, int(h * .035 * (1 - u)))
        cv2.circle(img, (int(cx), int(cy)), r, (255, 226, 130), -1, cv2.LINE_AA)


def actor_item(a, t, dur, cam, bubbles):
    if "_pts" not in a:
        prep_actor(a, dur)
    pts = a["_pts"]
    x, d = _pos(pts, t)
    x2, d2 = _pos(pts, t + .06)
    x1, d1 = _pos(pts, t - .06)
    vx = (x2 - x1) / .12
    vz = (d2 - d1) / .12 * DEPTHK                                  # speed along the depth axis (towards / away from the camera)
    face0 = float(a.get("face", 1))
    if a.get("face2_t") is not None:
        face0 = lerp(face0, float(a.get("face2", -face0)), ease((t - float(a["face2_t"])) / .3))
    w = 0.0 if a.get("lock") else clamp(abs(vx) / 14.0)      # "lock": true = keep facing while walking (backing away)
    f = lerp(face0, clamp(vx / 25.0, -1, 1), w)
    dr = abs(vz) / (abs(vx) + abs(vz) + 1e-6) if abs(vz) > 6 else 0.0
    f *= 1 - .92 * dr * clamp(abs(vz) / 20.0)                      # walking straight at the camera = front view (3/4 view keeps the depth)
    hw = BASE_H * LS(d)
    act, a0 = _act(a, t)
    age = t - a0
    run = act == "run"
    amp = clamp(math.hypot(vx, vz) / (.30 * hw)) * (1.15 if run else 1.0)
    ph = _phase(a, t)
    hop = 0.0
    sz = float(a.get("size", 1.0))
    h = BASE_H * sz * cam.k(LS(d))
    if act == "cheer":
        hop = abs(math.sin(t * 7 + a.get("seed", 1))) * .10 * h
    elif act == "laugh":
        hop = abs(math.sin(t * 11 + a.get("seed", 1))) * .035 * h
    elif act == "jump":
        hop = abs(math.sin((t - a0) * 5.2)) * .20 * h
    elif act == "dance":
        hop = abs(math.sin(t * 8 + a.get("seed", 1))) * .06 * h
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
    emo = a.get("emote")

    vt = a.get("vanish")
    vt = None if vt is None else float(vt)

    def fn(img):
        X, FY = cam.X(x), cam.Y(GYL(d))
        if X < -h or X > W + h:
            return
        if vt is not None and t >= vt:                              # gone: only the poof is left
            if t - vt < POOF_T:
                _poof(img, X, FY, h, t - vt)
            return
        shadow(img, X, FY, h * .24, h * .055)
        hx, hy, r = draw_figure(img, X, FY, h, spec, f, ph, amp, act if act != "run" else "auto", t, expr, talk, int(a.get("seed", 1)), True, lean, hop, age)
        if bub and bub["t0"] <= t < bub["t1"]:
            bubbles.append((hx, hy, r, bub["text"], clamp((t - bub["t0"]) / .15) * clamp((bub["t1"] - t) / .15)))
        if emo and emo["t0"] <= t < emo["t1"]:                      # comic emote icon above the head (! ? ... heart anger idea sparkle)
            bubbles.append((hx, hy, r, ("emote", emo["k"], t - emo["t0"]), clamp((emo["t1"] - t) / .2)))
    return d, fn


# ------------------------------------------------------------------ crowd
VILLAGER_COLS = [(150, 96, 168), (212, 72, 70), (74, 110, 168), (232, 176, 54), (226, 120, 150), (96, 148, 98), (200, 130, 70)]    # no grey (= hero)
IDLE_ACTS = ("auto", "talk", "look", "auto", "shrug", "auto", "talk")


def make_crowd(c, seed):
    rnd = random.Random(seed)
    x0, x1 = float(c.get("x0", 1100)), float(c.get("x1", 1900))
    l0, l1 = c.get("lanes", [.30, .60])
    if not c.get("front"):
        l1 = min(float(l1), .60)                                     # crowd stays BEHIND the named people: nobody walks between camera and the subject
        l0 = min(float(l0), l1 - .05)
    focus = c.get("focus")
    people = []
    whos = list(SPECS.values())
    for i in range(int(c.get("n", 20))):
        sp = dict(hood=rnd.choice(VILLAGER_COLS), hair=rnd.choice(F._HAIR_COLS), style=rnd.choice(("tuft", "long", "fringe", "none")), hoodie=False)   # villagers never copy the hero's hoodie / grey colours
        x = rnd.uniform(x0, x1)
        people.append(dict(i=i, x=x, lane=rnd.uniform(l0, l1), h=rnd.uniform(112, 138), spec=sp, s=i + seed * 13, dir=rnd.choice((-1, 1)),
                           sp=rnd.uniform(26, 46), ph0=rnd.random() * 6.28, face=rnd.choice((-1, 1)),
                           delay=(abs(x - focus) / 900.0 if focus else 0) + rnd.uniform(0, .35)))
    people.sort(key=lambda p: p["lane"])
    return people


def crowd_items(c, people, t, cam, out):
    x0, x1 = float(c.get("x0", 1100)), float(c.get("x1", 1900))
    span = max(200.0, x1 - x0)
    focus = c.get("focus")
    cv = c.get("vanish_t")                                          # the whole crowd disappears one after another (poof wave)
    for p in people:
        vt_p = None if cv is None else float(cv) + p["delay"] * .9
        if "keep_from" in c:
            if p["i"] >= c["keep_from"]:
                continue
            if p["i"] >= c["keep_to"]:
                vt_p = float(c["leave_t"]) + p["delay"] * .5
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
            expr, act = "worry", ("scratch" if p["s"] % 4 == 0 else "auto")
        elif mode == "sad":
            expr = "sad"
        elif mode == "idle":
            act = IDLE_ACTS[p["s"] % len(IDLE_ACTS)]                  # no mannequin crowd: some chat, some look around
            talk = (.4 + .4 * abs(math.sin(t * 5 + p["s"]))) if act == "talk" else 0.0
        lane = p["lane"]
        k = cam.k(LS(lane))
        spec = p["spec"]
        if vt_p is not None and t >= vt_p:
            if t - vt_p < POOF_T:
                out.append((lane, (lambda img, X=x, ln=lane, hp=h_u * k, ag=t - vt_p: _poof(img, cam.X(X), cam.Y(GYL(ln)), hp, ag))))
            continue
        out.append((lane, _crowd_fn(cam, x, lane, h_u * k, spec, f, ph, amp, act, t, expr, talk, p["s"], hop)))


def _crowd_fn(cam, x, lane, hpx, spec, f, ph, amp, act, t, expr, talk, seed, hop):
    def fn(img):
        X, FY = cam.X(x), cam.Y(GYL(lane))
        if X < -hpx or X > W + hpx:
            return
        shadow(img, X, FY, hpx * .24, hpx * .05, .22)
        draw_figure(img, X, FY, hpx, spec, f, ph, amp, act, t, expr, talk, int(seed), False, .01 * amp, hop)
    return fn
