"""Render the fixed story "The Town Where You Cannot Blink" (no Gemini key needed).

    python render_blink.py [out.mp4]          # VOICE_ENGINE=fake for an offline preview
"""
import os
import sys

os.environ.update(STORY_STYLE="town", TOWN_FORMAT="rule", TOWN_ENGINE="3d")    # before the imports below

import render_story  # noqa: E402
import story_town  # noqa: E402

LINES = [("In this town, you cannot blink.", "square"), ("The kid blinked.", "fountain"), ("The stranger blinked.", "street"),
         ("The neighbor blinked.", "home"), ("The mayor blinked.", "stage"), ("Even I blinked.", "square"), ("Now the town is empty.", "square")]


def main():
    cast = ["hero", "kid", "stranger", "neighbor", "mayor"]
    raw = {"title": "The Town Where You Cannot Blink", "topic": "a town where blinking makes people disappear", "rule": "NO BLINKING",
           "description": "In this town, one blink is all it takes.", "tags": ["storytime", "animation", "mystery", "town", "shorts"],
           "music_mood": "mysterious", "scenes": [{"narration": n, "at": at} for n, at in LINES]}
    data = story_town.finalize_single(story_town.clean_rule(raw, cast), raw, "blinking")
    render_story.create(data, sys.argv[1] if len(sys.argv) > 1 else "output_blink.mp4")


if __name__ == "__main__":
    main()
