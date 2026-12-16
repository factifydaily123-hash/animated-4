# quiz-shorts-bot v5 ("parable explainer" Shorts)

Har run: Gemini ek **bilkul nayi parable-story** likhta hai ("The Difference Between Rich And Poor" jaisi: chhoti si allegory-duniya
jahan 2-4 gol-sar characters kisi money/society/psychology ke idea ko events se samjhate hain) -> narrator voice (Kokoro, free) ->
har location ka khaali **3D-diorama background** (Pollinations, free) -> **animated characters** code se (`rick.py`: chalna, ishare,
expressions, lipsync) -> camera moves + word-by-word captions -> Instagram Reel.

Characters code se draw hote hain, isliye har scene mein bilkul **same** dikhte hain (AI images mein ye nahi hota).

Files: `story_gen.py` (story + cast + locations) | `voice.py` (awaaz + word timing + mouth data) | `bgimg.py` (backgrounds + fallback) |
`rick.py` (character engine) | `render_story.py` (actors, camera, captions, mix) | `music.py` (music + sfx) | `main.py` (Instagram post).

Offline test (bina internet / bina API key):
`ALLOW_FALLBACK=1 python story_gen.py && BG_OFFLINE=1 VOICE_ENGINE=fake python render_story.py`

Tweak:
- Topics: `story_gen.py` -> `CONCEPTS`, `WORLDS`, `FORMATS`, `RULES`
- Awaaz: workflow `KOKORO_VOICE`, `VOICE_SPEED`
- Characters: `rick.py` (look) | `story_gen.py` -> `HATS`, `SHIRT_C` (options)
- Shot size / positions: `render_story.py` -> `SHOT_H`, `SHOT_TOP`, `SLOTS`
- Background look: `bgimg.py` -> `STYLE`
- Captions: `render_story.py` -> `word_sprite()` (size, colour, outline), `fonts/Poppins-Bold.ttf`

## v6: 2.5D parallax + flat-vector props
- `depth.py`: har location ka depth map (Depth Anything V2 Small, CPU; fail/`DEPTH_OFFLINE=1` par synthetic ground-plane depth). Camera dolly/orbit mein pixels depth ke hisaab se hilte hain; characters/props bhi usi parallax mein.
- `props.py`: murgi, barrel, chalkboard, sikke, ande, ghar, ped, sign, bori, graph, hath. Naya prop = ek function + `PROP_TYPES` mein naam.
- Offline test: `ALLOW_FALLBACK=1 python story_gen.py && BG_OFFLINE=1 VOICE_ENGINE=fake DEPTH_OFFLINE=1 python render_story.py`

## v7: detailed characters + rich backgrounds + better hook/captions
- `toon/rig.py` (v2): shaded rounded body, sleeves/pants, hands with thumbs, iris+highlight eyes, brows, nose, blush, teeth/tongue, hats (crown, straw, chef, beanie...), beards, head tilt, breathing, arm-swing walk, jump. Sirf character ROI par supersample (tez).
- `toon/characters.py`: 18 characters (8 purane + sultan, tara, sami, rosa, otto, kai, zara, ravi, nora, felix). Naya = ek `_c(...)` line.
- `toon/scenery.py`: har outdoor preset ka themed backdrop (sooraj, badal, parinde, pahariyan, skyline/barn/windmill/samundar), ground detail (ghaas, phool, raaste), set pieces (stalls, ghar, ped...), background NPC log, jaanwar (murghi, seagull, kekra, billi, titli), particles, vignette; indoor decor (khidki, frames, ghari, qaleen).
- `render_story.py`: highlighted word-by-word captions (bolta lafz peela), hook banner (pehle 2.4s), progress bar, aakhri "THE LESSON" card.
- `story_gen.py`: `hook_text`, naye gestures (think, hold_up, jump...) aur hand props (coin, money_bag, bread, fish, apple); description template: hook + lesson + CTA + hashtags.
- `python preview.py [place ...]` -> `preview.png` (backgrounds ka quick contact sheet).

