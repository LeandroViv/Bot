
import json,urllib.request,time
key=open('/tmp/live_key.txt').read().strip()
AS="https://aswrhciktrzuaris.prod-runtime.all-hands.dev"
def bash(cmd,to=120):
    b=json.dumps({"command":cmd,"timeout":to}).encode()
    r=urllib.request.Request(AS+"/api/bash/execute_bash_command",data=b,
      headers={"X-Session-API-Key":key,"Content-Type":"application/json"},method="POST")
    o=json.load(urllib.request.urlopen(r,timeout=to+40))
    return o.get('stdout') or o.get('stderr') or ''
print(bash("pgrep -af 'voz/servidor.py|supervisor_voz' | head -20"))
