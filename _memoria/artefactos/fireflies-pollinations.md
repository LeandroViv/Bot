# Fireflies Talk, Voice Agents y Pollinations (verificado)

## 1. Fireflies TALK — es DICTADO, no un STT por API
**https://fireflies.ai/talk**

Es lo que Leandro usa: "Talk instead of type". Dictado **gratis e ilimitado** en
todos los planes, desktop + iPhone + Android.
- **Cómo funciona**: mantenés una tecla, hablás, y el texto limpio aparece donde
  tengas el cursor. Es una **app de escritorio/móvil**, no un endpoint.
- **NO tiene API pública de STT.** No le podés mandar un WAV y recibir texto.
  Es una herramienta para escribir en tus apps.
- Su tier gratis: transcripción ilimitada, 400 min storage, 20 AI credits,
  **API access NO** (eso es Pro, $18/mes).

**Conclusión**: Fireflies Talk no se puede enchufar al bot. Sirve para dictar
mientras trabajás, no como servicio de transcripción.

## 2. Fireflies VOICE AGENTS — esto SÍ es un agente de voz
**https://fireflies.ai/voice-agents**

Su doc dice:
> "From interviews to sales calls - Fireflies handles the routine calls at scale"
> "1. Enable a Voice Agent: **choose one or create your own, and define questions,
>   instructions, and guardrails**."
> "Natural, Human-Like Conversations" + **Voice Cloning**

O sea: **es exactamente un agente de voz con instrucciones propias**.
- Podés definir el prompt (instructions), las preguntas y los guardrails.
- Corre llamadas por vos, 24/7, con link para compartir.
- Tiene **clonación de voz** ("make your agent sound like you").
- "Get Started for free".

**PERO**: es para **llamadas** (entrevistas, ventas, research). No es una API
para meter en tu bot. Se configura en SU panel, y las llamadas corren en SU infra.
- La API de Fireflies (GraphQL) es para **leer transcripciones**, no para correr
  agentes. No hay endpoint de voice agent.
- Su tier gratis: **sin API access** (Pro lo tiene).

**Conclusión**: Fireflies Voice Agents es lo más parecido a "agente de voz con
prompt" de todo lo que vimos, pero **no es programable**: se usa desde su web.

## 3. POLLINATIONS — es texto/imagen, audio limitado
**https://pollinations.ai**

- Su API anónima devuelve **1 solo modelo**: `openai-fast` (GPT-OSS 20B).
- `input_modalities: ["text"]`, `output_modalities: ["text"]`, `audio: false`.
- Tiene endpoint `/openai` (compatible OpenAI) y `/openai/audio/speech` **existe**
  pero da **402 FREE_LIMIT**: *"1 reply every 45 seconds per IP"*.
- Con una **pollen key** (registrándote en enter.pollinations.ai) tenés "every
  image, text, audio and video model" y **sin límite por IP**.
- Los "pollen" se ganan con quests o se compran.

**Conclusión**: Pollinations tiene audio, pero con la key anónima está limitado a
1 respuesta cada 45 segundos. Con cuenta y pollen key se destraba.

## 4. "Como Groq pero gratis" — la respuesta honesta
Groq **ya es gratis** para lo que necesitamos: `whisper-large-v3-turbo`,
20 req/min, 2.000 req/día, **8 horas de audio/día**. No hay nada mejor gratis.

| Opción | STT gratis | Se puede enchufar al bot |
|---|---|---|
| **Groq** | ✅ 8h/día | ✅ **sí** (código ya escrito) |
| Fireflies Talk | ✅ ilimitado | ❌ no tiene API |
| Fireflies Voice Agents | ✅ para probar | ❌ no es API |
| Pollinations | ⚠️ 1 req/45s | ⚠️ con pollen key |
| OpenRouter STT | ❌ pide $0.50 | ❌ |
| Whisper local | ✅ | ✅ (es el que usás, 1.9s) |

**La respuesta: Groq ES el "gratis" que buscás.** No hay que buscar más — hay que
sacar la key.

## 5. Lo que Leandro quería (y dónde está)
| Lo que quiere | Dónde está |
|---|---|
| Dictado de voz a texto gratis | **Fireflies Talk** (ya lo usa) |
| Agente de voz con prompt | **Fireflies Voice Agents** (su web) |
| STT gratis para el bot | **Groq** (falta la key) |
| Agente de voz programable | **Pipecat** (ya implementado) |
