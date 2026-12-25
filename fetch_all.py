
import json, os, sys, time, urllib.request

CID = "0848d2cdbea34a7cab1975413b7a169c"
KEY = os.environ["OPENHANDS_API_KEY"]
BASE = "https://app.all-hands.dev/api/v1/conversation/%s/events/search" % CID

def fetch(off=None, limit=100):
    url = "%s?limit=%d" % (BASE, limit)
    if off is not None:
        url += "&page_id=%s" % off
    req = urllib.request.Request(url, headers={"Authorization":"Bearer %s"%KEY,"Accept":"application/json"})
    last=None
    for a in range(5):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except Exception as e:
            last=e; time.sleep(3)
    raise last

all_items=[]; off=None
while True:
    d=fetch(off)
    items=d.get("items",[])
    all_items.extend(items)
    print("off",off,"got",len(items),"total",len(all_items),file=sys.stderr, flush=True)
    if len(items)<100: break
    off=d.get("next_page_id")
    if not off: break
json.dump(all_items, open("all_events.json","w"))
print("TOTAL", len(all_items))
