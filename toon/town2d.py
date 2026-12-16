"""toon/town2d.py - flat-2D TOWN scenes (style "town"). NO 3D: layered 2D parallax, full-body people, crowd, mood/lighting, 2D camera.

render_scene(frame_idx, fps, scene, talk_lookup=None, t_offset=0.0) -> BGR uint8 (H, W, 3)    (same API as flat2d / world)

scene fields (all optional):
  at        : home | street | fountain | square | stage | shops | cart      (default camera spot)
  mood      : day | golden | dusk | night | gloomy   OR  ["day","dusk"] (smooth lighting shift)   mood_t: [t0, t1]
  cast      : [ {id, who, x, lane, face, emote:{k,t0,t1} (!|?|!?|...|heart|anger|idea|sparkle), expr, exprs:[[t,expr]], path:[[t,x,(lane)],...], acts:[[t0,t1,act]], talk:[t0,t1], bubble:{text,t0,t1}, size} ]
              who = hero|mom|jay|woman|kid|dad|boss|stranger|cop|girl|grandpa|teacher|friend|neighbor|mayor|baker|artist|farmer
              act = auto(walk/idle) | run | wave | point | cheer | shock | think | facepalm | clap | talk | shrug | scratch | tremble | hide | jump | salute | dance | cower | look | sneak
  crowd     : {n, x0, x1, lanes:[a,b], mode, react, react_t, focus}  (or a list of them)   mode/react = idle|walk|run|cheer|gasp|clap|point|worry|sad
  cam       : {x0,x1, z0,z1, ty0,ty1, ease:inout|linear, follow:<id>, fx, shake, pop:[t,amt], dur}      cam2 + cut_t = hard cut inside the scene
  fx        : ["confetti","rain","fireflies","leaves","dust"]  or [["confetti", t0], ...]
  stage_text, badge, tag, end_card
  vanish    : on a cast member: second at which he disappears in a poof;  on a crowd: vanish_t = second at which the crowd starts to disappear (wave)
  props     : apple / cart / splash with freeze effects (see toon/town_power.py)
  design_dur: seconds the keyframes were written for; they are rescaled to the actual scene length
  sfx       : [[position 0..1, name, gain]]  (mixed by render_story.py)
"""
import math

import cv2
import numpy as np

from toon import flat2d as F
from toon import town_actors as A
from toon import town_env as E
from toon import town_power as P
from toon.flat2d import W, H, S, clamp, lerp, ease


def _cam(sc, t, dur, actors):
    cs = sc.get("cam") or {}
    t_loc, d = t, dur
    cut = sc.get("cut_t")
    if sc.get("cam2") and cut is not None:
        if t >= float(cut):
            cs, t_loc, d = sc["cam2"], t - float(cut), max(.3, dur - float(cut))
        else:
            d = max(.3, float(cut))
    d = float(cs.get("dur", d))
    u = clamp(t_loc / max(.1, d))
    e = u if cs.get("ease") == "linear" else ease(u)
    x0 = float(cs.get("x0", E.ZONES.get(sc.get("at", "square"), 1400)))
    x1 = float(cs.get("x1", x0))
    z0 = float(cs.get("z0", 1.4)); z1 = float(cs.get("z1", z0))
    y0 = float(cs.get("ty0", .10)); y1 = float(cs.get("ty1", y0))
    x, z, ty = lerp(x0, x1, e), lerp(z0, z1, e), lerp(y0, y1, e)
    fol = cs.get("follow")
    if fol:
        for a in actors:
            if fol in (a.get("id"), a.get("who")):
                ax = sum(A._pos(a["_pts"], max(0.0, t - .30 + o))[0] for o in (-.3, -.15, 0, .15, .3)) / 5      # lagged + averaged = glide, no hunting
                x = ax + float(cs.get("fx", 0))
                break
    x += math.sin(t * .45) * 1.6                                         # very slow float only (no jitter, no zoom breathing, no roll noise)
    pop = cs.get("pop")
    if pop and t >= float(pop[0]):                                       # impact punch-in: smooth attack (~0.1 s) then ease out, never a snap
        dt = t - float(pop[0])
        z *= 1 + float(pop[1]) * (dt / .10) * math.exp(1 - dt / .10)
    sh = float(cs.get("shake", 0))
    shx = shy = 0.0
    if sh:                                                               # shake ONLY as a short decaying hit at the impact moment (shake_t, default = pop time / scene start)
        t_imp = float(cs.get("shake_t", pop[0] if pop else 0.0))
        dt = t - t_imp
        if 0 <= dt < .55:
            dec = math.exp(-dt * 7.5) * min(1.0, dt / .03)
            shx = math.sin(dt * 46) * sh * S * 6 * dec
            shy = math.cos(dt * 39) * sh * S * 4 * dec
    c = E.Cam(x, z, ty, shx, shy)
    c.roll = lerp(float(cs.get("roll0", 0)), float(cs.get("roll1", cs.get("roll0", 0))), e)      # intentional dutch tilt only
    return c


