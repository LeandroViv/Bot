
import json, os, sys, urllib.request
URL = os.environ.get("PING_URL", "https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/ping")
def fire_callback(status="COMPLETED", error=None):
    url = os.environ.get("AUTOMATION_CALLBACK_URL", "")
    if not url: return
    body = {"status": status, "run_id": os.environ.get("AUTOMATION_RUN_ID", "")}
    if error: body["error"] = error
    try:
        urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode(),
            headers={"Content-Type":"application/json","Authorization": f"Bearer {os.environ.get('AUTOMATION_CALLBACK_API_KEY','')}"}))
    except Exception: pass
try:
    with urllib.request.urlopen(URL, timeout=30) as r: print("ping ok")
    fire_callback("COMPLETED")
except Exception as e:
    fire_callback("FAILED", str(e)); sys.exit(1)
