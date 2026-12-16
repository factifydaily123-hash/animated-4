"""Block avatars with TRUE 360-degree turning: every body part is a real 3D box (front, side, back)."""
import math
import random
import zlib

import cv2
import numpy as np

LINE = (26, 22, 34)
SKIN = (232, 180, 136)
LOOKS = {   # colours are RGB.  style = hair (spiky|messy|curly|afro|side|long|bun|pony|buzz), outfit = tee|hoodie|jacket|suit|robe|dress
    "hero":     dict(shirt=(52, 116, 232), pants=(48, 52, 70), hair=(98, 62, 38), style="messy", outfit="jacket", inner=(240, 240, 240), shoe=(236, 236, 240), pack=(36, 62, 120), band=True),
    "rico":     dict(shirt=(204, 46, 46), pants=(34, 34, 42), hair=(24, 22, 28), style="spiky", outfit="tee", stripe=(245, 245, 245), shorts=True, shoe=(245, 245, 245)),
    "sam":      dict(shirt=(50, 160, 100), pants=(74, 84, 120), hair=(214, 112, 40), style="curly", outfit="hoodie", shoe=(250, 214, 80)),
    "mom":      dict(shirt=(150, 96, 170), pants=(72, 60, 90), hair=(70, 42, 34), style="long", outfit="dress", shoe=(60, 40, 60)),
    "dad":      dict(shirt=(96, 112, 92), pants=(56, 58, 66), hair=(52, 40, 34), style="side", outfit="jacket", inner=(230, 226, 214), beard=True, shoe=(60, 44, 36)),
    "mayor":    dict(shirt=(126, 84, 50), pants=(66, 46, 34), hair=(196, 196, 202), style="side", outfit="suit", tie=(160, 36, 44), tophat=True, shoe=(24, 20, 26)),
    "stranger": dict(shirt=(30, 30, 40), pants=(22, 22, 30), hair=(20, 20, 26), outfit="hoodie", hood=True),
    "kaizen":   dict(shirt=(24, 24, 38), pants=(18, 18, 28), hair=(22, 24, 38), style="spiky", outfit="robe", trim=(232, 190, 90), shoe=(30, 26, 38)),
}
# pose -> (left arm, right arm, leg swing, lean). Arm angle: 0 = down, positive = forward/up.
POSES = {
    "idle": (0.05, 0.05, 0, 0), "walk": (0, 0, .55, .03), "run": (0, 0, .95, .16), "point": (.1, 1.55, 0, 0),
    "reach": (.3, 1.5, 0, .05), "rise": (.5, .5, 0, -.08), "power": (2.6, 2.6, 0, -.06), "cast": (1.5, 1.5, .1, .08),
    "cheer": (2.8, 2.8, 0, 0), "cover": (2.1, 2.1, 0, .1), "recoil": (.6, 1.9, 0, -.12), "look": (.15, 2.35, 0, .05),
    "slump": (.12, .12, 0, .2), "hold": (1.0, 1.0, 0, 0), "laugh": (.6, .6, 0, -.1), "wrist": (1.35, .9, 0, .1),
    "scared": (2.15, 2.15, 0, -.12), "angry": (.95, .95, 0, .16), "wave": (.1, 2.7, 0, 0), "sob": (2.4, 2.4, 0, .24),
    "shrug": (.9, .9, 0, 0), "clap": (1.25, 1.25, 0, 0), "think": (.15, 2.5, 0, .06), "sneak": (.2, .2, .35, .12),
}
ARMS_FREE = ("idle", "walk", "run", "slump", "sneak")          # while walking, only these swing their arms; every other pose keeps its arms


