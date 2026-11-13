# Bot de Telegram serverless, con el deepseek de OpenRouter

## Por que
El bot actual corre en el sandbox con polling: un proceso siempre vivo. Cuando el
sandbox se recicla, el bot se cae y hay que levantarlo. Este Worker NO.

Telegram manda cada mensaje por webhook, el Worker llama al modelo y contesta.
Entre mensajes no hay proceso vivo. Gratis hasta 100.000 requests/dia.

## Probado (local, con la key real)
```
salud: {"ok":true,"modelo":"deepseek/deepseek-v4.1-flash"}
turno 1: 1087ms -> "Soy el bot de Leandro, che, el que te responde cuando él no está..."
turno 2: 1500ms -> "Recién hablamos de que soy el bot de Leandro, che, nada más..."
chat no permitido -> ignorado OK
```
1.1-1.5s por turno. Mas rapido que el sandbox (3.85s) porque no hay sandbox.

## Archivos (en /workspace/tgworker/)
- index.js — el Worker completo (115 lineas). El cerebro.
- wrangler.toml — config de deploy.
- package.json — scripts (dev, deploy, webhook).
- set_webhook.mjs — registra/borra el webhook en Telegram.
- probar.mjs — prueba local (simula un update, sin mandar nada a Telegram).

## Deploy paso a paso (5 minutos)
1. Crear cuenta gratis en cloudflare.com (si no tenes)
2. `npx wrangler login`
3. Cargar los secrets:
   - `npx wrangler secret put TELEGRAM_TOKEN`  (el token de @BotFather)
   - `npx wrangler secret put OPENROUTER_KEY`  (la key sk-or-v1-...)
   - `npx wrangler secret put ALLOWED_CHAT_IDS` (opcional: 7043094764)
   - `npx wrangler secret put SISTEMA` (opcional: el prompt)
   - `npx wrangler secret put MODELO` (opcional)
4. `npx wrangler deploy`  -> te da la URL del Worker
5. `TELEGRAM_TOKEN=... WORKER_URL=https://... node set_webhook.mjs`
6. `curl https://.../salud`

## IMPORTANTE: apagar el bot del sandbox
Si el bot del sandbox sigue con polling y ademas pones el webhook, los DOS pelean
por el mismo token y Telegram devuelve 409 Conflict. Hay que parar el del sandbox:
```
pkill -f "bot_vib[e].py"
pkill -f "watchdog_vibebot.sh"
```

## Que tiene y que NO
| | |
|---|---|
| Chat de texto | SI |
| Memoria de la charla | en RAM (se pierde entre invocaciones) |
| Voz (STT/TTS) | NO: Workers no corre Whisper ni Piper |
| Se cae al reciclarse | NO, es serverless |
| Costo | gratis hasta 100k req/dia |

Para memoria persistente: KV o Durable Objects (incluidos en el tier gratis).

## Para tener voz tambien
Todo por API (el Worker no puede correr modelos locales):
Telegram -> Worker -> Groq (STT) -> deepseek (LLM) -> Groq/OpenRouter (TTS) -> Telegram
