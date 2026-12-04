# MEMORY — bot de voz de Leandro

## PARA CONTINUAR: leer [ESTADO.md](ESTADO.md) primero
Ahí está todo: dónde vive el proyecto AHORA, los links, la arquitectura final,
las trampas, y los pendientes.

## Lo mínimo que hay que saber
- **El sandbox viejo `39Zv84...` SE PERDIÓ.** El proyecto vive ahora en el sandbox
  de trabajo `48TdJIi3TKxeH7PnRlvuAl` (runtime `aswrhciktrzuaris`), en `/workspace`.
- **Los links rotan** en cada reciclado. Sacarlos con `sandboxes/search`.
- **@lv_vibebot** (Telegram) es el único link que NO cambia.
- Levantar todo: `bash /workspace/arrancar.sh` (agenda + voz).

## Arquitectura final (todo $0)
| Etapa | Motor |
|---|---|
| Oido | Web Speech API (navegador) o OVH whisper |
| Cerebro | **cascada**: LLM7 `turbo` -> OVH -> Ollama local -> OpenRouter |
| Voz | Web Speech API (navegador) o Piper `es_MX-ald-medium` |

## Documentos
- **[ESTADO.md](ESTADO.md)** — el índice completo (leer primero)
- `artefactos/musica/LEEME.md` — **TODO lo de musica** (como suena en el celu)
- `artefactos/` — TODO el código (voz, agenda, bot, livekit) + análisis
- `artefactos/musica/` — los scripts de musica (musica.py, fondo.sh, etc.)
- `artefactos/memoria_bot/` — COPIA de la memoria del bot (diario, reflexiones,
  conceptos, silogismos, lecciones) por si se pierde el sandbox.

## MUSICA (2026-11-13) — resumen
Le pedis musica a Vera y **suena en el celu**. Ver `artefactos/musica/LEEME.md`.
- **Cola HTTP** (`/musica`), NO getUpdates (Telegram deja 1 poller por token).
- **`/fondo.sh`** = **2do PLANO** (mpv en el celu; YouTube pausa al cambiar de app).
- **`/musica.py`** = abre el video en la app (autoplay, pero pausa en 2do plano).
- Clave: el **celu** saca la URL del audio (su IP -> sin 403). La del sandbox da 403.
- Una **busqueda** NO suena sola: solo deja las palabras. Hay que abrir el video.

## CUOTA DE SANDBOXES (2026-11-11) — leer `artefactos/cuota-sandboxes.md`
- **Cada corrida de una automatizacion = 1 sandbox NUEVO** (aunque sea un GET sin
  LLM). Tope **20/dia**. Los sandboxes quedan PAUSED para siempre y se acumulan.
- **Borrar un sandbox NO devuelve cuota** (es cupo de *nacimientos*, no de vivos).
- **`resume` NO gasta cuota** (probado). Solo CREAR gasta.
- Habia **57 sandboxes**, 54 vacios: los creo la automatizacion cada 2 h.
- **DESHABILITADAS las 2 automatizaciones** que los generaban:
  "Ping del bot de voz" (`*/15`, 96/dia) y "Telegram Bot Keepalive" (`0 */2`,
  apuntaba a un proyecto muerto).
- **Alternativa SIN cuota**: cron-job.org -> GET cada 5 min a la URL `/ping`.
  Ver `artefactos/cronjob-org.md`. **NO darle `OPENHANDS_API_KEY` a cron-job.org.**
- **Si el sandbox se recicla**: `bash /workspace/urls.sh` canta las URLs nuevas
  (usa `RUNTIME_ID` del entorno, sin API). Solo cambia el `RUNTIME_ID`.
- Limpieza: `python3 artefactos/limpiar_sandboxes.py` (borra los vacios, no toca el RUNNING).

## PUERTOS (regla)
- **Agenda = 12000 (work-1)**, **voz/Vera = 12001 (work-2)**. Si no coincide, work-1 da 502.

## Lo más valioso aprendido
1. **LLM7** (`https://api.llm7.io/v1`, modelo `turbo`) es **anónimo y gratis**.
2. **OVH**: header `X-OVH-Api-Key` (no Bearer). Oido anda; voz no.
3. **Ollama**: `think:false` = 17x más rápido. Pero usar llama3.2:3b, no qwen chico.
4. **Piper**: `ald-medium` es 6x más rápido que `daniela-high`.
5. **WebLLM** no corre en su compu (Intel HD 520 no compila shaders).
6. **Telegram**: solo la Mini App permite audio automático + micrófono.

## Ultimo (2026-11-10)
- **NVIDIA NIM conectado**: charla y agente usan `google/gemma-4-31b-it` (rapido,
  tool calling OK). Key en `/workspace/.env.voz`.
- **Eco arreglado**: `_es_eco_de_prompt()` filtra el system prompt devuelto como
  respuesta; y las llamadas de reformular no mandan `PROMPT_HERRAMIENTAS`.
- **OVH solo anonimo** (sin key): con key COBRA. Ya no se manda la key.
- **Llamada entrante**: el bot de Telegram abre la Mini App con `?ring=1`; suena
  un ring y atendés tocando Atender. Reiniciar solo voz: `bash reiniciar_voz.sh`.