def _emo(expr, t, s):
    """Body language of an emotion -> (nod, roll, head_yaw, bounce, tremble, lean).  Angles in radians, bounce/tremble in avatar units."""
    nod = roll = hy = bounce = trem = lean = 0.0
    if expr == "happy":
        roll, nod, bounce = .08 * math.sin(t * 2.6 + s), -.06, .07 * abs(math.sin(t * 5 + s))
    elif expr == "smile":
        roll, nod = .06 * math.sin(t * 2.2 + s), -.03
    elif expr == "laugh":
        roll, nod, bounce, lean = .13 * math.sin(t * 9 + s), -.22 + .1 * math.sin(t * 14 + s), .16 * abs(math.sin(t * 9 + s)), -.08
    elif expr == "shock":
        nod, trem = -.16, .05
    elif expr == "scared":
        nod, trem, roll, hy = -.1, .1, .06 * math.sin(t * 21 + s), .25 * math.sin(t * 5 + s)
    elif expr == "worry":
        roll, hy, nod = .1 * math.sin(t * 1.2 + s), .45 * math.sin(t * 1.5 + s), .07
    elif expr == "sad":
        nod, roll, lean = .32 + .03 * math.sin(t * 1.5 + s), .05 * math.sin(t * 1.1 + s), .06
    elif expr == "cry":
        nod, bounce, trem, roll = .34, .07 * abs(math.sin(t * 7 + s)), .05, .04 * math.sin(t * 6 + s)
    elif expr == "angry":
        nod, trem, lean, roll = .14, .06, .05, -.05
    elif expr == "smirk":
        roll, nod, hy = -.13, -.05, .14 * math.sin(t * .9 + s)
    else:
        hy, nod = .3 * math.sin(t * .8 + s) * math.sin(t * .31 + s * 2) , .03 * math.sin(t * 1.7 + s)
    return nod, roll, hy, bounce, trem, lean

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


# ------------------------------------------------------------------------------------------------------------------------------
# HAIR: real 3D pieces (plates + tapered shards + cubes) that wrap the WHOLE head, so the hair looks right from every angle
# of the 360-degree turn (front, side, back).  Head box: x +-.71, y 4.02..5.34, z +-.65 (z+ = face side).
# A piece = (corners, colour, bias).  bias > 0 means "always draw after the head skin" (crown, fringe).
# ------------------------------------------------------------------------------------------------------------------------------
HAIR_STYLES = ("spiky", "messy", "curly", "afro", "side", "long", "bun", "pony", "buzz")


def _tint(col, k):
    return tuple(int(max(0, min(255, v * k))) for v in col)


def _frustum(cx, cy, cz, w, h, d, tip=.2, lx=0.0, lz=0.0, down=False):
    """Box that narrows to a tip (up, or down when down=True); lx/lz lean the tip sideways -> a spiky shard of hair."""
    c = _corners(cx, cy, cz, w, h, d)
    for i in ((2, 3, 6, 7) if down else (0, 1, 4, 5)):
        c[i, 0] = cx + lx + (c[i, 0] - cx) * tip
        c[i, 2] = cz + lz + (c[i, 2] - cz) * tip
    return c


def _spin(c, ang):
    mx, mz = c[:, 0].mean(), c[:, 2].mean()
    ca, sa = math.cos(ang), math.sin(ang)
    q = c.copy()
    q[:, 0] = mx + (c[:, 0] - mx) * ca + (c[:, 2] - mz) * sa
    q[:, 2] = mz - (c[:, 0] - mx) * sa + (c[:, 2] - mz) * ca
    return q


def _shell(col, thin=1.0):
    """Hair cap that follows the skull: top, back, both sides.  The face stays free."""
    t = thin
    return [
        (_corners(0, 5.40 + .02 * t, 0, 1.58, .26 + .08 * t, 1.48), col, .5),                     # crown
        (_corners(0, 4.84, -.70, 1.58, 1.22, .16 + .06 * t), _tint(col, .9), 0.0),               # back of the head
        (_corners(-.745, 4.99, -.10, .14 + .04 * t, .70, 1.22), _tint(col, .95), 0.0),           # left side
        (_corners(.745, 4.99, -.10, .14 + .04 * t, .70, 1.22), _tint(col, .95), 0.0),            # right side
        (_corners(0, 5.22, .68, 1.50, .27, .10 + .02 * t), col, .5),                              # hairline band over the forehead
    ]