def _emote(img, hx, hy, r, kind, age, al):
    cx, cy = hx + r * .95, hy - r * 1.95 + math.sin(age * 4) * r * .04
    sc = min(1.0, age / .18) ** .5 * (1 + .12 * math.exp(-age * 8)) * .62      # small pop-in icon (was oversized)
    ow = max(2, int(r * .08))
    if kind in ("!", "?", "!?", "..."):
        col = {"!": (255, 72, 72), "?": (255, 214, 80), "!?": (255, 140, 60), "...": (255, 255, 255)}[kind]
        spr = E.text_sprite(kind, max(14, int(r * 1.7)), col, (44, 36, 48), max(3, int(r * .12)))
        spr = cv2.resize(spr, None, fx=sc, fy=sc, interpolation=cv2.INTER_LINEAR) if sc < .98 or sc > 1.02 else spr
        E.blit(img, spr, cx, cy, al)
        return
    k = r * .9 * sc
    if kind == "heart":
        pts = []
        for i in range(36):
            a = i / 36 * 2 * math.pi
            pts.append((cx + 16 * math.sin(a) ** 3 * k / 16, cy - (13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)) * k / 16 * 1.05))
        F.poly(img, pts, (238, 78, 116), ow)
    elif kind == "idea":
        F.circ(img, (cx, cy), k * .62, (255, 226, 90), ow)
        F.rrect(img, cx - k * .24, cy + k * .55, cx + k * .24, cy + k * .88, int(k * .1), (150, 150, 160), ow)
        for a in (-2.2, -1.57, -.94):
            cv2.line(img, (int(cx + math.cos(a) * k * .85), int(cy + math.sin(a) * k * .85)), (int(cx + math.cos(a) * k * 1.2), int(cy + math.sin(a) * k * 1.2)), (255, 226, 90), ow + 1, cv2.LINE_AA)
    elif kind == "anger":
        c = (224, 48, 48)
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            cv2.ellipse(img, (int(cx + sx * k * .5), int(cy + sy * k * .5)), (int(k * .42), int(k * .42)), 0, 0 if sx * sy > 0 else 180, (90 if sx * sy > 0 else 270), c, ow + 2, cv2.LINE_AA)
    else:                                                            # sparkle
        for ox, oy, rr in ((0, 0, k), (k * 1.0, k * .6, k * .5), (-k * .8, k * .7, k * .4)):
            F.poly(img, [(cx + ox, cy + oy - rr), (cx + ox + rr * .28, cy + oy - rr * .28), (cx + ox + rr, cy + oy), (cx + ox + rr * .28, cy + oy + rr * .28),
                         (cx + ox, cy + oy + rr), (cx + ox - rr * .28, cy + oy + rr * .28), (cx + ox - rr, cy + oy), (cx + ox - rr * .28, cy + oy - rr * .28)], (255, 236, 130), ow)


def _bubble(img, hx, hy, r, text, al):
    if isinstance(text, tuple):                                      # ("emote", kind, age)
        return _emote(img, hx, hy, r, text[1], text[2], al)
    spr = E.text_sprite(text, max(10, int(r * .95)), (44, 36, 48), (255, 255, 255), 0)
    h, w = spr.shape[:2]
    cx, cy = hx + r * 1.5, hy - r * 2.3
    base = img.copy() if al < .98 else img
    F.rrect(base, cx - w / 2 - r * .4, cy - h / 2 - r * .15, cx + w / 2 + r * .4, cy + h / 2 + r * .15, int(r * .5), (255, 255, 255), max(2, int(r * .06)))
    F.poly(base, [(cx - r * .5, cy + h / 2 + r * .1), (cx - r * .1, cy + h / 2 + r * .1), (hx + r * .6, hy - r * 1.2)], (255, 255, 255), max(2, int(r * .06)))
    F.rrect(base, cx - w / 2 - r * .35, cy + h / 2 - r * .1, cx - r * .12, cy + h / 2 + r * .14, 0, (255, 255, 255), 0)
    E.blit(base, spr, cx, cy)
    if base is not img:
        img[:] = cv2.addWeighted(img, 1 - al, base, al, 0)


