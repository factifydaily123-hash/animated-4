"""python render_power.py        -> output_part1.mp4 ... output_part4.mp4
python render_power.py 2      -> only part 2"""
import os
import sys

os.environ["STORY_STYLE"] = "town"                                # before render_story is imported
os.environ.setdefault("LS_EXTRA", "0.35")                         # tight pacing so a part stays under 60 seconds

import render_story  # noqa: E402
import story_power  # noqa: E402

render_story.MAX_SEC = 90                                         # never cut the ending of a part
_fit = render_story.fit_voice
render_story.fit_voice = lambda scenes, tmp, **k: _fit(scenes, tmp, min_scenes=len(scenes))   # never drop a story line

if __name__ == "__main__":
  for n in ([int(sys.argv[1])] if len(sys.argv) > 1 else [1, 2, 3, 4]):
    render_story.create(story_power.script(n), f"output_part{n}.mp4")
