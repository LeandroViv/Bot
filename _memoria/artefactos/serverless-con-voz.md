# Serverless que SI corre voz: Google Cloud Run

## La respuesta
**Google Cloud Run.** Es serverless (scale-to-zero, pagás por uso) pero corre
**contenedores Docker con CPU real** — a diferencia de Cloudflare Workers, que
solo corre JS.

O sea: **podes meter Whisper, Piper y el bot adentro**, como si fuera una VM,
pero sin mantener un server encendido.

## El tier gratis (siempre, todos los meses)
| Recurso | Gratis por mes |
|---|---|
| CPU | **180.000 vCPU-segundos** |
| RAM | **360.000 GiB-segundos** |
| Requests | **2.000.000** |

Y lo clave: **Cloud Run no cobra cuando no hay request** (scale to zero). Los
vCPU-segundos son de **CPU activa**, no de tiempo encendido.

## LA CUENTA: alcanza para el bot de voz?
| | |
|---|---|
| 180.000 vCPU-seg ÷ 4s por turno | **45.000 turnos/mes** |
| | **= ~1.500 turnos/día** |

Con 2 vCPU (Whisper mas rapido): ~750 turnos/dia. **De sobra.**

## La trampa: el COLD START
Es serverless, asi que si nadie lo usa, la instancia se apaga. El proximo mensaje
paga el arranque:

- El contenedor tiene que arrancar y **cargar Whisper en memoria** (~1-2 GB).
- Eso tarda **varios segundos** (10-30s con modelos grandes).
- Google dice: un request espera hasta **3.5x el tiempo de arranque, o 10s**.

**Para un bot de charla, 20s de espera en el primer mensaje es feo.**

### La solucion: `min-instances=1`
Cloud Run deja fijar **1 instancia minima siempre encendida**. Asi nunca hay cold
start. Pero:
- Una instancia encendida **consume CPU** (aunque sea poco).
- Con `min-instances=1` y 1 vCPU, la CPU idle igual se factura... o entra en el
  tier gratis? **Esto hay que verificarlo** (Google cobra "CPU always allocated"
  si lo configuras asi, pero hay un modo "CPU only during request" que es mas
  barato).

**Con `min-instances=1` + CPU solo durante requests**, la instancia esta viva pero
no consume CPU entre pedidos. El tier gratis deberia aguantar.

## Otras opciones de contenedores (verificadas)
| Plataforma | Gratis | Contenedores | Notas |
|---|---|---|---|
| **Google Cloud Run** | ✅ 180k vCPU-s/mes | ✅ | el mas generoso |
| **Koyeb** | ⚠️ "5h" | ✅ | 0.25 vCPU / 1 GB, poco |
| **Northflank** | ✅ tiene free | ✅ | revisar limites |
| **Railway** | ⚠️ $5 credito | ✅ | trial |
| **Zeabur** | ⚠️ | ✅ | revisar |
| Render | ✅ 512MB | ✅ | muy poco, se duerme |
| Fly.io | trial | ✅ | pago |

## La tabla final: serverless CON voz
| Plataforma | Tipo | Corre Whisper | Gratis | Cold start |
|---|---|---|---|---|
| **Google Cloud Run** | contenedor | ✅ **si** | 180k vCPU-s/mes | si (arreglable) |
| Cloudflare Workers | JS | ❌ | 100k req/dia | no |
| Cloudflare + Workers AI | JS + modelos | ✅ (API) | 10k neuronas/dia | no |
| Deno Deploy | JS | ❌ | generoso | no |
| Koyeb | contenedor | ⚠️ 1GB | 5h | si |
| Render | contenedor | ❌ 512MB | si | si (se duerme) |

## Las 2 mejores opciones para VOZ serverless
1. **Cloudflare Workers + Workers AI** — Whisper y TTS por API, **sin cold start**,
   todo serverless de verdad. 1.000 turnos/dia gratis. **La mas simple.**
2. **Google Cloud Run** — contenedor con Whisper/Piper locales, 1.500 turnos/dia
   gratis. Mas potente pero tiene cold start (se arregla con min-instances=1).

## Conclusion
- Si queres **serverless de verdad y con voz**: **Cloudflare Workers + Workers AI**
  es la mejor (no hay cold start, todo por API, 1.000 turnos/dia).
- Si queres **contenedor con todo local**: **Cloud Run** (1.500 turnos/dia, pero
  hay que manejar el cold start).
- **Oracle Always Free** sigue siendo la mejor si aceptas que NO es serverless:
  es una VM siempre encendida, gratis, sin cold start, sin limites de CPU.
