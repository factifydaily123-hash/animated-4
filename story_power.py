"""IN THIS TOWN, EVERYONE GETS A POWER AT THIRTEEN - a fixed 4-part story. Each line is written together with its picture."""


def P(who, x=0.0, z=0.0, face=0.0, pose="idle", expr="neutral", **k):
    return dict(who=who, x=x, z=z, face=face, pose=pose, expr=expr, **k)


def S(line, cam, people, at="plaza", mood="day", **k):
    return dict(narration=line, cam=cam, people=people, at=at, mood=mood, **k)


R, L = 1.5708, -1.5708                                            # face: turn towards screen right / left
def hero(**k):
    k.setdefault("expr", "worry")
    return P("hero", **k)


CROWD = dict(n=13, pose="idle")
WOW = dict(n=13, pose="mixed", expr="shock")

PART1 = [
    S("In this town, everyone gets a superpower at thirteen.", "wide", [P("mayor", 0, .5, pose="power", expr="happy")], crowd=dict(n=14, pose="cheer", expr="happy"), panel=("POWER AT 13", .2)),
    S("The sky strikes you once. That power is yours forever.", "rise", [P("sam", 0, 0, pose="power", expr="happy", power="gold", power_t=.25)], crowd=WOW, hits=[.25]),
    S("No second chance. No trading. No escape.", "high", [P("mayor", 0, .3, pose="point")], crowd=CROWD),
    S("And tomorrow, you turn thirteen.", "close", [hero(expr="smile")], panel=("TOMORROW: AGE 13", .4)),
    S("Rico has pushed you around for years.", "duel", [hero(x=-.8, face=R, pose="recoil"), P("rico", .8, face=L, pose="reach", expr="smirk", size=1.12, tag="RICO")], mood="golden"),
    S("He turns thirteen tomorrow too.", "low", [P("rico", 0, pose="point", expr="smirk", size=1.12, tag="RICO")], mood="golden"),
    S("So does Sam, your only friend.", "orbit", [P("sam", .7, face=-.4, pose="cheer", expr="happy", tag="SAM"), hero(x=-.7, face=.4, expr="smile")], mood="golden"),
    S("All three of you were born on the same night.", "back", [hero(x=-1.2), P("sam", 0), P("rico", 1.2, size=1.12)], mood="golden"),
    S("Outside your house, Mom checks your yellow wristband again.", "close", [hero(x=-.55, face=.5, pose="wrist"), P("mom", .7, face=-.9, pose="reach", expr="worry", tag="MOM")], at="home", mood="dusk"),
    S("\"Never take it off,\" she says. She never says why.", "shoulder", [hero(x=-.5, face=3.14), P("mom", .5, .9, pose="point", expr="sad")], at="home", mood="dusk"),
    S("That night, Dad carries a locked box outside.", "side", [P("dad", -1.0, face=R, pose="hold", expr="worry", box="DO NOT OPEN", to=(.8, 0), tag="DAD")], at="home", mood="night"),
    S("Your name is written inside the lid.", "close", [P("dad", 0, face=.3, pose="hold", expr="sad", box="YOUR NAME")], at="home", mood="night"),
    S("Then Mom whispers, \"If the sky finds him, we lose him.\"", "orbit", [P("mom", -.6, face=.8, pose="cover", expr="cry"), P("dad", .6, face=-.8, pose="hold", expr="worry", box="DO NOT OPEN")], at="home", mood="night", badge="PART 2: THE STRIKE"),
]
PART2 = [
    S("In this town, the strike begins at sunset.", "wide", [P("mayor", 0, .8, pose="power")], crowd=CROWD, mood="golden", panel=("THE STRIKE", .2)),
    S("Mom begged you to stay home. You came anyway.", "back", [hero(pose="walk", z=-1.0, to=(0, .6), face=3.14)], crowd=CROWD, mood="golden"),
    S("Rico steps up first, grinning right at you.", "front", [P("rico", 0, pose="walk", expr="smirk", z=.8, to=(0, 0), size=1.12, tag="RICO")], crowd=CROWD, mood="golden"),
    S("The sky turns dark above his head.", "rise", [P("rico", 0, pose="look", size=1.12)], crowd=WOW, mood="dusk"),
    S("Then the whole sky hits him at once.", "low", [P("rico", 0, pose="power", expr="shock", power="lightning", power_t=.3, size=1.12)], crowd=WOW, mood="dusk", hits=[.3, .62]),
    S("Storm power. The rarest one in fifty years.", "spin", [P("rico", 0, pose="power", expr="smirk", power="lightning", lift=.45, size=1.12)], crowd=WOW, mood="dusk", panel=("POWER: STORM", .15)),
    S("He throws one bolt, just past your ear.", "duel", [hero(x=-.8, face=R, pose="recoil", expr="shock"), P("rico", .8, face=L, pose="cast", expr="smirk", power="lightning", power_t=.3, size=1.12)], mood="dusk", hits=[.3]),
    S("Sam walks up next, shaking.", "shoulder", [P("sam", 0, z=.4, face=3.14, pose="walk", to=(0, 1.4))], crowd=CROWD, mood="dusk"),
    S("Fire swirls around him and lifts him off the ground.", "orbit", [P("sam", 0, pose="power", expr="shock", power="fire", power_t=.2, lift=.55)], crowd=WOW, mood="dusk", hits=[.2]),
    S("Flight and fire. Two powers in one.", "low", [P("sam", 0, pose="power", expr="happy", power="fire", lift=.7)], crowd=WOW, mood="dusk", panel=("POWER: FIRE + FLIGHT", .15)),
    S("Now the mayor reads the last name.", "close", [P("mayor", 0, face=.2, pose="hold", expr="neutral", box="LAST NAME")], mood="dusk"),
    S("It is yours. Your wristband starts burning.", "close", [hero(pose="wrist", expr="shock", burn=True)], mood="night", hits=[.55]),
    S("And far behind you, a man in black whispers, \"Not again.\"", "shoulder", [P("stranger", .5, z=.6, face=3.14, pose="look"), hero(x=-.6, z=4.0, face=3.14)], mood="night", badge="PART 3: ERROR"),
]
PART3 = [
    S("In this town, nobody has ever left the circle empty.", "high", [hero(pose="idle")], crowd=CROWD, mood="night"),
    S("You step into the middle and look up.", "orbit", [hero(pose="look", z=-.6, to=(0, 0))], crowd=CROWD, mood="night"),
    S("The sky turns. The crowd holds its breath.", "rise", [hero(pose="look", expr="shock")], crowd=CROWD, mood="night"),
    S("One bolt comes down, and stops above your head.", "low", [hero(pose="look", expr="shock", power="lightning", power_t=.25, at_t=(.6, "cover", "scared"))], crowd=WOW, mood="night", hits=[.25]),
    S("Then it shatters. No fire. No storm. Nothing.", "front", [hero(pose="slump", expr="sad")], crowd=CROWD, mood="night", hits=[.15]),
    S("The great screen shows one word. Error.", "back", [hero(pose="look", expr="shock")], crowd=WOW, mood="night", glitch=.55, panel=("ERROR", .55)),
    S("Rico laughs so loud that everyone joins him.", "duel", [hero(x=-.9, face=R, pose="slump", expr="sad"), P("rico", .9, face=L, pose="laugh", expr="happy", size=1.12)], crowd=dict(n=13, pose="laugh", expr="happy"), mood="night"),
    S("\"Zero,\" he says. \"You were always zero.\"", "low", [P("rico", 0, pose="point", expr="smirk", power="lightning", size=1.12)], mood="night"),
    S("Only Sam stands next to you.", "orbit", [hero(x=-.55, face=.3, pose="slump", expr="cry"), P("sam", .55, face=-.6, pose="reach", expr="worry")], mood="night"),
    S("You run home. Your parents are already packing.", "wide", [hero(z=-2.0, to=(-.8, 0), pose="run", face=3.14), P("mom", .5, .6, face=3.14, pose="hold", box="CLOTHES"), P("dad", 1.6, .6, face=-.6, pose="hold", box="DO NOT OPEN")], at="home", mood="night"),
    S("Dad will not look you in the eye.", "close", [P("dad", 0, face=1.3, pose="slump", expr="sad")], at="home", mood="night"),
    S("\"It was not an error,\" Mom says. \"It was a warning.\"", "shoulder", [hero(x=-.55, face=3.14), P("mom", .45, .9, pose="reach", expr="cry")], at="home", mood="night"),
    S("Behind you, the air starts to glitch. Someone found you.", "front", [hero(x=-.6, expr="shock"), P("stranger", 1.2, 2.6, pose="point", power="error", power_t=.4)], at="home", mood="night", glitch=.4, hits=[.4], badge="PART 4: THE TRUTH"),
]
PART4 = [
    S("In this town, the sky cannot give you what you already have.", "spin", [hero(pose="idle", expr="shock")], at="plaza", mood="night", panel=("POWER ALREADY GIVEN", .5)),
    S("Dad finally opens the box.", "close", [P("dad", 0, face=.25, pose="hold", expr="worry", box="THE TRUTH")], at="home", mood="night"),
    S("\"The night you were born, lightning struck you first,\" he says.", "duel", [hero(x=-.8, face=R, expr="shock"), P("dad", .8, face=L, pose="hold", box="THE TRUTH")], at="home", mood="night", hits=[.55]),
    S("\"You took a piece of every power in the sky.\"", "orbit", [hero(pose="look", expr="shock")], at="plaza", mood="night", panel=("ALL POWERS", .4)),
    S("\"The wristband is the only thing holding it.\"", "close", [hero(pose="wrist", expr="worry")], at="home", mood="night"),
    S("The man in black raises his hand. Rico and Sam come running.", "wide", [P("stranger", 0, 1.6, pose="cast", power="error"), P("rico", -1.8, -1.0, face=.9, pose="run", expr="angry", size=1.12), P("sam", 1.8, -1.0, face=-.9, pose="run", expr="worry")], mood="night"),
    S("Rico's storm cannot even scratch him.", "duel", [P("rico", -.8, face=R, pose="cast", expr="shock", power="lightning", size=1.12), P("stranger", .8, face=L, pose="point", power="error")], mood="night", hits=[.4]),
    S("Sam falls out of the sky.", "low", [P("sam", 0, pose="recoil", expr="scared", lift=.8, fall=True, at_t=(.55, "slump", "cry"))], mood="night", hits=[.55]),
    S("Mom is crying, but she nods.", "close", [P("mom", 0, face=-.2, pose="cover", expr="cry", at_t=(.6, "idle", "sad"))], mood="night"),
    S("You pull the wristband off.", "close", [hero(pose="wrist", expr="angry", power="gold", power_t=.55, look=dict(shirt=(52, 116, 232), pants=(48, 52, 70), hair=(98, 62, 38), style="messy", outfit="jacket", inner=(240, 240, 240), shoe=(236, 236, 240), pack=(36, 62, 120)))], mood="night", hits=[.55]),
    S("The whole town stares as you start to rise.", "spin", [hero(pose="power", expr="angry", power="gold", lift=.8)], crowd=WOW, mood="night", hits=[.1]),
    S("One look, and the man in black backs away.", "shoulder", [hero(x=-.4, face=3.14, pose="cast", power="gold"), P("stranger", .3, 2.6, pose="recoil", expr="scared", to=(.3, 4.4))], mood="night", hits=[.4]),
    S("He smiles. \"Good. Now the others can see you too.\"", "front", [P("stranger", 0, pose="look", expr="smirk")], mood="night", glitch=.8, panel=("12 MORE ARE COMING", .6), badge="FOLLOW FOR SEASON 2"),
]
PARTS = [PART1, PART2, PART3, PART4]
SFX = {"hits": ("thud", "whoosh")}


def script(n):
    """Script dict for part n (1-4), ready for render_story.create()."""
    scenes = []
    for i, s in enumerate(PARTS[n - 1]):
        sc = dict(s, power=True, seed=n * 100 + i, duration=2.5, sfx=[[h, name, .7] for h in s.get("hits", []) for name in SFX["hits"]])
        if i == 0:
            sc["badge"] = f"PART {n} OF 4"
        scenes.append(sc)
    return {"style": "town", "topic": f"thirteenth birthday power, part {n}", "title": f"In This Town Everyone Gets A Power At 13 (Part {n})",
            "description": "In this town, everyone gets a superpower at thirteen. Except you?", "music_mood": "mysterious", "hook_text": "", "fact": "", "scenes": scenes}
