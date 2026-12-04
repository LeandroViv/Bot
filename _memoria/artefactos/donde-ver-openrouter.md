# Por qué no ves esos modelos en la web de OpenRouter (y dónde están)

## El motivo: la web filtra por defecto a modelos de CHAT
La página `openrouter.ai/models` muestra por defecto los modelos de **texto/chat**.
Los de **voz (TTS)** y **transcripción (STT)** están en **otra categoría** y no
aparecen si no cambiás el filtro. No es que no existan.

## DÓNDE VERLOS (URLs verificadas, dan 200)

### 1. La colección de TTS (la lista curada)
**https://openrouter.ai/collections/text-to-speech-models**

Ahí están todos los de voz: HeyGen, Fish Audio, ElevenLabs, Gemini TTS, Kokoro...

### 2. La colección de STT (el oído)
**https://openrouter.ai/collections/speech-to-text-models**

### 3. La página del modelo (link directo)
- **https://openrouter.ai/heygen/heygen-voice-1-turbo:free**  (gratis)
- **https://openrouter.ai/fish-audio/s2.1-pro-free:free**  (gratis)

### 4. El filtro por API (si preferís la web con filtro)
En `openrouter.ai/models` cambiá el filtro de **"Output Modalities"** a
**"Speech"**. Ahí aparecen los 38 modelos TTS.

## Los GRATIS (confirmado en la API, dos veces)
| Modelo | Nombre | Precio |
|---|---|---|
| `heygen/heygen-voice-1-turbo:free` | HeyGen Voice Turbo (free) | **$0** |
| `fish-audio/s2.1-pro-free:free` | Fish Audio S2.1 Pro Free (free) | **$0** |

El `pricing` que devuelve la API para los dos es `{"prompt": "0", "completion": "0"}`.

## Y sí: soportan clonación (lo dice la API de endpoints)
Para `fish-audio/s2.1-pro-free:free`, el endpoint declara:
```json
{
  "supports_voice_cloning": true,
  "supports_multiple_audio_references": false,
  "supports_image_reference": false
}
```
O sea: **clona una voz** (un solo clip de referencia). Confirmado por la API, no
por mi suposición.

## La forma MÁS FÁCIL de verlos: la API
```bash
curl "https://openrouter.ai/api/v1/models?output_modalities=speech"
```
Devuelve los 38 modelos TTS con su precio. Los gratis son los que tienen
`"prompt": "0"` o terminan en `:free`.

Y para el STT:
```bash
curl "https://openrouter.ai/api/v1/models?output_modalities=transcription"
```

## Resumen: cómo se configura
1. **Verlos**: https://openrouter.ai/collections/text-to-speech-models
2. **Elegir**: `fish-audio/s2.1-pro-free:free` (gratis, acepta mp3)
3. **Llamar**: `POST https://openrouter.ai/api/v1/audio/speech`
4. **Body**: model + input + response_format + input_references (el clip de voz)
5. **Key**: la tuya (`sk-or-v1-...`)

Nada de esto se configura en un panel: **es una llamada a la API**. OpenRouter no
tiene una pantalla de "elegí tu voz" como HeyGen o ElevenLabs. Vos mandás el clip
en cada request.
