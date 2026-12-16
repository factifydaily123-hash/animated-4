"""TOWN-style series (STORY_STYLE=town): narrator 'you' ko ek chhote shehar ki ajeeb kahani sunata hai.
Screen par flat-2D town (toon/town2d.py): chalte-phirte log, bheed, mood/lighting shifts, 2D camera, har part ke end par A-or-B card.

API story_pov.py / story_roblox.py jaisi hai (story_gen.py seedha use karta hai): series ka plan (bible), har part ka prompt + schema,
validation (clean_pov), aakhri step (finalize_pov), offline fallback.

Gemini SIRF simple scene fields deta hai (at, mood, who, expr, act, move, crowd, fx, shot...). Positions / paths / camera / crowd ka
poora town-scene dict yahan code banata hai (_scene) - isliye Gemini ko x-coordinates ya camera numbers kabhi nahi likhne padte."""
import copy
import datetime
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
LEAD = "hero"                                                    # 'you' - har series mein hamesha pehla
POV_ROLES = {
    "hero": "YOU (hoodie, brown hair) - the viewer; the story is told to him as 'you'",
    "neighbor": "your friendly neighbour, brown hair, teal jacket - smiles a little too wide",
    "mayor": "the town mayor, grey hair, plum coat - always calm, always has a speech ready",
    "baker": "the baker, white apron - knows every secret because everyone buys bread",
    "artist": "the town artist, long purple hair, orange top - paints things nobody should have seen",
    "farmer": "the farmer, green vest - quiet, watches the road",
    "kid": "a kid in a purple hoodie who sees everything and says too much",
    "grandpa": "an old man with white hair in a brown coat - remembers how the town used to be",
    "cop": "the town police officer in blue - says 'it is nothing' too fast",
    "woman": "a stranger in a red coat with long dark hair",
    "mom": "your worried mother, long blonde hair, blue top",
    "jay": "your best friend, black hair, yellow shirt - knows more than he says",
    "stranger": "a mysterious person in a black hoodie who knows too much",
    "teacher": "a teacher with brown hair in a green top",
    "mailman": "the mailman in a blue uniform",
}
POV_WHO = tuple(POV_ROLES)
ZONES = {"home": 360, "street": 640, "fountain": 1150, "square": 1400, "stage": 1620, "shops": 2300, "cart": 2250}
MOODS = ("day", "golden", "dusk", "night", "gloomy")
EXPRS = ("neutral", "worry", "sad", "cry", "shock", "scared", "angry", "smile")
ACTS = ("auto", "run", "wave", "point", "cheer", "shock", "think", "facepalm", "clap", "shrug", "scratch", "tremble", "hide", "jump", "salute", "dance", "cower", "look", "sneak")
MOVES = ("stand", "walk_in", "walk_away", "run_in", "run_away", "walk_toward", "run_toward", "walk_with", "pace", "sneak")   # *_toward = walks at the camera (grows bigger, front view)
EMOTES = ("none", "!", "?", "!?", "...", "heart", "anger", "idea", "sparkle")                  # comic icon above the head
CROWDS = ("none", "idle", "walk", "run", "cheer", "gasp", "clap", "point", "worry", "sad")
CROWD_SIZES = ("small", "medium", "large")
CROWD_N = {"small": 6, "medium": 14, "large": 28}
FXS = ("none", "confetti", "rain", "fireflies", "leaves", "dust")
SHOTS = ("close", "xclose", "mid", "wide", "low", "two", "orbit", "track")
WPS = 2.7                                                        # narrator ki andazan raftaar (words/sec)
EXTRA = 1.3                                                      # har scene mein awaaz ke baad ka average reaction-waqt (LS_EXTRA ~1.6 tak)
SINGLE = os.environ.get("TOWN_SINGLE", "1") != "0"               # 1 = ek video = poori kahani (koi Part / A-or-B card / series nahi); 0 = purani series
MAX_SEC = float(os.environ.get("TOWN_MAX_SEC", "56" if SINGLE else "54"))   # single mode: end card nahi, isliye 56s tak; Short < 59.5s (render_story MAX_SEC)
MIN_SEC = float(os.environ.get("TOWN_MIN_SEC", "40" if SINGLE else "34"))
MIN_SCENES = 14 if SINGLE else 11
RULE = os.environ.get("TOWN_FORMAT", "rule").strip().lower() == "rule"      # rule = kuch-second ki "ajeeb rule + sab gayab" Short (reference); story = purani lambi kahani
if RULE:
    SINGLE = True
    MAX_SEC, MIN_SEC, MIN_SCENES = float(os.environ.get("RULE_MAX_SEC", "30")), float(os.environ.get("RULE_MIN_SEC", "8")), 5

GENRES = {   # har nayi series ek ALAG genre se; pichle 5 genres dobara nahi aate. Sab PG: koi gore/nafrat/asli log nahi.
    "town-rule": "a friendly town has ONE strange rule everybody follows and nobody explains (never look at the clock tower after dark)",
    "everyone-knows": "the whole town knows something about YOU and nobody will say what; they just smile",
    "festival-trap": "a big welcome festival is held for you, but the town needs something from you before sunset",
    "same-day": "the day keeps repeating, but only YOU notice; the town resets a little differently every time",
    "missing-person": "someone in town vanishes and everybody acts as if they never existed",
    "new-neighbour": "a new neighbour moves in and the whole street changes how it behaves",
    "the-double": "someone in town looks exactly like you and everybody treats them like the real you",
    "forbidden-place": "a place in town that is closed, and every townsperson gives a different reason",
    "countdown": "a countdown appears on town signs and only you can see it",
    "gift-from-town": "the town gives you a gift every morning and each gift is a clue to a secret",
}
GENRES_RULE = {   # RULE mode: har story = EK ajeeb rule + jo rule todta hai wo gayab. Sab PG (gayab = poof, koi gore nahi).
    "breathing": "in this town, anyone who breathes disappears",
    "blinking": "in this town, anyone who blinks disappears",
    "talking": "in this town, anyone who says a word disappears",
    "laughing": "in this town, anyone who laughs disappears",
    "moving": "in this town, anyone who moves disappears",
    "looking-up": "in this town, anyone who looks up at the sky disappears",
    "smiling": "in this town, anyone who smiles disappears",
    "sneezing": "in this town, anyone who sneezes disappears",
    "clapping": "in this town, anyone who claps disappears",
    "names": "in this town, anyone whose name is said out loud disappears",
    "sleeping": "in this town, anyone who closes their eyes for a second disappears",
    "lying": "in this town, anyone who tells a lie disappears",
}
if RULE:
    GENRES = GENRES_RULE
PREMISES = [   # sirf style ke liye (copy nahi)
    "You move to a friendly town where nobody looks at the clock tower after dark",
    "Every neighbour waves at exactly 8 a.m. and then goes back inside at exactly the same second",
    "The baker hands you a loaf with a note inside: 'Do not trust the mayor'",
    "A stage with your name on it appears in the square overnight",
    "The whole crowd turns to look at you and nobody blinks",
    "Every window in the street is lit, and every curtain is open",
]

BIBLE_RULES = """You plan a MINI-SERIES of animated 'what would YOU do' Shorts told by a narrator in SECOND PERSON ("You moved in yesterday...", "You walk to the square...").
Setting (fixed): ONE colourful small TOWN seen from the side: your home, a street, a fountain, the square with a stage, the shops. Townspeople walk around and gather in crowds that react (cheer, gasp, clap, point, worry). The light changes through the story (day, golden, dusk, night).
One part is posted per day. The series has {lo} to {hi} parts, then a brand new series starts. Every part ends on a cliffhanger where YOU must choose A or B; the LAST part pays off every mystery with a satisfying twist.
Reference style (do NOT copy): "This town has one rule. Nobody looks at the clock tower after dark. You moved in yesterday. Your neighbor smiles. A little too wide. Lanterns. Music. A stage with your name on it. The mayor shakes your hand. Then he leans close and whispers. Leave before sunset."
The topic must feel SUSPICIOUS, mysterious and impossible to scroll past: something is clearly going on, everyone in town knows except you, the clues are ordinary (a smile, a rule, a festival, a sign, a crowd, the clock tower). Keep it PG: no gore, no real people or brands, nothing hateful or dangerous to imitate.
Return: title (series name, 3-7 words, curiosity gap), topic (ONE specific sentence logline, must be new), total_parts ({lo}..{hi}), hud_label (ONE short label for the series' running number, max 24 chars, e.g. 'SMILES COUNTED', 'DAYS LEFT'), hud_start (its first value, max 14 chars), cast (3-5 exact names from the catalog, 'hero' FIRST, he is YOU), arc (exactly total_parts items: beat = what happens in that part in 1-2 sentences, stakes higher than the part before, no repeats; choice_a / choice_b = the two things YOU could do at the end of that part, max 4 words each; for the last part both = 'THE END').
CAST catalog: {cast}.
"""

