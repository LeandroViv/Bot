
#!/bin/bash
K="023b3a5145b14f6fbb91a09a00579c34"
MK=$(curl -s -m 20 "https://app.all-hands.dev/api/keys/llm/managed/current" -H "X-Session-API-Key: $K")
echo "### managed key: ${MK:0:6}... (len ${#MK})"
echo
echo "--- [1] /v1/models ---"
curl -s -m 20 "https://llm-proxy.app.all-hands.dev/v1/models" -H "Authorization: Bearer $MK" -o /tmp/a -w "[%{http_code}]"; head -c 120 /tmp/a; echo
echo "--- [2] chat/completions + X-Session-API-Key ---"
curl -s -m 45 -X POST "https://llm-proxy.app.all-hands.dev/v1/chat/completions" \
  -H "Authorization: Bearer $MK" -H "X-Session-API-Key: $K" -H "Content-Type: application/json" \
  -d '{"model":"deepseek-v4-flash","messages":[{"role":"user","content":"hola"}],"max_tokens":10}' \
  -o /tmp/b -w "[%{http_code}]"; head -c 200 /tmp/b; echo
echo "--- [3] con user-agent del SDK ---"
curl -s -m 45 -X POST "https://llm-proxy.app.all-hands.dev/v1/chat/completions" \
  -H "Authorization: Bearer $MK" -H "Content-Type: application/json" \
  -H "User-Agent: litellm/1.0" \
  -d '{"model":"deepseek-v4-flash","messages":[{"role":"user","content":"hola"}],"max_tokens":10}' \
  -o /tmp/c -w "[%{http_code}]"; head -c 200 /tmp/c; echo
echo "--- [4] /api/keys/llm/byor/permitted ---"
curl -s -m 20 "https://app.all-hands.dev/api/keys/llm/byor/permitted" -H "Authorization: Bearer $K" | head -c 120; echo
echo "--- [5] otros endpoints del proxy ---"
for p in /v1/completions /v1/embeddings /health /v1/model/info; do
  printf "  %-20s " "$p"; curl -s -m 20 -o /tmp/d -w "[%{http_code}]" "https://llm-proxy.app.all-hands.dev$p" -H "Authorization: Bearer $MK"; echo " $(head -c 90 /tmp/d|tr -d '\n')"
done
