"""output.mp4 ko Instagram Reel ki tarah post karta hai (token GitHub secrets se)."""
import json
import os
import re
import subprocess
import sys

import instagram

HISTORY = "history.json"


def quality_gate(path, d):
    """Upload se pehle video ki jaanch: lambai, size 9:16, awaaz maujood aur sunai de, video freeze to nahi. -> (ok, [wajah])"""
    why = []
    try:
        pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration", "-of", "json", path],
                            capture_output=True, text=True, timeout=60)
        info = json.loads(pr.stdout or "{}")
        dur = float((info.get("format") or {}).get("duration") or 0)
        st = info.get("streams") or []
        vid = next((x for x in st if x.get("codec_type") == "video"), {})
        has_audio = any(x.get("codec_type") == "audio" for x in st)
    except Exception as e:
        print(f"[gate] ffprobe chal nahi saka ({e}) -> gate skip")
        return True, []
    MIN_DUR = 6 if os.environ.get("TOWN_FORMAT", "rule").lower() == "rule" and os.environ.get("STORY_STYLE", "").lower() == "town" else 20
    MAX_DUR = 90 if d.get("power_part") else 59.9      # power parts run a bit past a minute
    if not MIN_DUR <= dur <= MAX_DUR:
        why.append(f"lambai {dur:.1f}s ({MIN_DUR}-{MAX_DUR} chahiye)")
    w, h = int(vid.get("width") or 0), int(vid.get("height") or 0)
    if not h or abs(w / h - 9 / 16) > 0.02:
        why.append(f"size {w}x{h} (9:16 nahi)")
    if not has_audio:
        why.append("awaaz track nahi")
    else:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-vn", "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True, timeout=180)
        m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr)
        if m and float(m.group(1)) < -42:
            why.append(f"awaaz bohot dheemi/khali (mean {m.group(1)} dB)")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-an", "-vf", "freezedetect=n=-55dB:d=2.5", "-f", "null", "-"], capture_output=True, text=True, timeout=300)
    frozen = sum(float(x) for x in re.findall(r"freeze_duration:\s*([\d.]+)", r.stderr))
    if dur and frozen > 0.4 * dur:
        why.append(f"video {frozen:.0f}s tak freeze")
    if len(d.get("scenes") or []) < 6:
        why.append("6 se kam scenes")
    if len(str(d.get("title", ""))) < 15:
        why.append("title bohot chhota")
    print(f"[gate] {dur:.1f}s {w}x{h} audio={has_audio} frozen={frozen:.1f}s -> {'OK' if not why else 'FAIL: ' + '; '.join(why)}")
    return not why, why


def record_reel(title, url):
    try:
        hist = json.load(open(HISTORY, encoding="utf-8"))
        for h in reversed(hist):
            if h.get("title") == title and not h.get("reel_url"):
                h["reel_url"] = url
                break
        json.dump(hist, open(HISTORY, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except Exception as e:
        print(f"[history] reel link save nahi hua: {e}")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def summary(lines):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")


def main():
    if not os.path.exists("output.mp4") or os.path.getsize("output.mp4") < 100_000:
        sys.exit("ERROR: output.mp4 missing/too small - post nahi hui")
    if not instagram.token():
        sys.exit("ERROR: IG_ACCESS_TOKEN nahi mila (secrets aur workflow env check karo)")
    d = load("script.json")
    ok, why = quality_gate("output.mp4", d)
    if not ok:
        summary(["### Quality gate FAIL", *[f"- {w}" for w in why]])
        sys.exit("ERROR: quality gate fail: " + "; ".join(why) + " - post nahi hui")
    # test run: error se rukta hai taake history/series aage na barhe
    if os.environ.get("UPLOAD_PRIVACY", "public").lower() in ("private", "unlisted"):
        sys.exit("TEST RUN: Instagram par private post nahi hoti, is liye kuch post nahi kiya")
    title = d.get("title", "")
    try:
        url = instagram.post_reel("output.mp4", f"{title}\n\n{d.get('description', '')}")
    except Exception as e:
        summary(["### Instagram FAIL", f"- {e}"])
        sys.exit(f"ERROR: Instagram upload fail: {e}")
    record_reel(title, url)
    print(f"Reel upload done! {url}")
    summary(["### Uploaded", f"- Reel: {url}"])


if __name__ == "__main__":
    main()