RULES = """You write ONE PART of a mini-series of vertical animated 'what would YOU do' TOWN Shorts, 42-54 seconds, narrated by one energetic voice, in the style of the reference below.
REFERENCE (Part 1, study the rhythm): "This town has one rule. Nobody looks at the clock tower after dark. You moved in yesterday. Your neighbor smiles. A little too wide. You walk to the square. Everyone is setting up a festival. Lanterns. Music. A stage with your name on it. The mayor shakes your hand. Then he leans close and whispers. Leave before sunset. The whole crowd turns. Nobody is smiling now. You run. The streetlights flicker on, one by one. Someone is standing at the end of the street. It walks closer. It looks exactly like you. Behind you, the clock tower strikes thirteen. What do you do?"
VOICE: one energetic narrator, SECOND PERSON, present tense. Short punchy sentences (4-10 words), concrete details, a question or a reveal every 2-3 scenes, nothing explained away. Characters never speak aloud; their words sit inside the narration or in a tiny bubble (field 'say', max 3 words).
SIMPLE WORDS (the audience is 8-16 year olds, many not native English speakers): everyday words only, no idioms, no fancy words.
HOOK: the first scene is a COLD OPEN, max 10 words, a complete odd fact the viewer understands instantly (Part 1); on Parts 2+ scene 1 is the recap, max 12 words, starting 'Last time,' and scene 2 is a NEW shock at once.
LENGTH (hard rules, the video must stay under 54 seconds): EXACTLY 13-16 scenes. Each scene = ONE picture + ONE narration (usually 4-10 words, NEVER more than 12). TOTAL narration 70-95 words - HARD LIMIT 100 words. Count scenes and words before you answer.
SCENE FIELDS (the app builds positions, walking and the camera itself, you only choose):
 - at: home | street | fountain | square | stage | shops | cart (where the scene happens; use at least 3 different places per part, 'square' the most)
 - mood: day | golden | dusk | night | gloomy (the light; the story goes day -> golden -> dusk -> night as it gets scarier). mood_to (optional): a second mood the light slowly changes into during the scene.
 - who: the cast member in focus (cast names only; default hero). expr: neutral | worry | sad | cry | shock | scared | angry | smile. expr_to (optional): the face he changes to half way through (a reveal).
 - act (optional): auto | run | wave | point | cheer | shock | think | facepalm | clap.
 - move: stand | walk_in | walk_away | run_in | run_away (how 'who' moves in this scene; use walk/run in about a third of the scenes).
 - with (optional, max 2): other cast members standing next to 'who': each {who, expr, act}.
 - crowd: none | idle | walk | run | cheer | gasp | clap | point | worry | sad (the townspeople), crowd_size: small | medium | large. Use a crowd in at least 5 scenes, and let its mood match the story.
 - fx: none | confetti | rain | fireflies | leaves | dust.   shot: close | mid | wide (close for feelings, wide for crowds and big reveals; never the same shot 3 times in a row).
 - say (optional, max 3 words, a tiny speech bubble), stage_text (only at 'stage', max 3 words, e.g. 'WELCOME HOME'), tag (optional tiny label, max 3 words, e.g. 'DAY 1').
 - narration, duration (seconds, ~2.5-4).
Never the same picture twice in a row. The last scene you write stops right at the choice moment (the app adds the 'WHAT DO YOU DO? A / B' card by itself; do not write 'Part 2' or 'comment').
SERIES RULES: use ONLY the given cast (same people every part, never a new face). Part 1: hook in the first 2 seconds, 'badge' = a short ALL-CAPS line for the top pill (e.g. 'DAY 1 · WELCOME HOME'). Middle parts: recap first, then a NEW twist at once, escalate harder, end on a NEW cliffhanger, do NOT solve the main mystery. Final part: recap, then pay off EVERY mystery with a satisfying twist, last scene = strong closing line, no cliffhanger.
Also return: title (35-60 chars, curiosity gap, no part number), description (ONE hook sentence max 140 chars, no hashtags), tags (6-10), music_mood 'mysterious' or 'quirky', topic (specific, new), recap (ONE sentence max 25 words of what happened in THIS part), choice_a / choice_b (max 4 words each, empty for the final part), badge (only Part 1, else empty).
Keep it PG, mysterious and believable. No real people or brands.
"""


def cast_catalog():
    return "; ".join(f"{k} = {v}" for k, v in POV_ROLES.items())


def bible_rules(lo, hi):
    return BIBLE_RULES.format(lo=lo, hi=hi, cast=cast_catalog())


def pname(n):
    """Cast naam -> catalog naam (galat naam par None)."""
    n = re.sub(r"[^a-z]", "", str(n or "").lower())
    n = {"you": "hero", "narrator": "hero", "me": "hero", "mayor": "mayor"}.get(n, n)
    return n if n in POV_WHO else next((k for k in POV_WHO if n and (k.startswith(n) or n.startswith(k))), None)


def schema(strict=True):
    S = lambda **k: {"type": "STRING", **{a: b for a, b in k.items() if strict or a != "enum"}}
    wi = {"type": "OBJECT", "properties": {"who": S(enum=list(POV_WHO)), "expr": S(enum=list(EXPRS)), "act": S(enum=list(ACTS))}, "required": ["who"]}
    sc = {"type": "OBJECT", "properties": {
        "narration": S(), "duration": {"type": "NUMBER"}, "at": S(enum=list(ZONES)), "mood": S(enum=list(MOODS)), "mood_to": S(enum=list(MOODS)),
        "who": S(enum=list(POV_WHO)), "expr": S(enum=list(EXPRS)), "expr_to": S(enum=list(EXPRS)), "act": S(enum=list(ACTS)), "move": S(enum=list(MOVES)),
        "with": {"type": "ARRAY", "items": wi}, "crowd": S(enum=list(CROWDS)), "crowd_size": S(enum=list(CROWD_SIZES)), "fx": S(enum=list(FXS)),
        "shot": S(enum=list(SHOTS)), "emote": S(enum=list(EMOTES)), "say": S(), "stage_text": S(), "tag": S()},
        "required": ["narration", "at", "mood"]}
    return {"type": "OBJECT", "properties": {
        "topic": S(), "title": S(), "description": S(), "tags": {"type": "ARRAY", "items": S()}, "music_mood": S(enum=["mysterious", "quirky"]),
        "recap": S(), "choice_a": S(), "choice_b": S(), "badge": S(), "scenes": {"type": "ARRAY", "items": sc}},
        "required": ["topic", "title", "description", "tags", "music_mood", "scenes"]}


def part_prompt(S, n):
    N = S["total_parts"]
    done = "\n".join(f"Part {p['n']}: {p['recap']} (it ended on the choice: {p.get('choice_a', '')} OR {p.get('choice_b', '')})" for p in S["parts"]) or "(nothing yet, this is Part 1)"
    cast = ", ".join(f"{c} ({POV_ROLES.get(c, '')})" for c in S["cast"])
    return (f"{RULES}\nSERIES: \"{S['title']}\" - {S['topic']}\nTHIS IS PART {n} OF {N}.\nCAST (use ONLY these 'who' names): {cast}.\n"
            f"Running number for the story: '{S['hud_label']}' (last value: '{S.get('hud_value', '')}') - show it on a 'tag' or in the narration where it fits.\n"
            f"PLAN FOR THIS PART: {S['arc'][n - 1]['beat']}\nPREVIOUSLY:\n{done}\n")