def _build_hair(style, col, seed, rich=True):
    rnd = random.Random(int(abs(seed) * 977) % 99991 + zlib.crc32(style.encode()) % 997)
    P = _shell(col, .35 if style == "buzz" else 1.0)
    jit = lambda a, b: rnd.uniform(a, b)

    def shard(x, base_y, z, w, h, d, tip, lx, lz, down=False, bias=.5, k=None):
        cy = base_y - h / 2 if down else base_y + h / 2
        P.append((_frustum(x, cy, z, w, h, d, tip, lx, lz, down), _tint(col, k if k else jit(.88, 1.12)), bias))

    if style in ("spiky", "messy"):
        wild = 1.0 if style == "spiky" else .62
        n = 9 if rich else 6
        for i in range(n):                                                      # crown ring: shards leaning outwards
            a = i / n * 6.283 + jit(-.2, .2)
            r = jit(.36, .55)
            h, lean = jit(.9, 1.45) * wild, jit(.22, .6) * (1.0 if style == "spiky" else 1.5)
            shard(math.cos(a) * r, 5.22, math.sin(a) * r * .9, jit(.46, .62), h, jit(.46, .62), .10, math.cos(a) * lean, math.sin(a) * lean)
        for x, z in ((0.0, .08), (-.3, -.22), (.3, -.22), (0.0, -.4)):           # tall centre shards
            shard(x, 5.3, z, jit(.5, .62), jit(1.25, 1.85) * wild, jit(.5, .62), .08, jit(-.15, .15), jit(-.2, .1))
        for x in ([-.62, -.31, 0.0, .31, .62] if rich else [-.5, 0.0, .5]):       # jagged hair hanging down the back of the head / neck
            shard(x + jit(-.05, .05), 5.42, -.70, .40, jit(.95, 1.45) * (1 if style == "spiky" else .7), .30, .14, 0.0, jit(-.25, -.05), down=True, bias=0.0)
        for sx in (-1, 1):                                                       # side locks hanging next to the ears
            for z in ((-.5, -.12, .26) if rich else (-.3,)):
                shard(sx * .79, 5.34, z, .22, jit(.62, 1.0) * (1 if style == "spiky" else .8), .42, .16, sx * jit(.02, .14), 0.0, down=True, bias=0.0)
        for x in ([-.6, -.3, 0.0, .3, .6] if rich else [-.4, 0.0, .4]):          # fringe spikes over the forehead (stay above the brows)
            shard(x + jit(-.04, .04), 5.40, .72, .36, jit(.26, .36), .2, .15, jit(-.08, .08), jit(.02, .1), down=True)
    elif style == "curly":
        rings = ((5.64, .40, 5, .52), (5.46, .78, 10, .52), (5.08, .88, 9, .48), (4.66, .9, 7, .44))
        for li, (y, r, n, sz) in enumerate(rings):
            if not rich and li == 3:
                continue
            for i in range(n):
                a = i / n * 6.283 + li * .5 + jit(-.15, .15)
                x, z = math.cos(a) * r, math.sin(a) * r * .95
                if li >= 2 and z > .12:
                    continue                                                    # keep the face clear
                c = _spin(_corners(x, y + jit(-.05, .05), z, sz * jit(.9, 1.25), sz * jit(.85, 1.15), sz * jit(.9, 1.25)), jit(0, 1.5))
                P.append((c, _tint(col, jit(.82, 1.15)), .5 if y > 5.3 else 0.0))
        for x in (-.5, -.17, .17, .5):                                           # little curls on the forehead
            P.append((_spin(_corners(x, 5.36, .72, .34, .3, .22), jit(-.5, .5)), _tint(col, jit(.9, 1.1)), .5))
    elif style == "afro":                                                        # round puff built from stepped cubes
        P.append((_corners(0, 5.2, -.3, 2.1, 1.3, 1.7), _tint(col, .9), 0.0))
        for li, (y, r, n, sz) in enumerate(((6.05, .45, 5, .8), (5.8, 1.0, 11, .78), (5.35, 1.18, 12, .74), (4.85, 1.12, 10, .66))):
            for i in range(n):
                a = i / n * 6.283 + li * .45 + jit(-.1, .1)
                x, z = math.cos(a) * r, math.sin(a) * r * .9 - .22
                if li >= 2 and z > .1:
                    continue
                if li == 1 and z > .55:
                    continue
                c = _spin(_corners(x, y + jit(-.04, .04), z, sz * jit(.95, 1.15), sz * jit(.9, 1.1), sz * jit(.95, 1.15)), jit(0, 1.5))
                P.append((c, _tint(col, jit(.85, 1.12)), .5 if y > 5.3 else 0.0))
    elif style == "side":
        for i, x in enumerate((-.55, -.28, 0.0, .28, .55)):                      # swept fringe
            shard(x, 5.42, .70, .34, jit(.24, .34), .2, .3, .14 + i * .03, .04, down=True)
        shard(.05, 5.5, .05, 1.1, .42, 1.0, .8, .18, .1)                         # soft quiff
    elif style == "long":
        P.append((_corners(0, 3.9, -.78, 1.74, 1.55, .22), _tint(col, .92), 0.0))             # back curtain down to the shoulders
        for sx in (-1, 1):
            P.append((_corners(sx * .82, 4.32, -.42, .2, 1.1, .8), _tint(col, .95), 0.0))
        for x in (-.55, -.18, .18, .55):
            shard(x, 5.40, .70, .36, jit(.3, .42), .2, .25, jit(-.1, .1), .04, down=True)
    elif style == "bun":
        P.append((_spin(_corners(0, 6.0, -.25, .86, .72, .86), .5), _tint(col, 1.1), .5))
        P.append((_spin(_corners(0, 5.78, -.25, 1.1, .3, 1.1), .3), col, .5))
    elif style == "pony":
        P.append((_frustum(0, 4.35, -1.0, .62, 1.8, .46, .35, 0.0, -.1, down=True), _tint(col, 1.05), 0.0))
        P.append((_corners(0, 5.15, -.9, .52, .4, .4), _tint(col, .8), 0.0))
        for x in (-.4, 0.0, .4):
            shard(x, 5.40, .70, .36, jit(.22, .3), .2, .3, jit(-.05, .05), .04, down=True)
    return P


