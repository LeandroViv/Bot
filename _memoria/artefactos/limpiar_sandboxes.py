import json, subprocess, sys, time

API = "https://app.all-hands.dev/api/v1"
import os
KEY = os.environ["OPENHANDS_API_KEY"]
KEEP = {"48TdJIi3TKxeH7PnRlvuAl"}   # el sandbox ACTUAL (RUNNING)

def curl(method, url):
    r = subprocess.run(["curl","-s","-m","30","-X",method,
                        "-H",f"Authorization: Bearer {KEY}", url],
                       capture_output=True, text=True)
    return r.stdout

sbs = json.loads(curl("GET", f"{API}/sandboxes/search?limit=100"))["items"]
convos = json.loads(curl("GET", f"{API}/app-conversations/search?limit=100"))["items"]
used = {c.get("sandbox_id") for c in convos if c.get("sandbox_id")}

borrar = []
for s in sbs:
    sid = s["id"]
    if sid in KEEP:
        continue
    if s["status"] == "MISSING":
        borrar.append((sid, s["status"], "missing"))
    elif s["status"] == "PAUSED" and sid not in used:
        borrar.append((sid, s["status"], "paused-sin-charlas"))

print(f"A borrar: {len(borrar)} de {len(sbs)}")
for sid, st, why in borrar:
    out = curl("DELETE", f"{API}/sandboxes/{sid}")
    ok = '"success":true' in out
    print(f"  {sid} [{st}/{why}] -> {'OK' if ok else out[:80]}")
    time.sleep(0.2)

print("\n--- quedan ---")
sbs2 = json.loads(curl("GET", f"{API}/sandboxes/search?limit=100"))["items"]
for s in sbs2:
    print(" ", s["id"], s["status"], s["created_at"][:19])