## v8: roz ek video, random waqt + quality upgrades
- **Schedule** (`.github/workflows/daily.yml`): roz ek video, random ghanta (0-19 UTC) + random minute (`MAX_DELAY_MIN`). Aaj ki video ho chuki ho to skip; cron miss/fail par agle 2 ghante retry.
- **Length**: 30-45 sec (`story_gen.py` -> `MAX_SEC`, `MAX_WORDS`, `MIN_SEC`). **Loop ending**: aakhri line pehli line mein wapas milti hai (RULES mein LOOP ENDING).
- **Shots**: `assign_shots()` har scene ko close/medium/wide deta hai (hook = close, wide max 2); zoom `toon/world.py` -> `SHOT_ZOOM`.
- **Transitions**: `render_story.py` -> `TRANS` (flash / punch-zoom / dip / cut). Pehle frame par flash nahi.
- **Topic ke hisab se place**: `story_gen.py` -> `PLACE_KEYS` / `places_for()`.
- **Fact check**: `fact_check()` dusri Gemini call; galat fact par story dobara banti hai. `FACT_CHECK=0` se band.
- **Quality gate** (`main.py`): post se pehle lambai, 9:16, awaaz, freeze check. Fail par post nahi hoti.

## v9: suspense-story style (HUD board + narrator) + fixed run time, random post slot
- **Style**: `STORY_STYLE=suspense` (default, workflow `env`). Narrator second-person mein bolta hai ("You come home..."), characters khamosh actors hain (muh nahi hilta), screen par upar-left **HUD board** (`HIGHEST BID $500,000`) aur baad mein **countdown** (`MIDNIGHT IN 05:58:43`) - `render_story.py` -> `hud_board()` / `hud_timer()`. Purana explainer: `STORY_STYLE=parable`.
- **Story**: `story_gen.py` -> `SCENARIOS` (premise list; 40% baar Gemini khud naya premise sochta hai), `RULES_SUSPENSE`, `SUSPENSE_PLACES`. Scene fields: `narration`, `hud_label`, `hud_value`, `hud_timer`, `hud_timer_label`.
- **Look**: naye presets `suburb_street`, `front_porch`, `street_crowd` (sunset suburb: ghar, ped, mailbox, police car, limo, van - `toon/props.py` mein `house`, `police_car`, `limo`, `van`); naye characters `jake` (hero, green beanie), `cole` (suit), `sheriff`, `lena`, `walt` (`toon/characters.py`; `hat_col` se topi ka rang).
- **Post time**: Reel usi waqt live hoti hai jab workflow chalta hai (waqt `daily.yml` ke cron se badlo).
- Offline test: `ALLOW_FALLBACK=1 python story_gen.py && BG_OFFLINE=1 VOICE_ENGINE=fake python render_story.py`

## v10: multi-part series (roz ek part) + phone screens
- **Series**: `SERIES_MODE=1` (workflow `env`). Pehli run Gemini se poori series ka plan banata hai (`story_gen.py` -> `make_bible()`: title, 3-5 parts, har part ka beat, fixed cast, ek HUD label). Phir **roz ek part**: Part 1 hook + cliffhanger, beech ke parts `Last time,...` recap se shuru, aakhri part sab raaz kholta hai. Series khatam hote hi agli run khud **nayi series** shuru karti hai.
- **Continuity**: cast har part mein wohi (`enforce_cast`), HUD label wohi aur value pichle part se aage, recap + choices `series.json` mein.
- **Har part ke end par**: end card `COMMENT A OR B / A - ... / B - ... / PART 3 TOMORROW`; aakhri part par `THE END / NEW STORY TOMORROW`. Title mein `(Part 2/4)`, upar-right `PART 2 OF 4` badge.
- **Phone screens** (reference video jaise): scene field `phone_kind` = stat (followers) / list (comments) / call / search / text (messages) + `phone_a`, `phone_b`, `phone_items` -> `render_story.py` -> `phone_sprite()`. Peeche ka scene dhundhla, phone neeche se pop-in.
- **State**: `series.json` sirf upload kamyab hone par commit hota hai, isliye render/upload fail ho to wohi part dobara banta hai (part number aage nahi badhta).
- **Tweak**: parts ki hadd `SERIES_MIN` / `SERIES_MAX`; premises `story_gen.py` -> `SERIES_PREMISES` (40% baar Gemini khud naya premise sochta hai); story ke rules `RULES_SERIES` / `BIBLE_RULES`.
- Offline test (asli `series.json` ko nahi chhoota, `series_test.json` use karta hai; har run agla part): `ALLOW_FALLBACK=1 python story_gen.py && BG_OFFLINE=1 VOICE_ENGINE=fake python render_story.py`. Test ke baad `series_test.json` delete kar do.

