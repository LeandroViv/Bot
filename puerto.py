
import json,urllib.request
key=open('/tmp/live_key.txt').read().strip()
AS="https://aswrhciktrzuaris.prod-runtime.all-hands.dev"
def bash(cmd,to=120):
    b=json.dumps({"command":cmd,"timeout":to}).encode()
    r=urllib.request.Request(AS+"/api/bash/execute_bash_command",data=b,
      headers={"X-Session-API-Key":key,"Content-Type":"application/json"},method="POST")
    o=json.load(urllib.request.urlopen(r,timeout=to+40))
    return o.get('stdout') or o.get('stderr') or ''
print(bash("python3 - <<'P'\nimport glob,os,re\ninos=set()\nfor ruta in ('/proc/net/tcp','/proc/net/tcp6'):\n    try:\n        for ln in open(ruta).read().splitlines()[1:]:\n            f=ln.split()\n            if len(f)<10: continue\n            if f[3]=='0A' and int(f[1].split(':')[1],16)==12001: inos.add(f[9])\n    except OSError: pass\nprint('inodos LISTEN 12001:', inos)\nfor fd in glob.glob('/proc/[0-9]*/fd/*'):\n    try: link=os.readlink(fd)\n    except OSError: continue\n    m=re.match(r'socket:\\[(\\d+)\\]',link)\n    if m and m.group(1) in inos: print('PID', fd.split('/')[2])\nP"))