def _txt(s, limit):
    import story_gen as G
    return G._line(s, limit)


def _pick(v, allowed, default=None):
    v = str(v or "").strip().lower()
    return v if v in allowed else default


def _who(v, cast):
    w = pname(v)
    if w and (w in cast or w == LEAD):
        return w
    return None


def est_sec(sc):
    return len(str(sc.get("narration") or "").split()) / WPS + EXTRA


# ------------------------------------------------------------------ camera / choreography helpers (all numbers are made here, Gemini only picks words)
K_HEAD = 150.0 / 1280.0                                           # hero height as a fraction of the frame height at zoom 1 (toon/town_actors.BASE_H)
SHOT_TAB = {                                                      # name: (zoom start, zoom end, head height start, head height end) - head height = where the face sits (0 top .. 1 bottom)
    "xclose": (2.8, 3.15, .42, .42), "close": (2.1, 2.45, .40, .40), "mid": (1.6, 1.85, .46, .46), "wide": (1.0, 1.14, .52, .52),
    "low": (1.9, 2.15, .30, .27), "two": (1.7, 1.85, .44, .44), "orbit": (1.6, 2.05, .44, .44), "track": (2.0, 2.25, .42, .42)}
ALT_SHOT = {"close": "low", "low": "xclose", "xclose": "close", "mid": "two", "two": "orbit", "orbit": "mid", "wide": "orbit", "track": "mid"}
STAND_EXPR = ("shock", "cry", "sad")                              # these feelings are played standing still
AUTO_ACT = {"shock": "shock", "scared": "cower", "worry": "scratch", "angry": "point", "smile": "wave", "sad": "facepalm", "cry": "facepalm"}
CALM_ACTS = ("look", "think", "talk", "shrug")
AUTO_EMOTE = {"shock": "!", "scared": "!", "worry": "...", "angry": "anger"}
ACT_EMOTE = {"think": "?", "scratch": "?", "shrug": "?", "look": "?", "dance": "sparkle", "cheer": "sparkle", "jump": "sparkle", "clap": "sparkle"}


def _ty(z, lane, head):
    """Camera 'ty' that puts the head of a person standing on depth lane `lane` at screen height `head` (0..1) when the zoom is z."""
    g = .585 + (.80 - .585) * lane
    foot = .66 + (g - .66) * z
    return round(foot - (head + .86 * K_HEAD * z * (.62 + .38 * lane)), 3)


def _path(move, x, lane, dd, i):
    """Mover path [[t, x, lane], ...] ending at (x, lane) for in-moves. Returns (pts, face, dirn). Walk speed ~125 units/s, run ~300."""
    T = round(dd * .97, 2)
    run = move.startswith("run")
    dist = (300 if run else 125) * dd * (.55 if move == "sneak" else .9)
    dirn = -1 if (x + dist > 2380 or (i % 4 == 1 and x > 900 and x - dist > 100)) else 1
    X = lambda v: max(60.0, min(2400.0, v))
    if move in ("walk_in", "run_in", "walk_with", "sneak"):
        return [[0, X(x - dirn * dist), lane], [T, X(x), lane]], dirn, dirn
    if move in ("walk_away", "run_away"):
        return [[0, X(x), lane], [T, X(x + dirn * dist), lane]], dirn, dirn
    if move in ("walk_toward", "run_toward"):                      # straight at the camera: the person grows bigger, front view
        l0, l1 = max(.66, lane - (.22 if run else .18)), min(.95, lane + .07)      # never closer to the crowd lanes (<= .60) than .66
        return [[0, X(x - dirn * dist * .15), l0], [T, X(x + dirn * dist * .12), l1]], dirn, 0
    if move == "pace":
        return [[0, X(x - 70), lane], [round(T * .35, 2), X(x + 90), lane], [round(T * .7, 2), X(x - 40), lane], [T, X(x + 60), lane]], 1, 1
    return [[0, x, lane]], 1, 1


