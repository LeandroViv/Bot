
#!/bin/bash
# down.sh <remote_abs> [local]
U=https://aswrhciktrzuaris.prod-runtime.all-hands.dev
K=$(curl -s -H "Authorization: Bearer $OPENHANDS_API_KEY" "https://app.all-hands.dev/api/v1/sandboxes?id=48TdJIi3TKxeH7PnRlvuAl" | python3 -c "import sys,json;print(json.load(sys.stdin)[0]['session_api_key'])")
curl -s -m 120 -H "X-Session-API-Key: $K" --get --data-urlencode "path=$1" "$U/api/file/download" -o "${2:-/tmp/down.bin}" -w "%{http_code} %{size_download}\n"
