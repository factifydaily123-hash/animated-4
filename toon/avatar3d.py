"""Block avatars with TRUE 360-degree turning: every body part is a real 3D box (front, side, back)."""
import math

import cv2
import numpy as np

LINE = (26, 22, 34)
SKIN = (232, 180, 136)
LOOKS = {   # colours are RGB
    "hero":     dict(shirt=(52, 116, 232), pants=(48, 52, 70), hair=(98, 62, 38), pack=(36, 62, 120), band=True),
    "rico":     dict(shirt=(204, 46, 46), pants=(34, 34, 42), hair=(24, 22, 28), spikes=True, stripe=(245, 245, 245)),
    "sam":      dict(shirt=(50, 160, 100), pants=(74, 84, 120), hair=(214, 112, 40), stripe=(250, 214, 80)),
    "mom":      dict(shirt=(150, 96, 170), pants=(72, 60, 90), hair=(70, 42, 34), long=True),
    "dad":      dict(shirt=(96, 112, 92), pants=(56, 58, 66), hair=(52, 40, 34), beard=True),
    "mayor":    dict(shirt=(126, 84, 50), pants=(66, 46, 34), hair=(196, 196, 202), tophat=True),
    "stranger": dict(shirt=(30, 30, 40), pants=(22, 22, 30), hair=(20, 20, 26), hood=True),
}
# pose -> (left arm, right arm, leg swing, lean). Arm angle: 0 = down, positive = forward/up.
POSES = {
    "idle": (0.05, 0.05, 0, 0), "walk": (0, 0, .55, .03), "run": (0, 0, .95, .16), "point": (.1, 1.55, 0, 0),
    "reach": (.3, 1.5, 0, .05), "rise": (.5, .5, 0, -.08), "power": (2.6, 2.6, 0, -.06), "cast": (1.5, 1.5, .1, .08),
    "cheer": (2.8, 2.8, 0, 0), "cover": (2.1, 2.1, 0, .1), "recoil": (.6, 1.9, 0, -.12), "look": (.15, 2.35, 0, .05),
    "slump": (.12, .12, 0, .2), "hold": (1.0, 1.0, 0, 0), "laugh": (.6, .6, 0, -.1), "wrist": (1.35, .9, 0, .1),
}
_FACES = (((0, 1, 2, 3), (0, 0, 1)), ((5, 4, 7, 6), (0, 0, -1)), ((4, 0, 3, 7), (-1, 0, 0)),
          ((1, 5, 6, 2), (1, 0, 0)), ((4, 5, 1, 0), (0, 1, 0)), ((3, 2, 6, 7), (0, -1, 0)))


def _corners(cx, cy, cz, w, h, d):
    a, b, c = w / 2, h / 2, d / 2
    return np.array([(cx - a, cy + b, cz + c), (cx + a, cy + b, cz + c), (cx + a, cy - b, cz + c), (cx - a, cy - b, cz + c),
                     (cx - a, cy + b, cz - c), (cx + a, cy + b, cz - c), (cx + a, cy - b, cz - c), (cx - a, cy - b, cz - c)], float)


def _pitch(p, py, pz, ang):
    """Swing around an x-axis joint; positive angle moves the lower end forward (+z)."""
    q = p.copy()
    y, z = p[:, 1] - py, p[:, 2] - pz
    s, c = math.sin(ang), math.cos(ang)
    q[:, 1] = py + y * c - z * s
    q[:, 2] = pz + z * c - y * s
    return q


