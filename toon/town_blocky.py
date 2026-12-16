"""toon/town_blocky.py - town people in the channel's Roblox-style block look (same boxes, side faces and face art as toon/roblox.py),
drawn on the flat-2D town. Walking is driven by distance (ph) so feet keep pace with the ground."""
import math

import cv2

from toon import roblox as R
from toon.flat2d import clamp, ell, mix

SKIN_MIX = ("tan", "tan", "pale", "brown", "yellow")


def _pose(act, f, ph, amp, t, seed):
    """Arm/leg angles (radians, 0 = hanging down). Negative right arm / positive left arm = raised outwards."""
    d = 1 if f >= 0 else -1
    sw = math.sin(ph) * .60 * amp
    br = math.sin(t * 2.4 + seed) * .04
    p = dict(la=sw + br, ra=-sw - br, ll=-sw, rl=sw, rot=0.0)

    def forward(angle):                                              # arm on the side the person faces
        p["ra" if d > 0 else "la"] = -angle * d

    if act in ("cheer", "shock", "jump"):
        wob = math.sin(t * (8 if act in ("cheer", "jump") else 16) + seed) * (.22 if act in ("cheer", "jump") else .06)
        p.update(la=2.55 + wob, ra=-2.55 + wob)
    elif act == "wave":
        forward(2.5 + math.sin(t * 9) * .35)
    elif act == "point":
        forward(1.55)
    elif act == "cast":
        forward(1.75 + math.sin(t * 30) * .03)
    elif act == "grab":
        p.update(la=-1.45 * d, ra=-1.65 * d)
    elif act in ("think", "facepalm"):
        p.update(ra=-2.3 if act == "think" else -2.75)
    elif act == "clap":
        c = math.sin(t * 14 + seed) * .22
        p.update(la=-1.0 + c, ra=1.0 - c)
    elif act == "laugh":
        p.update(la=-.55, rot=math.sin(t * 12 + seed) * .04)
        forward(1.3 + math.sin(t * 14 + seed) * .1)
    elif act == "talk":
        forward(.7 + math.sin(t * 4.5 + seed) * .35)
    elif act == "shrug":                                             # both hands out, shoulders bounce once
        k = .85 + math.sin(t * 5 + seed) * .12
        p.update(la=k, ra=-k)
    elif act == "scratch":                                           # hand on the back of the head
        p.update(ra=-2.65 + math.sin(t * 9 + seed) * .12, la=.05)
    elif act == "tremble":                                           # arms tight, whole body shivers
        p.update(la=.35, ra=-.35, rot=math.sin(t * 24 + seed) * .03)
    elif act == "hide":                                              # both arms up in front of the face, leaning back
        p.update(la=2.35 + math.sin(t * 20) * .05, ra=-2.35 - math.sin(t * 20) * .05, rot=-.10 * d)
    elif act == "salute":
        forward(2.55)
    elif act == "dance":
        w = math.sin(t * 8 + seed)
        p.update(la=1.9 + w * .7, ra=-1.9 + w * .7, rot=math.sin(t * 4 + seed) * .08)
    elif act == "cower":                                             # hands up, body folded away from the danger
        p.update(la=1.4, ra=-1.4, rot=-.17 * d + math.sin(t * 25 + seed) * .02)
    elif act == "look":                                              # hand over the eyes, scanning
        forward(2.3)
        p["rot"] = math.sin(t * 1.6 + seed) * .03
    elif act == "sneak":
        p.update(la=sw * .5 + .25, ra=-sw * .5 - .25, rot=.12 * d)
    return p


