"""output.mp4 ko Instagram Reel ki tarah post karta hai.

Secrets: IG_ACCESS_TOKEN (zaroori), IG_USER_ID (optional - na ho to token se khud nikalta hai).
  EAA... token (Facebook Login): video seedha Meta ko upload hoti hai.
  IGAA... token (Instagram Login): Meta ko public video link chahiye -> GitHub release mein
  temporary file (repo PUBLIC ho, workflow mein GITHUB_TOKEN + contents: write).
"""
import os
import re
import time

import requests

API = os.environ.get("IG_API_VERSION", "").strip() or "v25.0"
GITHUB = "https://api.github.com"


def token():
    return (os.environ.get("IG_ACCESS_TOKEN") or os.environ.get("INSTAGRAM_ACCESS_TOKEN") or "").strip()


def check(r):
    """JSON wapas do; error par API ka message (token kabhi print nahi hota)."""
    try:
        data = r.json()
    except ValueError:
        data = {}
    if not r.ok:
        err = data.get("error") or data.get("debug_info") or data
        msg = (err.get("error_user_msg") or err.get("message")) if isinstance(err, dict) else err
        raise RuntimeError(f"HTTP {r.status_code}: {str(msg or r.text)[:300]}")
    return data


def caption(text):
    """Text -> Instagram caption: #Shorts ki jagah #reels, 30 hashtags / 2200 chars ki hadd."""
    text = re.sub(r"#shorts\b", "#reels", text, flags=re.I)
    count = 0

    def limit(m):
        nonlocal count
        count += 1
        return m.group(0) if count <= 30 else ""

    text = re.sub(r"#\w+", limit, text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:2200]


def user_id(host, headers):
    uid = (os.environ.get("IG_USER_ID") or "").strip()
    if uid:
        return uid
    if "instagram.com" in host:
        return str(check(requests.get(f"{host}/me", params={"fields": "user_id"}, headers=headers, timeout=30))["user_id"])
    # Facebook Login: user token -> pages ki list; page token -> khud page
    r = requests.get(f"{host}/me/accounts", params={"fields": "instagram_business_account"}, headers=headers, timeout=30)
    pages = r.json().get("data", []) if r.ok else []
    if not pages:
        pages = [check(requests.get(f"{host}/me", params={"fields": "instagram_business_account"}, headers=headers, timeout=30))]
    ids = [p["instagram_business_account"]["id"] for p in pages if p.get("instagram_business_account")]
    if len(ids) != 1:
        raise RuntimeError(f"{len(ids)} Instagram accounts mile - IG_USER_ID secret mein sahi ID daalo")
    return ids[0]


def public_url(path):
    """Video ko temporary GitHub release mein rakho. -> (url, cleanup)"""
    repo, gh = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not repo or not gh:
        raise RuntimeError("IGAA token ke liye workflow env mein GITHUB_TOKEN chahiye")
    h = {"Authorization": f"Bearer {gh}", "Accept": "application/vnd.github+json"}
    if check(requests.get(f"{GITHUB}/repos/{repo}", headers=h, timeout=30)).get("private"):
        raise RuntimeError("repo private hai, Instagram video download nahi kar sakta. Repo public karo ya EAA token lo")
    tag = f"ig-temp-{int(time.time())}"
    rel = check(requests.post(f"{GITHUB}/repos/{repo}/releases", headers=h, timeout=30,
                              json={"tag_name": tag, "name": tag, "prerelease": True}))

    def cleanup():
        for url in (f"{GITHUB}/repos/{repo}/releases/{rel['id']}", f"{GITHUB}/repos/{repo}/git/refs/tags/{tag}"):
            try:
                check(requests.delete(url, headers=h, timeout=30))
            except Exception as e:
                print(f"[instagram] temporary release delete nahi hui ({tag}): {e}")

    try:
        with open(path, "rb") as f:
            asset = check(requests.post(rel["upload_url"].split("{")[0], params={"name": "reel.mp4"},
                                        headers={**h, "Content-Type": "video/mp4"}, data=f, timeout=600))
    except Exception:
        cleanup()
        raise
    return asset["browser_download_url"], cleanup


def post_reel(path, text):
    """Reel publish karo -> link."""
    tok = token()
    direct = not tok.startswith("IG")          # EAA... = Facebook Login
    host = f"https://graph.{'facebook' if direct else 'instagram'}.com/{API}"
    headers = {"Authorization": f"Bearer {tok}"}
    uid = user_id(host, headers)
    data = {"media_type": "REELS", "caption": caption(text), "share_to_feed": "true"}
    cleanup = None
    try:
        if direct:
            data["upload_type"] = "resumable"
        else:
            data["video_url"], cleanup = public_url(path)
        box = check(requests.post(f"{host}/{uid}/media", headers=headers, data=data, timeout=60))
        cid = box["id"]
        if direct:
            url = box.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{API}/{cid}"
            with open(path, "rb") as f:
                check(requests.post(url, data=f, timeout=600, headers={
                    "Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(os.path.getsize(path))}))
        for _ in range(60):                    # Meta video process karta hai: 10 min tak intezar
            st = check(requests.get(f"{host}/{cid}", params={"fields": "status_code,status"}, headers=headers, timeout=30))
            if st.get("status_code") == "FINISHED":
                break
            if st.get("status_code") in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"processing fail: {st.get('status')}")
            time.sleep(10)
        else:
            raise RuntimeError("processing 10 minute mein khatam nahi hui")
        # publish dobara try nahi karte, warna reel do baar post ho sakti hai
        media = check(requests.post(f"{host}/{uid}/media_publish", headers=headers, data={"creation_id": cid}, timeout=60))
    finally:
        if cleanup:
            cleanup()
    try:
        return check(requests.get(f"{host}/{media['id']}", params={"fields": "permalink"}, headers=headers, timeout=30))["permalink"]
    except Exception:
        return f"(media id {media['id']})"
