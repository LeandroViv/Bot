# OpenRouter como AGENTE DE VOZ: qué se puede y qué no

## La respuesta corta
OpenRouter **NO tiene un endpoint realtime/voz-a-voz**. Verificado: `/api/v1/realtime`
da 404. No es como OpenAI Realtime o Gemini Live.

Pero **sí se puede armar un agente de voz** — con el patrón "pipeline", que es el
mismo que ya usás (STT -> LLM -> TTS). OpenRouter te da las tres piezas.

## Las 3 piezas (todas verificadas)

| Pieza | Endpoint | Modelos |
|---|---|---|
| **Oído** (STT) | `POST /api/v1/audio/transcriptions` | whisper-large-v3, scribe-v2, voxtral |
| **Cerebro** (LLM) | `POST /api/v1/chat/completions` | cualquiera (deepseek, gemini, etc.) |
| **Voz** (TTS) | `POST /api/v1/audio/speech` | 38 modelos, 2 gratis |

Su propia doc lo dice (cookbook "Long-Horizon Agent"):
> *"Optionally accepts voice input via OpenRouter's Speech-to-Text endpoint and
> replies with Text-to-Speech."*

Y hay un cookbook "Push-to-Talk Voice Button" que es exactamente esto:
grabás -> transcribe con `scribe-v2` -> un chat model contesta -> habla con
`eleven-v4-turbo`.

## El problema: el audio pide SALDO
Probé los modelos que aceptan audio y **TODOS dan 402**:
```
HTTP 402: "This request requires at least $0.50 in balance for audio"
```
- `openai/gpt-audio-mini` (voz-a-voz) -> 402
- `nvidia/nemotron-...:free` (acepta audio) -> 402

O sea: **el TTS/clonación de texto a voz anda gratis, pero el audio de ENTRADA
(al STT por chat, o voz-a-voz) pide $0.50 de saldo.**

**Y el STT dedicado TAMBIEN da 402.** Probado con `whisper-large-v3` y
`scribe-v2` -> los dos: `"requires at least $0.50 in balance for audio"`.
(Campo correcto del body: `input_audio: {data, format}` — ojo, es `format`, no
`format_` como en el SDK de Python.)

## Lo que SÍ se puede hacer GRATIS
1. **TTS gratis** (`heygen:free`, `fish-audio:free`) -> la voz.
2. **STT**: hay que probar `/audio/transcriptions` con la key free.
3. **Cerebro**: el chat normal (deepseek free) funciona.

O sea: el agente de voz se puede armar **gratis** si el STT dedicado funciona.
Lo que NO se puede gratis es el modo "voz-a-voz" de un solo modelo.

## Cómo se configura un agente de voz (el patrón)
```
[mic] -> /audio/transcriptions -> texto
      -> /chat/completions      -> respuesta texto
      -> /audio/speech          -> audio
      -> [parlante]
```
Cada paso es un POST. La conversación la mantenés vos (mandás el historial en
`messages`, como en cualquier chat).

## Diferencia con un agente de voz "de verdad"
| | OpenRouter (pipeline) | OpenAI Realtime / Gemini Live |
|---|---|---|
| Endpoint | 3 endpoints separados | 1 solo, WebSocket |
| Latencia | suma los 3 saltos | full-duplex |
| Interrupción | la manejás vos | nativa |
| Gratis | ✅ (si el STT anda) | ❌ |

## Lo honesto
- OpenRouter **no es** un proveedor de agentes de voz en tiempo real. Es un
  proveedor de MODELOS, y te da las piezas para armarlo.
- Para un agente de voz real (full-duplex, interrupción), lo que sirve es
  **Pipecat** (que ya tenés andando) usando OpenRouter como cerebro + TTS.
- O sea: **Pipecat + OpenRouter** = agente de voz completo. Eso es lo que
  habría que enchufar.
