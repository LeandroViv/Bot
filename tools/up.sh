
#!/bin/bash
# up.sh <local> <remote_abs>
U=https://aswrhciktrzuaris.prod-runtime.all-hands.dev
K=$(curl -s -H "Authorization: Bearer $OPENHANDS_API_KEY" "https://app.all-hands.dev/api/v1/sandboxes?id=48TdJIi3TKxeH7PnRlvuAl" | python3 -c "import sys,json;print(json.load(sys.stdin)[0]['session_api_key'])")
LOCAL="$1"; REMOTE="$2"
python3 - "$U" "$K" "$LOCAL" "$REMOTE" <<'PY'
import sys,urllib.request,json,uuid
U,K,LOCAL,REMOTE=sys.argv[1:5]
data=open(LOCAL,'rb').read()
b='----oh'+uuid.uuid4().hex
body=b''.join([
 b'--'+b.encode()+b'\r\nContent-Disposition: form-data; name="file"; filename="f"\r\nContent-Type: application/octet-stream\r\n\r\n',
 data, b'\r\n--'+b.encode()+b'--\r\n'])
req=urllib.request.Request(U+"/api/file/upload?path="+urllib.parse.quote(REMOTE),data=body,
  headers={"Content-Type":"multipart/form-data; boundary="+b,"X-Session-API-Key":K},method="POST")
r=urllib.request.urlopen(req,timeout=120)
print(r.status, r.read()[:200])
PY