def _scene(raw, cast, i=0, prev=None):
    """Gemini ka ek simple scene -> town2d scene dict (positions, walking paths, camera, crowd, emotes sab yahan banta hai)."""
    narr = _txt(raw.get("narration"), 20)
    if not narr:
        return None
    at = _pick(raw.get("at"), ZONES, "square")
    base = ZONES[at]
    m1 = _pick(raw.get("mood"), MOODS, "day")
    m2 = _pick(raw.get("mood_to"), MOODS)
    mood = [m1, m2] if m2 and m2 != m1 else m1
    vt = len(narr.split()) / WPS + 0.3                                   # awaaz ka andazan
    dur = round(min(max(vt + 1.5, 2.6), 6.5), 1)                         # design time: paths/camera run for the WHOLE shot (render stretches it to the real voice length)
    main = _who(raw.get("who"), cast) or LEAD
    expr = _pick(raw.get("expr"), EXPRS, "neutral")
    expr_to = _pick(raw.get("expr_to"), EXPRS)
    act = _pick(raw.get("act"), ACTS, "auto")
    move = _pick(raw.get("move"), MOVES, "stand")
    others = []
    if main != LEAD:
        others.append({"who": main, "expr": expr, "act": act, "main": True})
    for w in (raw.get("with") or [])[:2]:
        if isinstance(w, dict):
            ww = _who(w.get("who"), cast)
            if ww and ww != LEAD and all(o["who"] != ww for o in others):
                others.append({"who": ww, "expr": _pick(w.get("expr"), EXPRS, "neutral"), "act": _pick(w.get("act"), ACTS, "auto")})
    others = others[:2]
    hero_main = main == LEAD
    feeling = expr_to or expr
    if move == "stand" and i % 3 != 1 and expr not in STAND_EXPR and feeling != "shock":      # lots of walking: only every 3rd shot (or a big shock / sad beat) stands still
        move = ("walk_toward", "walk_in", "walk_with" if others else "pace", "walk_toward", "walk_in")[i % 5]
    if move == "walk_with" and not others:
        move = "walk_in"
    moving = move != "stand"
    if act == "auto" and not moving:                                      # standing people still act (no frozen mannequins)
        act = AUTO_ACT.get(expr) or CALM_ACTS[i % len(CALM_ACTS)]
        if act == "wave" and i % 2:
            act = "shrug"
    hero = {"id": LEAD, "who": LEAD, "lane": .86, "face": 1, "expr": expr if hero_main else _pick(raw.get("hero_expr"), EXPRS, "worry")}
    cast_l = [hero]
    for k, o in enumerate(others):
        cast_l.append({"id": o["who"], "who": o["who"], "x": base + 110 + k * 130, "lane": .86 - .05 * k, "face": -1, "expr": o["expr"]})
        if o["act"] != "auto":
            cast_l[-1]["acts"] = [[0.3, dur, o["act"]]]
    mover = cast_l[0] if hero_main else (cast_l[1] if len(cast_l) > 1 else cast_l[0])
    focus = mover if not hero_main else cast_l[0]
    if hero_main and act != "auto":
        hero["acts"] = [[0.3, dur, act]]
    elif not hero_main and act == "auto" and not moving:
        mover["acts"] = [[0.3, dur, AUTO_ACT.get(expr) or "talk"]]
    stand_x = base - 70
    hero["x"] = stand_x
    dirn = 1
    lane0 = lane1 = mover.get("lane", .86)
    mx = stand_x if mover is hero else mover["x"]
    if moving:
        pts, face, dirn = _path(move, mx, mover.get("lane", .86), dur, i)
        mover.pop("x", None)
        mover["path"], mover["face"] = pts, face
        lane0, lane1 = pts[0][2], pts[-1][2]
        if move.startswith("run"):
            mover["acts"] = [[0, dur, "run"]]
        elif move == "sneak":
            mover["acts"] = [[0, dur, "sneak"]]
        if move == "walk_with":                                       # companions walk next to him, a little ahead (depth + side by side)
            for k, c in enumerate(cast_l):
                if c is mover:
                    continue
                dx = (95 + 90 * k) * (1 if dirn >= 0 else -1) * (1 if mover is hero else -1)
                c0 = c.get("x", base)
                c.pop("x", None)
                c["path"] = [[t_, max(60, min(2400, x_ + dx)), c.get("lane", .86)] for t_, x_, _l in pts]
                c["face"] = face
    elif others and i % 2 == 0 and mover is hero:                     # others walk up to meet him
        for k, c in enumerate(cast_l[1:]):
            c0 = c.pop("x")
            c["path"] = [[0, min(2400, c0 + 300), c["lane"]], [round(dur * .8, 2), c0, c["lane"]]]
    fol_dir = dirn
    # ---- shot (never the same shot three times in a row)
    shot = _pick(raw.get("shot"), SHOTS, "mid")
    if moving and shot in ("mid", "close", "two", "orbit"):
        shot = "track"
    elif not moving and shot == "mid" and others:
        shot = "two"
    elif not moving and shot == "mid" and i % 4 == 3:
        shot = "low"
    if prev and prev.get("_shot") == shot and prev.get("_shot2") == shot:
        shot = ALT_SHOT.get(shot, "mid")
        if moving and shot in ("orbit", "two"):
            shot = "track"
    z0, z1, h0, h1 = SHOT_TAB[shot]
    if i % 3 == 2 and shot in ("mid", "close", "xclose", "track"):    # sometimes pull out instead of pushing in
        z0, z1 = z1, z0
    sgn = 1 if i % 2 else -1
    cx = mx + (45 * (1 if others and mover is hero else 0))
    if shot == "two" and len(cast_l) > 1:
        cx = (stand_x + cast_l[1].get("x", base + 110)) / 2
    cam = {"x0": cx, "x1": cx + (30 if i % 2 else -30), "z0": z0, "z1": z1, "ty0": _ty(z0, lane0, h0), "ty1": _ty(z1, lane1, h1)}
    if moving or shot == "track":
        cam = {"follow": mover["id"], "fx": 75 * fol_dir, "z0": z0, "z1": z1, "ty0": _ty(z0, lane0, h0), "ty1": _ty(z1, lane1, h1)}
    elif shot == "orbit":                                             # swing around him: the parallax + roll gives a real 3D orbit feel
        cam.update(x0=cx - 190 * sgn, x1=cx + 190 * sgn, roll0=-3.0 * sgn, roll1=3.0 * sgn)
    elif shot == "low":
        cam.update(roll0=-2.5 * sgn, roll1=-2.5 * sgn)
    if feeling in ("shock", "scared", "angry"):                       # impact: shake + pop + dutch tilt
        cam["shake"] = 0.06                                           # one short decaying hit at the reveal (not for the whole shot)
        cam["pop"] = [round(vt * 0.45, 2), 0.05]
        cam["shake_t"] = cam["pop"][0]
        if shot not in ("orbit", "low"):
            cam["roll0"], cam["roll1"] = 0.0, 3.5 * sgn
    out = {"narration": narr, "characters": [], "duration": dur, "design_dur": dur, "at": at, "base": base, "mood": mood, "seed": i + 1, "cam": cam, "cast": cast_l,
           "_shot": shot, "_shot2": prev.get("_shot") if prev else None}
    if expr_to and expr_to != expr:
        focus["exprs"] = [[round(vt * 0.5, 2), expr_to]]
    # ---- comic emote icon above the main person at the reveal
    emo = _pick(raw.get("emote"), EMOTES)
    if not emo or emo == "none":
        emo = AUTO_EMOTE.get(feeling)                                     # icons only for real shock / fear / anger beats (no constant "?" icons)
    if emo and emo != "none":
        t0 = round(vt * .5, 2) if expr_to else .35
        focus["emote"] = {"k": emo, "t0": t0, "t1": round(t0 + 1.0, 2)}
    say = _txt(raw.get("say"), 3)
    if say:
        focus["bubble"] = {"text": say[:20], "t0": 0.5, "t1": round(vt + 0.8, 2)}
    cm = _pick(raw.get("crowd"), CROWDS, "none")
    if cm != "none":
        size = _pick(raw.get("crowd_size"), CROWD_SIZES, "large" if shot == "wide" else "medium")
        x0 = max(80, base - 260)
        c = {"n": CROWD_N[size], "x0": x0, "x1": min(2350, base + 560), "lanes": [0.30, 0.60], "mode": cm}
        if cm not in ("walk", "run"):
            c["focus"] = base
        out["crowd"] = c
    elif i % 4 != 3:                                                  # the town is alive: a few people always walk about in the background
        out["crowd"] = {"n": 4, "x0": max(80, base - 420), "x1": min(2350, base + 620), "lanes": [0.30, 0.58], "mode": "walk"}
    fx = _pick(raw.get("fx"), FXS, "none")
    if fx == "rain" and m1 not in ("gloomy", "night", "dusk"):
        fx = "none"
    if fx != "none":
        out["fx"] = [[fx, 0.3]] if fx == "confetti" else [fx]
    if at == "stage":
        out["stage_text"] = _txt(raw.get("stage_text"), 3).upper() or "TOWN FEST"
    tag = _txt(raw.get("tag"), 3).upper()
    if tag:
        out["tag"] = tag[:16]
    return out


def clean_pov(d, cast, S=None):
    """Gemini response -> script.json ke liye town scenes. ValueError = dobara try."""
    scenes, prev = [], None
    for k, r in enumerate(d.get("scenes") or []):
        if k >= 22:
            break
        s = _scene(r, cast, len(scenes), prev) if isinstance(r, dict) else None
        if s:
            scenes.append(s)
            prev = s
    if len(scenes) < MIN_SCENES:
        raise ValueError(f"only {len(scenes)} scenes (need {'14-17' if SINGLE else '13-16'} scenes, each with ONE short sentence of 4-9 words)")
    words = sum(len(s["narration"].split()) for s in scenes)
    total = sum(est_sec(s) for s in scenes)
    first = scenes[0]["narration"]
    if not first.lower().startswith("last time") and len(first.split()) > 12:
        raise ValueError(f"hook too long ({len(first.split())} words): the first line must be a punchy cold open of max 10 words")
    longs = [s["narration"] for s in scenes if len(s["narration"].split()) > 14]
    if len(longs) > 1:
        raise ValueError(f"{len(longs)} narration lines are longer than 14 words, e.g. '{longs[0][:60]}': split them into short sentences of 4-10 words")
    while total > MAX_SEC and len(scenes) > MIN_SCENES:
        k = max(range(2, len(scenes) - 2), key=lambda i: est_sec(scenes[i]))
        total -= est_sec(scenes.pop(k))
    if total > MAX_SEC + 3:
        raise ValueError(f"too long: ~{total:.0f}s (max {MAX_SEC:.0f}s), {words} words. Use max {'100' if SINGLE else '95'} words in total: {'14-17' if SINGLE else '13-16'} scenes with 4-9 words each")
    if total < MIN_SEC:
        raise ValueError(f"too short: ~{total:.0f}s (min {MIN_SEC:.0f}s). Use {'14-17' if SINGLE else '13-16'} scenes and {'85-100' if SINGLE else '70-95'} words in total")
    if len({s["at"] for s in scenes}) < 2:
        raise ValueError("use at least 3 different places ('at')")
    for k, s in enumerate(scenes):
        s["seed"] = k + 1
        s.pop("_shot", None)
        s.pop("_shot2", None)
    return scenes


