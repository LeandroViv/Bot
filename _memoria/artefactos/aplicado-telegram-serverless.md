# 1. APLICADO: cerebro rápido (openrouter sin envoltorio)

## Resultado medido (real, no estimado)
| Etapa | Antes | Ahora |
|---|---|---|
| STT (Whisper) | 2.05s | 2.14s |
| **Cerebro** | **4.26s** | **1.26s** |
| TTS (Piper) | 0.17s | 0.45s |
| **TOTAL 1er sonido** | **6.85s** | **3.85s** |

**Bajó 3 segundos.** El cerebro se redujo 3.4x. Mismo modelo
(`deepseek/deepseek-v4.1-flash`), pero **pelado**: sin el system prompt del
agente, sin herramientas, sin loop.

## Cómo quedó
- `.env`: `VOZ_LLM=openrouter` + `OPENROUTER_API_KEY` (la key de Leandro).
- `bot_vibe.py`: `_responder_voz_oh` ahora elige camino; `_openrouter_chat()`
  llama al modelo directo. Si OpenRouter falla, **cae a `_oh_ask`** (agente)
  solo. Sin romper nada.
- Backups: `bot_vibe.py.bak.veloz`, `.env.bak.veloz`.
- Regresión: **65 OK, 0 fallas**.

## Para bajar MÁS (a ~2s)
Falta el STT por Groq: 2.14s -> 0.3s. Código ya escrito (`OIDO=groq`).
**Solo falta la key** de console.groq.com (gratis).

# 2. Telegram serverless: SÍ se puede (Cloudflare Workers)

## La idea
En vez de correr el bot en un server siempre encendido, corre en **Cloudflare
Workers** (serverless): Telegram manda cada mensaje por **webhook** y el Worker
responde. No hay proceso vivo entre mensajes.

## El tier gratis de Cloudflare Workers
| | Free |
|---|---|
| Requests | **100.000 por día** |
| CPU por invocación | 10 ms |
| Duración | sin cargo |
| KV (config) | incluido |

Para un bot personal: 100k mensajes/día es de sobra.

## El proyecto que ya lo hace: `TBXark/ChatGPT-Telegram-Workers`
- **3.813 estrellas**, licencia **MIT**.
- Deploy en **un clic** (botón "Deploy to Cloudflare").
- **Serverless**, single-file, **sin dominio**, sin entorno local.
- **Multi-proveedor**: OpenAI, Cloudflare AI, Cohere, Anthropic, Mistral,
  **DeepSeek**, **Groq**.
- Config por KV (variables en el panel de Cloudflare).
- También deploya en Vercel o Docker si preferís.

Otros: `cvzi/telegram-bot-cloudflare` (496★, ejemplo mínimo),
`adityash4ma/flaregram` (141★, framework).

## Webhook vs polling (lo que cambia)
| | Polling (lo que usa el bot hoy) | Webhook (serverless) |
|---|---|---|
| Quién inicia | tu bot pregunta cada rato | Telegram empuja |
| Proceso vivo | sí, siempre | **no, se apaga** |
| Reciclado del sandbox | lo mata | **no aplica** |
| Requiere | nada | URL pública (Workers la da) |

## Lo que esto resuelve (y lo que NO)
**Resuelve**: el bot deja de depender del sandbox. No se cae cuando el sandbox se
recicla. Gratis, sin server propio.

**NO resuelve**: la VOZ. Cloudflare Workers no puede correr Whisper ni Piper
(no hay CPU ni binarios). El bot serverless sería **solo texto**. Para voz
seguiría haciendo falta un server (o Groq/OpenRouter por API).

## Cómo sería un bot de voz serverless
```
Telegram -> Cloudflare Worker -> Groq (STT por API) -> LLM -> Groq/OpenRouter (TTS por API) -> Telegram
```
Todo por API, nada local. **Se puede** — pero depende de Groq para oído y voz.
El Worker no puede correr Whisper ni Piper.