## v11: reference-video look (POV story) - flat 2D engine
- `toon/flat2d.py`: video jaisa flat 2D look - cream gol chehra + bade round eyes + gehra outline, hoodie bust, suburb sunset road, phones wali crowd,
  dark vignette phone scenes (haath mein phone: followers / comments / call / search / REC), bedroom + note + "WHAT DO YOU DO? A/B" end card.
- `script.json` mein `"style": "pov"` ho to `render_story.py` flat2d use karta hai (koi HUD/hook/subscribe/progress bar nahi). Scene fields: `bg`, `bust`, `phone`, `extra`, `badge`, `tag`, `end_card`, `narration`.
  Misaal: `script_pov_example.json` (is video ki poori story). Preview: `python preview_pov.py`.
- Captions: condensed font (Roboto Condensed, Oswald jaisa), bolta lafz gold, soft shadow, `CAP_Y` / `CAP_WORDS` / `CAP_CHARS` render_story.py mein.
- Voice: `python voice_match.py reference.mp4` reference narrator (pitch ~136 Hz, ~4.1 syllable/sec) naap kar `voice_profile.json` likhta hai; `voice.py` usse voice/pitch/speed leta hai
  (env se override: `KOKORO_VOICE`, `VOICE_PITCH`, `VOICE_SPEED`).
- Purani story_gen (Gemini) abhi pov scenes nahi banati - pov ke liye script.json haath se / alag generator se.

## v12: reference-video look + auto series (STORY_STYLE=pov, default)
- **Look/voice/animation**: flat-2D engine (`toon/flat2d.py`), narrator voice `voice_profile.json` (reference narrator se naapi: pitch ~136 Hz, ~4.1 syllable/sec), gold highlighted captions, phone scenes, A/B end card. Fonts ab repo mein hain (`fonts/`) taake GitHub runner par bhi caption bilkul wese aayein.
- **Series**: `story_pov.py` + `story_gen.py`. Pehli run Gemini se 4-5 parts ki series ka plan banata hai (`SERIES_MIN`/`SERIES_MAX`), roz ek part: Part 1 hook + A/B cliffhanger, beech ke parts `Last time,...` recap se shuru, aakhri part sab raaz kholta hai ("THE END / NEW STORY TOMORROW"). Series khatam hote hi agli run **nayi series** banati hai.
- **Topics (suspicious/mysterious)**: `story_pov.py` -> `GENRES` (12 genres, pichle 5 dobara nahi aate), `PREMISES` (sirf style ke liye). Naya genre/premise = ek line. Sab PG: gore, asli log aur brands nahi.
- **Cast**: `story_pov.py` -> `POV_ROLES` / `toon/flat2d.py` -> `WHO` (hero, mom, dad, jay, friend, woman, kid, boss, stranger, cop, girl, grandpa, teacher, neighbor). Naya chehra = `WHO` mein ek line.
- **Lambai**: `POV_MAX_SEC` (default 56 estimate, ~52 asli) / `POV_MIN_SEC` - Short 59.9s se kam rehti hai (main.py gate).
- Offline test: `ALLOW_FALLBACK=1 python story_gen.py && BG_OFFLINE=1 VOICE_ENGINE=fake python render_story.py` (series_test.json use hoti hai; baad mein delete karo).