def finalize_pov(scenes, raw, S, n):
    """Part ka aakhri step: title, aakhri A/B end card scene, description, series metadata. Returns (script dict, part-info for series.json)."""
    import story_gen as G
    import series as ser
    N = S["total_parts"]
    final = n == N
    arc = S["arc"][n - 1]
    a = G._line(raw.get("choice_a"), 4) or arc.get("choice_a", "")
    b = G._line(raw.get("choice_b"), 4) or arc.get("choice_b", "")
    if not final and (not a or not b or a.lower() == b.lower() or a.upper() == "THE END"):
        a, b = "Run away", "Face them"
    badge = re.sub(r"[^\w\s·,.'$%+&-]", "", str(raw.get("badge") or "")).strip().upper()[:30]
    scenes = [copy.deepcopy(s) for s in scenes]
    scenes[0]["badge"] = badge[:30] if (badge and n == 1) else f"PART {n} OF {N}"
    if final:
        card = {"title": "THE END", "a": "", "b": "", "footer": "NEW STORY TOMORROW · FOLLOW"}
        end_narr = "That's the end. A brand new story starts tomorrow."
    else:
        card = {"title": "WHAT DO YOU DO?", "a": a.upper(), "b": b.upper(), "footer": f"COMMENT A OR B · PART {n + 1} NEXT"}
        end_narr = "What do you do?"
    last = scenes[-1]
    lm = last.get("mood", "night")
    lm = lm[-1] if isinstance(lm, list) else lm
    at = last.get("at", "square")
    bx = ZONES.get(at, 1400)
    scenes.append({"narration": end_narr, "characters": [], "duration": 2.6, "at": at, "mood": lm, "seed": len(scenes) + 1,
                   "cam": {"x0": bx, "x1": bx, "z0": 1.3, "z1": 1.4},
                   "cast": [{"id": "hero", "who": "hero", "x": bx - 70, "lane": 0.9, "face": 1, "expr": "scared" if not final else "smile"}],
                   "end_card": card})
    title = re.sub(r"\s*#shorts\s*", " ", str(raw.get("title") or S["title"]), flags=re.I).strip()
    title = f"{title[:92 - len(f' (Part {n}/{N})')].rstrip()} (Part {n}/{N})"
    tags = [re.sub(r"[^\w]", "", str(t)).lower() for t in (raw.get("tags") or [])][:6]
    htags = []
    for t in ["shorts", "storytime", "whatif", "animation", "mystery", f"part{n}"] + tags:
        if t and t not in htags and len(t) < 25:
            htags.append(t)
    hook = re.sub(r"#\w+", "", str(raw.get("description") or "")).strip().split("\n")[0].strip()[:160] or title
    lines = [hook, f"\"{S['title']}\" - Part {n} of {N}."]
    prev = ser.prev_url(S) if n > 1 else ""
    if prev:
        lines.append(f"Missed the last part? {prev}")
    lines.append("That was the final part! A brand new story starts tomorrow - follow so you don't miss it." if final
                 else f"A or B? Comment below and follow so you don't miss Part {n + 1} tomorrow.")
    lines.append(" ".join("#" + t for t in htags[:8]))
    d = {"style": "town", "topic": str(raw.get("topic") or S["topic"])[:140], "title": title, "hook_text": "", "description": "\n\n".join(lines)[:900],
         "tags": htags[:10], "music_mood": raw.get("music_mood") if raw.get("music_mood") in ("mysterious", "quirky") else "mysterious", "fact": "",
         "series": {"id": S["id"], "title": S["title"], "part": n, "total": N, "final": final, "badge": ""}, "scenes": scenes}
    info = {"n": n, "recap": G._line(raw.get("recap"), 28) or d["topic"], "choice_a": "" if final else a, "choice_b": "" if final else b,
            "hud_value": "", "date": datetime.date.today().isoformat()}
    return d, info


def fallback_part(n):
    """Offline test (ALLOW_FALLBACK): script_town.json ki poori Part-1 story, har part ke liye."""
    d = json.load(open(os.path.join(HERE, "script_town.json"), encoding="utf-8"))
    sc = [copy.deepcopy(s) for s in d["scenes"] if not s.get("end_card")]
    raw = {"topic": d["topic"], "title": d["title"], "description": d["description"].split("\n")[0], "tags": d["tags"], "music_mood": d["music_mood"],
           "recap": "Your three second pause saved Mia and silenced the town.", "choice_a": "Show off", "choice_b": "Stay humble", "badge": "HARVEST FAIR"}
    return sc, raw


FALLBACK_BIBLE = {"title": "The Three Second Power", "topic": "a town laughs at your power to pause one thing for three seconds", "total_parts": 4,
                  "hud_label": "SECONDS", "hud_start": "3", "cast": ["hero", "girl", "farmer", "baker"],
                  "arc": [{"beat": "Your tiny power saves your sister", "choice_a": "Show off", "choice_b": "Stay humble"},
                          {"beat": "The mayor wants to test the power", "choice_a": "Agree", "choice_b": "Refuse"},
                          {"beat": "Someone tampered with the cart brake", "choice_a": "Investigate", "choice_b": "Tell mayor"},
                          {"beat": "You catch the culprit with one pause", "choice_a": "THE END", "choice_b": "THE END"}]}


# ====================================================================================================== SINGLE STORY (ek video = poori kahani)
RULES_SINGLE = """You write ONE COMPLETE SHORT STORY for a vertical animated TOWN Short, 46-56 seconds, narrated by one energetic voice, second person ("You...").
THE WHOLE STORY HAPPENS IN THIS ONE VIDEO: hook, build-up, twist and ending. There are NO parts, NO series, NO 'what do you do?' question, NO cliffhanger, no 'to be continued'. The viewer must finish the video knowing exactly what happened and why.
STORY SHAPE (use every step, 2-3 scenes per step): 1 HOOK (scene 1 = a cold open, max 10 words, odd but instantly clear) -> 2 SETUP (who, where, the strange thing) -> 3 CLUES (small wrong details) -> 4 ESCALATE (it gets bigger: crowd, chase, night) -> 5 CLIMAX (the big shock) -> 6 TWIST (the real reason, the 'ohh!' moment) -> 7 ENDING (calm, everything explained, a clever / funny / warm last line that echoes the hook). Every mystery you open is solved before the end.
REFERENCE of the RHYTHM only (do NOT copy): "This town has one rule. Never look at the clock tower after dark. You moved in yesterday. Tonight, the bell rings. Everyone freezes. You look up. The clock shows your face. The crowd turns. Slowly. You run to the square. The mayor blocks the way. He smiles. Happy birthday. Lanterns glow. A cake appears. It was a surprise party. The rule was a secret. Welcome home."
VOICE: second person, present tense. Short punchy sentences (4-9 words), concrete details, a question or a reveal every 2-3 scenes. Characters never speak aloud; their words sit inside the narration or in a tiny bubble (field 'say', max 3 words).
SIMPLE WORDS (audience 8-16 years old, many not native English speakers): everyday words only, no idioms, no fancy words.
LENGTH (hard rules, the video must stay under 56 seconds): EXACTLY 14-17 scenes. Each scene = ONE picture + ONE narration (usually 4-9 words, NEVER more than 12). TOTAL narration 85-100 words - HARD LIMIT 100 words. Count scenes and words before you answer.
SCENE FIELDS (the app builds positions, walking, camera and crowd itself, you only choose):
 - at: home | street | fountain | square | stage | shops | cart (use at least 3 different places, move through the town as the story goes)
 - mood: day | golden | dusk | night | gloomy (story goes day -> golden -> dusk -> night as it gets scarier, can go back to day for the happy ending). mood_to (optional): second mood the light slowly changes into.
 - who: the cast member in focus (cast names only; default hero). expr: neutral | worry | sad | cry | shock | scared | angry | smile. expr_to (optional): face changes half way (a reveal).
 - act (optional, a body reaction): auto | run | wave | point | cheer | shock | think | facepalm | clap | shrug | scratch | tremble | hide | jump | salute | dance | cower | look | sneak. Use a DIFFERENT act in almost every scene, they are the acting.
 - move (WALK A LOT - in at least 10 scenes): walk_in | walk_away | run_in | run_away | walk_toward (walks straight at the camera, great for reveals) | run_toward | walk_with (he walks side by side with the 'with' person) | pace | sneak | stand (only for shock / sad beats).
 - with (optional, max 2): others standing/walking next to 'who': each {who, expr, act}.
 - crowd: none | idle | walk | run | cheer | gasp | clap | point | worry | sad, crowd_size: small | medium | large (at least 4 scenes with a crowd that reacts to the story).
 - emote (optional icon above the head): ! | ? | !? | ... | heart | anger | idea | sparkle | none. Use in about half of the scenes at the feeling moments.
 - shot: close | xclose (face fills the screen: big feelings) | mid | wide (crowds, reveals) | low (hero looks powerful / scary) | two (two people) | orbit (camera circles around) | track (follows a walker). Mix them, never the same shot 3 times in a row, at least 3 close/xclose scenes.
 - fx: none | confetti | rain | fireflies | leaves | dust.   say (optional, max 3 words, tiny speech bubble), stage_text (only at 'stage', max 3 words), tag (optional tiny label, max 3 words, e.g. 'DAY 1').
 - narration, duration (seconds, ~2.5-4).
Never the same picture twice in a row. The LAST scene is the final closing line of the story (no question, no card).
Use ONLY the given cast (same people, never a new face). Also return: title (35-60 chars, curiosity gap, NO part number), description (ONE hook sentence max 140 chars, no hashtags), tags (6-10), music_mood 'mysterious' or 'quirky', topic (ONE specific sentence logline, must be new).
Keep it PG, mysterious and believable. No real people or brands. The ending is satisfying: surprising but fair, funny or warm or clever.
"""


