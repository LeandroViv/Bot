# Similar a Cloudflare pero gratis: las alternativas (verificado)

## LA MEJOR: Oracle Cloud Always Free (VM ARM real)
**No es serverless: es una VM de verdad, gratis PARA SIEMPRE.**

| Recurso | Cuanto |
|---|---|
| **CPU** | **2 OCPU ARM** (Ampere A1) |
| **RAM** | **12 GB** |
| **Disco** | 200 GB de block volume |
| **Red** | 10 TB/mes de salida |
| Duracion | **"for the life of the account"** (siempre) |

### Por que es la mejor para el bot de voz
- **Es una VM Linux completa.** Corre lo que quieras: Python, Ollama, Whisper,
  Piper, el bot, la agenda. **Todo lo que hoy corre en el sandbox.**
- **No se recicla.** No es un sandbox: es un server tuyo.
- **12 GB de RAM** (vs 15 GB del sandbox) y 2 cores ARM.
- **Gratis de verdad**, no un trial: "Always Free".
- **Y tiene GPU?** No en el tier gratis. Pero con 2 OCPU ARM, Whisper corre
  parecido a ahora (~2s). Y se puede usar Groq/OpenRouter para lo que sea API.

### La trampa (importante)
Oracle **puede reclamar** una VM "idle": si en 7 dias el CPU (p95) es <20%,
la red <20% y la RAM <20%, la recuperan. Para un bot que corre 24/7 y hace
whisper/ollama, **el CPU no va a estar idle**. Pero hay que saberlo.

### Comparado con Cloudflare Workers
| | Cloudflare Workers | **Oracle Always Free** |
|---|---|---|
| Tipo | serverless | **VM completa** |
| Corre Whisper/Piper | ❌ no | ✅ **si** |
| Corre Ollama | ❌ no | ✅ **si** |
| Se cae | no | no |
| RAM | limitada | **12 GB** |
| Gratis | 100k req/dia | **siempre** |
| Trampa | limites de CPU (10ms) | reclamo si esta idle |

## Las otras (peores para esto)

### Deno Deploy
- "Generous free tier", corre TypeScript/JS.
- **No corre Whisper ni Piper** (es un runtime JS).
- Sirve para el bot de TEXTO, no para voz.

### Render (free)
- **512 MB de RAM, menos de 1 CPU.** Muy poco.
- **Se duerme** por inactividad (cold start lento).
- No alcanza para Whisper (necesita ~1 GB solo el modelo).

### Fly.io
- Tiene free trial, no un tier gratis permanente claro.
- Las VMs chicas no alcanzan para Whisper.

### Vercel
- Serverless, para frontend/APIs JS.
- **No corre binarios pesados** ni Whisper.
- Limites de duracion agresivos.

### Val.town
- Corre JS/TS chico. No sirve para voz.

## La tabla final
| Plataforma | Gratis | VM completa | Whisper | Piper | Sirve para el bot de voz |
|---|---|---|---|---|---|
| **Oracle Always Free** | ✅ siempre | ✅ | ✅ | ✅ | ✅ **SI** |
| Cloudflare Workers | ✅ 100k/dia | ❌ | ❌ | ❌ | ⚠️ solo texto (o con Workers AI) |
| Deno Deploy | ✅ | ❌ | ❌ | ❌ | ⚠️ solo texto |
| Render free | ✅ | ⚠️ 512MB | ❌ | ❌ | ❌ |
| Fly.io | trial | ✅ | ⚠️ | ⚠️ | ⚠️ pago |
| Vercel | ✅ | ❌ | ❌ | ❌ | ❌ |

## Conclusion
**Si queres "como Cloudflare pero gratis y que corra la VOZ", la respuesta es
Oracle Cloud Always Free.**

Es una VM ARM con 2 cores y 12 GB, gratis para siempre. Ahi corre TODO lo que
hoy corre en el sandbox (bot, agenda, Ollama, Whisper, Piper), **y no se recicla**.

La unica contra: Oracle reclama VMs idle. Con el bot + ollama + whisper andando,
no va a estar idle.

**Cloudflare Workers** sigue siendo mejor si solo queres el bot de TEXTO (mas
simple, sin server). **Oracle** es mejor si queres el bot completo CON VOZ y sin
que se caiga nunca.