## v11: Roblox-style series (`STORY_STYLE=roblox`)
- **Look**: `toon/roblox.py` - blocky avatars (cube head, box body, smiley face, sleeves + hands), pseudo-3D boxes, perspective baseplate, neon rings, glowing swords/staffs/shields, chat bubbles, rarity banner (`pop`), `title`, fx (sparkle / shake / flash / boom / embers / lightning / snow). 8 maps: town, arena, forest, castle, cave, lava, sky, dungeon (+ `color:<name>` close-ups). Sab code se draw hota hai, isliye har part mein characters aur maps bilkul same.
- **Characters** (`toon/roblox.py` -> `WHO`): hero (YOU), noob, knight, mage, redhead, rogue, king, girl, guard, ghost, villain, kid. Naya character = `WHO` mein ek dict line + `story_roblox.py` -> `POV_ROLES` mein ek line.
- **Story**: `story_roblox.py` (same API as `story_pov.py`): `GENRES` (magic-swords, boss-raid, haunted-map, betrayal-team ...), `PREMISES`, `RULES`. Series logic wahi hai: 4-5 parts, roz ek part, A-or-B end card, khatam hote hi nayi series.
- **Purani series**: style badalne par pichli (doosre style ki) adhoori series chhod di jati hai aur nayi Roblox series shuru hoti hai (`series.json` mein ab `style` likha jata hai).
- Wapas purana look: workflow `env` mein `STORY_STYLE: pov`.
- Preview: `python preview_roblox.py` -> `preview_roblox.png`.
- Offline test: `STORY_STYLE=roblox ALLOW_FALLBACK=1 python story_gen.py && STORY_STYLE=roblox BG_OFFLINE=1 VOICE_ENGINE=fake python render_story.py`

## v13: natural voice + simple-words story + bug fixes (Roblox series)
- **Voice**: ab pehle `edge-tts` (zyada natural), fail ho to Kokoro (`VOICE_ORDER`). Bhari pitch-shift + EQ hata di (wahi awaaz ko robotic banati thi); sirf halka compressor. `EDGE_VOICE`, `EDGE_RATE`, `EDGE_PITCH` se tweak. Awaaz chunne ke liye **Actions -> Voice Test** chalao, wav sun kar naam `daily.yml` mein `EDGE_VOICE` mein likho.
- **Story**: `story_roblox.py` -> `SIMPLE_WORDS` + `HOOK_RULES` (aasaan lafz, 3-9 lafz ke jumle, cold-open hook, har part ka shape), naye genres (monster-map, strange-rules, nameless-player, night-shift, forbidden-door, missing-players, lying-boss, mirror-map, silent-server). `check_simple()` mushkil lafz (absorb, ancient, reveal...) / lambe jumle / kamzor hook par story reject karke Gemini se dobara likhwata hai (`SKIP_SIMPLE_CHECK=1` se band).
- **Bug fix 1**: awaaz 59.5s se lambi ho to aakhri end card kat jata tha -> `render_story.fit_voice()` beech ka scene hata kar dobara banata hai.
- **Bug fix 2**: Gemini ki scene `duration` har jumle ke baad 1-2s khamoshi daal deti thi -> Roblox mode mein awaaz ki lambai par chalta hai (`LS_LEAD/LS_TAIL/LS_EXTRA/LS_GAP`).
- **Bug fix 3**: `scipy` requirements mein nahi tha (voice_match.py) -> add. `edge-tts>=7` pin (purane version 403 dete hain).
- Captions: 1-2 bade lafz (`CAP_WORDS`).

