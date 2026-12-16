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
}
POV_WHO = tuple(POV_ROLES)
ZONES = {"home": 360, "street": 640, "fountain": 1150, "square": 1400, "stage": 1620, "shops": 2300, "cart": 2250}
MOODS = ("day", "golden", "dusk", "night", "gloomy")
EXPRS = ("neutral", "worry", "sad", "cry", "shock", "scared", "angry", "smile")
ACTS = ("auto", "run", "wave", "point", "cheer", "shock", "think", "facepalm", "clap")
MOVES = ("stand", "walk_in", "walk_away", "run_in", "run_away")
CROWDS = ("none", "idle", "walk", "run", "cheer", "gasp", "clap", "point", "worry", "sad")
CROWD_SIZES = ("small", "medium", "large")
CROWD_N = {"small": 6, "medium": 14, "large": 28}
FXS = ("none", "confetti", "rain", "fireflies", "leaves", "dust")
SHOTS = ("close", "mid", "wide")
WPS = 2.7                                                        # narrator ki andazan raftaar (words/sec)
EXTRA = 1.3                                                      # har scene mein awaaz ke baad ka average reaction-waqt (LS_EXTRA ~1.6 tak)
MAX_SEC = float(os.environ.get("TOWN_MAX_SEC", "54"))            # end card ke baghair; Short < 59.5s (render_story MAX_SEC)
MIN_SEC = float(os.environ.get("TOWN_MIN_SEC", "34"))
MIN_SCENES = 11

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
        "shot": S(enum=list(SHOTS)), "say": S(), "stage_text": S(), "tag": S()},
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


