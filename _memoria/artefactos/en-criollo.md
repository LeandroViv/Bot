# En criollo: ¿existe algo como Dopppel pero gratis, con GPU y prompteable?

## La respuesta corta
**No, no existe.** Y no es que no buscamos bien: **la combinación no se puede
sostener gratis**. Siempre falta una pata.

## Por qué (la cuenta que no cierra)
Alguien tiene que pagar la GPU. Si es gratis para vos, alguien la paga:

| Quién paga la GPU | Cómo lo hace | Qué te cobra |
|---|---|---|
| **Dopppel** | publicidad en tu chat | nada, pero **no tiene API** |
| **HF Spaces** | presupuesto de HF | **5-10 min/día** |
| **Fireflies** | vendiendo el plan Pro | **solo su web**, no API |
| **Groq** | su negocio de inferencia | **8h/día** (generoso) |
| **OpenRouter** | cobrando por token | el STT pide **$0.50** |
| **Pollinations** | queriendo que te registres | **1 req/45s** |

## Las 3 patas que querés (y por qué no cierran juntas)
1. **Gratis**
2. **GPU** (rápido, sin quemar tu CPU)
3. **Prompteable** (que le pongas tu persona)

Y encima: **4. Que sea API** (para meterlo en tu bot)

| Opción | Gratis | GPU | Prompteable | API | Veredicto |
|---|---|---|---|---|---|
| **Dopppel** | ✅ | ✅ (de OpenAI) | ✅ | ❌ | no se puede enchufar |
| **HF Realtime Voice** | ✅ | ❌ CPU | ✅ | ⚠️ WebSocket | 5-10 min/día |
| **Fireflies Voice Agents** | ✅ | ✅ | ✅ | ❌ | solo su web |
| **Fireflies Talk** | ✅ | ✅ | ❌ | ❌ | es dictado, no agente |
| **Groq** | ✅ 8h/día | ✅ | ✅ | ✅ | **solo el oído, no la voz** |
| **OpenRouter TTS** | ✅ | ✅ | ✅ (clona) | ✅ | **solo la voz, no el oído** |
| **Pollinations** | ⚠️ | ✅ | ✅ | ✅ | 1 req/45s sin pollen key |
| **speech-to-speech** | ✅ | **la tuya** | ✅ | ✅ | **la única completa** |

## Lo que SÍ existe, según qué estés dispuesto a ceder
- **Ceder la API** -> Fireflies Voice Agents (prompteable, con GPU, gratis, su web)
- **Ceder la GPU** -> HF Realtime Voice (prompteable, gratis, CPU, 10 min/día)
- **Ceder el "todo en uno"** -> Groq (oído) + OpenRouter (voz) = **gratis, con GPU,
  prompteable y API**. Pero son dos servicios y hay que armarlo.
- **Ceder el "gratis"** -> LiveKit Cloud ($50/mes), ElevenLabs, etc.
- **Poner tu GPU** -> `speech-to-speech` local: **gratis, ilimitado, prompteable,
  API**. Es lo único completo, y la GPU la ponés vos.

## La conclusión honesta
**Dopppel es gratis porque te come con publicidad y no te da API.** Eso no se
puede replicar gratis Y con API: si te dieran API gratis, cualquiera lo usaría de
servidor y fundirían la GPU en una semana.

Por eso **todos** los gratis tienen un tope:
- Dopppel: no tiene API (te obliga a su web)
- HF: 10 min/día
- Groq: 8h/día
- OpenRouter: $0.50 para audio
- Pollinations: 1 req/45s

## Lo que ya tenés armado (y es lo más cerca)
**Pipecat + Whisper local + deepseek free** = agente de voz, gratis, sin tope,
prompteable. Corre en el sandbox. **Ya anda.**
- Lo que le falta: GPU (por eso el Whisper tarda 1.9s).
- Con la key de Groq, el oído pasa a la GPU de ellos -> **gratis y rápido**.

O sea: **Pipecat + Groq (oído) + deepseek (cerebro) + Piper/OpenRouter (voz)** es
el Dopppel gratis que buscás. Está todo, solo falta la key de Groq.