## v14: cinematic renderer + series psychology + character/visual continuity (Roblox series)
- **Naya renderer** `toon/cinema.py` (sirf cv2/numpy/PIL, koi nayi dependency / API nahi): 3-layer parallax camera (bg dheema, characters, foreground silhouettes tez),
  push_in / pull_out / pan / tilt / orbit / handheld / crash_in / punch_out + beat kick + dutch tilt; map ki roshniyan (chaand, mashal, crystal, lava), light shafts, ground fog,
  character halo (talwar ke rang ki), bloom, colour grade (cool/warm/neon/ember/toxic), mood vignette, 3 depth ke particles (fireflies/dust/spores/embers/bokeh), shallow-focus bg.
- **Characters** (`toon/roblox.py` -> `_face`): aankhon mein chamak + nazar doosre character ki taraf, alag brows, muh hilna (`say`), blush/paseena/gussa, pop-in spring, status: `hurt` (patti), `cursed` / `powered` (aura).
- **Pacing = awaaz**: `render_story.py` lipsync ke lafzon se beats nikalta hai (`cinema.beats_from`) -> har beat par camera kick + brows + chromatic split + spark burst + thud SFX; har scene ka camera/mood/transition `cinema.plan()` tay karta hai (map badle -> whip-pan, boom -> flash, shock -> punch).
- **Series psychology** (`story_roblox.py` -> `PART_ROLES`): Part 1 = hook + 1 clue + open loop | middle = ESCALATE / TWIST / NO WAY BACK (har part ka alag cliffhanger type) | last = payoff + Part-1 clue ka twist. Har part ke aakhri scene par `crash_in` sting, `Last time,...` scene = flashback look (sepia + letterbox).
- **Continuity**: `series.json` mein ab `theme` (signature glow, colour grade, motif) aur `state` (har character ki cheez / glow / status) hai. Gemini har part ke end par `end_state` deta hai, agla part usi se shuru hota hai (`apply_state`). Purani chalti series (bina theme/state) genre se default theme leti hai.
- **Credits**: koi EXTRA Gemini call nahi - wohi bible call (+ theme) aur wohi part call (+ mood/cam/status/end_state fields). Render ke liye `CINEMA_LEVEL` (3/2/1).
- Offline test: `STORY_STYLE=roblox ALLOW_FALLBACK=1 python story_gen.py && STORY_STYLE=roblox BG_OFFLINE=1 VOICE_ENGINE=fake python render_story.py` (baad mein `series_test.json` delete).

