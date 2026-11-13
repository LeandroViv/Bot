# OpenRouter SÍ tiene voz (y hay cosas GRATIS)

## Skill: NO existe
Revisé los 72 skills. **No hay ninguno de OpenRouter** (ni de voz).
El único que menciona proveedores LLM es `openhands-sdk`.

## Pero OpenRouter tiene audio completo (verificado contra su API)

### TTS: `POST https://openrouter.ai/api/v1/audio/speech`
Compatible con la API de OpenAI. Devuelve el audio crudo (mp3 o pcm).
- **38 modelos TTS** disponibles.
- Params: `model`, `input` (texto o lista de turnos), `voice`, `instructions`
  (tono/emoción), `response_format`, `speed`, `input_references`.

**Modelos TTS GRATIS (verificado en el catálogo):**
| Modelo | Precio |
|---|---|
| `heygen/heygen-voice-1-turbo:free` | **$0** |
| `fish-audio/s2.1-pro-free:free` | **$0** |
| `bytedance-seed/seed-audio-1-0` | $0 (precio 0, sin :free) |

**Baratos (por si el gratis no alcanza):**
| Modelo | Precio |
|---|---|
| `google/gemini-3.8-flash-lite-tts` | $0.0000005 |
| `hexgrad/kokoro-82m` | $0.00000062 |
| `elevenlabs/eleven-v4-turbo` | $0.00004 |

### STT: `POST https://openrouter.ai/api/v1/audio/transcriptions`
- Recibe audio en base64 (JSON) o multipart, devuelve texto.
- Modelos: `elevenlabs/scribe-v2`, `openai/whisper-large-v3`,
  `mistralai/voxtral-small-24b-2507`.
- `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` acepta audio y es GRATIS
  (pero es un LLM multimodal, no un STT puro).

### LO MEJOR: clonación de voz SIN subir nada
El parámetro `input_references` permite **clonar la voz en la misma request**:
mandás 1-3 clips de audio de referencia (con o sin transcripción) y el TTS
imita esa voz. **No hay paso previo de crear/registrar la voz.**
- "stateless voice cloning" — lo dice su doc textual.
- Sirve para clonar TU voz: mandás un clip tuyo y el bot habla como vos.
- También soporta `image_url` como escena (en los providers que lo soportan).

### Multi-speaker
`input` puede ser una lista de turnos, cada uno con su `voice` y `instructions`.
Lo sintetiza TODO en un stream. Soportado por Gemini TTS y Fish Audio.
Ejemplo de su doc: un podcast de 2 voces, 49 segundos, **$0.0074**.

## Por qué esto importa para tu caso
1. **TTS gratis** (`heygen-voice-1-turbo:free`) -> podrías tener voz SIN pagar.
2. **Clonación stateless** -> la voz de Leandro sin pasos previos, en una request.
3. **STT incluido** -> se puede reemplazar el Whisper local (lento) por el de ellos.
4. Todo por **un solo proveedor** con una sola key (la que ya tenés).

## Lo que hay que verificar antes de usarlo
- El `:free` de TTS: ¿tiene rate limit? (los :free suelen tener 1 proveedor -> 429)
- Si la key free puede usar `/audio/speech` (no lo probé con la key real).
- El costo real: el precio es por TOKEN de texto, no por segundo de audio.

## Comandos de prueba (con la key real)
```bash
# TTS gratis
curl -X POST https://openrouter.ai/api/v1/audio/speech \
  -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"model":"heygen/heygen-voice-1-turbo:free","input":"Hola che","voice":"...","response_format":"mp3"}' \
  -o salida.mp3

# STT
curl -X POST https://openrouter.ai/api/v1/audio/transcriptions \
  -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"model":"openai/whisper-large-v3","input_audio":{"data":"<base64>","format_":"wav"}}'
```
