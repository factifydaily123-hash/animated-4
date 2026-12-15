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
    t = (os.environ.get("IG_ACCESS_TOKEN") or os.environ.get("INSTAGRAM_ACCESS_TOKEN") or "").strip()
    t = t.strip("\"'").strip()                 # secret mein quotes copy ho gaye ho to hata do
    if t.lower().startswith("bearer "):
        t = t[7:].strip()
    return "".join(t.split())                   # beech mein newline / space ho to bhi hata do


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
    # Facebook Login (EAA token). Teen tareeke, jo pehle kaam kare:
    fields = {"fields": "instagram_business_account"}
    found, why = [], []

    def collect(pages):
        for p in pages:
            ig = p.get("instagram_business_account")
            if ig and ig.get("id") and ig["id"] not in found:
                found.append(ig["id"])

    # 1) FB_PAGE_ID secret (optional): seedha us Page se
    page_id = (os.environ.get("FB_PAGE_ID") or "").strip()
    if page_id:
        try:
            collect([check(requests.get(f"{host}/{page_id}", params=fields, headers=headers, timeout=30))])
        except Exception as e:
            why.append(f"FB_PAGE_ID: {e}")
    # 2) User token: /me/accounts (Pages ki list)
    if not found:
        r = requests.get(f"{host}/me/accounts", params=fields, headers=headers, timeout=30)
        try:
            body = r.json()
        except ValueError:
            body = {}
        if r.ok:
            pages = body.get("data", [])
            collect(pages)
            if not pages:
                why.append("/me/accounts khali hai (token mein pages_show_list / Page access nahi, ya Page Business Portfolio mein hai)")
        else:
            why.append(f"/me/accounts: {str((body.get('error') or {}).get('message') or r.text)[:200]}")
    # 3) Page token: /me khud Page hota hai (user token par ye field nahi hota, isliye sirf try)
    if not found:
        r = requests.get(f"{host}/me", params=fields, headers=headers, timeout=30)
        if r.ok:
            collect([r.json()])
    # 4) Token ke granular scopes: Page Business Portfolio mein ho to /me/accounts khali aata hai,
    #    magar token ke target_ids mein Page ID / Instagram ID maujood hoti hai.
    if not found:
        try:
            app_id = (os.environ.get("FB_APP_ID") or "").strip()
            app_secret = (os.environ.get("FB_APP_SECRET") or "").strip()
            dbg_headers = {"Authorization": f"Bearer {app_id}|{app_secret}"} if app_id and app_secret else headers
            dbg = check(requests.get(f"{host}/debug_token", params={"input_token": token()}, headers=dbg_headers, timeout=30)).get("data", {})
            for gs in dbg.get("granular_scopes", []) or []:
                for tid in gs.get("target_ids", []) or []:
                    tid = str(tid)
                    if gs.get("scope") in ("instagram_basic", "instagram_content_publish", "instagram_manage_insights") and tid not in found:
                        found.append(tid)          # seedha Instagram account ki ID
                    elif gs.get("scope") in ("pages_show_list", "pages_read_engagement", "pages_manage_posts"):
                        try:
                            collect([check(requests.get(f"{host}/{tid}", params=fields, headers=headers, timeout=30))])
                        except Exception as e:
                            why.append(f"page {tid}: {e}")
            if not found:
                why.append("token ke granular_scopes mein koi Page/Instagram ID nahi")
        except Exception as e:
            why.append(f"debug_token: {e}")
    # 5) Business Portfolio: /me/businesses -> owned/client pages + instagram accounts
    if not found:
        try:
            for b in check(requests.get(f"{host}/me/businesses", headers=headers, timeout=30)).get("data", []):
                for edge in ("owned_instagram_accounts", "instagram_business_accounts"):
                    try:
                        for ig in check(requests.get(f"{host}/{b['id']}/{edge}", headers=headers, timeout=30)).get("data", []):
                            if ig.get("id") and ig["id"] not in found:
                                found.append(ig["id"])
                    except Exception:
                        pass
                for edge in ("owned_pages", "client_pages"):
                    try:
                        collect(check(requests.get(f"{host}/{b['id']}/{edge}", params=fields, headers=headers, timeout=30)).get("data", []))
                    except Exception:
                        pass
            if not found:
                why.append("/me/businesses se bhi account nahi mila")
        except Exception as e:
            why.append(f"/me/businesses: {e}")
    if len(found) == 1:
        return found[0]
    if not found:
        raise RuntimeError("Instagram account nahi mila. " + " | ".join(why) +
                           " -> FIX: GitHub secret IG_USER_ID mein Instagram account ki numeric ID daalo "
                           "(ya FB_PAGE_ID mein Facebook Page ID)")
    raise RuntimeError(f"{len(found)} Instagram accounts mile ({', '.join(found)}) - IG_USER_ID secret mein sahi ID daalo")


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


