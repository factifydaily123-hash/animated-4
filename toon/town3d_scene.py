"""toon/town3d_scene.py - the TOWN story in REAL 3D (STORY_STYLE=town, TOWN_ENGINE=3d).

Same scene dict as toon/town2d.py (cast paths, vanish, crowd, mood, cam, fx ...), but the world is toon/town3d.py:
textured houses / shops / plaza + fountain, real perspective camera with parallax, sun / moon / lamps, shadows, fog.
People are the channel's block avatars (toon/roblox.py) placed at real 3D positions (1 unit = 1 m, hero 1.95 m), depth-sorted
together with the buildings and trees, so nobody is ever bigger than a house and everything occludes correctly.

render_scene(frame_idx, fps, scene, talk_lookup=None, t_offset=0.0) -> BGR uint8 (H, W, 3)      (same API as town2d)

Rules that keep the picture clean:
  * ONE fixed place per location (plaza / home street / shop street / bakery) in every light -> same buildings across cuts.
  * Camera = town3d.Rig (smooth dolly / orbit / float) + a gentle follow; shake only as a short decaying hit at an impact.
  * Camera x is kept on the road, subjects stay between the trees, the crowd stands BEHIND the named people -> nothing blocks the view.
"""
import math

import cv2
import numpy as np

from toon import flat2d as F
from toon import roblox as RB
from toon import town2d as T2
from toon import town3d as T3
from toon import town_actors as A
from toon import town_env as E
from toon.flat2d import W, H, clamp, lerp

M = 0.013                      # metres per town unit (hero 150 units = 1.95 m)
LANE0 = 0.86                   # lane of the hero / named people = the plane the camera is framed on
DEPTH_M = 8.0                  # metres per lane (lane up = closer to the camera)
BG_OF = {"day": "square", "golden": "street", "gloomy": "street", "dusk": "dusk", "night": "town"}
TINT = {"day": (1.0, 1.0, 1.0), "golden": (1.08, .94, .80), "gloomy": (.86, .88, .94), "dusk": (.94, .78, .86), "night": (.66, .72, 1.0)}

# --- town roles as block avatars (same colours as the 2D cast so people stay recognisable)
RB.WHO.update({
    "teacher": dict(shirt=(88, 150, 126), pants=(60, 70, 90), skin="tan", hair=(90, 56, 44), style="long", hat=None, cape=None),
    "mailman": dict(shirt=(52, 92, 168), pants=(40, 50, 80), skin="tan", hair=(70, 60, 54), style="block", hat="beanie", cape=None),
    "mayor": dict(shirt=(120, 52, 70), pants=(50, 40, 50), skin="pale", hair=(190, 190, 196), style="block", hat="tophat", cape=None),
    "baker": dict(shirt=(250, 244, 232), pants=(110, 90, 70), skin="pale", hair=(110, 80, 56), style="block", hat=None, cape=None),
    "artist": dict(shirt=(226, 150, 60), pants=(60, 40, 90), skin="tan", hair=(60, 40, 90), style="long", hat=None, cape=None),
    "farmer": dict(shirt=(96, 140, 90), pants=(110, 90, 60), skin="tan", hair=(130, 104, 70), style="block", hat="beanie", cape=None),
    "grandpa": dict(shirt=(146, 104, 72), pants=(80, 70, 60), skin="pale", hair=(200, 200, 204), style="block", hat=None, cape=None),
    "cop": dict(shirt=(52, 84, 150), pants=(36, 46, 80), skin="brown", hair=None, style="none", hat="helmet", cape=None),
    "mom": dict(shirt=(84, 114, 160), pants=(60, 60, 90), skin="pale", hair=(188, 138, 88), style="long", hat=None, cape=None),
    "dad": dict(shirt=(70, 124, 92), pants=(60, 60, 70), skin="tan", hair=(52, 40, 36), style="block", hat=None, cape=None),
    "neighbor": dict(shirt=(64, 150, 160), pants=(70, 70, 90), skin="tan", hair=(120, 96, 70), style="block", hat=None, cape=None),
    "jay": dict(shirt=(232, 176, 52), pants=(50, 50, 70), skin="brown", hair=(32, 30, 38), style="block", hat=None, cape=None),
    "stranger": dict(shirt=(30, 30, 38), pants=(24, 24, 30), skin="pale", hair=None, style="none", hat="hood", cape=None),
    "woman": dict(shirt=(196, 70, 70), pants=(50, 40, 50), skin="pale", hair=(38, 30, 34), style="long", hat=None, cape=None),
    "boss": dict(shirt=(44, 56, 96), pants=(36, 36, 46), skin="tan", hair=(150, 150, 156), style="block", hat=None, cape=None),
    "friend": dict(shirt=(236, 128, 64), pants=(60, 70, 100), skin="tan", hair=(40, 30, 28), style="block", hat=None, cape=None),
})
RB.WHO["kid"] = dict(shirt=(244, 130, 32), pants=(60, 100, 170), skin="tan", hair=(60, 40, 30), style="block", hat="cap", cape=None)
RB.WHO["mayor"].update(shirt=(128, 84, 48), pants=(74, 50, 34), trim=(92, 58, 34), coat=True)
RB.NPCS["n5"]["shirt"] = (186, 170, 146)          # villagers never look like the hero
RB.NPCS["n7"]["shirt"] = (150, 116, 156)
NPC_KEYS = list(RB.NPCS)