def draw(img, cx, fy, height, who, yaw, pose="idle", expr="neutral", t=0.0, seed=0.0, lid=0.0, light=(1, 1, 1), look=None, glow_eyes=None, gait=None, mouth=0.0):
    """Draw one person standing at (cx, fy). yaw 0 = facing camera, pi = back. -> (head_x, head_top_y, hand_xy).
    gait = (phase, amplitude): legs walk with this phase (driven by the distance walked, so feet never slide); arms swing only for ARMS_FREE poses."""
    s = look or LOOKS.get(who) or LOOKS["hero"]
    u = height / 5.3
    la, ra, sw, lean = POSES.get(pose, POSES["idle"])
    bob = 0.0
    if gait:
        ph, amp = gait
        step = math.sin(ph) * amp
        if pose in ARMS_FREE:
            sgn = .9 if amp > .7 else .7
            la, ra = -step * sgn, step * sgn
            lean += .03 + .12 * max(0.0, amp - .5)
        bob = abs(math.sin(ph)) * (.1 + .08 * amp)
    elif sw:
        a = math.sin(t * (9 if pose == "run" else 6) + seed)
        step = a * sw
        if pose in ("walk", "run", "sneak"):
            la, ra = -step, step
    else:
        step = 0.0
    if pose == "cheer":
        la, ra = la + math.sin(t * 8 + seed) * .25, ra - math.sin(t * 8 + seed) * .25
    elif pose == "wave":
        ra += math.sin(t * 9 + seed) * .35
    elif pose == "clap":
        d = math.sin(t * 12 + seed) * .3
        la, ra = la + d, ra + d
    elif pose == "shrug":
        d = max(0.0, math.sin(t * 3 + seed)) * .45
        la, ra = la + d, ra + d
    elif pose in ("scared", "sob"):
        la, ra = la + math.sin(t * 17 + seed) * .08, ra - math.sin(t * 17 + seed) * .08
    elif pose in ("idle", "hold", "point", "reach", "look", "recoil", "wrist", "cover", "slump", "think", "angry") and not gait:
        la, ra = la + math.sin(t * 1.9 + seed + 1) * .05, ra + math.sin(t * 2.1 + seed) * .05     # arms are never dead still
    e_nod, e_roll, e_hy, e_bounce, e_trem, e_lean = _emo(expr, t, seed)
    lean += e_lean
    breathe = math.sin(t * 2.4 + seed) * .03 + bob + e_bounce
    cx += e_trem * u * math.sin(t * 47 + seed * 3)                # scared / angry / crying: the whole body trembles
    fy += e_bounce * .0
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

    ch, sh_ = math.cos(e_hy), math.sin(e_hy)
    cr, sr = math.cos(e_roll), math.sin(e_roll)

    def hdx(p):                                                   # head moves on the neck: turn, tilt, nod
        q = p.copy()
        x, y, z = q[:, 0].copy(), q[:, 1] - 4.0, q[:, 2].copy()
        q[:, 0], q[:, 2] = x * ch + z * sh_, -x * sh_ + z * ch
        x, y = q[:, 0].copy(), y
        q[:, 0], q[:, 1] = x * cr - y * sr, x * sr + y * cr + 4.0
        return _pitch(q, 4.0, 0.0, e_nod)

    parts = []                                                    # (depth, [(corners, colour)], tag)

    def add(boxes, tag=None, bias=0.0):
        bs = [(rot(p), col) for p, col in boxes]
        parts.append((float(np.mean([p[:, 2].mean() for p, _ in bs[:1]])) + bias, bs, tag))

    # ---- OUTFIT: tee | hoodie | jacket | suit | robe | dress  (+ shorts, shoe colour, trim, inner, tie).  Every one is real 3D boxes.
    o = s.get("outfit", "tee")
    long_sl = o in ("hoodie", "jacket", "robe", "suit", "dress")
    sh = s["shirt"]
    dk = _tint(sh, .68)
    trim = s.get("trim") or ((232, 190, 90) if o == "robe" else None)
    shoe_c = s.get("shoe", (38, 34, 44))
    cuff = trim or (_tint(sh, .62) if o in ("hoodie", "jacket") else (244, 244, 244) if o == "suit" else None)

    def dec(c, col):                                              # flat decal on the front / back of the torso, depth-sorted on its own
        add([(upper(c), col)], None, bias=.02)

    for side, ang in ((-1, step), (1, -step)):
        if s.get("shorts"):
            leg = _pitch(_corners(side * .5, 1.5, 0, .96, 1.0, .96), 2.0, 0, ang)
            calf = _pitch(_corners(side * .5, .6, 0, .8, .9, .8), 2.0, 0, ang)
            shoe = _pitch(_corners(side * .5, .16, .12, 1.0, .34, 1.2), 2.0, 0, ang)
            add([(leg, s["pants"]), (calf, SKIN), (shoe, shoe_c)])
        else:
            leg = _pitch(_corners(side * .5, 1.05, 0, .96, 1.9, .96), 2.0, 0, ang)
            shoe = _pitch(_corners(side * .5, .16, .12, 1.0, .34, 1.2), 2.0, 0, ang)
            add([(leg, s["pants"]), (shoe, shoe_c)])
    if o in ("robe", "dress"):                                    # long skirt / robe skirt over the legs
        skirt = [(_corners(0, 1.2, 0, 2.1, 1.6, 1.14), _tint(sh, .92))]
        if trim:
            skirt.append((_corners(0, .55, 0, 2.16, .22, 1.2), trim))
        add(skirt, None, bias=.12)
    torso = [(upper(_corners(0, 3.0, 0, 1.96, 2.0, 1.02)), sh)]
    if s.get("stripe"):
        torso.append((upper(_corners(0, 3.15, 0, 2.02, .28, 1.08)), s["stripe"]))
    if o in ("jacket", "suit", "robe"):                           # belt / sash
        torso.append((upper(_corners(0, 2.14, 0, 2.02, .22, 1.08)), trim if o == "robe" else (30, 28, 34)))
    if o == "hoodie":
        torso.append((upper(_corners(0, 3.93, 0, 1.5, .3, 1.3)), dk))
    elif o in ("jacket", "robe", "dress"):
        torso.append((upper(_corners(0, 3.93, 0, 1.2, .24, 1.1)), trim or dk))
    elif o == "suit":
        torso.append((upper(_corners(0, 3.93, 0, 1.2, .24, 1.1)), (244, 244, 244)))
    add(torso, "torso")
    if o == "robe" and trim:
        dec(_corners(0, 3.0, .54, .24, 2.0, .06), trim)
        dec(_corners(0, 3.0, -.54, .24, 2.0, .06), trim)
        dec(_corners(0, 3.6, .55, 1.3, .1, .05), trim)
    elif o == "hoodie":
        dec(_corners(0, 2.45, .54, 1.15, .5, .06), dk)
        dec(_corners(-.22, 3.5, .55, .07, .6, .05), (236, 236, 236))
        dec(_corners(.22, 3.5, .55, .07, .6, .05), (236, 236, 236))
        dec(_corners(0, 3.65, -.6, 1.3, .7, .2), dk)              # hood resting on the back
    elif o == "jacket":
        dec(_corners(0, 3.0, .54, .62, 2.0, .06), s.get("inner", (238, 238, 238)))
        dec(_corners(0, 3.0, .58, .05, 2.0, .03), (40, 36, 44))
    elif o == "suit":
        dec(_corners(0, 3.45, .54, .62, 1.1, .06), (244, 244, 244))
        dec(_corners(0, 3.25, .58, .17, 1.0, .05), s.get("tie", (190, 40, 56)))
        dec(_corners(-.52, 3.3, .55, .36, 1.3, .05), dk)
        dec(_corners(.52, 3.3, .55, .36, 1.3, .05), dk)
    if s.get("pack"):
        add([(upper(_corners(0, 3.05, -.76, 1.35, 1.45, .5)), s["pack"])])
    for side, ang in ((-1, la), (1, ra)):
        if long_sl:
            arm = [(_corners(side * 1.45, 3.45, 0, .86, 1.1, .9), sh), (_corners(side * 1.45, 1.98, 0, .7, .4, .74), SKIN),
                   (_corners(side * 1.45, 2.55, 0, .8, .7, .84), _tint(sh, .95))]
            if cuff:
                arm.append((_corners(side * 1.45, 2.24, 0, .88, .2, .92), cuff))
            if o == "robe" and trim:
                arm.append((_corners(side * 1.45, 3.9, 0, .98, .26, 1.02), trim))
        else:
            arm = [(_corners(side * 1.45, 3.45, 0, .86, 1.1, .9), sh), (_corners(side * 1.45, 2.35, 0, .78, 1.1, .82), SKIN)]
        if s.get("band") and side < 0:
            arm.append((_corners(side * 1.45, 2.05, 0, .88, .34, .92), (255, 196, 40)))
        add([(upper(_pitch(p, 3.8, 0, ang)), col) for p, col in arm], "arm%d" % side, bias=0.0)
    hair = s["hair"]
    head = [(hdx(upper(_corners(0, 4.68, 0, 1.42, 1.32, 1.3))), SKIN)]
    pre, post, headparts = [], [], head
    if s.get("hood"):
        top = [(hdx(upper(_corners(0, 5.45, -.05, 1.7, .36, 1.62))), s["shirt"]), (hdx(upper(_corners(0, 4.75, -.8, 1.7, 1.55, .24))), s["shirt"]),
               (hdx(upper(_corners(-.82, 4.75, 0, .2, 1.55, 1.5))), s["shirt"]), (hdx(upper(_corners(.82, 4.75, 0, .2, 1.55, 1.5))), s["shirt"])]
        headparts = head + top
    else:
        style = s.get("style") or ("long" if s.get("long") else "spiky" if s.get("spikes") else "side")
        pieces = _build_hair(style, hair, seed, rich=height > 230)
        if s.get("beard"):
            pieces.append((_corners(0, 4.16, .62, 1.2, .34, .14), hair, .5))
        if s.get("tophat"):
            pieces += [(_corners(0, 5.78, 0, 2.1, .16, 2.0), (28, 24, 32), .5), (_corners(0, 6.38, 0, 1.25, 1.1, 1.2), (28, 24, 32), .5)]
        for c, col, bias in pieces:
            c = upper(c)
            if c[:, 1].min() < 4.05:                                  # hangs below the chin line: depth-sort it with the body
                add([(c, col)], "hair")
                continue
            r = rot(hdx(c))
            key = float(r[:, 2].mean()) + bias
            (post if key >= 0 else pre).append((key, r, col))
        pre.sort(key=lambda a: a[0])
        post.sort(key=lambda a: a[0])

    def faces(corners, col, hairy=False):
        ctr = corners.mean(0)
        for idx, _ in _FACES:
            q = corners[list(idx)]
            n = q.mean(0) - ctr
            n /= np.linalg.norm(n) + 1e-9
            if n[2] + n[1] * .16 <= .02:
                continue
            k = max(.45, .66 + .34 * n[2] + .2 * n[1] - .14 * n[0])
            if hairy:                                                 # hair: sky/rim light so dark hair keeps its shape and shine
                rim = max(0.0, .75 * n[1] + .35 * n[2] - .25 * n[0])
                lift = (14 + 34 * rim, 16 + 38 * rim, 26 + 56 * rim)
                c = tuple(int(min(255, v * k * m + l)) for v, m, l in zip(col, light, lift))
                ol = tuple(int(v * .42) for v in c)
                lw = max(1, int(u * .028))
            else:
                c = tuple(int(min(255, v * k * m)) for v, m in zip(col, light))
                ol, lw = LINE, max(1, int(u * .055))
            pts = scr(q).astype(np.int32)
            cv2.fillConvexPoly(img, pts, c, cv2.LINE_AA)
            cv2.polylines(img, [pts], True, ol, lw, cv2.LINE_AA)

    parts.sort(key=lambda a: a[0])
    hand = (cx, fy - height * .5)
    head_done = False
    for _, boxes, tag in parts:
        for p, col in boxes:
            faces(p, col, tag == "hair")
        if tag == ("arm-1" if s.get("band") else "arm1"):
            hand = tuple(scr(boxes[1][0][[3, 2, 6, 7]].mean(0, keepdims=True))[0])
    # ---- head is always on top of the body: hair behind the skull -> skull -> face -> hair in front of it
    hb = rot(head[0][0])
    if s.get("hood"):
        for p, col in sorted(((rot(p), c) for p, c in headparts), key=lambda a: a[0][:, 2].mean()):
            faces(p, col)
    else:
        for _, p, col in pre:
            faces(p, col, True)
        faces(hb, SKIN)
    late = []                                                     # small emote marks (sweat, anger vein), drawn after the hair
    v1, v2 = hb[1] - hb[0], hb[3] - hb[0]
    nzf = -float(np.cross(v1, v2)[2]) / (np.linalg.norm(v1) * np.linalg.norm(v2) + 1e-9)
    if nzf > .08 and not head_done:                               # face features, foreshortened with the head turn
        f = scr(hb[[0, 1, 2, 3]])
        o, ex, ey = f.mean(0), (f[1] - f[0]) / 2, (f[3] - f[0]) / 2

        def P(a, b):
            return o + ex * a + ey * b

        def oval(a, b, rx, ry, col):
            pts = np.array([P(a + rx * math.cos(k / 14 * 6.283), b + ry * math.sin(k / 14 * 6.283)) for k in range(14)], np.int32)
            cv2.fillConvexPoly(img, pts, col, cv2.LINE_AA)

        def line(pts, col=LINE, w=.07):
            cv2.polylines(img, [np.array([P(a, b) for a, b in pts], np.int32)], False, col, max(1, int(u * w)), cv2.LINE_AA)

        def poly(pts, col):
            cv2.fillPoly(img, [np.array([P(a, b) for a, b in pts], np.int32)], col, cv2.LINE_AA)

        # expression table: brow raise (neg = up), brow slant (neg = inner end up), eye openness, pupil size, eye style, mouth
        shock, scared, sad, cry = expr == "shock", expr == "scared", expr in ("sad", "worry", "cry"), expr == "cry"
        angry, laugh, happy = expr == "angry", expr == "laugh", expr == "happy"
        raise_, slant, eo, pup = 0.0, 0.0, 1.0, 1.0
        if shock:
            raise_, eo, pup = -.2, 1.35, .55
        elif scared:
            raise_, slant, eo, pup = -.18, -.2, 1.3, .5
        elif expr == "worry":
            raise_, slant = -.04, -.2
        elif expr == "sad":
            raise_, slant, eo = .02, -.24, .8
        elif cry:
            raise_, slant, eo = .02, -.26, .7
        elif angry:
            raise_, slant, eo = .06, .24, .72
        elif expr == "smirk":
            raise_, slant, eo = -.02, .08, .85
        elif happy or laugh or expr == "smile":
            raise_ = -.07
        blink = max(0.0, 1 - abs(((t + seed * 1.7) % 3.1) - .08) / .08)           # natural blinking
        lidv = max(lid, blink * .95)
        gx, gy = .07 * math.sin(t * .8 + seed) + e_hy * .25, .03 * math.sin(t * 1.1 + seed * 2)
        for sd in (-1, 1):
            ex_ = sd * .4
            if happy or laugh:                                                       # happy closed eyes  ^ ^
                line([(ex_ - .19, -.02), (ex_, -.2), (ex_ + .19, -.02)], w=.09)
            elif lidv > .7:
                line([(ex_ - .18, -.08), (ex_, -.03), (ex_ + .18, -.08)])
            else:
                ry = .22 * eo * (1 - lidv * .9)
                oval(ex_, -.1, .17, ry, (255, 255, 255))
                px, py = ex_ + gx * (1.1 if shock or scared else .8), -.1 + gy
                pr = .105 * pup
                oval(px, py, pr, pr * 1.25 * (1 - lidv), glow_eyes or LINE)
                if not glow_eyes:
                    oval(px + .035, py - .05, .035, .035, (255, 255, 255))
                if angry or expr == "smirk":                                         # heavy upper lid
                    poly([(ex_ - .2, -.34), (ex_ + .2, -.34), (ex_ + .2, -.1 - .2 * (1 - eo) * 1.0 - (.02 if sd < 0 else .0)), (ex_ - .2, -.1 - .2 * (1 - eo))], SKIN)
            by = -.43 + raise_
            lift2 = -.1 if (expr == "smirk" and sd > 0) else 0.0
            line([(sd * .62, by + lift2), (sd * .2, by + lift2 + slant)], w=.11)
        mo = math.sin(t * 13 + seed) * .5 + .5
        if laugh:
            poly([(-.34, .36), (.34, .36), (.3, .52 + .1 * mo), (0, .72 + .12 * mo), (-.3, .52 + .1 * mo)], (86, 30, 44))
            poly([(-.3, .38), (.3, .38), (.28, .44), (-.28, .44)], (255, 255, 255))
        elif happy:
            poly([(-.3, .38), (.3, .38), (.2, .62), (0, .7), (-.2, .62)], (86, 30, 44))
            poly([(-.27, .4), (.27, .4), (.25, .46), (-.25, .46)], (255, 255, 255))
        elif expr == "smile":
            line([(-.34, .36), (-.15, .54), (.15, .54), (.34, .36)], w=.08)
        elif expr == "smirk":
            line([(-.28, .5), (.1, .52), (.38, .3)], w=.08)
        elif shock:
            oval(0, .52, .15 + .02 * mo, .2 + .03 * mo, (76, 30, 42))
        elif scared:
            poly([(-.3, .42), (-.15, .5), (0, .42), (.15, .5), (.3, .42), (.24, .62), (0, .68), (-.24, .62)], (76, 30, 42))
        elif cry:
            oval(0, .54, .2, .12 + .05 * mo, (76, 30, 42))
        elif angry:
            poly([(-.3, .44), (.3, .44), (.26, .6), (-.26, .6)], (86, 30, 44))
            poly([(-.27, .46), (.27, .46), (.25, .53), (-.25, .53)], (255, 255, 255))
        elif sad:
            line([(-.3, .6), (-.1, .45), (.1, .45), (.3, .6)], w=.08)
        elif mouth > .05:
            oval(0, .5, .13, .06 + .14 * mouth, (76, 30, 42))
        else:
            line([(-.2, .48), (.2, .48)])
        if cry:
            for sd in (-1, 1):
                oval(sd * .42, .08 + (t * 1.3 + sd) % .6, .07, .12, (120, 190, 255))
        if happy or laugh or expr == "smile":
            for sd in (-1, 1):
                oval(sd * .66, .3, .12, .07, (244, 150, 150))
        if shock or scared or expr == "worry":                                       # small sweat drop on the temple
            sx, sy = P(.9, -.5 + ((t * .7 + seed) % 1.0) * .3)
            late.append(lambda sx=sx, sy=sy: (cv2.circle(img, (int(sx), int(sy + u * .1)), max(2, int(u * .16)), (140, 205, 255), -1, cv2.LINE_AA),
                                              cv2.fillPoly(img, [np.array([(sx, sy - u * .28), (sx - u * .13, sy), (sx + u * .13, sy)], np.int32)], (140, 205, 255), cv2.LINE_AA)))
        if angry:                                                                    # anger vein
            vx, vy = P(.62, -.92)
            def vein(vx=vx, vy=vy):
                r = max(3, int(u * .22))
                for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                    cv2.line(img, (int(vx + dx * r * .2), int(vy + dy * r * .2)), (int(vx + dx * r), int(vy + dy * r)), (60, 40, 235), max(2, int(u * .07)), cv2.LINE_AA)
            late.append(vein)
    for _, p, col in post:
        faces(p, col, True)
    for fn_ in late:
        fn_()
    hp = scr(rot(hdx(upper(np.array([[0, 5.7, 0.0]])))))[0]
    return float(hp[0]), float(hp[1]), (float(hand[0]), float(hand[1]))