def single_prompt(genre, cast, recent, err=""):
    import random as _r
    cast_s = ", ".join(f"{c} ({POV_ROLES.get(c, '')})" for c in cast)
    style = " | ".join(_r.sample(PREMISES, 3))
    return (f"{RULES_SINGLE}\nGENRE for this story: {genre} - {GENRES.get(genre, '')}. Invent a FRESH, specific, believable premise in this genre (new setting, new twist). For style only (do not copy): {style}\n"
            f"CAST (use ONLY these 'who' names, 'hero' = YOU): {cast_s}.\nDo NOT repeat or resemble these past stories: {recent[-40:]}\n"
            f"{('Your previous answer failed: ' + err + '. Fix it. ') if err else ''}Return JSON only.")


def finalize_single(scenes, raw, genre=""):
    """Poori kahani ek video mein: koi Part badge / A-or-B card / series nahi. Returns script dict."""
    import story_gen as G
    scenes = [copy.deepcopy(s) for s in scenes]
    scenes = [s for s in scenes if not s.get("end_card")]
    for s_ in scenes:
        if not RULE:                                                     # rule mode keeps the first scene's RULE banner
            s_.pop("badge", None)
    scenes[-1]["duration"] = round(float(scenes[-1].get("duration", 3)) + .9, 1)     # the last line gets a moment to land
    title = re.sub(r"\s*#shorts\s*", " ", str(raw.get("title") or "A Strange Day In Town"), flags=re.I).strip()
    title = re.sub(r"\s*\((part|pt)\s*\d+(/\d+)?\)\s*$", "", title, flags=re.I)[:92].rstrip()
    tags = [re.sub(r"[^\w]", "", str(t)).lower() for t in (raw.get("tags") or [])][:6]
    htags = []
    for t in ["shorts", "storytime", "animation", "mystery", "story"] + tags:
        if t and t not in htags and len(t) < 25:
            htags.append(t)
    hook = re.sub(r"#\w+", "", str(raw.get("description") or "")).strip().split("\n")[0].strip()[:160] or title
    desc = "\n\n".join([hook, "A brand new animated story every day - follow so you do not miss the next one.", " ".join("#" + t for t in htags[:8])])[:900]
    return {"style": "town", "topic": str(raw.get("topic") or title)[:140], "title": title, "hook_text": "", "description": desc, "tags": htags[:10],
            "music_mood": raw.get("music_mood") if raw.get("music_mood") in ("mysterious", "quirky") else "mysterious", "fact": "", "genre": genre, "scenes": scenes}


# ====================================================================================================== RULE MODE (TOWN_FORMAT=rule)
# Reference: "In this town, if you breathe, you disappear. The teacher? Gone. The mailman? Gone. Even I disappeared. Now the whole town is empty."
# Hamesha: 1 ajeeb rule -> ek ek karke log gayab (poof) -> narrator khud bhi -> khali shehar. Visual narration se KABHI alag nahi:
# narration mein jis role ka naam aaye wo usi scene mein screen par hota hai, 'disappears/gone' aaye to uska poof usi scene mein hota hai,
# aur jo gayab ho chuka wo agle scenes mein dobara nahi dikhta. Ye sab code narration text se nikalta hai (Gemini ki marzi par nahi).
RULES_RULE = """You write ONE ultra-short animated TOWN Short (12-25 seconds) in this exact format: ONE strange rule, then people break it and DISAPPEAR one by one, then the whole town is empty.
REFERENCE (copy the rhythm, NOT the idea): "In this town, if anyone breathes, they disappear. The teacher? Gone. The mailman? Gone. The kid? Gone. Even I disappeared. Now the whole town is empty."
STRUCTURE (6-9 scenes, ONE short sentence each, 2-8 words, NEVER more than 10):
 1 RULE: scene 1 states the rule in plain words ("In this town, if anyone breathes, they disappear.").
 2-5 VICTIMS: one scene per victim, in this shape: "The <role>? Gone." or "The <role> <breaks the rule>. Poof." Each victim is a DIFFERENT role from the cast. The narration must name the role with the exact catalog word (teacher, mailman, mayor, baker, artist, farmer, kid, grandpa, cop, mom, dad, neighbor, friend, stranger, woman, boss, girl).
 NEXT: the narrator ('I' / 'you') breaks the rule too and disappears ("Even I disappeared." / "Now you disappear too.").
 LAST: the empty town ("Now the whole town is empty." / "Nobody is left."). Optionally a tiny funny or creepy sting after it (one more short line).
HARD RULES: every sentence must describe exactly what the picture shows (the picture is made from your words: the named role is on screen, 'gone / disappeared / vanished' makes that person vanish in a puff of smoke). Only use the words gone / disappear / vanish / poof for a REAL disappearing in that very scene. Never mention anyone who is not in the cast list (no dogs, no animals, no props). Do not make a person vanish twice. No explanation, no moral. PG: no gore, no death words (use disappear/gone).
SIMPLE WORDS: everyday English, short sentences, audience 8-16 year olds.
SCENE FIELDS (the app builds positions, camera and the poof itself): at (home|street|fountain|square|stage|shops|cart; use 2-3 different places), mood (day|golden|dusk|night|gloomy: the story gets gloomier toward the empty town), who (cast name, who is in focus), expr (neutral|worry|sad|shock|scared), act (optional), crowd (none|idle|walk|gasp|worry, only before the whole town vanishes), emote, fx (none|dust|leaves|rain), narration, duration (~2-3). Also return 'rule' = the rule as a 2-5 word ALL-CAPS banner (e.g. 'NO BREATHING').
Also return: title (30-60 chars, curiosity gap, e.g. 'Do Not Breathe In This Town'), description (ONE hook sentence max 120 chars, no hashtags), tags (6-10), music_mood 'mysterious' or 'quirky', topic (ONE specific sentence logline).
"""

ROLE_WORDS = {
    "teacher": ("teacher",), "mailman": ("mailman", "mail carrier", "postman", "mailwoman"), "mayor": ("mayor",), "baker": ("baker",),
    "artist": ("artist", "painter"), "farmer": ("farmer",), "kid": ("kid", "child"), "grandpa": ("grandpa", "grandfather", "old man"),
    "cop": ("cop", "police officer", "policeman", "officer", "sheriff"), "mom": ("mom", "mother"), "dad": ("dad", "father"),
    "neighbor": ("neighbor", "neighbour"), "jay": ("friend", "best friend"), "stranger": ("stranger",), "woman": ("woman", "lady"),
    "boss": ("boss",), "girl": ("girl",),
}
VANISH_RE = re.compile(r"\b(gone|disappear\w*|vanish\w*|poof|erased|fades?|faded|blinked|blinks)\b", re.I)
COND_RE = re.compile(r"\b(if|cannot|can't|never|don't|do not|must not)\b", re.I)      # a rule sentence is not an event
EVERYONE_RE = re.compile(r"\b(everyone|everybody|whole town|all of them|all the people|the crowd|the people|townspeople)\b", re.I)
SELF_RE = re.compile(r"\b(i|you|me)\b", re.I)
EMPTY_RE = re.compile(r"\b(empty|nobody|no one|no-one|deserted)\b", re.I)