ACT3 = {"auto": "idle", "run": "run", "wave": "wave", "point": "point", "cheer": "cheer", "shock": "scared", "think": "think", "facepalm": "shrug",
        "clap": "clap", "shrug": "shrug", "scratch": "think", "tremble": "scared", "hide": "scared", "jump": "jump", "salute": "raise",
        "dance": "cheer", "cower": "scared", "look": "gawk", "sneak": "walk", "talk": "idle", "laugh": "laugh",
        "rub": "rub", "recoil": "recoil", "cover": "cover", "reach": "reach", "lookaround": "lookaround", "hug": "hug"}
EXPR3 = {"neutral": "smile", "smile": "smile", "happy": "smile", "excited": "smile", "proud": "smile", "smug": "smirk", "worry": "worry", "confused": "worry",
         "thinking": "worry", "sad": "sad", "cry": "cry", "shock": "shock", "scared": "shock", "surprised": "shock", "gasp": "shock", "awe": "shock",
         "fear": "shock", "angry": "angry", "laugh": "smile"}

_PLACE = {}


# ------------------------------------------------------------------ fixed places (same street in every light)
def _world():
    return T3._world("square")


def _count(kind, z):
    return sum(1 for u in _world()["units"] if u["kind"] == kind and u["z1"] > z - 2 and u["z0"] < z + 10)


def _no_car(z):
    cars = [b["z"] for b in _world()["boxes"] if b["k"] == "car"]
    return all(abs(c - z) > 5 for c in cars)


def _clear(z):
    for k in range(0, 40):
        for sg in (1, -1):
            zz = z + sg * k * 1.5
            if _no_car(zz):
                return zz
    return z


