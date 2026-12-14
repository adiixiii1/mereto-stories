"""Post today's Mereto Instagram Stories through Composio. Run by GitHub Actions (see .github/workflows).

Needs the repo secret COMPOSIO_API_KEY. Optional: COMPOSIO_CONNECTED_ACCOUNT_ID (else the active Instagram
account in Composio is used). Every outcome is appended to posted.log, which the workflow commits back,
so a file is never posted twice.
"""
import datetime, json, os, sys, urllib.error, urllib.request

API = "https://backend.composio.dev/api/v3"
KEY = os.environ["COMPOSIO_API_KEY"]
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
        raise RuntimeError("No active Instagram connection in Composio")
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


def main():
    ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    today = (sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else datetime.datetime.now(ist).strftime("%Y-%m-%d"))
    sched = json.load(open(os.path.join(HERE, "schedule.json"), encoding="utf-8"))
    files = sched["days"].get(today)
    if not files:
        print(f"{today}: nothing scheduled")
        return
    done = open(LOG, encoding="utf-8").read() if os.path.exists(LOG) else ""
    account = instagram_account()
    for f in files:
        if f"{today} {f} POSTED" in done:
            print(f"{today} {f} already posted")
            continue
        url = sched["base_url"] + f
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
                if r.status != 200 or "image/jpeg" not in r.headers.get("Content-Type", ""):
                    raise RuntimeError(f"bad image url {r.status}")
            c = execute(account, "INSTAGRAM_POST_IG_USER_MEDIA",
                        {"ig_user_id": sched["ig_user_id"], "image_url": url, "media_type": "STORIES"})
            p = execute(account, "INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH",
                        {"ig_user_id": sched["ig_user_id"], "creation_id": str(c["id"]), "max_wait_seconds": 120})
            log(f"{today} {f} POSTED {p.get('id')}")
        except Exception as e:  # stop on the first failure; never retry a publish blindly
            log(f"{today} {f} FAILED {str(e)[:200]}")
            sys.exit(1)


if __name__ == "__main__":
    main()