def render_scene(frame_idx, fps, scene, talk_lookup=None, t_offset=0.0):
    fps = max(1, int(fps))
    dur = max(.1, float(scene.get("duration", 3.0)))
    t = frame_idx / float(fps)
    if scene.get("design_dur"):                                  # stretch all keyframes to the real voice length (stays in sync)
        design = float(scene["design_dur"])
        t, dur = t * design / dur, design
    actors = scene.get("cast") or []
    for a in actors:
        if "_pts" not in a:
            A.prep_actor(a, dur)
    cam = _cam(scene, t, dur, actors)
    mt = scene.get("mood_t") or [0, dur]
    pal = E.pal_at(scene.get("mood", "day"), clamp((t - mt[0]) / max(.1, mt[1] - mt[0])))
    img = E.sky_img(pal)
    E.backdrop(img, cam, pal, t)
    E.ground(img, cam, pal, t)
    em, bubbles, items = [], [], []
    ax_scr = [cam.X(A._pos(a["_pts"], t)[0]) for a in actors]          # where the named people are on screen (keeps the view to them clear)
    for it in E.world():
        if it["k"] == "stage":
            it["text"] = scene.get("stage_text", "TOWN FEST")
        if it["k"] == "fgbush" and (cam.z > 1.25 or any(abs(cam.X(it["x"], it.get("p", 1.0)) - X0) < W * .34 for X0 in ax_scr)):
            continue                                                    # foreground greenery never covers the subject / close-ups
        items.append((it["lane"], (lambda im, fn=E.DRAW[it["k"]], it=it: fn(im, cam, it, t, em, pal))))
    crowds = scene.get("crowd") or []
    if isinstance(crowds, dict):
        crowds = [crowds]
    for ci, c in enumerate(crowds):
        if "_p" not in c:
            c["_p"] = A.make_crowd(c, int(scene.get("seed", 1)) * 31 + ci)
        A.crowd_items(c, c["_p"], t, cam, items)
    for a in actors:
        items.append(A.actor_item(a, t, dur, cam, bubbles))
    overlays = []
    for p in scene.get("props") or []:
        items.append(P.prop_item(p, t, cam, overlays))
    items.sort(key=lambda p: p[0])
    done = 0
    bk = clamp((cam.z - 1.55) / 1.1)
    if bk > .05 and actors:                                          # shallow focus: everything behind the actors goes soft on close shots (depth feel)
        fl = min(A._pos(a["_pts"], t)[1] for a in actors) - .03
        while done < len(items) and items[done][0] < fl:
            items[done][1](img)
            done += 1
        sm = cv2.resize(img, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
        sm = cv2.GaussianBlur(sm, (0, 0), (1.5 + 6.0 * bk) / 2)
        img = cv2.resize(sm, (W, H), interpolation=cv2.INTER_LINEAR)
    for _, fn in items[done:]:
        fn(img)
    E.grade(img, pal)
    E.emissive(img, em, pal)
    for fn in overlays:
        fn(img)
    for k in scene.get("fx") or []:
        kind, t0 = (k, 0.0) if isinstance(k, str) else (k[0], float(k[1]))
        E.fx(img, kind, t, int(scene.get("seed", 1)), t0)
    for b in bubbles:
        _bubble(img, *b)
    img = F.vignette(img, .30, (14, 10, 22))
    rl = getattr(cam, "roll", 0.0)
    if abs(rl) > .08:                                                # camera roll (dutch tilt / orbit); slight over-scale hides the corners
        img = cv2.warpAffine(img, cv2.getRotationMatrix2D((W / 2, H / 2), rl, 1 + .02 * abs(rl)), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT101)
    if scene.get("end_card"):
        img = (img.astype(np.float32) * .42).astype(np.uint8)
        F.render_end_card(img, scene["end_card"], t)
    if scene.get("badge") and t >= .6:
        F._pill(img, scene["badge"], W / 2, H * .052, F.font(F.R(24)), F.GOLD + (255,), (60, 40, 30), 24, 9, alpha=clamp((t - .6) / .25))
    if scene.get("tag"):
        F._pill(img, scene["tag"], W / 2, H * .845, F.font(F.R(26)), F.GOLD + (255,), (44, 32, 30), F.R(26), F.R(9))
    return np.ascontiguousarray(cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
