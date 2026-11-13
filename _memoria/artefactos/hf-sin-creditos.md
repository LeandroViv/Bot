# HF: cómo tener voz sin créditos / sin cuota

## 1. Hay Spaces de voz SIN limiter propio (pero con menos funciones)
Verificado: estos NO traen medidor de tiempo (no tienen limiter.py):

| Space | Estado | Tiene prompt? | Ojo |
|---|---|---|---|
| `Groq/groq-gradio-voice-assistant` | RUNNING | fijo ("helpful assistant") | **pide TU key de Groq** |
| `fastrtc/llm-voice-chat` | RUNNING | no | usa **ELEVENLABS_API_KEY** (paga) |
| `coqui/voice-chat-with-mistral` | PAUSED | — | corre local (llama.cpp) |
| `KingNish/Voice-Chat-AI` | SLEEPING | — | — |
| `RamAnanth1/chatGPT_voice` | RUNTIME_ERROR | — | roto |

**Problema**: los que andan o piden una API key tuya, o no tienen prompt
configurable. No son mejores que el de smolagents.

## 2. LA SOLUCIÓN REAL: duplicar el Space (gratis, sin cuota)
El limiter del Space de smolagents es **configurable por variables de entorno**:

```python
ANON_SEC = int(os.environ.get("LIMIT_ANON_SEC", "300"))   # 5 min
FREE_SEC = int(os.environ.get("LIMIT_FREE_SEC", "600"))   # 10 min
```

O sea: si **duplicás el Space a tu cuenta**, podés poner `LIMIT_FREE_SEC=999999`
y queda **sin tope**. Y hay más: `UNLIMITED_ORGS` en auth.py define orgs que son
ilimitadas por defecto.

### Cómo duplicar (5 clics, sin programar)
1. Abrí https://huggingface.co/spaces/smolagents/hf-realtime-voice
2. Los **tres puntos** arriba a la derecha -> **"Duplicate this Space"**
3. Elegí dueño (tu cuenta), nombre, y visibilidad (privado por defecto)
4. En **Secrets and variables**, agregá la variable:
   `LIMIT_FREE_SEC` = `999999`  (y `LIMIT_ANON_SEC` = `999999`)
5. Crear.

### El detalle IMPORTANTE (verificado en la doc de HF)
> "Static Spaces are free for everyone. **Gradio and Docker Spaces run on compute
> and require a paid plan to create**: PRO for personal accounts, Team or
> Enterprise for organizations. Free personal accounts in good standing can still
> host **up to 2 Gradio Spaces running on ZeroGPU**."

O sea:
- Este Space es **Docker** -> duplicarlo **requiere PRO** (~$9/mes).
- Pero si duplicás uno **Gradio** con ZeroGPU, **sí es gratis** (hasta 2).
- Y aun con PRO, tu Space duplicado **no tiene el limiter** de ellos (le ponés el
  que quieras, o ninguno).

## 3. ZeroGPU: la cuota de HF (para Spaces con GPU)
Si el Space usa ZeroGPU (GPU dinámica de HF), la cuota es **por cuenta**:

| Cuenta | Cuota diaria de GPU |
|---|---|
| Sin loguear | **2 min** |
| Free (con cuenta) | **5 min** |
| PRO | **40 min** (extensible con créditos) |
| Team/Enterprise | 40-60 min |

- Se resetea **24h después de tu primer uso**, no a medianoche.
- Menos cuota = menos prioridad en la cola.
- **Ojo**: el Space de smolagents corre en **cpu-basic**, NO en ZeroGPU. Su límite
  es el del limiter (5/10 min), no el de ZeroGPU.

## 4. La conclusión honesta
| Opción | Gratis | Sin cuota | Prompt libre |
|---|---|---|---|
| Space de smolagents tal cual | ✅ | ❌ 5-10 min/día | ✅ |
| **Duplicarlo (Gradio+ZeroGPU)** | ✅ | ✅ (le ponés el límite) | ✅ |
| Duplicarlo (Docker, este) | ❌ pide PRO | ✅ | ✅ |
| Correrlo vos (speech-to-speech) | ✅ | ✅ | ✅ |

**Lo más limpio y gratis de verdad**: duplicar un Space **Gradio** de voz (no este,
que es Docker) y ponerle tu prompt. O correr `speech-to-speech` en tu máquina.

## 5. Alternativa: Spaces de Gradio con voz y prompt
Los de `Gradio + ZeroGPU` son gratis de hostear (hasta 2). Buscando en HF:
https://huggingface.co/spaces?search=voice&sdk=gradio&sort=likes
