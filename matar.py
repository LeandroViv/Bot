
import json,urllib.request,time
key=open('/tmp/live_key.txt').read().strip()
AS="https://aswrhciktrzuaris.prod-runtime.all-hands.dev"
def bash(cmd,to=150):
    b=json.dumps({"command":cmd,"timeout":to}).encode()
    r=urllib.request.Request(AS+"/api/bash/execute_bash_command",data=b,
      headers={"X-Session-API-Key":key,"Content-Type":"application/json"},method="POST")
    o=json.load(urllib.request.urlopen(r,timeout=to+40))
    return o.get('stdout') or o.get('stderr') or ''
print(bash("kill -9 30957 2>/dev/null; sleep 2; "
 "pkill -9 -f 'voz/servidor.py' 2>/dev/null; pkill -9 -f supervisor_voz.sh 2>/dev/null; "
 "sleep 3; pgrep -af 'voz/servidor.py|supervisor_voz' | grep -v pgrep | head"))
print(bash("bash /workspace/reiniciar_voz.sh >/tmp/rv.log 2>&1; sleep 3; "
 "curl -s -m 8 http://127.0.0.1:12001/salud; echo; tail -6 /tmp/voz.log"))
