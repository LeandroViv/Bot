# HALLAZGO: voz clonada GRATIS con OpenRouter (probado, funciona)

## Resultado
Con la key free de OpenRouter, el endpoint TTS y **clonación de voz stateless**:
- Modelo: `heygen/heygen-voice-1-turbo:free` -> **$0** (gratis)
- Formato: `pcm` (obligatorio para HeyGen; con mp3 da 400)
- `input_references` con UN clip de audio -> clona esa voz en la misma request
- **Verificado**: 399.100 bytes de PCM = **8.3 segundos de voz real**
  (RMS hasta 7996 = voz hablada, no silencio)
- Audio publicado para escuchar:
  https://work-2-svhtmsdhvxgwktur.prod-runtime.all-hands.dev/preview/pipecat/voz_clonada.wav

## La receta exacta (funciona, copiar y pegar)
```python
import json, base64, urllib.request
b64 = base64.b64encode(open("mi_voz.wav","rb").read()).decode()
cuerpo = {
  "model": "heygen/heygen-voice-1-turbo:free",
  "input": "Che, esta es tu voz clonada.",
  "response_format": "pcm",
  "input_references": [
    {"type": "input_audio", "input_audio": {"data": b64, "format_": "wav"}}
  ],
}
req = urllib.request.Request("https://openrouter.ai/api/v1/audio/speech",
    data=json.dumps(cuerpo).encode(), method="POST",
    headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
audio_pcm = urllib.request.urlopen(req, timeout=120).read()
# -> PCM crudo, 24000 Hz, mono, int16
```
El PCM se envuelve en WAV con `wave` (1 canal, 2 bytes, 24000 Hz) y se reproduce.

## Detalles que costaron (probados)
1. **`response_format` DEBE ser `pcm`** con HeyGen. Con `mp3` da 400.
2. **Sin `voice` ni `input_references` da 400**: "An explicit voice is required
   unless input_references carries a reference recording".
   -> O sea: **la clonación es el camino más fácil**, no hace falta adivinar
   nombres de voz (probé default, en_US_1, Aria, Sarah... TODOS dan 400).
3. El audio de referencia: 6.1s de Leandro anduvo perfecto.
4. Es **stateless**: no hay que registrar la voz antes. Se manda en cada request.

## Lo que esto significa
- **TTS gratis con clonación de TU voz, por API, sin pasos previos.**
- Se puede enchufar al bot: reemplaza a Piper y suena como Leandro.
- Y lo mejor: **no es HeyGen directo** (que es pago), es vía OpenRouter con la
  key free que ya tenés.

## Otras opciones gratis (sin clonar, con voz del catálogo)
- `fish-audio/s2.1-pro-free:free` -> $0 (no probado)
- `bytedance-seed/seed-audio-1-0` -> $0 (no probado)
- STT gratis: `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` (multimodal)

## Pendiente
- Probar si el `:free` tiene rate limit (los :free suelen tener 1 proveedor).
- Probar el STT de OpenRouter para reemplazar el Whisper local.
- Enchufarlo al bot (reemplazar Piper) — pero OJO: eso gasta cuota de OpenRouter.
