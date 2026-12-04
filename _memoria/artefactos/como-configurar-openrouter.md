# Cómo configurar la voz en OpenRouter (guía completa, probada)

## 1. Lo que necesitás
- Una **key de OpenRouter** (la que ya tenés: `sk-or-v1-...`).
- Un **clip de audio** de la voz que querés (WAV, 6-10 segundos alcanza).
- Nada más. **No hay que registrar la voz** ni crear nada antes.

## 2. Los dos modelos GRATIS (probados, andan)
| Modelo | Formatos | Clonación | Verificado |
|---|---|---|---|
| `heygen/heygen-voice-1-turbo:free` | **solo `pcm`** | ✅ | 6/6 pedidos OK |
| `fish-audio/s2.1-pro-free:free` | `pcm` **y `mp3`** | ✅ | OK |

**Recomendado: `fish-audio/s2.1-pro-free:free`** — acepta mp3, que es más fácil
de reproducir.

## 3. La configuración exacta

### Endpoint
```
POST https://openrouter.ai/api/v1/audio/speech
Authorization: Bearer sk-or-v1-TU_KEY
Content-Type: application/json
```

### El cuerpo (JSON)
```json
{
  "model": "fish-audio/s2.1-pro-free:free",
  "input": "Che, esto es lo que quiero que diga.",
  "response_format": "mp3",
  "input_references": [
    {
      "type": "input_audio",
      "input_audio": { "data": "data:audio/wav;base64,UklGR..." }
    }
  ]
}
```

### Los 4 campos, uno por uno
| Campo | Valor | Obligatorio |
|---|---|---|
| `model` | `fish-audio/s2.1-pro-free:free` o `heygen/heygen-voice-1-turbo:free` | **SÍ** |
| `input` | el texto a decir | **SÍ** |
| `response_format` | `mp3` (fish) o `pcm` (heygen: **obligatorio**) | no, pero ojo |
| `input_references` | el clip de la voz a clonar | **SÍ si no ponés `voice`** |

### Sobre `input_references` (la clave)
- `data`: el audio en base64, con prefijo `data:audio/wav;base64,` (o sin prefijo).
- También acepta `url`: `{"input_audio": {"url": "https://.../voz.wav"}}` —
  OpenRouter lo baja y se lo pasa al proveedor.
- **Opcional pero mejora**: podés agregar la transcripción del clip:
  ```json
  [ {"type":"input_audio","input_audio":{"data":"..."}},
    {"type":"text","text":"esto es lo que dice el clip"} ]
  ```

## 4. Las 3 trampas (todas probadas)
1. **HeyGen solo acepta `pcm`**. Con `mp3` -> HTTP 400.
   Fish-audio acepta los dos.
2. **Sin `voice` NI `input_references` -> 400**:
   *"An explicit voice is required unless input_references carries a reference recording"*.
   Los nombres de voz comunes (default, Aria, Sarah, en_US_1...) dan **todos 400**.
   -> La clonación es el camino que funciona.
3. **El `pcm` es crudo**: 24000 Hz, mono, int16. Para reproducirlo hay que
   envolverlo en WAV (o mandarlo así a un reproductor que lo entienda).

## 5. Ejemplo en Python (copiar y pegar)
```python
import base64, json, urllib.request

KEY = "sk-or-v1-..."          # tu key
VOZ = "mi_voz.wav"            # tu clip de referencia

b64 = base64.b64encode(open(VOZ, "rb").read()).decode()
cuerpo = {
    "model": "fish-audio/s2.1-pro-free:free",
    "input": "Che, esto es lo que quiero que diga.",
    "response_format": "mp3",
    "input_references": [
        {"type": "input_audio",
         "input_audio": {"data": "data:audio/wav;base64," + b64}}
    ],
}
req = urllib.request.Request(
    "https://openrouter.ai/api/v1/audio/speech",
    data=json.dumps(cuerpo).encode(), method="POST",
    headers={"Authorization": "Bearer " + KEY,
             "Content-Type": "application/json"})
audio = urllib.request.urlopen(req, timeout=120).read()
open("salida.mp3", "wb").write(audio)
```

## 6. Lo que verifiqué (no es teoría)
- **6 pedidos seguidos con `heygen:free` -> 6 OK, 0 errores.** Sin rate limit visible.
- Audio de 8.3 segundos, RMS hasta 7996 = voz real.
- **Probado con la voz de Leandro** (6.1s de muestra).
- Escuchalo: https://work-2-svhtmsdhvxgwktur.prod-runtime.all-hands.dev/preview/pipecat/voz_clonada.wav

## 7. Y el STT (para el oído)
```
POST https://openrouter.ai/api/v1/audio/transcriptions
{"model":"openai/whisper-large-v3","input_audio":{"data":"<base64>","format_":"wav"}}
```
Modelos: `elevenlabs/scribe-v2`, `openai/whisper-large-v3`,
`mistralai/voxtral-small-24b-2507`.

## 8. Si lo querés en el bot
El bot ya tiene Piper aislado en `synthesize_charla`. Para cambiar a OpenRouter:
- Agregar `VOZ_TTS=piper|openrouter` en el `.env`.
- Si es `openrouter`, `synthesize_charla` llama al endpoint de arriba.
- El clip de referencia va fijo (un archivo en `/workspace/Bot/voices/`).
- Fallback a Piper si OpenRouter falla.