def _scene(raw, cast, i=0, prev=None):
    """Gemini ka ek simple scene -> town2d scene dict (positions, paths, camera, crowd sab yahan banta hai)."""
    narr = _txt(raw.get("narration"), 20)
    if not narr:
        return None
    at = _pick(raw.get("at"), ZONES, "square")
    base = ZONES[at]
    m1 = _pick(raw.get("mood"), MOODS, "day")
    m2 = _pick(raw.get("mood_to"), MOODS)
    mood = [m1, m2] if m2 and m2 != m1 else m1
    vt = len(narr.split()) / WPS + 0.3                                   # awaaz ka andazan
    dur = round(min(max(vt + 1.2, 2.4), 6.0), 1)
    shot = _pick(raw.get("shot"), SHOTS, "mid")
    if prev and prev.get("_shot") == shot and prev.get("_shot2") == shot:   # teen baar ek hi shot nahi
        shot = {"mid": "close", "close": "wide", "wide": "mid"}[shot]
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
    hero = {"id": LEAD, "who": LEAD, "lane": 0.86, "face": 1, "expr": expr if hero_main else _pick(raw.get("hero_expr"), EXPRS, "worry")}
    cast_l = [hero]
    for k, o in enumerate(others):
        cast_l.append({"id": o["who"], "who": o["who"], "x": base + 110 + k * 130, "lane": 0.86 - 0.05 * k, "face": -1, "expr": o["expr"]})
        if o["act"] != "auto":
            cast_l[-1]["acts"] = [[0.3, dur, o["act"]]]
    mover = cast_l[0] if hero_main else (cast_l[1] if len(cast_l) > 1 else cast_l[0])
    if hero_main and act != "auto":
        hero["acts"] = [[0.3, dur, act]]
    dist = 700 if move.startswith("run") else 430
    t_end = round(max(1.4, vt * 0.9), 2)
    stand_x = base - 70
    if move in ("walk_in", "run_in"):
        mx = stand_x if mover is hero else mover["x"]
        mover.pop("x", None)
        mover["path"] = [[0, max(60, mx - dist)], [t_end, mx]]
    elif move in ("walk_away", "run_away"):
        mx = stand_x if mover is hero else mover["x"]
        mover.pop("x", None)
        mover["path"] = [[0, mx], [t_end, min(2400, mx + dist)]]
        mover["face"] = 1
    if "path" not in hero:
        hero["x"] = stand_x
    if move.startswith("run"):
        mover["acts"] = [[0, t_end + 0.3, "run"]]
    if expr_to and expr_to != expr:
        cast_l[0 if hero_main else 1]["exprs"] = [[round(vt * 0.5, 2), expr_to]]
    say = _txt(raw.get("say"), 3)
    if say:
        mover["bubble"] = {"text": say[:20], "t0": 0.5, "t1": round(vt + 0.8, 2)}
    zc = {"close": (1.75, 2.05, .13, .15), "mid": (1.4, 1.55, .10, .11), "wide": (1.1, 1.28, .05, .06)}[shot]
    z0, z1 = (zc[1], zc[0]) if i % 3 == 2 else zc[:2]                  # kabhi push-in, kabhi pull-out
    cx = base + (20 if others else -20)
    cam = {"x0": cx, "x1": cx + (30 if i % 2 else -30), "z0": z0, "z1": z1, "ty0": zc[2], "ty1": zc[3]}
    if move != "stand":
        cam = {"follow": mover["id"], "fx": 80, "z0": z0, "z1": z1, "ty0": zc[2], "ty1": zc[3]}
    if expr in ("shock", "scared") or (expr_to in ("shock", "scared")):
        cam["shake"] = 0.1
        cam["pop"] = [round(vt * 0.45, 2), 0.05]
    out = {"narration": narr, "characters": [], "duration": dur, "at": at, "mood": mood, "seed": i + 1, "cam": cam, "cast": cast_l, "_shot": shot, "_shot2": prev.get("_shot") if prev else None}
    cm = _pick(raw.get("crowd"), CROWDS, "none")
    if cm != "none":
        size = _pick(raw.get("crowd_size"), CROWD_SIZES, "large" if shot == "wide" else "medium")
        x0 = max(80, base - 260)
        c = {"n": CROWD_N[size], "x0": x0, "x1": min(2350, base + 560), "lanes": [0.3, 0.95], "mode": cm}
        if cm not in ("walk", "run"):
            c["focus"] = base
        out["crowd"] = c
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
        raise ValueError(f"only {len(scenes)} scenes (need 13-16 scenes, each with ONE short sentence of 4-10 words)")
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
        raise ValueError(f"too long: ~{total:.0f}s (max {MAX_SEC:.0f}s), {words} words. Use max 95 words in total: 13-16 scenes with 4-10 words each")
    if total < MIN_SEC:
        raise ValueError(f"too short: ~{total:.0f}s (min {MIN_SEC:.0f}s). Use 13-16 scenes and 70-95 words in total")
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
    raw = {"topic": d["topic"], "title": "The Town Where Nobody Looks At The Clock Tower", "description": "You just moved to a friendly town. But everyone is hiding one rule.",
           "tags": ["town", "mystery", "storytime"], "music_mood": "mysterious", "recap": "You moved to a town with one strange rule.", "choice_a": "Run away", "choice_b": "Face him",
           "badge": "DAY 1 · WELCOME HOME"}
    return sc, raw


FALLBACK_BIBLE = {"title": "The Town With One Rule", "topic": "you move to a friendly town where nobody looks at the clock tower after dark", "total_parts": 4,
                  "hud_label": "DAYS LEFT", "hud_start": "7", "cast": ["hero", "neighbor", "mayor", "baker", "kid"],
                  "arc": [{"beat": "You arrive and learn the one rule", "choice_a": "Run away", "choice_b": "Face him"},
                          {"beat": "The baker warns you about the mayor", "choice_a": "Trust the baker", "choice_b": "Ask the mayor"},
                          {"beat": "Someone who looks exactly like you walks the streets", "choice_a": "Follow him", "choice_b": "Hide"},
                          {"beat": "The truth about the clock tower", "choice_a": "THE END", "choice_b": "THE END"}]}