def _roles_in(narr):
    low = " " + re.sub(r"[^a-z' ]", " ", narr.lower()) + " "
    out = []
    for who, words in ROLE_WORDS.items():
        if any(f" {w} " in low or f" {w}s " in low or f" {w}'s " in low for w in words):
            out.append(who)
    return out


def rule_events(narr):
    """Narration -> {'roles': [...named roles], 'vanish': [roles that disappear], 'self': hero vanishes, 'all': crowd + everyone vanishes, 'empty': empty-town shot}."""
    roles = _roles_in(narr)
    v = bool(VANISH_RE.search(narr)) and not COND_RE.search(narr)
    ev = {"roles": roles, "vanish": [], "self": False, "all": False, "empty": False}
    if v:
        ev["vanish"] = list(roles)
        body = re.sub(r"\b(" + "|".join(w for ws in ROLE_WORDS.values() for w in ws) + r")\b", " ", narr, flags=re.I)
        if SELF_RE.search(body) and not roles:
            ev["self"] = True
        elif re.search(r"\b(even|also|too)\b", narr, re.I) and SELF_RE.search(body):
            ev["self"] = True
        if EVERYONE_RE.search(narr):
            ev["all"] = True
    if EMPTY_RE.search(narr) and not v:
        ev["empty"] = True
    elif EMPTY_RE.search(narr) and ev["all"]:
        ev["empty"] = False
    return ev


ROLE_SPOT = {"baker": "BAKERY", "mayor": "stage", "farmer": "cart", "mailman": "street", "cop": "street", "kid": "fountain", "grandpa": "fountain", "artist": "square", "teacher": "square"}


def _spot(role, at, base):
    """The place that fits a role (baker at the bakery, mayor at the stage ...) so the picture matches the narration."""
    key = ROLE_SPOT.get(role)
    if not key:
        return at, base
    if key in ZONES:
        return key, ZONES[key]
    try:
        from toon import town_env as E
        xs = [it["x"] for it in E.world() if it["k"] == "shop" and it.get("name") == key and it["x"] > 1000]
        if xs:
            x = xs[0]
            return min(ZONES, key=lambda z: abs(ZONES[z] - x)), x
    except Exception:
        pass
    return "shops", ZONES["shops"]


CROWD_LEFT = (14, 10, 7, 4, 2, 0)            # villagers still in town after 0, 1, 2 ... disappearances
VICTIM_ACT = {"kid": "rub", "stranger": "recoil", "neighbor": "reach", "mayor": "point", "hero": "cover"}
WITNESS_ACT = ("lookaround", "recoil", "rub", "hug", "think")

MOOD_LEVEL = {"day": 0, "golden": 1, "gloomy": 1, "dusk": 2, "night": 3}


def _vanish_time(narr, vt, dur):
    """Second at which the poof happens = when the narrator says gone / disappeared (not before the word)."""
    words = narr.split()
    idx = next((k for k, w in enumerate(words) if VANISH_RE.search(w)), None)
    frac = .55 if idx is None else (idx + .6) / max(1, len(words))
    return round(min(max(vt * frac + .12, .9), dur - 1.0), 2)


def _rule_scene(raw, cast, i, prev, state):
    """One rule-mode scene. state = {'gone': set(roles gone), 'crowd_gone': bool, 'hero_gone': bool} is updated. Picture always == narration."""
    narr = _txt(raw.get("narration"), 14)
    if not narr:
        return None
    at = _pick(raw.get("at"), ZONES, "square")
    base = ZONES[at]
    mood = _pick(raw.get("mood"), MOODS, "day")
    ev = rule_events(narr)
    new_roles = [r for r in ev["roles"] if r not in state["gone"]]
    if len(new_roles) == 1 and not ev["all"] and not ev["empty"]:    # a victim scene happens where that person belongs
        at, base = _spot(new_roles[0], at, base)
    vt = len(narr.split()) / WPS + .3
    dur = round(min(max(vt + 1.4, 2.8), 5.2), 1)
    t_v = _vanish_time(narr, vt, dur)                                 # the poof happens exactly on the spoken word
    seen = [r for r in ev["roles"] if r not in state["gone"]]
    people = list(dict.fromkeys(seen))
    focus = _who(raw.get("who"), cast) or LEAD
    cast_l = []
    show_hero = not state["hero_gone"]                                # the narrator stands there as a witness until he disappears himself
    xs = [base - 70, base + 70, base + 190, base + 300]
    k = 0
    if show_hero and not ev["empty"]:
        h = {"id": LEAD, "who": LEAD, "x": xs[0], "lane": .86, "face": 1, "expr": _pick(raw.get("expr"), EXPRS, "worry") if focus == LEAD else "worry"}
        cast_l.append(h)
        k = 1
    for r in people[:3]:
        if ev["empty"]:
            break
        cast_l.append({"id": r, "who": r, "x": xs[min(k, 3)], "lane": .86 - .04 * (k % 2), "face": -1 if k else 1, "expr": "scared" if r in ev["vanish"] else "worry"})
        k += 1
    if ev["all"] and not ev["empty"]:                                 # the visible cast vanishes with the crowd
        for c in cast_l:
            if c["who"] != LEAD or ev["self"]:
                c["vanish"] = round(t_v + .15 * len([1 for x in cast_l if "vanish" in x]), 2)
    for c in cast_l:
        if c["who"] in ev["vanish"] and c["who"] != LEAD:
            c["vanish"] = t_v
        if c["who"] == LEAD and ev["self"]:
            c["vanish"] = t_v
    if ev["empty"]:
        cast_l = []
    for c in cast_l:
        if c.get("vanish") is not None:
            c["expr"] = "scared"
            c["vanish"] = c["blink_at"] = round(c["vanish"] + .12, 2)        # eyes shut on the word, then gone
            c["acts"] = [[.2, c["vanish"], VICTIM_ACT.get(c["who"], "recoil")]] if c["vanish"] > .5 else []
            c["emote"] = {"k": "!", "t0": .15, "t1": round(c["vanish"] + .1, 2)}
        elif not c.get("acts"):
            c["acts"] = [[.2, dur, _pick(raw.get("act"), ACTS, "look") if _pick(raw.get("act"), ACTS, "look") not in ("auto", "run", "sneak") else "look"]]
    seen_n = state.get("victims", 0)
    for c in cast_l:
        if c["who"] == LEAD and c.get("vanish") is None:              # the witness: more eye strain after every loss
            c["strain"] = min(1.0, .15 + .22 * seen_n)
            c["expr"] = "shock" if any(o.get("vanish") is not None for o in cast_l) else "worry"
            c["acts"] = [[.2, dur, WITNESS_ACT[seen_n % len(WITNESS_ACT)]]]
    # ---- state update (who is gone for the NEXT scenes)
    for c in cast_l:
        if c.get("vanish") is not None:
            if c["who"] == LEAD:
                state["hero_gone"] = True
            else:
                state["gone"].add(c["who"])
    if ev["self"]:
        state["hero_gone"] = True
    if ev["all"]:
        state["crowd_gone"] = True
        state["gone"].update(ROLE_WORDS)
    out = {"narration": narr, "characters": [], "duration": dur, "design_dur": dur, "at": at, "base": base, "mood": mood, "seed": i + 1, "cast": cast_l,
           "_shot": "mid", "_shot2": None, "_ev": ev}
    if len(new_roles) == 1 and not ev["all"] and not ev["empty"] and new_roles[0] in ROLE_SPOT:
        out["spot"] = ROLE_SPOT[new_roles[0]]                              # 3D engine: baker -> bakery street, mayor -> plaza ...
    # ---- crowd: the SAME villagers in every scene, fewer after each disappearance
    before = state.get("victims", 0)
    lost = any(c.get("vanish") is not None for c in cast_l) or ev["all"]
    after = before + 1 if lost else before
    keep0 = CROWD_LEFT[min(before, len(CROWD_LEFT) - 1)]
    keep1 = 0 if (ev["all"] or ev["self"] or ev["empty"]) else CROWD_LEFT[min(after, len(CROWD_LEFT) - 1)]
    if state["crowd_gone"]:
        keep0 = 0
    if keep0:
        cm = _pick(raw.get("crowd"), CROWDS, "none")
        mode = cm if cm not in ("none", "run") else ("walk" if before == 0 else "worry")
        crowd = {"n": CROWD_LEFT[0], "seed": 77, "x0": max(80, base - 260), "x1": min(2350, base + 300), "lanes": [0.25, 0.58],
                 "mode": mode, "focus": base, "keep_from": keep0, "keep_to": keep1, "leave_t": .25 if ev["empty"] else t_v}
        if lost:
            crowd.update(react="gasp", react_t=t_v)
        out["crowd"] = crowd
    state["victims"] = after
    if ev["self"] or ev["empty"]:
        state["crowd_gone"] = True
    # ---- camera: static & wide enough that the person who vanishes is always in the frame
    n_vis = len(cast_l)
    shot = "wide" if (ev["all"] or ev["empty"]) else ("two" if n_vis >= 2 else "mid")
    z0, z1, h0, h1 = SHOT_TAB[shot]
    cx = base + (40 if n_vis >= 2 else 0)
    if n_vis >= 2:
        cx = sum(c["x"] for c in cast_l) / n_vis
    if ev["empty"]:
        z0, z1 = 1.0, 1.12                                             # slow push into the empty street
    cam = {"steady": True, "tilt": ev["empty"], "x0": cx, "x1": cx, "z0": z0, "z1": z1, "ty0": _ty(z0, .86, h0), "ty1": _ty(z1, .86, h1)}
    if any(c.get("vanish") is not None for c in cast_l):              # small hit exactly at the poof, then calm again
        cam["pulse"] = t_v                                             # one soft push at the blink, no shake
    out["cam"] = cam
    fx = _pick(raw.get("fx"), FXS, "none")
    if ev["empty"] and fx == "none":
        fx = "dust"
    if fx != "none" and not (fx == "rain" and mood not in ("gloomy", "night", "dusk")):
        out["fx"] = [fx]
    if i == 0:
        rule = re.sub(r"[^A-Za-z0-9 !?'-]", "", str(raw.get("_rule") or "")).strip().upper()[:26]
        if rule:
            out["badge"] = rule
    return out


