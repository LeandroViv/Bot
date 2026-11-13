# Spaces de Gradio con voz — los que se pueden duplicar GRATIS

## La regla de HF (textual de su doc)
> "Static Spaces are free for everyone. **Gradio and Docker Spaces run on compute
> and require a paid plan to create**: PRO for personal accounts..."
>
> "Free personal accounts in good standing (verified email, account older than
> 30 days) can still host **up to 2 Gradio Spaces running on ZeroGPU**."

**Traducción**: una cuenta gratis puede tener **2 Spaces de Gradio en ZeroGPU**.
Eso es lo que hay que aprovechar. Un Space de Gradio + ZeroGPU **sí es gratis
de hostear** (hasta 2), y encima **no lleva el limiter** del Space original.

## Los candidatos que encontré (Gradio + voz + prompt)

| Space | SDK | Estado | Tiene el prompt? | Ojo |
|---|---|---|---|---|
| **`KingNish/Voice-Chat-AI`** | gradio | SLEEPING | **SÍ, en el código** | usa HF Inference API (pide token) |
| `coqui/voice-chat-with-mistral` | gradio | PAUSED | corre local | pidió `t4-medium` (HW pago) |
| `eniolaa/voice-chat-with-llm` | gradio | PAUSED | chatbot + micro | llama.cpp local |
| `RamAnanth1/chatGPT_voice` | gradio | ROTO | **pide TU key de OpenAI** | no sirve |
| `tonyassi/voice-clone` | gradio | **RUNNING** (zero-a10g) | no es chat: clona voz | — |

## El mejor para duplicar: KingNish/Voice-Chat-AI
Es el más fácil porque **el prompt está en una línea del código**:

```python
system_instructions1 = "<s>[SYSTEM] Answer as OpenGPT 4o, Made by 'KingNish', \
Keep conversation very short, clear, friendly and concise. ... [USER]"
```

O sea: duplicás, editás esa línea con TU prompt, y listo. Es Gradio.

**El problema**: usa `client1.text_generation(...)` = HF Inference API, que pide
un token y el modelo puede haber desaparecido. Habría que apuntarlo a otro modelo
(o a Ollama).

## La receta concreta (sin programar mucho)

### Opción A — Duplicar un Space de Gradio y editarlo (gratis)
1. Creá cuenta gratis en HF (verificá el email; tiene que tener +30 días para
   hostear ZeroGPU).
2. Abrí `https://huggingface.co/spaces/KingNish/Voice-Chat-AI`
3. Tres puntos -> **Duplicate this Space** -> tu cuenta.
4. En la config del Space, elegí hardware **ZeroGPU** (zero-a10g). Es gratis
   para las 2 primeras.
5. Editá `app.py`: cambiá `system_instructions1` por tu prompt.
6. Listo. Sin limiter, sin cuota de minutos (solo la cuota de ZeroGPU).

### Opción B — Correrlo vos (lo más limpio, gratis, sin tope)
```bash
pip install speech-to-speech
speech-to-speech serve --tts kokoro --stt parakeet-tdt
```
- Sin cuenta, sin cuota, sin nube. Un comando.
- Pide GPU (24GB) o CPU (lento). En tu máquina, anda.

## La verdad incómoda
- **No hay** un Space de voz con prompt que esté (a) corriendo, (b) en Gradio y
  (c) listo para duplicar gratis. Los de Gradio con voz están dormidos o rotos.
- El único que anda bien con prompt (el de smolagents) es **Docker** -> duplicarlo
  pide PRO.
- Lo más cercano a "gratis y sin programar": duplicar el de KingNish (Gradio) y
  editar una línea. Pero hay que arreglarle el modelo.

## Lo que SÍ es 100% gratis y sin tope
Correr `speech-to-speech` en tu máquina. Nada más.