def place(at, spot=None):
    """-> (zf, side). zf = street position the camera frames, side = side of the street where the key building is (+1 / -1 / 0)."""
    key = (at, spot)
    if key in _PLACE:
        return _PLACE[key]
    side = 0
    if spot == "BAKERY":
        shop0 = T3._lib("square")["shops"][0]
        us = [u for u in _world()["units"] if u["ent"] is shop0]
        if us:
            u = us[0]
            zf, side = (u["z0"] + u["z1"]) / 2, u["side"]
        else:
            zf = max(range(-20, 170, 2), key=lambda z: _count("shop", z))
    elif at in ("square", "stage", "fountain") or spot in ("stage", "fountain", "square"):
        zf = T3.PLAZA_Z - (8.0 if at == "fountain" else 12.0)
    elif at in ("shops", "cart"):
        zf = _clear(max((z for z in range(-20, 170, 2) if abs(z - T3.PLAZA_Z) > T3.PLAZA_R + 4), key=lambda z: _count("shop", z)))
    elif at == "home":
        zf = _clear(max((z for z in range(-20, 170, 2) if abs(z - T3.PLAZA_Z) > T3.PLAZA_R + 4), key=lambda z: _count("house", z)))
    else:
        zf = _clear(86.0)
    _PLACE[key] = (zf, side)
    return zf, side


# ------------------------------------------------------------------ small helpers
def _shot_cam(cs):
    z0, z1 = float(cs.get("z0", 1.6)), float(cs.get("z1", cs.get("z0", 1.6)))
    zv = (z0 + z1) / 2
    shot = "mid" if zv >= 2.4 else ("far" if zv >= 1.45 else "wide")      # people stay small next to the buildings; close-ups only for big feelings
    if abs(float(cs.get("roll1", 0)) - float(cs.get("roll0", 0))) > 1.0 and abs(float(cs.get("x1", 0)) - float(cs.get("x0", 0))) > 100:
        name = "orbit"
    elif z1 > z0 + .08:
        name = "push_in"
    elif z1 < z0 - .08:
        name = "pull_out"
    else:
        name = "float"
    return shot, name


def _expr(a, t):
    e = A._timeline(a, "exprs", t, a.get("expr", "neutral"))
    if a.get("expr2") and t >= float(a.get("expr2_t", 1e9)):
        e = a["expr2"]
    return EXPR3.get(e, "smile")


def _phase_t(ph, run):
    """avatar walk time from the distance-based phase (feet keep pace with the ground)."""
    return ph / ((3.4 if run else 2.2) * math.pi)


# ------------------------------------------------------------------ crowd (3D people behind the named cast)
def _crowd(c, people, t, to_w, rig, items, bubbles):
    x0, x1 = float(c.get("x0", 1100)), float(c.get("x1", 1900))
    span = max(200.0, x1 - x0)
    focus = c.get("focus")
    cv = c.get("vanish_t")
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
        x, face, act, expr, run = p["x"], p["face"], "idle", "smile", False
        tt, back = t + p["ph0"], False
        if c.get("mode") in ("walk", "run") and mode not in ("walk", "run"):
            x = x0 + ((p["x"] - x0 + p["dir"] * p["sp"] * (2.3 if c["mode"] == "run" else 1.0) * t_react) % span)
        if focus is not None and mode not in ("walk", "run"):
            face = 1 if focus > x else -1
        if mode in ("walk", "run"):
            run = mode == "run"
            sp = p["sp"] * (2.3 if run else 1.0)
            x = x0 + ((p["x"] - x0 + p["dir"] * sp * t) % span)
            face, act = p["dir"], ("run" if run else "walk")
            tt = _phase_t(p["ph0"] + sp * t / (.25 * p["h"] * A.LS(p["lane"])), run)
        elif mode == "cheer":
            act = "cheer"
        elif mode == "laugh":
            act = "laugh"
        elif mode == "gasp":
            act, expr = ("recoil", "shrug", "point", "lookaround")[p["s"] % 4], "shock"
        elif mode == "clap":
            act = "clap"
        elif mode == "point":
            act, expr = "point", "worry"
        elif mode == "worry":
            expr, act = "worry", ("think" if p["s"] % 4 == 0 else "idle")
        elif mode == "sad":
            expr = "sad"
        else:                                                           # idle: some look around, some shrug
            act = ("idle", "gawk", "idle", "shrug", "idle", "idle", "gawk")[p["s"] % 7]
        lx, lz = to_w(x, p["lane"], 9.0)
        wx, wz = rig.local_to_world(lx, lz)
        who = NPC_KEYS[p["s"] % len(NPC_KEYS)]
        hk = .92 + (p["h"] - 112) / 26.0 * .12
        seed = p["s"] * .7
        if vt_p is not None and t >= vt_p:
            if t - vt_p < A.POOF_T:
                items.append(dict(wx=wx, wz=wz, fn=(lambda wx=wx, wz=wz, hk=hk, ag=t - vt_p: _poof(rig, wx, wz, hk, ag))))
            continue
        items.append(dict(wx=wx, wz=wz, fn=(lambda wx=wx, wz=wz, hk=hk, who=who, tt=tt, act=act, expr=expr, face=face, seed=seed, back=back:
                                            _draw_person(rig, wx, wz, hk, who, tt, act, expr, face, seed, back, 0.0))))


