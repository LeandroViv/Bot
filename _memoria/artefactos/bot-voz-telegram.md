# AGENTE DE VOZ POR TELEGRAM (notas de voz) — 100% GRATIS

Estado: **verificado pieza por pieza** (2026-11-07). Falta solo tu token de Telegram.
Script: `bot_voz_openrouter.py` (en artefactos/ y en /workspace/Bot/).

## Que hace
Mandas una nota de voz al bot -> la transcribe -> razona con nemotron ->
te contesta con otra nota de voz (burbuja de voz nativa de Telegram).

## Las 3 piezas — TODAS GRATIS
| Etapa | Motor | Costo | Medido |
|---|---|---|---|
| Oido | faster-whisper local (`tiny`) | gratis (corre en tu maquina) | 0.97s |
| Cerebro | **OpenRouter nemotron-3-ultra-550b :free** | **gratis** | 1.00s |
| Voz | edge-tts (`es-AR-TomasNeural`) | gratis (voces de Microsoft) | 0.87s |
| **TOTAL** | | **$0** | **~2.8s** |

La conversion a OGG/Opus (la burbuja de voz) la hace **PyAV**, que ya viene con
faster-whisper. **NO hace falta ffmpeg.**

## LO QUE PEDISTE: "sacale deepseek que es pago y ponele el nemotron" -> HECHO
El CEREBRO es NVIDIA nemotron por OpenRouter, gratis:
- `nvidia/nemotron-3-ultra-550b-a55b:free` — principal (probado 3/3 OK, 1.7-3.2s)
- `nvidia/nemotron-3.5-super-vl:free` — respaldo (3/3 OK)
Con **fallback en cadena**: si uno falla o se le agota la cuota, pasa al otro.

**OJO con la cuota**: los `:free` tienen limite diario. Si se agota, agregá otro
modelo `:free` a la variable `OR_MODELOS`.

**Descartado**: `nvidia/nemotron-3.5-lightning:free` devolvia `content=null`
seguido (es de razonamiento y se corta). No se uso.

## POR QUE EL OIDO Y LA VOZ NO SON DE OPENROUTER (probado contra la API real)
- **deepseek NO acepta audio**: `404 No endpoints found that support input audio`.
- **CUALQUIER modelo con audio pide $0.50 de saldo MINIMO**, incluso los `:free`
  como el nemotron-omni: `402 This request requires at least $0.50 in balance for
  audio`. Es una regla de OpenRouter para audio, no del modelo.
- Solo 2 modelos de 460 en OpenRouter devuelven audio (`openai/gpt-audio` y
  `openai/gpt-audio-mini`) y son de pago.
Por eso: oido local + voz edge-tts (gratis los dos), cerebro nemotron gratis.

## TRAMPA de los modelos de razonamiento (deepseek y nemotron-lightning)
Gastan tokens "pensando" ANTES de contestar. Con `max_tokens` chico se cortan a
mitad de camino y devuelven `content: null`. Por eso el script usa
`max_tokens=400`. Medido: 400 -> OK; 80 -> null.

## SI ALGUN DIA PONES $0.50 EN OPENROUTER
Podes usar `openai/gpt-audio-mini` y hacer oido+voz en UNA sola llamada
(`modalities:["audio","text"]`). Reemplaza `pensar` y `decir` por una funcion.

## LLAMADAS TELEFONICAS DE TELEGRAM: NO SE PUEDE con un bot (verificado)
- La Bot API de Telegram **no tiene NINGUN metodo de llamadas ni WebRTC**
  (0 menciones de webrtc; "video chat" solo aparece para grupos/canales).
- **PyTgCalls es para chats de VOZ GRUPALES** (los bots de musica). Su README dice
  literal: "make group voice calls". NO hace ni recibe llamadas privadas 1 a 1.
- Las funciones que aparecen en los ejemplos que circulan (`receive_audio`,
  `send_audio`, `on_custom_update`) **NO EXISTEN** en la libreria.
- Con una cuenta personal (userbot) Telegram **prohibe automatizar y te puede
  banear**; y aun asi las llamadas privadas no estan soportadas.
- **El "agente telefonico en Telegram" es un cuento.** Lo mas parecido de verdad es
  este flujo de notas de voz, o un numero de telefono real (Twilio + Gemini Live).

## OJO: tu bot actual YA hace esto
`Bot/bot_vibe.py` ya tiene el handler `manejar_audio` (linea ~3455):
baja la nota de voz, la transcribe (Whisper local o Groq), la procesa y contesta
con `tts_reply` (Piper local). O sea: **el flujo de notas de voz ya funciona** en
@lv_vibebot, con voz Piper (mas rapida que edge-tts).
Este script nuevo es para tener uno STANDALONE, o si queres edge-tts en vez de Piper.

## Como correrlo
```bash
pip install python-telegram-bot faster-whisper edge-tts av
export TELEGRAM_TOKEN="..."            # @BotFather -> /newbot
export OPENROUTER_API_KEY="sk-or-..."  # openrouter.ai/keys
python3 bot_voz_openrouter.py
```
Necesita un token de bot NUEVO (no puede ser el mismo que usa bot_vibe.py: dos
procesos con el mismo token se pelean por los updates).
