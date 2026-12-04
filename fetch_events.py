
import json, os, sys, urllib.request

CID = "0848d2cdbea34a7cab1975413b7a169c"
KEY = os.environ["OPENHANDS_API_KEY"]
BASE = "https://app.all-hands.dev/api/v1/conversation/%s/events/search" % CID

def fetch(page_id=None, limit=100, order="TIMESTAMP_DESC"):
    url = "%s?limit=%d&sort_order=%s" % (BASE, limit, order)
    if page_id:
        url += "&page_id=%s" % page_id
    req = urllib.request.Request(url, headers={"Authorization": "Bearer %s" % KEY, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)

d = fetch(limit=100)
print("keys:", list(d.keys()))
items = d.get("items", [])
print("n items:", len(items))
print("next_page_id:", d.get("next_page_id"))
if items:
    print(json.dumps(items[0], indent=1)[:2000])
json.dump(d, open("events_page1.json","w"))
