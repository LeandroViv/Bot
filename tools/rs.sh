
#!/bin/bash
# remote shell on the Vera sandbox
U=https://aswrhciktrzuaris.prod-runtime.all-hands.dev
K=$(curl -s -H "Authorization: Bearer $OPENHANDS_API_KEY" "https://app.all-hands.dev/api/v1/sandboxes?id=48TdJIi3TKxeH7PnRlvuAl" | python3 -c "import sys,json;print(json.load(sys.stdin)[0]['session_api_key'])")
CMD="$1"
python3 - "$U" "$K" "$CMD" <<'PY'
import sys,json,urllib.request
U,K,CMD=sys.argv[1],sys.argv[2],sys.argv[3]
req=urllib.request.Request(U+"/api/bash/execute_bash_command",
    data=json.dumps({"command":CMD,"timeout":300}).encode(),
    headers={"Content-Type":"application/json","X-Session-API-Key":K})
r=json.load(urllib.request.urlopen(req,timeout=310))
print(r.get("stdout",""),end="")
e=r.get("stderr","")
if e: print("STDERR:",e,file=sys.stderr)
print(f"[exit={r.get('exit_code')}]")
PY