def draw(img, cx, fy, height, who, yaw, pose="idle", expr="neutral", t=0.0, seed=0.0, lid=0.0, light=(1, 1, 1), look=None, glow_eyes=None):
    """Draw one person standing at (cx, fy). yaw 0 = facing camera, pi = back. -> (head_x, head_top_y, hand_xy)."""
    s = look or LOOKS.get(who) or LOOKS["hero"]
    u = height / 5.3
    la, ra, sw, lean = POSES.get(pose, POSES["idle"])
    if sw:
        a = math.sin(t * (9 if pose == "run" else 6) + seed)
        step = a * sw
        if pose in ("walk", "run"):
            la, ra = -step, step
    else:
        step = 0.0
    if pose == "cheer":
        la, ra = la + math.sin(t * 8 + seed) * .25, ra - math.sin(t * 8 + seed) * .25
    breathe = math.sin(t * 2.4 + seed) * .03
    cyaw, syaw = math.cos(yaw), math.sin(yaw)

    def rot(p):
        q = p.copy()
        q[:, 0] = p[:, 0] * cyaw + p[:, 2] * syaw
        q[:, 2] = -p[:, 0] * syaw + p[:, 2] * cyaw
        return q

    def scr(p):
        return np.stack([cx + p[:, 0] * u, fy - p[:, 1] * u + p[:, 2] * u * .16], 1)

    def upper(p):
        return _pitch(p, 2.0, 0.0, -lean) + (0, breathe, 0)      # lean > 0 bends the chest forward

    parts = []                                                    # (depth, [(corners, colour)], tag)

    def add(boxes, tag=None, bias=0.0):
        bs = [(rot(p), col) for p, col in boxes]
        parts.append((float(np.mean([p[:, 2].mean() for p, _ in bs[:1]])) + bias, bs, tag))

    for side, ang in ((-1, step), (1, -step)):
        leg = _pitch(_corners(side * .5, 1.05, 0, .96, 1.9, .96), 2.0, 0, ang)
        shoe = _pitch(_corners(side * .5, .16, .12, 1.0, .34, 1.2), 2.0, 0, ang)
        add([(leg, s["pants"]), (shoe, (38, 34, 44))])
    torso = [(upper(_corners(0, 3.0, 0, 1.96, 2.0, 1.02)), s["shirt"])]
    if s.get("stripe"):
        torso.append((upper(_corners(0, 3.15, 0, 2.02, .28, 1.08)), s["stripe"]))
    add(torso, "torso")
    if s.get("pack"):
        add([(upper(_corners(0, 3.05, -.76, 1.35, 1.45, .5)), s["pack"])])
    for side, ang in ((-1, la), (1, ra)):
        arm = [(_corners(side * 1.45, 3.45, 0, .86, 1.1, .9), s["shirt"]), (_corners(side * 1.45, 2.35, 0, .78, 1.1, .82), SKIN)]
        if s.get("band") and side < 0:
            arm.append((_corners(side * 1.45, 2.15, 0, .88, .34, .92), (255, 196, 40)))
        add([(upper(_pitch(p, 3.8, 0, ang)), col) for p, col in arm], "arm%d" % side, bias=0.0)
    hair = s["hair"]
    head = [(upper(_corners(0, 4.68, 0, 1.42, 1.32, 1.3)), SKIN)]
    top = [(upper(_corners(0, 5.42, -.02, 1.54, .34, 1.42)), hair), (upper(_corners(0, 4.85, -.72, 1.54, 1.0, .2)), hair)]
    if s.get("long"):
        top += [(upper(_corners(0, 4.1, -.74, 1.56, 1.5, .22)), hair)]
    if s.get("spikes"):
        top += [(upper(_corners(x, 5.75, z, .34, .4, .34)), hair) for x, z in ((-.45, .2), (0, -.25), (.45, .2))]
    if s.get("beard"):
        top.append((upper(_corners(0, 4.16, .62, 1.2, .34, .14)), hair))
    if s.get("tophat"):
        top += [(upper(_corners(0, 5.65, 0, 2.1, .16, 2.0)), (28, 24, 32)), (upper(_corners(0, 6.25, 0, 1.25, 1.1, 1.2)), (28, 24, 32))]
    if s.get("hood"):
        top = [(upper(_corners(0, 5.45, -.05, 1.7, .36, 1.62)), s["shirt"]), (upper(_corners(0, 4.75, -.8, 1.7, 1.55, .24)), s["shirt"]),
               (upper(_corners(-.82, 4.75, 0, .2, 1.55, 1.5)), s["shirt"]), (upper(_corners(.82, 4.75, 0, .2, 1.55, 1.5)), s["shirt"])]
    headparts = head + top

    def faces(corners, col):
        ctr = corners.mean(0)
        for idx, _ in _FACES:
            q = corners[list(idx)]
            n = q.mean(0) - ctr
            n /= np.linalg.norm(n) + 1e-9
            if n[2] + n[1] * .16 <= .02:
                continue
            k = max(.45, .66 + .34 * n[2] + .2 * n[1] - .14 * n[0])
            c = tuple(int(min(255, v * k * m)) for v, m in zip(col, light))
            pts = scr(q).astype(np.int32)
            cv2.fillConvexPoly(img, pts, c, cv2.LINE_AA)
            cv2.polylines(img, [pts], True, LINE, max(1, int(u * .055)), cv2.LINE_AA)

    parts.sort(key=lambda a: a[0])
    hand = (cx, fy - height * .5)
    head_done = False
    for _, boxes, tag in parts:
        for p, col in boxes:
            faces(p, col)
        if tag == ("arm-1" if s.get("band") else "arm1"):
            hand = tuple(scr(boxes[1][0][[3, 2, 6, 7]].mean(0, keepdims=True))[0])
    # ---- head is always on top of the body
    hb = rot(head[0][0])
    for p, col in sorted(((rot(p), c) for p, c in headparts), key=lambda a: a[0][:, 2].mean()):
        faces(p, col)
    if cyaw > .06 and not head_done:                              # face features, foreshortened with the head turn
        f = scr(hb[[0, 1, 2, 3]])
        o, ex, ey = f.mean(0), (f[1] - f[0]) / 2, (f[3] - f[0]) / 2

        def P(a, b):
            return o + ex * a + ey * b

        def oval(a, b, rx, ry, col):
            pts = np.array([P(a + rx * math.cos(k / 14 * 6.283), b + ry * math.sin(k / 14 * 6.283)) for k in range(14)], np.int32)
            cv2.fillConvexPoly(img, pts, col, cv2.LINE_AA)

        def line(pts, col=LINE, w=.07):
            cv2.polylines(img, [np.array([P(a, b) for a, b in pts], np.int32)], False, col, max(1, int(u * w)), cv2.LINE_AA)

        shock, sad = expr in ("shock", "scared"), expr in ("sad", "worry", "cry")
        for sd in (-1, 1):
            ex_ = sd * .38
            if lid > .7:
                line([(ex_ - .17, -.08), (ex_, -.03), (ex_ + .17, -.08)])
            else:
                if shock:
                    oval(ex_, -.1, .2, .22 * (1 - lid), (255, 255, 255))
                oval(ex_, -.1, .1 if shock else .13, (.1 if shock else .18) * (1 - lid), glow_eyes or LINE)
                if not glow_eyes:
                    oval(ex_ + .04, -.16, .04, .04, (255, 255, 255))
            inner = -.14 if sad else (.1 if expr == "angry" or expr == "smirk" else 0)
            line([(sd * .58, -.42), (sd * .2, -.42 + inner)], w=.09)
        if expr in ("happy", "smile"):
            line([(-.34, .36), (-.14, .54), (.14, .54), (.34, .36)])
        elif expr == "smirk":
            line([(-.28, .48), (.1, .5), (.36, .32)])
        elif shock:
            oval(0, .48, .16, .2, (76, 30, 42))
        elif sad or expr == "angry":
            line([(-.3, .54), (-.1, .42), (.1, .42), (.3, .54)])
        else:
            line([(-.22, .46), (.22, .46)])
        if expr == "cry":
            for sd in (-1, 1):
                oval(sd * .4, .12 + (t * 1.3 + sd) % .6, .07, .12, (120, 190, 255))
    hp = scr(rot(upper(np.array([[0, 5.7, 0.0]]))))[0]
    return float(hp[0]), float(hp[1]), (float(hand[0]), float(hand[1]))