## v15: flat-2D TOWN (STORY_STYLE=town) - houses, crowd, walk cycles, mood shifts (NO 3D)
- **Engine**: `toon/town2d.py` (scene render + 2D camera) | `toon/town_env.py` (town world, moods, parallax, weather) | `toon/town_actors.py` (people, walk cycle, crowd). Same flat look as `flat2d.py` (cream faces via `flat2d._face`, thick dark outline). Default engine is now REAL 3D: `toon/town3d_scene.py` (scene adapter) on `toon/town3d.py` (textured 3D town + perspective camera) with block avatars; set `TOWN_ENGINE=2d` to go back to the flat engine.
- **Town**: residential street (houses, fences, trees, mailboxes), plaza (fountain, clock tower, benches, stage with banner, shops), shop street (awnings, signs, food cart), hills + skyline + clouds, foreground bushes (parallax).
- **Scale**: people ~150 units, houses ~250, trees ~215; depth lanes (`LS()`) shrink far people, so nobody is ever taller than a house/tree and feet always sit on the path/plaza (+ ground shadow).
- **Walking**: leg IK (knee bends, foot lifts only while swinging), opposite arm swing, body bob, lean when running, turning when direction changes. Cadence follows the DISTANCE walked (no foot sliding); smoothed start/stop. Paths: `"path": [[t, x, lane], ...]`.
- **Crowd**: `crowd: {n, x0, x1, lanes, mode, react, react_t, focus}` - back-to-front layered, modes idle/walk/run/cheer/gasp/clap/point/worry/sad; `react` spreads as a wave from `focus`.
- **Mood / lighting**: `mood: "day|golden|dusk|night|gloomy"` or `["day","dusk"]` (smooth shift); windows + lamps glow at dusk/night. Weather/fx: confetti, rain, fireflies, leaves, dust.
- **Camera**: `cam: {x0,x1,z0,z1,ty0,ty1, follow, fx, shake, pop}` pan/zoom/follow, subtle handheld drift always on; `cut_t` + `cam2` = hard cut inside a scene.
- **Expressions**: `expr` / `exprs:[[t,"worry"],...]` (neutral worry shock scared sad cry smile angry; happy/laugh/surprised... are aliases), `talk:[t0,t1]` mouth flap, `acts:[[t0,t1,"wave|point|cheer|shock|think|clap|talk|run"]]`, `bubble:{text,t0,t1}`.
- **Story**: `script_town.json` (Part 1 demo). Scene fields are documented at the top of `toon/town2d.py`.
- **Preview (fast, no voice)**: `python preview_town.py` -> `preview_town.png` (2 frames per scene).
- **Render**: `python render_town.py` -> `output_town.mp4` (offline test: `VOICE_ENGINE=fake python render_town.py`). Or `STORY_STYLE=town python render_story.py` with `script.json` containing `"style": "town"`.

## Instagram Reels
- Secrets: `IG_ACCESS_TOKEN` (zaroori), `IG_USER_ID` (optional). Account Business ya Creator hona chahiye.
- `daily.yml` mein `python main.py` wale step ke `env`: `IG_ACCESS_TOKEN`, `IG_USER_ID`, `GITHUB_TOKEN`.
- `EAA...` token: seedha upload. `IGAA...` token: repo public + `permissions: contents: write` chahiye.

## v16: ek video = poori kahani + 3D-feel camera + zyada chalna/emotes (STORY_STYLE=town)
- **Single story** (`TOWN_SINGLE=1`, default): har video mein hook -> build-up -> climax -> twist -> ending, sab ek hi video mein. Koi `PART n OF N` badge, `(Part n/N)` title, `WHAT DO YOU DO? A/B` card ya `series.json` nahi. Sirf EK Gemini call (bible wali alag call hat gayi). Purani series: `TOWN_SINGLE=0`.
- **Length**: 14-17 scenes, 85-100 words, ~46-56s (end card nahi hai isliye 56s tak). `TOWN_MAX_SEC` / `TOWN_MIN_SEC`.
- **Camera** (`story_town.py` -> `SHOT_TAB`): close, xclose (chehra poori screen), mid, wide, low (neeche se, hero bada), two (do log), orbit (subject ke gird ghoomta camera + roll), track (chalte hue ke saath). Dutch tilt + shake + pop shock par. `toon/town2d.py`: camera `roll0/roll1`, close shots par peeche ka background soft (shallow focus = depth).
- **3D feel**: characters ab hamesha 3/4 view (side + top face dikhta hai), camera ki taraf chalte waqt front view aur zyada pair-lift, depth mein chalne par bade hote jate hain (`walk_toward`), head bob / nod.
- **Walking**: kam az kam 2/3 scenes mein koi na koi chal raha hai (`move`: walk_in/away, run_*, walk_toward, walk_with, pace, sneak). Raasta poore shot tak chalta hai (design_dur). Peeche hamesha chhoti chalti bheed.
- **Emotes**: naye acts (shrug, scratch, tremble, hide, jump, salute, dance, cower, look, sneak) + sar ke upar comic icon (`!`, `?`, `!?`, `...`, heart, anger, idea, sparkle) - Gemini na de to code expression/act se khud lagata hai.
- Preview (bina voice): `python preview_town.py` -> `preview_town.png`.
