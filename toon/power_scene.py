"""Story renderer for the "13th birthday power" series: free 360 camera, 3D avatars, power effects."""
import math
import random

import cv2
import numpy as np

from toon import avatar3d as AV
from toon import flat2d as F
from toon import town3d as T3
from toon.flat2d import W, H, clamp

STAGE = {"plaza": T3.PLAZA_Z - 9.0, "home": 33.0, "street": 100.0}
BG = {"day": "square", "golden": "street", "dusk": "dusk", "night": "town"}
LIGHT = {"day": (1, 1, 1), "golden": (1.06, .93, .8), "dusk": (.92, .78, .88), "night": (.68, .74, 1.0)}
# camera: (angle start, angle end, distance start, distance end, eye height, look height, screen y of the look point)
CAMS = {
    "duel": (.3, .12, 9.6, 8.6, 1.9, 1.3, .55), "front": (0, 0, 7.6, 6.6, 1.6, 1.3, .55), "close": (.18, .08, 4.3, 3.7, 1.7, 1.55, .46), "low": (-.4, -.2, 5.6, 4.8, .45, 1.5, .48),
    "high": (.3, .1, 9.0, 8.0, 4.6, 1.0, .55), "side": (1.35, 1.15, 6.6, 6.0, 1.5, 1.3, .55), "back": (math.pi - .25, math.pi + .15, 6.4, 5.6, 2.2, 1.5, .55),
    "orbit": (-1.4, 1.4, 6.6, 5.8, 1.7, 1.35, .53), "spin": (0, 6.283, 6.2, 5.4, 1.5, 1.35, .53), "wide": (-.2, .15, 11.0, 9.5, 2.6, 1.2, .56),
    "shoulder": (math.pi - .6, math.pi - .5, 4.6, 4.1, 2.1, 1.6, .5), "rise": (-.3, .3, 7.0, 8.0, .7, 2.1, .48),
}
POWER = {"lightning": (120, 200, 255), "fire": (255, 130, 40), "gold": (255, 214, 90), "error": (255, 50, 80)}


def _glow(img, x, y, r, col, gain):
    T3._glow(img, x, y, r, col, gain)


def _bolt(img, a, b, col, seed, width):
    rnd = random.Random(seed)
    pts = [np.array(a, float)]
    for i in range(1, 9):
        p = np.array(a, float) + (np.array(b, float) - a) * (i / 9)
        pts.append(p + (rnd.uniform(-48, 48), rnd.uniform(-18, 18)))
    pts.append(np.array(b, float))
    arr = np.array(pts, np.int32)
    cv2.polylines(img, [arr], False, col, width * 3, cv2.LINE_AA)
    cv2.polylines(img, [arr], False, (255, 255, 255), width, cv2.LINE_AA)


def _power_fx(img, kind, x, fy, hh, t, front):
    col = POWER[kind]
    cy = fy - hh * .55
    if not front:
        _glow(img, x, cy, hh * .95, col, .65 + .15 * math.sin(t * 14))
        for k in range(2):                                        # shockwave rings on the ground
            u = (t * .8 + k * .5) % 1.0
            cv2.ellipse(img, (int(x), int(fy)), (max(1, int(hh * (.2 + u))), max(1, int(hh * (.06 + u * .28)))), 0, 0, 360, col, max(1, int(6 * (1 - u))), cv2.LINE_AA)
        return
    tick = int(t * 16)
    rnd = random.Random(tick)
    if kind == "lightning":
        _bolt(img, (x + rnd.uniform(-260, 260), 0), (x, fy - hh), col, tick, 4)
        for i in range(4):
            a = rnd.uniform(0, 6.28)
            _bolt(img, (x, cy), (x + math.cos(a) * hh * .65, cy + math.sin(a) * hh * .65), col, tick + i, 2)
    elif kind == "gold":
        for i in range(7):
            a = i * .898 + t * 1.7
            _bolt(img, (x, cy), (x + math.cos(a) * hh * .9, cy + math.sin(a) * hh * .9), col, tick * 7 + i, 2)
    elif kind == "fire":
        for i in range(46):
            u = (t * 1.3 + i * .137) % 1.0
            a = i * 2.4 + t * 3.5
            px, py = x + math.cos(a) * hh * .42 * (1 - u * .5), fy - u * hh * 1.35
            r = max(2, int(hh * .055 * (1 - u)))
            cv2.circle(img, (int(px), int(py)), r, (255, int(70 + 180 * (1 - u)), 30), -1, cv2.LINE_AA)


