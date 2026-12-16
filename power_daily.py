"""Daily auto run: makes the next power-story part (1 to 4) as output.mp4 + script.json. Stops after part 4."""
import datetime
import json
import os
import sys

import render_power  # sets the town env before render_story is imported
import render_story
import story_power


def main():
    done = json.load(open("power_state.json"))["done"]
    n = done + 1
    if n > len(story_power.PARTS):
        sys.exit("All 4 parts are already posted")
    data = dict(story_power.script(n), power_part=n)
    json.dump(data, open("script.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    render_story.create(data, "output.mp4")
    # these two files are committed by the workflow only after a successful upload
    hist = json.load(open("history.json", encoding="utf-8"))
    hist.append({"topic": data["topic"], "title": data["title"], "genre": "power", "date": datetime.datetime.utcnow().date().isoformat()})
    json.dump(hist[-1000:], open("history.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({"done": n}, open("power_state.json", "w"))


if __name__ == "__main__":
    main()