def _face(img, cx, cy, hw, hh, expr, d, t, seed, talk):
    lw = max(1, int(hw * .09))

    def line(x0, y0, x1, y1):
        cv2.line(img, (int(x0), int(y0)), (int(x1), int(y1)), R.LINE, lw, cv2.LINE_AA)

    if expr == "laugh":                                              # ^ ^ eyes + big open mouth
        for k in (-1, 1):
            x, y = cx + k * hw * .36 + d * hw * .06, cy - hh * .10
            line(x - hw * .18, y + hh * .08, x, y - hh * .10)
            line(x, y - hh * .10, x + hw * .18, y + hh * .08)
            ell(img, (cx + k * hw * .62, cy + hh * .25), (hw * .13, hh * .08), (255, 165, 150), 0)
        my = cy + hh * .28
        open_ = hh * (.30 + .12 * abs(math.sin(t * 14 + seed)))
        ell(img, (cx, my), (hw * .42, open_), (70, 30, 40), max(1, lw // 2), 0, R.LINE, 0, 180)
        line(cx - hw * .42, my, cx + hw * .42, my)
        return
    R.CTX.update(age=9.0, beat=0.0, look=0.0, talk=talk if talk > .25 else 0.0, status=None)
    R._face(img, cx, cy, hw, hh, "shock" if expr == "scared" else expr, d, t, seed)
    if expr == "neutral" and talk <= .25:
        line(cx - hw * .22, cy + hh * .34, cx + hw * .22, cy + hh * .34)


def figure(img, X, FY, h, spec, f, ph, amp, act, t, expr, talk, seed, detail=True, lean=0.0, hop=0.0, age=9.0):
    """Block person. X = centre, FY = ground y, h = height px. Returns head (x, y, r)."""
    u = h / 5.8                                                       # a little slimmer so neighbours do not overlap
    d = 1 if f >= 0 else -1
    who = spec.get("who", "")
    fr = 1.0 - .72 * (1.0 - abs(clamp(f, -1, 1))) * clamp(amp * 1.6)
    p = _pose(act, f, ph, amp, t, seed)
    if age < .30 and act not in ("auto", "run"):                      # ease from the resting pose into the gesture (no instant snap)
        r_ = _pose("auto", f, ph, amp, t, seed)
        k_ = clamp(age / .30)
        k_ = k_ * k_ * (3 - 2 * k_)
        for key in p:
            p[key] = r_[key] + (p[key] - r_[key]) * k_
    calm = 1.0 - clamp(amp * 2.0)
    p["rot"] += math.sin(t * .9 + seed) * .014 * calm                 # idle weight shift: standing people are never frozen
    p["la"] += math.sin(t * 1.3 + seed * 2) * .05 * calm
    p["ra"] -= math.sin(t * 1.1 + seed * 3) * .05 * calm
    for k_ in ("la", "ra", "ll", "rl"):
        if act in ("auto", "run", "sneak", "talk", "point", "wave", "look"):
            p[k_] *= (fr if k_ in ("ll", "rl") else (fr if act in ("auto", "run", "sneak") else 1.0))
    rot = p["rot"] + lean * 2.0 * clamp(f, -1, 1)
    dep = (u * d * (.17 + .22 * abs(clamp(f, -1, 1))), u * .30)       # 3/4 view: side + top face always visible = real depth
    ow = max(1, int(u * .09))
    skin = R.SKINS["tan" if who == "hero" else "pale" if who == "girl" else SKIN_MIX[seed % len(SKIN_MIX)]]
    shirt, hair, style = spec["hood"], spec["hair"], spec.get("style")
    pants = tuple(int(v) for v in mix(shirt, (44, 48, 60), .75))
    hipy = FY - hop - 2.0 * u - (1 - abs(math.cos(ph))) * -.10 * u * amp

    def Rt(px, py):                                                  # lean the upper body around the hips
        dx, dy = px - X, py - hipy
        return (X + dx * math.cos(rot) - dy * math.sin(rot), hipy + dx * math.sin(rot) + dy * math.cos(rot))

    for s, a in ((-1, p["ll"]), (1, p["rl"])):
        lift = max(0.0, math.cos(ph if s > 0 else ph + math.pi)) * (.25 + .22 * (1 - fr)) * u * amp
        R._obox(img, (X + s * .5 * u, hipy - lift), .98 * u, 2.0 * u, a, pants, dep, ow)
    shoulder = hipy - 1.95 * u
    R._obox(img, Rt(X, hipy - 2.0 * u), 2.0 * u, 2.0 * u, rot, shirt, dep, ow)

    def arm(side, angle):
        j = Rt(X + side * 1.5 * u, shoulder)
        a = angle + rot
        R._obox(img, j, .96 * u, 1.40 * u, a, shirt, dep, ow)
        hand = (j[0] - math.sin(a) * 1.40 * u, j[1] + math.cos(a) * 1.40 * u)
        R._obox(img, hand, .96 * u, .55 * u, a, skin, dep, ow, top=False)

    arm(-d, p["la"] if d > 0 else p["ra"])                           # far arm before the head, near arm last
    hj = Rt(X, hipy - 2.0 * u)
    hw, hh = .72 * u, .66 * u
    cx, cy = hj[0] + math.sin(rot) * .7 * u, hj[1] - math.cos(rot) * .7 * u
    cy += math.sin(t * 9 + seed) * .05 * u * clamp(talk) + abs(math.sin(ph)) * .05 * u * amp         # nod while talking, head bob while walking
    hd = (dep[0] * .8, dep[1] * .8)
    if style == "long":                                              # hair behind the head
        R._cube(img, cx - hw * 1.18, cy - hh, cx + hw * 1.18, cy + hh * 1.55, hair, hd, ow)
    R._cube(img, cx - hw, cy - hh, cx + hw, cy + hh, skin, hd, ow)
    _face(img, cx, cy, hw, hh, expr, d * abs(clamp(f, -1, 1)), t, seed, talk)
    if style != "none":
        R._cube(img, cx - hw * 1.05, cy - hh * 1.36, cx + hw * 1.05, cy - hh * .58, hair, hd, ow)
    arm(d, p["ra"] if d > 0 else p["la"])
    return cx, cy, hw * 1.3