def _box(img, hand, hh, label):
    x, y, w = int(hand[0]), int(hand[1]), int(hh * .17)
    cv2.rectangle(img, (x - w, y - w // 2), (x + w, y + w), (120, 78, 46), -1, cv2.LINE_AA)
    cv2.rectangle(img, (x - w, y - w // 2), (x + w, y + w), (26, 22, 34), 3, cv2.LINE_AA)
    cv2.circle(img, (x, y + w // 6), max(3, w // 5), (250, 204, 70), -1, cv2.LINE_AA)
    F._pill(img, label, x, y + w * 2.1, F.font(F.R(17)), (255, 236, 170, 255), (80, 30, 30), 16, 6)


def _adiff(a, b):
    """Shortest signed angle from a to b."""
    return (b - a + math.pi) % (2 * math.pi) - math.pi


def _route(p, u, dur):
    """Where is this person at progress u?  p["to"] = (x, z) or p["path"] = [(x, z), ...] (walk from p["x"], p["z"]); p["mv"] = (start, end) as fractions
    of the scene.  -> x, z, heading (world angle of travel, None when standing), distance walked so far, speed (units/sec), moving."""
    x0, z0 = p.get("x", 0.0), p.get("z", 0.0)
    pts = [(x0, z0)] + [tuple(q) for q in (p.get("path") or ([p["to"]] if p.get("to") else []))]
    if len(pts) < 2:
        return x0, z0, None, 0.0, 0.0, False
    m0, m1 = p.get("mv", (0.0, .8))
    k = clamp((u - m0) / max(.05, m1 - m0))
    k = .55 * k + .45 * k * k * (3 - 2 * k)                        # gentle start and stop
    segs = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])]
    total = sum(segs) or 1e-6
    d = k * total
    walked, hd = d, None
    for (a, b), L in zip(zip(pts, pts[1:]), segs):
        hd = math.atan2(b[0] - a[0], b[1] - a[1])
        if d <= L or (a, b) == (pts[-2], pts[-1]):
            f = clamp(d / max(L, 1e-6))
            return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, hd, walked, total / (max(.05, m1 - m0) * dur), 0 < k < 1
        d -= L
    return pts[-1][0], pts[-1][1], hd, total, 0.0, False


def render_scene(frame_idx, fps, scene, talk_lookup=None, t_offset=0.0):
    t = frame_idx / float(max(1, fps))
    dur = max(.1, float(scene.get("duration", 3.0)))
    u = clamp(t / dur)
    e = u * u * (3 - 2 * u)
    at, mood = scene.get("at", "plaza"), scene.get("mood", "day")
    a0, a1, d0, d1, eye, ly, sy = CAMS[scene.get("cam", "front")]
    az, d = a0 + (a1 - a0) * e, (d0 + (d1 - d0) * e) * .7
    if at != "plaza":                                             # narrow street: keep the camera on the road
        if math.cos(az) < 0:
            az = math.pi + clamp(az - math.pi, -.45, .45)
        else:
            az = clamp(az, -.5, .5)
    zf = STAGE[at]
    rig = T3.Rig(BG[mood], scene, [{}], "far", "float", t, dur, [], None, zf=zf, dirn=1)
    pos = np.array([-d * math.sin(az), eye, zf - d * math.cos(az)])
    ppl = scene.get("people") or []
    if ppl and scene.get("cam") != "wide":                         # the camera follows the people when they walk (parallel move, same angle)
        rs = [_route(q, u, dur) for q in ppl]
        mx, mz = sum(r[0] for r in rs) / len(rs), sum(r[1] for r in rs) / len(rs)
        pos = pos + np.array([mx * .6, 0.0, mz * .5])
    pos = pos + np.array([math.sin(t * .9) * .05, math.sin(t * 1.3) * .03, 0.0])     # tiny handheld drift: never a dead-still frame
    for hit in scene.get("hits") or []:                           # a short, soft punch only when a power strikes
        k = t - hit * dur
        if 0 <= k < .5:
            pos = pos + np.array([math.sin(az), 0, math.cos(az)]) * (.35 * math.sin(k / .5 * math.pi) ** 2)
    pitch = math.atan2(ly - eye, d) - math.atan((H / 2 - sy * H) / T3.F)
    s_, c_, sp, cp = math.sin(az), math.cos(az), math.sin(pitch), math.cos(pitch)
    rig.pos, rig.yaw, rig.pitch, rig.roll, rig.eye, rig.clear_r = pos, az, pitch, 0.0, eye, 14.0
    rig.M = np.stack([np.array([c_, 0, -s_]), np.array([-s_ * sp, cp, -c_ * sp]), np.array([s_ * cp, sp, c_ * cp])])

    base = np.zeros((H, W, 3), np.uint8)
    items, subjects, labels, boxes = [], [], [], []
    light = LIGHT[mood]

    def person(p, main):
        x, z, hd, walked, speed, moving = _route(p, u, dur)
        wx, wz = x, zf + z
        pose, expr = p.get("pose", "idle"), p.get("expr", "neutral")
        for tt, ex_ in p.get("exprs") or []:                       # expression timeline: [(fraction, expr), ...]
            if u >= tt:
                expr = ex_
        when = p.get("at_t")                                       # (fraction, pose, expr): reaction on the spoken beat
        if when and u >= when[0]:
            pose, expr = when[1], when[2]
        face = p.get("face", 0.0)
        gait = None
        if hd is not None:                                         # turns to the walking direction, then back to the pose direction at the end
            walk_face = math.pi - hd
            m1 = p.get("mv", (0.0, .8))[1]
            w = 1.0 if u < m1 else 1 - clamp((u - m1) / .15)
            face = face + _adiff(face, walk_face) * (w if u >= p.get("mv", (0.0, .8))[0] else 0.0)
            if moving:
                gait = (walked * 4.6 + p.get("seed", 1.0), .95 if speed > 2.6 else .5)
                if pose == "idle":
                    pose = "run" if speed > 2.6 else "walk"
        power = p.get("power") if u >= p.get("power_t", 0.0) else None
        lift = p.get("lift", 0.0) * clamp((u - p.get("power_t", 0.0)) * 3)
        if p.get("fall"):
            lift = p.get("lift", 0.0) * (1 - clamp((u - .45) * 3))
        if pose == "cheer" and not lift:
            lift = .05 * abs(math.sin(t * 8 + p.get("seed", 1.0)))     # happy hops

        def fn():
            cx, fy, hh, zc = rig.screen(wx, wz, p.get("size", 1.0))
            if zc < .8 or not -hh < cx < W + hh:
                return
            yaw = face + math.atan2(wx - rig.pos[0], wz - rig.pos[2])
            sh = np.zeros((H, W), np.uint8)
            cv2.ellipse(sh, (int(cx), int(fy)), (max(1, int(hh * .3)), max(1, int(hh * .07))), 0, 0, 360, 110, -1, cv2.LINE_AA)
            base[:] = (base * (1 - sh[..., None] / 255.0)).astype(np.uint8) if main else base
            fy -= lift * hh + (math.sin(t * 4) * .03 * hh if lift else 0)
            if power:
                _power_fx(base, power, cx, fy, hh, t, False)
            boxes.append((cx - hh * .45, fy - hh * 1.15, cx + hh * .45, fy))
            hx, top, hand = AV.draw(base, cx, fy, hh, p["who"], yaw, pose, expr, t, p.get("seed", 1.0), p.get("lid", 0.0), light,
                                    p.get("look"), POWER[power] if power else None, gait)
            if power:
                _power_fx(base, power, cx, fy, hh, t, True)
            if p.get("burn"):
                _glow(base, hand[0], hand[1], hh * .3, (255, 140, 40), .7 + .3 * math.sin(t * 18))
            if p.get("box"):
                _box(base, hand, hh, p["box"])
            if p.get("tag") and main:
                labels.append((p["tag"], hx, top - 40))
        items.append(dict(wx=wx, wz=wz, fn=fn))
        if main:
            q = rig.screen(wx, wz, 1.0)
            subjects.append((q[0], q[3]))

    for p in scene.get("people") or []:
        person(p, True)
    crowd = scene.get("crowd")
    if crowd:
        rnd = random.Random(5)
        for i in range(crowd.get("n", 12)):
            ang = -1.35 + 2.7 * (i + rnd.random() * .5) / crowd.get("n", 12)
            r = rnd.uniform(4.2, 6.0)
            x, z = math.sin(ang) * r, math.cos(ang) * r * .8
            fem = i % 3 == 0 and i % 2
            look = dict(shirt=rnd.choice([(232, 150, 60), (120, 110, 200), (90, 170, 160), (226, 120, 160), (170, 170, 120), (200, 60, 70), (60, 90, 170), (235, 235, 240), (40, 40, 52)]),
                        pants=rnd.choice([(60, 70, 100), (80, 62, 50), (40, 40, 50), (110, 120, 140), (120, 90, 60)]),
                        hair=rnd.choice([(40, 30, 28), (170, 120, 60), (90, 56, 40), (180, 180, 186), (22, 24, 38), (200, 90, 40)]),
                        outfit="dress" if fem else rnd.choice(("tee", "tee", "hoodie", "jacket", "suit", "hoodie")),
                        shorts=(not fem) and rnd.random() < .2, shoe=rnd.choice([(38, 34, 44), (236, 236, 240), (150, 60, 50), (60, 90, 150)]),
                        inner=rnd.choice([(240, 240, 240), (230, 200, 120)]), tie=rnd.choice([(190, 40, 56), (50, 80, 170)]),
                        style=("long", "pony", "bun")[i % 3] if fem else rnd.choice(("spiky", "messy", "curly", "side", "afro", "buzz")))
            pose = crowd.get("pose", "idle")
            if pose == "mixed":
                pose = ("cheer", "point", "recoil", "look")[i % 4]
            q = rig.screen(x, zf + z, 1.0)
            if any(q[3] < zc - .4 for _, zc in subjects):
                continue
            walker = crowd.get("pose", "idle") == "idle" and i % 3 == 1
            tx, tz = (x - math.copysign(rnd.uniform(.6, 1.2), x), z - rnd.uniform(.3, .9)) if walker else (None, None)
            cp = dict(who="hero", look=look, x=x, z=z, face=math.atan2(-x, z), pose=pose, expr=crowd.get("expr", "neutral"), seed=i * 1.7,
                      size=rnd.uniform(.9, 1.04))
            if walker:
                cp.update(to=(tx, tz), mv=(rnd.uniform(0, .2), rnd.uniform(.8, 1.0)))
            if pose == "idle" and not walker and crowd.get("expr", "neutral") == "neutral":
                cp["expr"] = ("neutral", "worry", "smile", "neutral")[i % 4]
            person(cp, False)
    rig.subjects = subjects
    lights = T3.draw(base, rig, t, items, "none")
    for lx, ly_, lr, lc, lg in lights:                              # lamp glow must never wash out a face: dim it where it overlaps a person
        for x0, y0, x1, y1 in boxes:
            if x0 - lr * .5 < lx < x1 + lr * .5 and y0 - lr * .5 < ly_ < y1 + lr * .5:
                lg *= .22
                break
        _glow(base, lx, ly_, lr, lc, lg)
    for text, x, y in labels:
        F._pill(base, text, x, max(150, y), F.font(F.R(20)), (255, 255, 255, 255), (40, 30, 50), 18, 7)
    for hit in scene.get("hits") or []:
        k = t - hit * dur
        if 0 <= k < .22:
            base = cv2.addWeighted(base, 1.0, np.full_like(base, 255), .6 * (1 - k / .22), 0)
    if scene.get("glitch") is not None and u >= scene["glitch"]:  # the ERROR effect
        rnd = random.Random(int(t * 12))
        base[..., 0] = np.roll(base[..., 0], rnd.randint(8, 22), 1)
        base[..., 2] = np.roll(base[..., 2], -rnd.randint(8, 22), 1)
        for _ in range(7):
            y = rnd.randrange(0, H - 40)
            base[y:y + rnd.randint(6, 30)] = np.roll(base[y:y + 1], rnd.randint(-70, 70), 1)
    panel = scene.get("panel")
    if panel and u >= panel[1]:
        col = (190, 30, 50) if scene.get("glitch") is not None else (36, 46, 90)
        F._pill(base, panel[0], W / 2, H * .17, F.font(F.R(34)), (255, 255, 255, 255), col, 30, 16)
    if scene.get("badge"):
        F._pill(base, scene["badge"], W / 2, H * .055, F.font(F.R(22)), F.GOLD + (255,), (50, 34, 30), 20, 8)
    base = F.vignette(base, .26, (14, 10, 22))
    return np.ascontiguousarray(cv2.cvtColor(base, cv2.COLOR_RGB2BGR))