def wait_ready(host, headers, cid):
    """Meta video process karta hai: 10 min tak intezar. Fail par RuntimeError."""
    for _ in range(60):
        st = check(requests.get(f"{host}/{cid}", params={"fields": "status_code,status"}, headers=headers, timeout=30))
        if st.get("status_code") == "FINISHED":
            return
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"processing fail: {st.get('status')}")
        time.sleep(10)
    raise RuntimeError("processing 10 minute mein khatam nahi hui")


def make_container(mode, host, headers, uid, tok, path, text):
    """Container banao + video do. mode: 'direct' (Meta ko seedha upload) ya 'url' (GitHub release link).
    -> (container_id, cleanup)"""
    data = {"media_type": "REELS", "caption": caption(text), "share_to_feed": "true"}
    cleanup = None
    try:
        if mode == "direct":
            data["upload_type"] = "resumable"
        else:
            data["video_url"], cleanup = public_url(path)
        box = check(requests.post(f"{host}/{uid}/media", headers=headers, data=data, timeout=60))
        cid = box["id"]
        if mode == "direct":
            url = box.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{API}/{cid}"
            with open(path, "rb") as f:
                body = f.read()                 # poori file bytes mein: streaming/chunked ki wajah se 400 na aaye
            r = requests.post(url, data=body, timeout=900, headers={
                "Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(len(body)),
                "Content-Type": "application/octet-stream"})
            print(f"[instagram] rupload HTTP {r.status_code}: {r.text[:300]}")
            check(r)
        wait_ready(host, headers, cid)
        return cid, cleanup
    except Exception:
        if cleanup:
            cleanup()
        raise


def post_reel(path, text):
    """Reel publish karo -> link. Direct upload fail ho to 2 baar retry, phir GitHub-link tareeka (fallback)."""
    tok = token()
    direct = not tok.startswith("IG")          # EAA... = Facebook Login
    host = f"https://graph.{'facebook' if direct else 'instagram'}.com/{API}"
    print(f"[instagram] token shuru: {tok[:4]}... (len {len(tok)}) -> host graph.{'facebook' if direct else 'instagram'}.com")
    headers = {"Authorization": f"Bearer {tok}"}
    uid = user_id(host, headers)

    attempts = ["direct", "direct", "url"] if direct else ["url"]
    errors, cid, cleanup = [], None, None
    for i, mode in enumerate(attempts, 1):
        try:
            print(f"[instagram] koshish {i}/{len(attempts)} ({mode})")
            cid, cleanup = make_container(mode, host, headers, uid, tok, path, text)
            break
        except Exception as e:
            errors.append(f"{mode}: {e}")
            print(f"[instagram] {mode} fail: {e}")
            time.sleep(10)
    if not cid:
        raise RuntimeError(" || ".join(errors))
    try:
        # publish dobara try nahi karte, warna reel do baar post ho sakti hai
        media = check(requests.post(f"{host}/{uid}/media_publish", headers=headers, data={"creation_id": cid}, timeout=60))
    finally:
        if cleanup:
            cleanup()
    try:
        return check(requests.get(f"{host}/{media['id']}", params={"fields": "permalink"}, headers=headers, timeout=30))["permalink"]
    except Exception:
        return f"(media id {media['id']})"