def clean_rule(d, cast, S=None):
    scenes, prev = [], None
    state = {"gone": set(), "crowd_gone": False, "hero_gone": False}
    raws = [r for r in (d.get("scenes") or []) if isinstance(r, dict)][:11]
    for k, r in enumerate(raws):
        r = dict(r)
        r["_rule"] = d.get("rule")
        s = _rule_scene(r, cast, len(scenes), prev, state)
        if s:
            scenes.append(s)
            prev = s
    if len(scenes) < MIN_SCENES:
        raise ValueError(f"only {len(scenes)} scenes (need 6-9: rule, 3-4 victims, the narrator, the empty town)")
    victims = sum(1 for s in scenes if any(c.get("vanish") is not None for c in s["cast"]) or s["_ev"]["all"])
    if victims < 3:
        raise ValueError("fewer than 3 disappearing scenes: write 'The <role>? Gone.' for 3-4 different roles, then the narrator, then the empty town")
    if not any(s["_ev"]["empty"] for s in scenes[-2:]):
        raise ValueError("the last scene must show the empty town: e.g. 'Now the whole town is empty.' (use the word empty / nobody)")
    if len(scenes[0]["narration"].split()) > 14:
        raise ValueError("scene 1 (the rule) is too long: max 12 words")
    long_ = [s["narration"] for s in scenes if len(s["narration"].split()) > 11]
    if long_:
        raise ValueError(f"narration too long: '{long_[0][:60]}' (max 10 words per scene)")
    total = sum(est_sec(s) for s in scenes)
    if total > MAX_SEC:
        raise ValueError(f"too long: ~{total:.0f}s (max {MAX_SEC:.0f}s). Use fewer / shorter scenes")
    if total < MIN_SEC:
        raise ValueError(f"too short: ~{total:.0f}s (min {MIN_SEC:.0f}s)")
    if "blink" in (str(d.get("rule", "")) + " " + scenes[0]["narration"]).lower():
        n = 0                                                          # day -> golden -> dusk -> night, driven by who is gone
        for s in scenes:
            s["noblink"] = True
            lost = any(c.get("vanish") is not None for c in s["cast"])
            n += 1 if lost else 0
            hero_out = any(c["who"] == LEAD and c.get("vanish") is not None for c in s["cast"])
            s["mood"] = "night" if (hero_out or s["_ev"]["empty"]) else ("day", "day", "golden", "dusk", "dusk")[min(n, 4)]
    lvl, cur = 0, None
    for s in scenes:                                                   # lighting never jumps backwards and always eases from the previous scene's light
        m = s["mood"] if isinstance(s["mood"], str) else s["mood"][-1]
        if MOOD_LEVEL.get(m, 0) < lvl:
            m = cur
        if cur is not None and m != cur:
            s["mood"] = [cur, m]
        else:
            s["mood"] = m
        lvl, cur = max(lvl, MOOD_LEVEL.get(m, 0)), m
    for k, s in enumerate(scenes):
        s["seed"] = k + 1
        for key in ("_shot", "_shot2", "_ev"):
            s.pop(key, None)
    return scenes


_clean_story = clean_pov
def clean_pov(d, cast, S=None):                                        # noqa: F811  (RULE mode swaps the cleaner; story_gen calls clean_pov)
    return clean_rule(d, cast, S) if RULE else _clean_story(d, cast, S)


_single_story = single_prompt
def single_prompt(genre, cast, recent, err=""):                        # noqa: F811
    if not RULE:
        return _single_story(genre, cast, recent, err)
    cast_s = ", ".join(f"{c} ({POV_ROLES.get(c, '')})" for c in cast if c != LEAD) + "; plus 'hero' = the narrator (I / you)"
    return (f"{RULES_RULE}\nRULE IDEA for this story: {GENRES.get(genre, genre)}. You may reword it, but keep it ONE clear rule that every victim visibly breaks.\n"
            f"CAST (victims must come from these roles): {cast_s}.\nDo NOT repeat or resemble these past stories: {recent[-40:]}\n"
            f"{('Your previous answer failed: ' + err + '. Fix it. ') if err else ''}Return JSON only.")


_fallback_story = fallback_part
def fallback_part(n):                                                  # noqa: F811
    if not RULE:
        return _fallback_story(n)
    raw = {"topic": "in a town where breathing makes you disappear, everyone vanishes", "title": "Do Not Breathe In This Town", "rule": "NO BREATHING",
           "description": "In this town, breathing is against the rule.", "tags": ["storytime", "animation", "mystery", "town", "shorts"], "music_mood": "mysterious",
           "scenes": [{"narration": "In this town, if anyone breathes, they disappear.", "at": "square", "mood": "day", "crowd": "walk"},
                      {"narration": "The teacher? Gone.", "at": "square", "mood": "day"},
                      {"narration": "The mailman? Gone.", "at": "street", "mood": "golden"},
                      {"narration": "The baker? Gone.", "at": "shops", "mood": "golden"},
                      {"narration": "Even I disappeared.", "at": "square", "mood": "dusk"},
                      {"narration": "Now the whole town is empty.", "at": "square", "mood": "night"}]}
    cast = ["hero", "teacher", "mailman", "baker"]
    return clean_rule(raw, cast), raw
