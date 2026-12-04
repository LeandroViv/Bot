
import json,urllib.request,os
key=os.environ['OPENHANDS_API_KEY']
def gj(u):
    r=urllib.request.Request(u,headers={"Authorization":f"Bearer {key}","Accept":"application/json"})
    return json.load(urllib.request.urlopen(r,timeout=40))
d=gj("https://app.all-hands.dev/api/v1/app-conversations/search?limit=50")
it=d.get('items',[]) if isinstance(d,dict) else d
c=[x for x in it if x.get('sandbox_id')=='48TdJIi3TKxeH7PnRlvuAl']
f=gj(f"https://app.all-hands.dev/api/v1/app-conversations?ids={c[0]['id']}")
f=f[0] if isinstance(f,list) else f
open('/tmp/live_key.txt','w').write(f.get('session_api_key') or '')
print("sandbox",f.get('sandbox_status'),"key",len(f.get('session_api_key') or ''))
