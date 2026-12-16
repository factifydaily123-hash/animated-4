"""preview_town.py -> preview_town.png : two frames of every scene in script_town.json on one contact sheet (fast, no voice, no video).

    python preview_town.py [script_town.json] [out.png]
"""
import json
import sys

import cv2
import numpy as np

from toon import town2d

src = sys.argv[1] if len(sys.argv) > 1 else "script_town.json"
out = sys.argv[2] if len(sys.argv) > 2 else "preview_town.png"
data = json.load(open(src, encoding="utf-8"))
tiles = []
for sc in data["scenes"]:
    d = float(sc.get("duration", 3.0))
    for k in (.22, .78):
        fr = town2d.render_scene(int(d * k * 30), 30, dict(sc, duration=d), None)
        tiles.append(cv2.resize(fr, (270, 480), interpolation=cv2.INTER_AREA))
cols = 8
while len(tiles) % cols:
    tiles.append(np.zeros_like(tiles[0]))
cv2.imwrite(out, np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]))
print("ok", out)
