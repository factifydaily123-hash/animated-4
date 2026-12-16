"""render_town.py - render the flat-2D TOWN story (walking people, crowd, mood shifts) to an mp4.

    python render_town.py                         # script_town.json -> output_town.mp4
    python render_town.py my_script.json out.mp4

Offline / no API key test (fake voice, no network):   VOICE_ENGINE=fake python render_town.py
"""
import json
import os
import sys

os.environ["STORY_STYLE"] = "town"                 # must be set before render_story is imported (1080x1920 + town captions)

import render_story  # noqa: E402


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "script_town.json"
    out = sys.argv[2] if len(sys.argv) > 2 else "output_town.mp4"
    data = json.load(open(src, encoding="utf-8"))
    data["style"] = "town"
    render_story.create(data, out)


if __name__ == "__main__":
    main()
