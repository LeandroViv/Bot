# LINKS PARA USAR (2026-11-07)

## Celular / compu (los que sirven)
- **Charla por voz, todo en tu aparato (RECOMENDADO)**:
  https://work-2-svhtmsdhvxgwktur.prod-runtime.all-hands.dev/preview/vozapp/
- **Charla por voz clasica del bot** (usa el CPU del server):
  https://work-2-svhtmsdhvxgwktur.prod-runtime.all-hands.dev/voz/
- **Agenda** (pide token):
  https://work-2-svhtmsdhvxgwktur.prod-runtime.all-hands.dev/
- **Blog** (sirve work-1):
  https://work-1-svhtmsdhvxgwktur.prod-runtime.all-hands.dev/

## Telegram (el unico link ESTABLE, no cambia nunca)
- **@lv_vibebot** -> mandale nota de voz, contesta con nota de voz.

## OJO: los links del sandbox ROTAN
Cada vez que el sandbox se pausa/recicla, cambia el subdominio
(`work-2-XXXX...prod-runtime.all-hands.dev`). Para sacar los nuevos:
```bash
curl -s -H "Authorization: Bearer $OPENHANDS_API_KEY" \
  "https://app.all-hands.dev/api/v1/sandboxes/search?limit=100"
# buscar id 39Zv84... -> exposed_urls[].url
```
El bot de Telegram es el unico que NO cambia.

## Pipecat (charla en vivo por WebSocket): CAIDO al 2026-11-07
work-1 sirve el blog, no el WebSocket. Para levantarlo:
`bash /workspace/Bot/start_pipecat.sh` (y ojo: pelea el puerto 12000 con el blog).