def _poof(rig, wx, wz, hk, age):
    cx, fy, hh, zc = rig.screen(wx, wz, hk)
    if zc > .8 and age < A.POOF_T:
        A._poof(_IMG[0], cx, fy, hh, age)


_IMG = [None]


def _draw_person(rig, wx, wz, hk, who, tt, act, expr, face, seed, back, talk, lid=0.0, strain=0.0):
    cx, fy, hh, zc = rig.screen(wx, wz, hk)
    if zc < .8 or hh < 14 or not -hh < cx < W + hh:
        return None
    RB.CTX.update(lid=lid, strain=strain, age=9.0, talk=talk, look=0.0, beat=0.0, status=None)
    return RB.draw_avatar(_IMG[0], cx, fy, hh, who, tt, act, expr, -1 if face < 0 else 1, "none", "gold", seed, back=back), (cx, fy, hh)


# ------------------------------------------------------------------ scene
def render_scene(frame_idx, fps, scene, talk_lookup=None, t_offset=0.0):
    fps = max(1, int(fps))
    dur = max(.1, float(scene.get("duration", 3.0)))
    t = frame_idx / float(fps)
    if scene.get("design_dur"):
        design = float(scene["design_dur"])
        t, dur = t * design / dur, design
    actors = scene.get("cast") or []
    for a in actors:
        if "_pts" not in a:
            A.prep_actor(a, dur)
    mood = scene.get("mood", "day")
    m = mood if isinstance(mood, str) else mood[-1]
    bg = BG_OF.get(m, "street")
    at, spot = scene.get("at", "square"), scene.get("spot")
    zf, side = place(at, spot)
    ref = float(scene.get("base", E.ZONES.get(at, 1400)))
    off = side * 2.4 if side else 0.0

    def to_w(x, lane, lim=5.2):
        return max(-lim, min(lim, (x - ref) * M + off)), -(lane - LANE0) * DEPTH_M

    cs = scene.get("cam") or {}
    shot, cam_name = _shot_cam(cs)
    if cs.get("steady"):
        cam_name = "tilt_up" if cs.get("tilt") else "steady"
    pm = mood if isinstance(mood, str) else mood[0]
    mk = A.ease(clamp(t / min(1.6, dur)))                               # light eases from the previous scene's mood
    RB.CTX["noblink"] = bool(scene.get("noblink"))
    RB.CTX["tint"] = tuple(lerp(p0, p1, mk) for p0, p1 in zip(TINT.get(pm, TINT["day"]), TINT.get(m, TINT["day"])))
    shake, beats = None, []
    if cs.get("shake"):
        t_imp = float(cs.get("shake_t", (cs.get("pop") or [0.0])[0]))
        shake, beats = (min(1.0, float(cs["shake"]) * 12.0), t_imp), [t_imp]
    n = max(1, min(len(actors), 4))
    yaw0 = (.85 * side) if (spot == "BAKERY" and side) else 0.0
    rig = T3.Rig(bg, scene, [{}] * n, shot, cam_name, t, dur, beats, shake, zf=zf, dirn=1, yaw0=yaw0)
    rig.clear_r = 10.0
    rig.blend(BG_OF.get(pm, "street"), mk)
    if cs.get("pulse") is not None:                                      # smooth push-in and release at the blink
        u = (t - float(cs["pulse"])) / .7
        if 0 < u < 1:
            fwd = rig.M[2]
            rig.pos = rig.pos + np.array([fwd[0], 0.0, fwd[2]]) * (.22 * math.sin(math.pi * u) ** 2)
    # ---- camera follows the subject gently (lagged + averaged = glide), never leaves the road
    pts = []
    fol = cs.get("follow")
    fa = next((a for a in actors if fol and fol in (a.get("id"), a.get("who"))), None)
    if fa is not None:
        for o in (-.3, -.15, 0, .15, .3):
            x, d = A._pos(fa["_pts"], max(0.0, t - .30 + o))
            pts.append(to_w(x, d))
        zk = .6
    else:
        for a in actors:
            x, d = A._pos(a["_pts"], 0.0)
            pts.append(to_w(x, d))
        zk = 1.0
    if pts:
        fx_, fz_ = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        if fa is not None:
            fx_ += float(cs.get("fx", 0)) * M * .5
        w0, w1 = rig.local_to_world(0, 0), rig.local_to_world(fx_, fz_ * zk)
        rig.pos = rig.pos + np.array([w1[0] - w0[0], 0.0, w1[1] - w0[1]])
    rig.pos[0] = max(-4.4, min(4.4, rig.pos[0]))

    base = np.zeros((H, W, 3), np.uint8)
    _IMG[0] = base
    bubbles, items = [], []
    # ---- named people
    for a in actors:
        x, d = A._pos(a["_pts"], t)
        x2, d2 = A._pos(a["_pts"], t + .06)
        x1, d1 = A._pos(a["_pts"], t - .06)
        vx, vz = (x2 - x1) / .12, (d2 - d1) / .12 * A.DEPTHK
        speed = math.hypot(vx, vz)
        face0 = float(a.get("face", 1))
        if a.get("face2_t") is not None:
            face0 = lerp(face0, float(a.get("face2", -face0)), A.ease((t - float(a["face2_t"])) / .3))
        wgt = 0.0 if a.get("lock") else clamp(abs(vx) / 14.0)
        face = lerp(face0, clamp(vx / 25.0, -1, 1), wgt)
        act, a0 = A._act(a, t)
        moving = speed > 25 and act in ("auto", "run", "sneak")
        run = act == "run"
        back = moving and abs(vz) > abs(vx) * .7 and vz < 0
        action = ("run" if run else "walk") if moving else ACT3.get(act, "idle")
        ph = A._phase(a, t)
        seed = float(a.get("seed", 1)) * .9
        tt = _phase_t(ph, run) if moving else t + seed
        tk = a.get("talk") or []
        if tk and not isinstance(tk[0], (list, tuple)):
            tk = [tk]
        talk = (.35 + .65 * abs(math.sin(t * 13 + seed))) if (act == "talk" or any(r0 <= t < r1 for r0, r1 in tk)) else 0.0
        lx, lz = to_w(x, d)
        wx, wz = rig.local_to_world(lx, lz)
        who = a.get("who", "hero")
        hk = T3.HEIGHT_K.get(who, 1.0) * float(a.get("size", 1.0))
        expr = _expr(a, t)
        vt = None if a.get("vanish") is None else float(a["vanish"])
        ba = a.get("blink_at")
        lid = 0.0 if ba is None else clamp((t - (float(ba) - .42)) / .28)
        strain = float(a.get("strain", 0.0))
        bub, emo = a.get("bubble"), a.get("emote")

        def fn(wx=wx, wz=wz, hk=hk, who=who, tt=tt, action=action, expr=expr, face=face, seed=seed, back=back, talk=talk, vt=vt, bub=bub, emo=emo, t=t, lid=lid, strain=strain):
            if vt is not None and t >= vt:                              # gone: only the poof is left
                if t - vt < A.POOF_T:
                    _poof(rig, wx, wz, hk, t - vt)
                return
            r = _draw_person(rig, wx, wz, hk, who, tt, action, expr, face, seed, back, talk, lid, strain)
            if not r:
                return
            (tx, ty), (cx, fy, hh) = r[0], r[1]
            hx, hy, rr = cx, ty + hh * .12, hh * .11
            if bub and bub["t0"] <= t < bub["t1"]:
                bubbles.append((hx, hy, rr, bub["text"], clamp((t - bub["t0"]) / .15) * clamp((bub["t1"] - t) / .15)))
            if emo and emo["t0"] <= t < emo["t1"]:
                bubbles.append((hx, hy, rr, ("emote", emo["k"], t - emo["t0"]), clamp((emo["t1"] - t) / .2)))
        items.append(dict(wx=wx, wz=wz, fn=fn))
    # ---- crowd (behind the named people)
    crowds = scene.get("crowd") or []
    if isinstance(crowds, dict):
        crowds = [crowds]
    for ci, c in enumerate(crowds):
        if "_p" not in c:
            c["_p"] = A.make_crowd(c, int(c.get("seed", int(scene.get("seed", 1)) * 31 + ci)))
        _crowd(c, c["_p"], t, to_w, rig, items, bubbles)
    rig.subjects = []
    for a in actors:
        x, d = A._pos(a["_pts"], t)
        q = rig.screen(*rig.local_to_world(*to_w(x, d)), 1.0)
        rig.subjects.append((q[0], q[3]))
    # ---- the 3D world (sky, ground, houses, shops, trees, lamps, fountain) + everyone, depth-sorted
    lights = T3.draw(base, rig, t, items, "none")
    for lx_, ly_, lr_, lc_, lg_ in lights:
        T3._glow(base, lx_, ly_, lr_, lc_, lg_)
    RB.CTX.update(lid=0.0, strain=0.0)
    if m in ("golden", "dusk", "night"):                                # soft bloom around lamps, windows and the moon
        sm = cv2.resize(base, (W // 6, H // 6), interpolation=cv2.INTER_AREA)
        sm = cv2.GaussianBlur(cv2.subtract(sm, (150, 150, 150, 0)), (0, 0), 6)
        base = cv2.addWeighted(base, 1.0, cv2.resize(sm, (W, H)), .7 * mk, 0)
    for k in scene.get("fx") or []:
        kind, t0 = (k, 0.0) if isinstance(k, str) else (k[0], float(k[1]))
        E.fx(base, kind, t, int(scene.get("seed", 1)), t0)
    for b in bubbles:
        T2._bubble(base, *b)
    base = cv2.convertScaleAbs(base, alpha=1.05, beta=-5)               # a little contrast (not flat)
    base = F.vignette(base, .30, (14, 10, 22))
    rl = rig.roll
    if abs(rl) > .08:
        base = cv2.warpAffine(base, cv2.getRotationMatrix2D((W / 2, H / 2), rl, 1 + .02 * abs(rl)), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT101)
    if scene.get("end_card"):
        base = (base.astype(np.float32) * .42).astype(np.uint8)
        F.render_end_card(base, scene["end_card"], t)
    if scene.get("badge") and t >= .6:
        F._pill(base, scene["badge"], W / 2, H * .052, F.font(F.R(24)), F.GOLD + (255,), (60, 40, 30), 24, 9, alpha=clamp((t - .6) / .25))
    if scene.get("tag"):
        F._pill(base, scene["tag"], W / 2, H * .845, F.font(F.R(26)), F.GOLD + (255,), (44, 32, 30), F.R(26), F.R(9))
    return np.ascontiguousarray(cv2.cvtColor(base, cv2.COLOR_RGB2BGR))
