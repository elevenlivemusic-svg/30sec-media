"""Publishes the next due reel from queue.json to Instagram.

Needs one repository secret, INSTAGRAM_TOKEN. Uses only the Python standard library.
"""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

API = os.environ.get("IG_API", "")  # chosen from the kind of token when empty
ACCOUNT = "30secfilmschool"
ACCOUNT_ID = "17841453914827096"  # shown next to the account in the Meta app dashboard
MEDIA = "https://raw.githubusercontent.com/elevenlivemusic-svg/30sec-media/main/"
EARLY = timedelta(minutes=16)  # start this early and wait for the exact time
LATE = timedelta(hours=3)      # older posts are not sent; they need a new time
POLL = float(os.environ.get("POLL", 15))


def call(method, path, token, **params):
    data = urllib.parse.urlencode(params)
    url = f"{API}/{path}" + (f"?{data}" if method == "GET" and data else "")
    req = urllib.request.Request(url, method=method, data=data.encode() if method == "POST" else None,
                                 headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"Instagram answered {e.code} for {method} {path}: {e.read().decode()[:600]}")


def next_due(queue, now):
    due = [p for p in queue if not p.get("instagram") and -LATE <= datetime.fromisoformat(p["at"]) - now <= EARLY]
    return min(due, key=lambda p: datetime.fromisoformat(p["at"]), default=None)


def main():
    token = os.environ.get("INSTAGRAM_TOKEN", "").strip()
    if not token:
        print("INSTAGRAM_TOKEN is not set yet. Nothing was published.")
        return
    if not token.startswith(("IG", "EAA")):
        print("INSTAGRAM_TOKEN does not hold a real access token yet. Nothing was published.")
        return
    global API
    instagram_login = token.startswith("IG")
    kind = "Instagram" if instagram_login else "Facebook" if token.startswith("EAA") else "unknown"
    # Says only what kind of text was saved, never the text itself.
    print(f"Key check: kind {kind}, {len(token)} characters, spaces inside: {any(c.isspace() for c in token)}.")
    if not API:
        API = f"https://graph.{'instagram' if instagram_login else 'facebook'}.com/v25.0"
    if instagram_login:
        me = call("GET", "me", token, fields="user_id,username")
        me = me.get("data", [me])[0]
    else:
        me = {"user_id": ACCOUNT_ID, **call("GET", ACCOUNT_ID, token, fields="username")}
    if me["username"] != ACCOUNT:
        sys.exit(f"The token belongs to @{me['username']}, not @{ACCOUNT}. Nothing was published.")
    print(f"Connected to @{ACCOUNT}.")
    queue = json.load(open("queue.json", encoding="utf-8"))
    post = next_due(queue, datetime.now(timezone.utc))
    if not post:
        print("No post is due.")
        return
    uid = me["user_id"]
    recent = call("GET", f"{uid}/media", token, fields="id,caption", limit=25).get("data", [])
    same = [m for m in recent if (m.get("caption") or "").strip() == post["caption"].strip()]
    if same:
        media_id = same[0]["id"]
        print(f"{post['file']} is already on the profile.")
    else:
        box = call("POST", f"{uid}/media", token, media_type="REELS", video_url=MEDIA + post["file"],
                   caption=post["caption"], share_to_feed="true", is_ai_generated="true")["id"]
        for _ in range(40):
            time.sleep(POLL)
            state = call("GET", box, token, fields="status_code,status")
            if state["status_code"] == "FINISHED":
                break
            if state["status_code"] in ("ERROR", "EXPIRED"):
                sys.exit(f"Instagram could not process {post['file']}: {state}")
        else:
            sys.exit(f"Instagram is still processing {post['file']}. Nothing was published.")
        wait = (datetime.fromisoformat(post["at"]) - datetime.now(timezone.utc)).total_seconds()
        if wait > 0:
            time.sleep(wait)
        media_id = call("POST", f"{uid}/media_publish", token, creation_id=box)["id"]
        print(f"Published {post['file']}.")
    post["instagram"] = media_id
    with open("queue.json", "w", encoding="utf-8") as f:
        json.dump(queue, f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
