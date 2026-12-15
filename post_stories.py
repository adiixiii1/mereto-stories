"""Post today's Mereto Instagram Stories through Composio. Run by GitHub Actions (see .github/workflows).

Needs the repo secret COMPOSIO_API_KEY. Optional: COMPOSIO_CONNECTED_ACCOUNT_ID (else the active Instagram
account in Composio is used). Every outcome is appended to posted.log, which the workflow commits back,
so a file is never posted twice.
"""
import datetime, json, os, sys, urllib.error, urllib.request

API = "https://backend.composio.dev/api/v3"
KEY = os.environ.get("COMPOSIO_API_KEY", "")
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "posted.log")


def call(method, path, body=None):
    req = urllib.request.Request(API + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"x-api-key": KEY, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Composio {e.code}: {e.read().decode()[:300]}")


def log(line):
    print(line)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def instagram_account():
    acc_id = os.environ.get("COMPOSIO_CONNECTED_ACCOUNT_ID", "").strip()
    items = call("GET", "/connected_accounts?toolkit_slugs=instagram&statuses=ACTIVE").get("items", [])
    if acc_id:
        items = [a for a in items if a.get("id") == acc_id] or [{"id": acc_id}]
    if not items:
        raise RuntimeError("No active Instagram connection in the Composio project of this API key. "
                           "Use the API key from the same Composio project/org where Instagram (mereto.in) is connected, "
                           "or set the COMPOSIO_CONNECTED_ACCOUNT_ID secret.")
    print(f"Composio Instagram account: {items[0].get('id')}")
    return items[0]


def execute(account, slug, arguments):
    body = {"connected_account_id": account["id"], "arguments": arguments}
    if account.get("user_id"):
        body["user_id"] = account["user_id"]
    r = call("POST", f"/tools/execute/{slug}", body)
    if not r.get("successful", True) or r.get("error"):
        raise RuntimeError(f"{slug}: {r.get('error')}")
    data = r.get("data") or {}
    inner = data.get("data") if isinstance(data.get("data"), dict) else data
    return inner


IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


def best_hour(account, sched):
    """Hour (IST) when most followers are online, from Instagram's online_followers report.
    Instagram only gives this data at 100+ followers; until then use the schedule's default hour."""
    default = int(sched.get("default_hour_ist", 20))
    lo, hi = sched.get("window_ist", [9, 22])
    try:
        from zoneinfo import ZoneInfo
        r = execute(account, "INSTAGRAM_GET_USER_INSIGHTS", {"metric": ["online_followers"], "period": "lifetime"})
        rows = r.get("data") if isinstance(r.get("data"), list) else []
        counts = (rows[0]["values"][-1]["value"] if rows else {}) or {}
        if not counts:
            print(f"online_followers not available yet; default {default}:00 IST")
            return default
        # Instagram reports these hours in Pacific time; convert to IST.
        now = datetime.datetime.now(ZoneInfo("America/Los_Angeles"))
        by_ist = {}
        for h, n in counts.items():
            pt = now.replace(hour=int(h), minute=0, second=0, microsecond=0)
            ih = pt.astimezone(IST).hour
            by_ist[ih] = by_ist.get(ih, 0) + int(n)
        inside = {h: n for h, n in by_ist.items() if lo <= h <= hi} or by_ist
        best = max(inside, key=inside.get)
        print(f"followers online by IST hour: {dict(sorted(by_ist.items()))} -> post at {best}:00 IST")
        return best
    except Exception as e:
        print(f"could not read online_followers ({e}); default {default}:00 IST")
        return default


def main():
    now = datetime.datetime.now(IST)
    forced = len(sys.argv) > 1 and bool(sys.argv[1])
    today = sys.argv[1] if forced else now.strftime("%Y-%m-%d")
    sched = json.load(open(os.path.join(HERE, "schedule.json"), encoding="utf-8"))
    files = sched["days"].get(today)
    if not files:
        print(f"{today}: nothing scheduled")
        return
    done = open(LOG, encoding="utf-8").read() if os.path.exists(LOG) else ""
    if all(f"{today} {f} POSTED" in done for f in files):
        print(f"{today}: already posted")
        return
    account = instagram_account()
    if not forced:
        target = best_hour(account, sched)
        if now.hour < target:
            print(f"{today}: not yet, posting at {target}:00 IST (now {now:%H:%M})")
            return
    for f in files:
        if f"{today} {f} POSTED" in done:
            print(f"{today} {f} already posted")
            continue
        url = sched["base_url"] + f
        try:
            video = f.endswith(".mp4")
            ok_types = ("video/mp4", "application/octet-stream") if video else ("image/jpeg",)
            with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
                if r.status != 200 or not r.headers.get("Content-Type", "").startswith(ok_types):
                    raise RuntimeError(f"bad media url {r.status} {r.headers.get('Content-Type')}")
            media = {"video_url": url} if video else {"image_url": url}
            c = execute(account, "INSTAGRAM_POST_IG_USER_MEDIA",
                        {"ig_user_id": sched["ig_user_id"], **media, "media_type": "STORIES"})
            p = execute(account, "INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH",
                        {"ig_user_id": sched["ig_user_id"], "creation_id": str(c["id"]),
                         "max_wait_seconds": 240 if video else 120})
            log(f"{today} {f} POSTED {p.get('id')}")
        except Exception as e:  # stop on the first failure; never retry a publish blindly
            log(f"{today} {f} FAILED {str(e)[:200]}")
            sys.exit(1)


if __name__ == "__main__":
    try:
        if not KEY.strip():
            raise RuntimeError("COMPOSIO_API_KEY secret is empty or missing")
        main()
    except SystemExit:
        raise
    except Exception as e:  # make setup errors visible in posted.log (public), not only in the Actions log
        d = datetime.datetime.now(IST).strftime("%Y-%m-%d %H:%M")
        log(f"{d} FAILED setup: {str(e)[:300]}")
        sys.exit(1)
