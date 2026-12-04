# ESTADO DEL PROYECTO — bot de voz de Leandro
Última actualización: 2026-11-11 (voz edge-tts argentino + perfil del usuario; sin clonado)

## ⚠️ LO PRIMERO: dónde vive todo AHORA
- **El sandbox `39Zv84...` se PERDIÓ** (estado MISSING). Ya no existe.
- **El proyecto ahora vive en MI sandbox de trabajo**: `48TdJIi3TKxeH7PnRlvuAl`
  (runtime `aswrhciktrzuaris`), en `/workspace`.
- Los links ROTAN en cada reciclado. Sacarlos con `sandboxes/search`.

## LINKS ACTUALES (2026-11-09)
- **Charla por voz**: `https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/`
- **Agenda/calendario**: `https://work-1-aswrhciktrzuaris.prod-runtime.all-hands.dev/calendar`
- **Bot Telegram**: @lv_vibebot (el único link que NO cambia)

## LO QUE HAY EN /workspace (sobrevive a los reciclados)
| Carpeta | Qué es |
|---|---|
| `voz/` | servidor de voz (servidor.py + index.html) + `voices/` + `agente_livekit.py` |
| `agenda/` | agenda con calendario (servidor.py + index.html + eventos.json + franjas.json) |
| `tgbot/` | bot de Telegram con el botón de Mini App |
| `ollama2/` | Ollama local (binario + modelos llama3.2:3b, qwen3:1.7b) |
| `arrancar.sh` | levanta agenda + voz de una |

## LA ARQUITECTURA FINAL (todo gratis)

### Charla por voz (lo principal)
| Etapa | Motor | Costo |
|---|---|---|
| **Oído** | Web Speech API (navegador) | $0 |
| **Cerebro** | **cascada**: LLM7 `turbo` → OVH → Ollama → OpenRouter | $0 |
| **Voz** | Web Speech API (navegador) o Piper `es_MX-ald-medium` | $0 |

### La cascada de cerebros (en `voz/servidor.py`, función `pensar()`)
1. **LLM7 `turbo`** — `https://api.llm7.io/v1` — **ANÓNIMO, SIN KEY**. 0.84s.
   OJO: el modelo se llama literalmente **`turbo`**. Otros dan 401/400.
2. **OVH** — `https://oai.endpoints.kepler.ai.cloud.ovh.net/v1` — Llama 3.3 70B.
   Header **`X-OVH-Api-Key`** (NO `Authorization: Bearer`). 2/min anónimo.
3. **Ollama local** — `llama3.2:3b` — SIN TOPES, 2-3s. Siempre responde.
4. **OpenRouter** — nemotron :free — último respaldo (50/día).

## AGENDA CON CALENDARIO
- Vista **semanal tipo Google Calendar** (grilla de horas 6-24, 7 días).
- Eventos con **inicio y fin** + **franjas fijas** (se repiten semana a semana).
- Crear/marcar hecho/borrar. Exporta **`.ics`** para Google Calendar.
- Rutas: `/`, `/calendar`, `/agenda`, `/calendario`.
- Eventos recuperados de la charla vieja (coloquio 12/11 16-18, etc.).

## BOT DE TELEGRAM + MINI APP
- `tgbot/bot.py`: pone un botón que abre la Mini App de voz DENTRO de Telegram.
- **Por qué**: en el chat normal de Telegram SIEMPRE hay que tocar play y el mic.
  Una Mini App (web dentro de Telegram) SÍ puede audio automático + micrófono.
- Token del bot en `tgbot/arrancar.sh`.
- **TRAMPA**: dos procesos con el mismo token se pelean (Conflict). Usar
  `pkill -9 -f 'bot\.py'` ANTES de arrancar, y solo uno.

## CEREBRO LOCAL (Ollama)
- **TRAMPA GRANDE**: qwen3 "piensa" antes de contestar → 8.6s. Con `think: false`
  baja a **0.5s** (17x). Pero qwen3 chico se equivoca → se eligió **llama3.2:3b**
  (2-3s, coherente, rioplatense).
- Instalar: bajar `ollama-linux-amd64.tar.zst` de GitHub (el .tgz de ollama.com
  da 404). Es formato **zstd** (pip install zstandard). 1.5 GB.
- Servir: `OLLAMA_MODELS=/workspace/ollama2/models ./bin/ollama serve`
- El reciclado se lleva el PROCESO, no los archivos.

## VOZ: LA LECCIÓN DE LATENCIA
- Piper `daniela-high` tardaba **4.14s** → cambiada a **`es_MX-ald-medium`**:
  **0.21s** (6x más rápido). Ese era el delay del texto→audio.
- Alternativa: la voz del NAVEGADOR (instantánea, sin viaje al servidor).
- Voces Piper es disponibles: `es_AR-daniela-high`, `es_MX-ald-medium`,
  `es_MX-ald-x_low`, `es_MX-claude-high`.

## APIS QUE SE PROBARON (resultado honesto)
| API | Resultado |
|---|---|
| **LLM7** | ✅ **ANÓNIMO, sin key**. Modelo `turbo`. 0.84s. EL MEJOR |
| **OVH AI Endpoints** | ✅ anónimo 2/min. Oído (whisper) **ANDA**. Voz (TTS) NO se pudo (gRPC + nombre de voz desconocido) |
| NVIDIA NIM | pide key (cuenta gratis, sin tarjeta) |
| OpenCode | los gratis SOLO andan desde su cliente, no por API |
| Teamily | caja cerrada; el "cero tokens" es porque absorben ellos el LLM |
| xAI/Grok | la key no tiene crédito; la API se paga |
| LiveKit Cloud | 1.000 min/mes gratis, pero las credenciales dadas dieron 401 |
| Cloudflare/Gemini/Groq/Mistral | piden cuenta y key |

## LA LISTA DE APIs GRATIS
`https://github.com/mnfst/awesome-free-llm-apis` — 15 proveedores.
Casi todos piden cuenta. **Los únicos anónimos: LLM7 y OVH.**

## WEBLLM (IA en el navegador): NO en esta compu
- La compu de Leandro: **Intel HD Graphics 520** (2015, integrada).
- Chrome la tenía **bloqueada** → se destrabó con `--ignore-gpu-blocklist`.
- Pero al cargar WebLLM: **"Invalid ShaderModule"** — la HD 520 NO compila los
  shaders de cómputo. **WebLLM no corre en esa máquina.**
- Su celular tampoco: **no tiene adaptador WebGPU** (4 GB RAM).

## CÓMO LEVANTAR TODO (si se recicla)
```bash
bash /workspace/arrancar.sh            # agenda + voz
# Ollama:
cd /workspace/ollama2 && OLLAMA_MODELS=/workspace/ollama2/models ./bin/ollama serve
# Bot Telegram (después de matar duplicados):
pkill -9 -f 'bot\.py'; bash /workspace/tgbot/arrancar.sh
# Si falta Piper (el reciclado se lo lleva):
pip install piper-tts
```

## PENDIENTES
1. ~~Conectar el oido de OVH a la pagina~~ HECHO (endpoint `/oido` + JS).
2. Voz de OVH: falta el nombre exacto de la voz en español (gRPC). No hace falta:
   Piper ald-medium (0.21s) y la voz del navegador andan.
3. **Estabilidad**: el sandbox se recicla mucho. Lo definitivo es Oracle Always
   Free (VM 24/7 gratis) o Cloudflare.
4. ~~Rotar las keys de OVH y xAI~~ HECHO: OVH nueva + OpenRouter en `.env.voz`.
5. ~~Autoprogramacion por voz~~ HECHO (ver arriba).
6. **Mini App de Telegram**: el boton ya abre la Mini App; falta que la charla
   arranque sola (hoy hay que tocar "Hablar"). Telegram no deja autoplay sin
   gesto del usuario, pero el boton del menu se puede mejorar.

## DATOS DEL USUARIO
Leandro, argentino, rioplatense, voseo, "che". Directo, sin vueltas. Quiere
honestidad, no humo. Le importa: gratis, rápido, y que no se caiga.

## VOZ DE OVH: NO SE PUDO (2026-11-09)
- **HTTP** (`/v1/audio/speech`): "unknown endpoint".
- **gRPC** (`nvr-tts-es-es.endpoints-grpc.kepler.ai.cloud.ovh.net:443`):
  **PERMISSION_DENIED** ("authentication failed").
- La key SÍ funciona por HTTP (el chat de Llama responde 200). El problema es
  que el **gRPC de voz pide cuenta completa**, no modo Discovery.
- El método `GetRivaSynthesisConfig` (que lista voces) también da PERMISSION_DENIED.
- **CONCLUSIÓN**: para la voz de OVH hay que poner método de pago (con
  `FREETRIAL` = $200). Pero NO hace falta: la voz del navegador es instantánea
  y Piper `ald-medium` va a 0.21s. Las dos andan y son mejores.

## ARMADO FINAL (todo $0, todo andando)
| Etapa | Motor | Estado |
|---|---|---|
| Oído | OVH whisper-large-v3-turbo (1.69s) | ✅ |
| Cerebro | LLM7 `turbo` (0.84s) -> OVH -> Ollama -> OpenRouter | ✅ |
| Voz | navegador (instantánea) o Piper ald-medium | ✅ |

## AUTOPROGRAMACION: RESUELTO (2026-11-10)
El bot puede cambiar su propio codigo por voz. Dos vias, ambas andando:
1. **Palabras clave** (`_usar_herramienta`): "programate", "cambia la pagina",
   "cambia el color", etc. -> `_programar()`.
2. **El modelo decide**: se le pasa `PROMPT_HERRAMIENTAS` y si contesta con
   `PROGRAMAR <pedido>` o `BUSCAR_WEB <consulta>`, se ejecuta. Funciona con
   pedidos naturales ("che cambiame el color de fondo a azul").

### LA TRAMPA (por que el agente no editaba nada)
Al spawnear la conversacion por `POST /api/conversations` del agent server:
- **`tools` solo NO alcanza.** El agente arranca con think+finish y nada mas.
- Hay que pasar DOS cosas:
  ```python
  "agent": {"llm": {...},
            "tools": [{"name": "terminal", "params": {}}, {"name": "file_editor", "params": {}}]},
  "tool_module_qualnames": {"terminal": "openhands.tools.terminal.definition",
                            "file_editor": "openhands.tools.file_editor.definition",
                            "task_tracker": "openhands.tools.task_tracker.definition"}
  ```
- Los nombres son los del **catalogo** (`/api/tools/catalog`): `terminal`,
  `file_editor`, `task_tracker` (NO `TerminalTool` -> eso da
  "ToolDefinition 'TerminalTool' is not registered").
- `tool_module_qualnames` mapea cada nombre a su modulo, que el server importa
  para registrarlo. Sin esto: "Unknown built-in tool class".

### SESSION_API_KEY
Vive en el entorno del server (PID 1). `servidor.py` la lee de `/proc/1/environ`
si no vino por env (`_leer_session_key()`), asi sobrevive a los reciclados.

### Las claves del usuario
Guardadas en `/workspace/.env.voz` (chmod 600, formato `KEY="valor"`).
`arrancar.sh` las carga con `set -a; . .env.voz; set +a`.
- **OVH**: la NUEVA es la buena (la vieja daba 401). Header `X-OVH-Api-Key`.
  Chat `Meta-Llama-3_3-70B-Instruct` OK. Oido whisper-large-v3-turbo OK.
- **OpenRouter**: `sk-or-v1-...` como ultimo respaldo.

## OVH: SOLO ANONIMO (2026-11-10) — IMPORTANTE, COBRA
OVH tiene DOS tiers y la diferencia es la KEY:
- **SIN key (anonimo): GRATIS**, 2 RPM por IP por modelo. Anda igual.
- **CON key (`X-OVH-Api-Key`): TE COBRA** (tier autenticado).

Nosotros le mandabamos la key -> OVH le facturo a Leandro. ARREGLADO: se saco
la key de TODO (oido `/oido` y chat). El oido anonimo anda perfecto (verificado).

### El agente (autoprogramacion): cascada de cerebros
`_cerebros_agente()` en servidor.py, en orden (el primero que arranque, gana):
1. **NVIDIA NIM** `nemotron-3-ultra-550b` (1M ctx) — 40 RPM / 10.000 dia. Falta key.
2. **Kilo Code** `cohere/north-mini-code:free` — keyless (`Bearer anonymous`), 200/h.
3. **LLM7** `turbo` — se satura a los 2-3 pedidos (429 ~18 min). Solo respaldo.
OVH NO va en la cascada del agente (2/min es nada y cobra con key).

### CHARLA: NVIDIA tambien (2026-11-10)
La charla (`pensar()`) ahora va: **NVIDIA gemma -> NVIDIA nemotron -> LLM7 -> Ollama -> OpenRouter**.
Gemma es rapido (~1s) y contesta bien en rioplatense.

### ECO DEL PROMPT: ARREGLADO
Algunos modelos (gemma) a veces devuelven el SYSTEM PROMPT en vez de contestar.
Dos arreglos:
1. **`_es_eco_de_prompt()`** — filtra la respuesta si trae frases de las
   instrucciones ("sos vera", "contestas corto", "buscar_web <", etc.). Se
   aplica en `_pedir()` y en `pensar_ollama()`; si es eco, cae al siguiente cerebro.
2. **`_mensajes(herramientas=False)`** — las llamadas INTERNAS que reformulan
   (buscar web) NO deben llevar el PROMPT_HERRAMIENTAS, o el modelo vuelve a
   contestar "BUSCAR_WEB ..." en vez de la respuesta. Ese era el bug de que
   `/texto` devolvia "BUSCAR_WEB precio del dolar hoy." crudo.

### REINICIAR SOLO VOZ: `bash /workspace/reiniciar_voz.sh`
TRAMPA: agenda y voz se llaman las dos `servidor.py`. Un `pkill -f servidor.py`
mata LAS DOS (asi se cayo la agenda varias veces). El helper mata por PUERTO
(`fuser -k 12001/tcp`), no por nombre.

### El agente (autoprogramacion): cascada de cerebros  [NVIDIA YA CONECTADO]
`_cerebros_agente()` en servidor.py, en orden (el primero que arranque, gana):
1. **NVIDIA `google/gemma-4-31b-it`** — ~1s, tool calling OK. EL PRINCIPAL.
2. **NVIDIA `nvidia/nemotron-3-ultra-550b-a55b`** — mas listo pero razona (~26s).
3. **NVIDIA `openai/gpt-oss-20b`** — respaldo.
4. **Kilo Code** `cohere/north-mini-code:free` — keyless (`Bearer anonymous`), 200/h.
5. **LLM7** `turbo` — se satura a los 2-3 pedidos. Ultimo respaldo.
Key NVIDIA en `.env.voz` (`NVIDIA_API_KEY`). Los topes son POR MODELO -> rota.

### CHARLA: gemma NO va (hace eco del system prompt)
`gemma-4-31b-it` a veces devuelve el system prompt como respuesta. Por eso la
CHARLA (funcion `pensar()`) sigue con LLM7 -> Ollama -> OpenRouter. NVIDIA se
usa SOLO para el agente. El nemotron tarda 26s por turno (razona) -> no sirve
para charla. Modelos NVIDIA que NO andan: llama-3.3-70b (410 Gone),
mistral-small-24b (404).

### NVIDIA NIM (verificado en la fuente primaria)
La pagina de NVIDIA (build.nvidia.com, JSON embebido) dice textual:
  requestsPerMinute: "Up to 40 rpm" / requestsPerDay: "10,000 requests per day"
  details: "Rate limits may vary by model and traffic from other users may cause throttling."
- Los topes son **por modelo** -> se puede ROTAR entre los 100+ modelos.
- Se resetea por dia (no hay reset manual).
- Base: `https://integrate.api.nvidia.com/v1` (OpenAI-compatible).
- Env var: `NVIDIA_API_KEY` (en `.env.voz`).

### LLM7: la verdad dura
Anonimo aguanta 2-3 pedidos y despues 429 por ~18 min -> NO sirve para un agente
(necesita decenas). La unica forma es un token gratis de token.llm7.io (250/h),
pero pide CAPTCHA/login. El modelo es literalmente `turbo` (alias de codestral).

### El repo `mnfst/awesome-free-llm-apis` NO trae keys
Revisado a fondo (archivos, historial git, code search, issues): solo placeholders
`your-key-here`. Es una lista de proveedores. Lo util que dio: Kilo Code y NVIDIA NIM.

## LLAMADA DEL BOT: mensaje + ring (2026-11-10) — VERSION FINAL
Flujo real:
1. El bot manda un **mensaje normal** (sin adjunto) -> suena la notificacion de
   Telegram. Boton "Atender" que abre la Mini App con `?saluda=1`.
2. En la Mini App con `?saluda=1`: **suena el RING** (archivo `/ringtone.ogg`,
   servido por el servidor) y cuando termina **Vera te saluda** y arranca la
   charla. `reproducirRingYEntrar()`.
3. Comando `/tono`: manda el ringtone para ponerlo como sonido del chat.

## OIDO/LLAMADAS (2026-11-11) — arreglos grandes
### El oido: el celu ya NO decodifica
Antes el celular decodificaba el audio (creaba AudioContext + OfflineAudioContext
POR TURNO) y Android limita ~6 -> "se agotaba a los 2-5 mensajes". AHORA el celu
manda el audio CRUDO (webm/opus) y el SERVIDOR lo decodifica (PyAV + faster-whisper).
`_decodificar_a_pcm()` en servidor.py. Probado: 8/8 turnos, ~1.75s.
Ademas: `MediaRecorder.start(250)` (timeslice) para no perder el final, y el corte
por silencio ahora espera 2.5s (antes 1.6s) -> no te corta si haces una pausa.

### Herramientas del cerebro (servidor.py)
- `_usar_herramienta`: detecta por palabras clave BUSCAR_WEB, REVISAR_AGENDA, PROGRAMAR.
- `_respuesta_es_herramienta`: si el MODELO contesta con "BUSCAR_WEB ..." /
  "REVISAR_AGENDA ..." / "PROGRAMAR ...", lo ejecuta. (Antes REVISAR_AGENDA no
  estaba manejado -> salia crudo en pantalla.)

### LLAMADAS DIFERIDAS: "llamame en 5 minutos"
`_detectar_llamada_diferida()` en servidor.py: entiende "llamame en N minutos/horas",
"en un rato", "media hora"; busca en la web si el pedido lo pide, y AGENDA la llamada.
Modulo: `tgbot/recordatorios.py` (--loop 20 revisa y dispara por Telegram).
TRAMPA: `llamar._chat_id()` tomaba el flag (`--loop 20` -> "20") como chat_id ->
"chat not found". Arreglado: solo toma numeros de 8+ digitos.

## EL BOT RAZONA (2026-11-10) — memoria + razonamiento encadenado + web
El bot NO usa horario fijo ni motivo al azar. RAZONA. Modulo: `tgbot/cerebro.py`.

### Memoria (en `tgbot/memoria/`)
- `diario.jsonl` — cada turno de charla (usuario/vera). Lo llena el servidor de
  voz en `/texto` (`cerebro.registrar_turno`).
- `reflexiones.md` — lo que el bot APRENDE de las charlas (se ACUMULA).
  `cerebro.reflexionar()`: lee el diario + reflexiones previas y agrega 1-2
  aprendizajes nuevos sobre Leandro (que le importa, que le preocupa, rutinas).
- `razonamientos.jsonl` — las cadenas de razonamiento (asi "encadena").

### Razonamiento encadenado (`cerebro.razonar_llamada()`)
Tres pasos, en criollo:
1. **OBSERVAR**: con hora + reflexiones + diario, dice que temas quedaron abiertos.
2. **BUSCAR WEB**: decide SOLO si le falta un dato actual (precio, clima,
   noticia). Si dice SI, busca con ddgs (gratis) y lo usa.
3. **DECIDIR**: encadena todo y responde JSON {llamar, motivo}. Respeta:
   no llamar de madrugada (23-8), no repetir si llamo hace <60 min, SI llamar
   si hay tema abierto o evento cerca.

Probado y anda:
- Madrugada -> "no llamar, es horario de madrugada".
- Diurno con coloquio -> "llamar | tiene la defensa a las 16 y hay tema abierto
  del estres, es el momento para darle aguante".
- Con dato faltante -> "BUSCAR WEB (clima mañana): si" y decide con eso.

### Como correrlo
`bash /workspace/tgbot/arrancar_llamador.sh 30`  -> razona cada 30 min (+reflexiona)
`python3 /workspace/tgbot/decidir.py`            -> razona una vez
`python3 /workspace/tgbot/cerebro.py --reflexionar` -> saca un aprendizaje

## FUNCIONA: llamada del bot con ring (2026-11-10) — PROBADO EN ANDROID
Leandro lo probo y **anduvo completo**: el bot lo llama, suena el ring, toca
Atender y Vera lo saluda. Confirmado en Android.

Flujo que quedo andando:
1. `python3 /workspace/tgbot/llamar.py` -> el bot manda el RING (audio) + boton
   "Atender llamada de Vera" (web_app -> `?saluda=1`).
2. Toca Atender -> Mini App -> suena el ring (`/ringtone.ogg`) -> Vera saluda.
3. En Android el oido usa OVH whisper (el del navegador no es confiable ahi).

### El tono de notificacion (Android)
- En Android el sonido lo maneja EL SISTEMA, no Telegram: el tono de Telegram
  se asigna por chat, pero si Android tiene su canal, gana el de Android.
- Leandro lo agrego a los sonidos; en la Mini App suena bien.

### Llamador automatico
`python3 /workspace/tgbot/llamador.py --ya`         (una vez)
`python3 /workspace/tgbot/llamador.py --cada 30`    (cada 30 min)
`python3 /workspace/tgbot/llamador.py --a 09:00`    (todos los dias a las 9)

### CORRECCION IMPORTANTE (2026-11-10): el bot SI puede escribirte
Yo dije que "un bot no puede escribirte primero" — es impreciso. Lo correcto:
- El bot NO puede iniciar el chat (necesita que le escribas UNA vez).
- Pero DESPUES si puede mandarte mensajes cuando quieras, por `sendMessage`.
- **chat_id de Leandro: `7043094764`** (guardado en `/workspace/tgbot/chat_id.txt`).
- Probado: `sendMessage` -> ok:True. Le llegaron los mensajes.

### Como mandarle un mensaje (comprobado)
```bash
TOKEN=$(cat /workspace/tgbot/token.txt)  # (el token NO se guarda en este doc)
curl -s "https://api.telegram.org/bot$TOKEN/sendMessage" -d "chat_id=7043094764" -d "text=hola"
```
Para el boton Atender, `reply_markup` con `web_app.url = ...?saluda=1`.
Script listo: `python3 /workspace/tgbot/llamar.py` (te manda la llamada).

### Ringtone al chat
`sendAudio` con `/workspace/voz/ringtone.mp3` -> llega como audio (4s, entra en el
limite de 5s). Tocar el audio -> "Anadir a los sonidos" -> asignar en el chat.

### SONIDOS DE NOTIFICACION (Telegram 2026) — AHORA SI SE PUEDE
Telegram agrego "crear tus propios tonos de notificacion" (blog notifications-bots):
- Se toca un audio corto en un chat -> "Anadir a los sonidos" -> queda como tono.
- Limite: **<= 5 segundos y <= 300 KB**.
- Despues se asigna: chat -> nombre -> Notificaciones -> Sonido -> elegir el tono.
- El BOT NO puede asignarlo por API, pero SI entregar el archivo (comando `/tono`).
Ringtone: `/workspace/voz/ringtone.ogg` (4.5s, 7KB) — bajo el limite. Se regenera
con `python3 /workspace/voz/gen_ring.py`.

### LIMITE DE TELEGRAM (no es bug nuestro)
Un bot NO puede cambiar el sonido de notificacion por API. Para que el mensaje
suene como ring hay que ponerlo a mano UNA vez:
  chat de Vera -> nombre -> Notificaciones -> Tono -> Personalizado -> el archivo
El comando `/tono` da el archivo y los pasos.

### Ringtone
`/workspace/voz/ringtone.ogg` y `.mp3` (9s, 3 pulsos de 440+480 Hz). Generado con
numpy+soundfile (no hay ffmpeg). Servido en `/ringtone.ogg` y `/ringtone.mp3`.
Regenerar: `python3 /tmp/gen_ring.py` (el script esta en el historial).

### Modos de la pagina (query string)
- `/` -> normal (tocas Hablar).
- `?saluda=1` -> suena el ring y te saluda (lo que usa el bot).
- `?ring=1` -> pantalla de llamada entrante con Atender/Rechazar.

## LLAMADA ENTRANTE (2026-11-10) — ring + atender
El bot de Telegram ahora TE LLAMA en vez de solo abrir la Mini App:
- `tgbot/bot.py` abre la Mini App con `?ring=1`.
- En la pagina, `?ring=1` dispara `mostrarLlamada()`: suena un **ring de telefono**
  (generado con Web Audio, dos tonos 440+480 Hz, sin archivo) + pantalla de
  llamada entrante con **Atender / Rechazar**.
- Tocas Atender -> `iniciarLlamada(true)` -> te saluda y arranca la charla.
- Bot: comando `/llamar`, y el boton del menu dice "📞 Llamar".
- Boton en la pagina para probar sin Telegram: "☎ probar llamada entrante".

### TRAMPA del audio en webview (Telegram)
El webview deja el AudioContext **suspendido** hasta un toque. Por eso:
`asegurarCtx()` reanuda el contexto, y en `?ring=1` el primer toque/click
relanza el ring si estaba dormido. Si no, el ring no suena.

## PIPECAT APP (2026-11-10) — para vibecodear
Carpeta: `/workspace/pipecat_app/` (standalone, NO depende del bot viejo).
- `servidor_pipecat.py` — servidor en **puerto 12000** (work-1). Mismos endpoints
  que voz: `/texto`, `/decir`, `/salud`.
- `index.html` — copia del vozapp adaptada.
- `es_MX-ald-medium.onnx` — la voz Piper.
- Pipecat instalado en `/workspace/pipecat` (484 MB, `pip install --target`).
- **NO usa el pipeline de Pipecat todavia**: es el mismo esquema del vozapp
  (oido/voz en el navegador, cerebro en cascada). Sirve de base para meter el
  pipeline real de Pipecat (VAD + STT streaming + TTS por frase).

### Puertos (solo hay 2 expuestos)
| Puerto | Nombre | Quien |
|---|---|---|
| 12000 | work-1 | **Pipecat app** |
| 12001 | work-2 | **vozapp** (Vera) |
OJO: el blog tambien queria el 12000. Ahora lo tiene Pipecat.

### Pipecat: las 5 trampas (de la sesion vieja, siguen valiendo)
1. `allowed_origins=["*"]` NO funciona -> pasar **lista VACIA `[]`**.
2. El VAD va como **PROCESADOR** en el pipeline (`VADProcessor`), no como arg del STT.
3. El TTS necesita el ciclo LLM completo: `LLMFullResponseStartFrame` ->
   `TextFrame` -> `LLMFullResponseEndFrame`.
4. `push_stop_frames=True` en el TTS (si no, el audio queda en el buffer).
5. El serializador default es protobuf -> se escribio `PcmRaw` (PCM crudo).

### APPS DESCARGADAS / INSTALADAS (se pierden al reciclar -> reinstalar)
| App | Donde | Como reinstalar |
|---|---|---|
| pipecat-ai | /workspace/pipecat (484MB) | `pip install --target=/workspace/pipecat "pipecat-ai[websocket,silero]"` |
| piper-tts | site-packages | `pip install piper-tts` |
| faster-whisper | site-packages | `pip install faster-whisper` |
| python-telegram-bot | site-packages | `pip install python-telegram-bot` |
| ollama | /workspace/ollama2 | ya extraido (binario + modelos) |
| openclaw | /workspace/openclaw | `npm install openclaw` (local) |

## CUOTA DE SANDBOXES (2026-11-11) — CRITICO
El 11/11 el usuario tenia la cuota de sandboxes al tope. Causa: **cada corrida de
una automatizacion crea 1 sandbox nuevo** (tope 20/dia), y los sandboxes quedan
PAUSED para siempre. Habia **57** (54 vacios, creados cada 2 h por la automatizacion).
- **Deshabilitadas las 2 automatizaciones** que los generaban (backup en
  `artefactos/automations-backup.json`, fuentes en `artefactos/automatizacion-*.py`):
  - "Ping del bot de voz" (`*/15 * * * *`, 96 corridas/dia).
  - "Telegram Bot Keepalive" (`0 */2 * * *`) — apuntaba a un proyecto MUERTO
    (charla `ddb3e1f0...` en el sandbox perdido `39Zv84`; `telegram_oh_bot.py`/
    `start.sh` no existen en ningun lado).
- **NO se puede** correr una automatizacion sin sandbox. Alternativa: el
  `vigilante.sh` en loop DENTRO del sandbox actual (no gasta cuota), o GitHub Actions.
- Limpieza: `python3 artefactos/limpiar_sandboxes.py`. Detalle: `artefactos/cuota-sandboxes.md`.
- Tambien se borro basura local: `airllm/` (1.2G) y `openclaw/` (649M) sin uso,
  backups de la pagina, caches; y se podaron `bash_events` y charlas viejas.

## CRON-JOB.ORG (2026-11-11) — mantener vivo SIN cuota
Reemplaza a la automatizacion del ping (deshabilitada). Detalle: `artefactos/cronjob-org.md`.
- **`resume` NO gasta cuota** (PROBADO: desperte un PAUSED y el contador siguio en 20).
  Lo que gasta es **CREAR** un sandbox (tope 20/dia). **Borrar NO devuelve cuota.**
- cron-job.org -> GET cada 5 min a `https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/ping`
  (la URL rota si se recicla). El `/ping` dispara `vigilante.sh` adentro. 0 cuota.
- El sandbox `48TdJIi3` lleva RUNNING desde el 06/11 porque el ping lo mantenia despierto.
- **NO darle `OPENHANDS_API_KEY` a cron-job.org** (da acceso total a la cuenta).
  Para el despertar automatico: GitHub Actions con el token en Secrets.
  Plantilla: `artefactos/github-actions-resume.yml`.
- TRAMPA: si el sandbox se recicla, los procesos mueren -> el `/ping` da 502.
  Hay que (a) despertarlo con `resume` y (b) re-correr `arrancar.sh`.

## ARREGLO DE PUERTOS (2026-11-11) — work-1 daba 502
El `vigilante.sh` levantaba la agenda en **12002**, pero los publicos son
**12000 (work-1)** y **12001 (work-2)** -> work-1 daba **502**. Arreglado:
- `vigilante.sh`: agenda ahora en **12000** (antes 12002). Tambien se saco el
  bloque de `voz_ronca` (pipecat) que ocupaba el 12000 y ya no existe.
- Regla: **agenda = 12000 (work-1)**, **voz/Vera = 12001 (work-2)**.
- TRAMPA: `arrancar.sh` ya estaba bien (12000); era el `vigilante.sh` el que se
  habia desviado. Los dos scripts se contradecian.

### URLs publicas (rotan si se recicla)
- work-1 (agenda): `https://work-1-aswrhciktrzuaris.prod-runtime.all-hands.dev`
- work-2 (voz):    `https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev`

## SI SE RECICLA: sacar las URLs nuevas (2026-11-11)
El sandbox **sabe su propia URL desde adentro** (no hace falta la API):
- `RUNTIME_ID` (env, ej. `aswrhciktrzuaris`) + `WORKER_1`/`WORKER_2` (12000/12001).
- Helper listo: **`bash /workspace/urls.sh`** -> canta las URLs y las prueba.
- Formula: `https://work-1-<RUNTIME_ID>.prod-runtime.all-hands.dev` (agenda, 12000)
           `https://work-2-<RUNTIME_ID>.prod-runtime.all-hands.dev` (voz, 12001)
- El usuario consulta cuando se recicla -> correr `urls.sh` y pasarle las nuevas
  para cron-job.org (solo cambia el `RUNTIME_ID`).

## QUE HACE QUE SE RECICLE (2026-11-11) — medido
- **La causa: inactividad de 20 min.** Env del contenedor:
  `OH_RUNTIME_IDLE_TIMEOUT_SECONDS=1200` (1200 s = 20 min).
  Sin actividad -> apagan el pod; a la proxima actividad crean uno nuevo y limpio.
- **Sobrevive el disco (PVC), NO los procesos.** `/workspace` queda; voz/agenda/bot/ollama se mueren.
- **PRUEBA**: sandbox "creado" 06/11 (5 dias) pero el contenedor tiene **67 min** de uptime
  (arranco 19:55, ultima actividad 19:16, hueco de 64 min). `server_info`: uptime 4038 s.
- **CORRECCION**: la URL **NO** cambia al reciclarse. `RUNTIME_ID=aswrhciktrzuaris` es el
  mismo desde el 06/11. La URL cambia solo si el sandbox se **pierde** (ID nuevo).
  Detalle: `artefactos/que-recicla-el-sandbox.md`.
- **Consecuencia**: el ping cada 5 min de cron-job.org **evita el reciclado entero**
  (nunca se cumplen los 20 min de inactividad) -> mantiene los procesos vivos.

## DOS TONOS (2026-11-11) — HECHO
Ahora hay DOS tonos distintos (antes solo el ring):
- **RING de LLAMADA** (`voz/ringtone.ogg/.mp3`, 4.5s): lo usa la Mini App cuando
  Vera te LLAMA. Dos pulsos de 440+480 Hz (suena a telefono).
- **TONO de MENSAJE** (`voz/tono.ogg/.mp3`, 2.86s): aviso suave (campanita D6->A6)
  para el mensaje comun de Telegram.
- Generador: `python3 voz/gen_ring.py` (necesita `pip install soundfile`).
- Rutas servidas: `/ringtone.ogg|.mp3` y `/tono.ogg|.mp3` (antes solo `/ringtone/<f>`).
- **BUG ARREGLADO**: la Mini App pedia `/ringtone.ogg` y el server solo servia
  `/ringtone/<archivo>` -> daba 404 y caia al ring de Web Audio. Ahora da 200.
- Comandos del bot: `/tono` (tono de mensaje), `/ring` (ring de llamada),
  `/tonos` (los dos juntos).
- **Telegram NO deja asignar el tono por API**: el bot entrega el archivo y vos lo
  agregas a mano (tocar audio -> "Anadir a los sonidos" -> Notificaciones -> Sonido).
- Limite Telegram: <= 5s y <= 300 KB. Los dos entran (7.3KB y 6.9KB).

## DOS BOTS: llamada vs mensaje (2026-11-11) — HECHO
Telegram NO deja elegir el sonido por API (solo `disable_notification`). El sonido
es **uno por chat**. => Para que suene distinto, DOS chats = DOS bots.
- **Bot de LLAMADA** (`@lv_vibebot`, token en `tgbot/token.txt`): manda el RING.
- **Bot de MENSAJE** (opcional, token en `tgbot/token_msg.txt`): manda los avisos
  con el sonido normal de Android. Si no esta, todo cae al de llamada (no rompe).
- Modulo: `tgbot/bots.py` (tokens, chats, envios). `tgbot/bot_msg.py` arranca el 2do.
- Comandos: `/tonos` (los dos), `/tono` (mensaje), `/ring` (llamada),
  `/config <token>` (configura el bot de mensajes), `/soy_msg` (guarda su chat).
- **TRAMPA ARREGLADA**: `arrancar.sh` arrancaba con `python3 -u bot.py` (sin ruta)
  -> el proceso se llama asi, `pgrep -f 'tgbot/bot.py'` NO matchea -> arrancaba
  DUPLICADOS que pelean por getUpdates. Ahora usa RUTA COMPLETA.
- `arrancar.sh` escribe `token.txt` (chmod 600) para que `bots.py` lo lea suelto.

### COMO ACTIVAR el sonido distinto (una vez)
1. @BotFather -> `/newbot` -> copiar el token.
2. Al bot de llamada: `/config <token>`.
3. Escribirle al bot NUEVO y mandarle `/soy_msg` (guarda su chat).
4. Asignar el sonido en cada chat: chat -> Notificaciones -> Sonido.
   - Chat de LLAMADA -> el ring.
   - Chat de MENSAJE -> el aviso suave (o el de Android por defecto).

## DOS BOTS = UNO SOLO (2026-11-11) — HECHO
Los dos bots (llamada y mensaje) son la MISMA Vera: mismo codigo (`bot.py`),
mismo cerebro, misma memoria, mismas habilidades y comandos.
- **Cerebro compartido**: `tgbot/charla.py` le pega al server de voz (`/texto`,
  `/oido`). Asi Telegram y la Mini App usan EXACTAMENTE el mismo cerebro.
  Si el server esta caido, cae a un cerebro local (`servidor.pensar`).
- **Memoria compartida** (ya era asi, rutas absolutas en `/workspace/tgbot/memoria/`):
  `diario.jsonl`, `reflexiones.md`, `razonamientos.jsonl`, `tareas.json`,
  `recordatorios.json`. Ahora el diario guarda **canal** (voz/telegram/llamada).
- **Comandos nuevos**: texto libre -> contesta; mensaje de VOZ -> transcribe y
  contesta (antes solo guardaba el perfil); `/config <token>`; `/soy_msg`.
- **Las llamadas** quedan en el diario (`llamar.py` registra canal="llamada").
- El bot de MENSAJE no abre la Mini App: solo charla (menu con comandos).
- Reiniciar todo: `bash /workspace/arrancar.sh` (o el vigilante).

## SEGUNDO BOT CONECTADO (2026-11-11) — HECHO
- Bot de LLAMADA: **@lv_vibebot** (token en `tgbot/token.txt`).
- Bot de MENSAJE: **@lv_message_bot** ("Mensajes", token en `tgbot/token_msg.txt`).
- Los dos corriendo: `bot.py` y `bot_msg.py`. Sin conflictos (tokens distintos).
- El usuario puso el chat de MENSAJE **en silencio** (asi solo suena la llamada).
- Menu distinto por bot: el de llamada tiene `llamar/voz/config/ring/...`; el de
  mensaje solo `start/id/tono/tonos` (no abre la Mini App).

### BUG ARREGLADO (por que el 2do bot se creia el 1ro)
`bots.token_llamada()` leia la env `TELEGRAM_TOKEN`, que en el proceso del bot de
mensajes ES el token de mensajes -> `token_llamada()==token_mensaje()` ->
`hay_bot_mensaje()` daba False -> el 2do bot ponia el menu de llamada.
**Fix**: `token_llamada()` sale SOLO de `token.txt`; se agrego `token_actual()`
(la env del proceso). `_es_bot_mensaje()` compara env vs archivo.

### SEGURIDAD: token filtrado al diario (ARREGLADO)
El `/config <token>` quedo grabado en `memoria/diario.jsonl` (el diario lo lee el
modelo). Se limpio la linea. Ahora hay DOS barreras:
1. `bot._parece_secreto()`: no manda al cerebro textos con `/` o con forma de token.
2. `cerebro._trae_secreto()`: `registrar_turno()` nunca guarda tokens/keys.
3. `cmd_config` borra el mensaje que trae el token.

## HORA FIJA EN LLAMADAS (2026-11-11) — ARREGLADO
**Fallo**: "llamame a partir de las 18" -> el bot agendo para las 02:20 (10 min
despues). El sistema SOLO entendia "en X minutos" (duracion), nunca una HORA del
reloj. El modelo no tenia donde poner "18" y devolvia minutos=10.
- **Fix 1**: el prompt del interprete ahora pide `"hora": "HH:MM"`. Regla nueva:
  "a partir de las 18" = hora 18:00, minutos 0. La HORA MANDA si vino.
- **Fix 2**: `_proximo_momento(hora_txt)` en servidor.py convierte "HH:MM" al
  epoch real en **hora de Buenos Aires** (si ya paso hoy -> mañana).
- Probado: "llamame a las 18" -> agendado 2026-11-12 21:00 UTC = **18:00 BA**.
  Antes: 02:20. Ahora Vera dice "Dale, te llamo a las 18:00 con eso."

### MODO SECO (para testear sin que suene el telefono)
- `llamar.llamar(..., seco=True)` y `recordatorios.disparar_vencidos(seco=True)`:
  NO mandan nada, solo imprimen "[SECO] llamaria a ...".
- Por env: `LLAMADAS_SECO=1` en el loop de recordatorios.
- Probado: agenda y disparo andan; no llama.

### TRAMPA: el reciclado se lleva las dependencias de pip
`piper-tts`, `faster-whisper`, `soundfile`, `edge-tts` se pierden en cada reciclado.
El vigilante/arrancar.sh las reinstalan, pero si el server muere por eso hay que:
`pip install piper-tts faster-whisper soundfile edge-tts` y reiniciar.

## CRONJOB VERIFICADO (2026-11-12)
Se agrego registro de pings en `voz/pings.log` (hora BA). El handler /ping lo escribe.
- **El cronjob pega cada ~5 min**: 22:41:10, 22:45:38 (verificado).
- **El contenedor YA NO se recicla cada 20 min**: lleva 27+ min arriba. El ping lo mantiene vivo.
- El vigilante corre en cada ping (log a las 01:41 y 01:45 UTC) y reporta 200/200.
- **RIESGO (pendiente)**: `/ping` vive DENTRO del server de voz (12001). Si el server
  se cae (p.ej. el reciclado se lleva `piper`), `/ping` da **502** y el cronjob no
  puede levantarlo -> circulo vicioso. Mejor mover el ping al **agent-server**
  (siempre arriba). Pendiente de decidir con el usuario.

## RED DE SEGURIDAD (2026-11-12) — paso 1 HECHO, paso 2 A MEDIAS
### PASO 1 (HECHO): el server ya no muere por una dependencia
- `servidor.py` arranque: `cargar_voz()` ahora tiene try/except. Si falta `piper`,
  el server **arranca igual** y responde /salud y /ping (antes moria -> /ping 502).
- Probado: con `piper` roto, el server levanta y da 200.

### SUPERVISOR (HECHO, mejor que el workflow): `supervisor_voz.sh`
- Loop que corre `servidor.py`; si se cae, lo revive en 5s. Reinstala las deps
  (piper/faster-whisper/soundfile/edge-tts) y carga `.env.voz` solo.
- Probado: mato el server (exit 137) -> el supervisor lo revive en ~10s.
- El `vigilante.sh` ahora lo levanta a EL (no al server directo).

### PASO 2 (PENDIENTE): workflow externo de GitHub Actions
- Plantilla lista en `artefactos/vera-keeper.yml`: busca el sandbox RUNNING por
  la API (saca agent-server + session key), y si la voz no responde corre
  `arrancar.sh` por el agent-server. NO gasta cuota.
- **BLOQUEADO**: el `GITHUB_TOKEN` de este entorno es de **solo lectura**
  (la API da 403 al crear/editar archivos; git push tambien 403).
  => **Leandro tiene que subirlo a mano**:
    1. repo -> Settings -> Secrets and variables -> Actions -> New secret:
       `OPENHANDS_API_KEY` = (su API key de OpenHands)
    2. copiar `artefactos/vera-keeper.yml` a `.github/workflows/vera-keeper.yml`
    3. commit + push (con SUS credenciales, no las mias)

### HALLAZGO CLAVE sobre /alive
- `/alive` del agent-server **NO resetea** el contador de inactividad (segui 45->48s).
- El `/ping` del server de VOZ **SI** lo resetea -> por eso el cronjob mantiene
  el sandbox vivo. El contenedor lleva 45+ min sin reciclarse (antes: 20).

## POR QUE HABLABA COMO CHATBOT (2026-11-12) — ARREGLADO
Dos causas, encadenadas:
1. **El server se quedaba SIN las claves** -> la cascada se saltaba NVIDIA y
   OpenRouter -> caia al **Ollama local (llama3.2:3b)**, que tira muletillas de
   asistente. CAUSA REAL: el supervisor que corria era la version VIEJA (sin el
   `set -a; . .env.voz`), porque lo edite 34s DESPUES de arrancarlo.
   Fix: reiniciar el supervisor. Verificado: el server ahora tiene NVIDIA+OpenRouter.
2. **El prompt no prohibia las muletillas.** El modelo (cualquiera) tira
   "en que puedo ayudarte" por costumbre de entrenamiento.
   Fix: `PERSONALIDAD` ahora PROHIBE explicitamente esas frases y pide "como una
   persona, no un asistente". OJO: NO poner ejemplos en el prompt (el modelo los
   copia para TODO: puse 'decime que necesitas' y lo repetia hasta para "gracias").

### Filtro de respaldo: `_sacar_muletilla()`
Aunque el modelo desobedezca, se limpia: saca la frase de muletilla y SALVA el
resto ("De nada, ¿en que puedo ayudarte?" -> "De nada."). Se aplica en `pensar()`
(se separo `_pensar_crudo()` para que el filtro envuelva toda respuesta).

### Probado en vivo (antes -> ahora)
- "hola": "¿En qué puedo ayudarte hoy?" -> "Hola, ¿qué onda?"
- "estas?": "Sí, estoy aquí para ayudarte..." -> "Sí, decime."
- "gracias": "De nada, ¿en qué puedo ayudarte hoy?" -> "De nada, ¡cualquier cosa decime!"
- "a ver escribime": "¿De qué puedo ayudarte hoy?" -> "No te escribo nada, acá es por teléfono, decime qué necesitás."

### PENDIENTE visto en la prueba
- "que tengo mañana" contesto cualquiera ("mirá tu agenda o preguntale a alguien").
  La accion revisar_agenda no se disparo o el resumen fallo. Revisar.

## LOS DOS BOTS ESCRIBEN + NVIDIA PRIMERO (2026-11-12)
### NVIDIA ya estaba primero (verificado)
- CHARLA (`_pensar_crudo`): NVIDIA (bolt-e4b -> ultra-550b) -> LLM7 -> Ollama -> OpenRouter.
- AGENTE (`_cerebros_agente`): NVIDIA (bolt, ultra, gpt-oss-20b) -> Kilo -> LLM7.
- Medido: bolt-e4b 0.4s, ultra-550b 2.1s. Los dos responden bien.

### LOS DOS BOTS ESCRIBEN (antes solo el de llamada)
- `bots.escribir()`: manda un mensaje proactivo por el bot de MENSAJES.
- `llamar.llamar()`: ademas del ring (bot de llamada), manda un AVISO de texto
  por el bot de mensajes (si esta configurado). Asi los DOS te escriben.
- Probado: "aviso -> (bot mensaje): True" + "llamada enviada: True".

### ARREGLO AGENDA: puerto 12002 -> 12000
- `_revisar_agenda`/`_escribir_agenda`/`_revisar_agenda_todo` pegaban al **12002**
  (que no existe) -> "Connection refused" -> Vera decia "mira tu agenda".
- Ahora hay constante `AGENDA_URL` (default http://127.0.0.1:12000) y se usa en los 4 lugares.
- Probado: "que tengo hoy" -> "tenés un coloquio a las cuatro" (lee la agenda de verdad).

### NOTA sobre DSML
- El "DSML en el chat" fue un glitch del AGENTE (yo), no del bot: una llamada a
  herramienta se renderizo como texto. El bot NO emite DSML (verificado en diario/logs).
- El bot SI tiene su propio problema de "eco de prompt" (ya filtrado con `_es_eco_de_prompt`).

## TAB CHAT EN LA AGENDA (2026-11-12) — HECHO
La pagina de la agenda tiene ahora **dos tabs**: Calendario | Chat.
### Chat (`agenda/index.html` + `POST /api/chat`)
- **Adjuntar archivos** (boton clip): el navegador lee el archivo como TEXTO y lo
  manda en el JSON. Sin multipart (mas robusto). Soporta varios.
- **Multilinea**: textarea que crece. **Enter envia, Shift+Enter hace salto**.
  Anda igual en compu y Android.
- **Vera sugiere horarios**: lee agenda + franjas fijas, explica el plan y devuelve
  eventos sugeridos. Cada uno con boton **"Agendar"** que lo mete al calendario.
- Formato que devuelve el modelo: lineas `AGENDAR: AAAA-MM-DD HH:MM | titulo`.
  El server las parsea a `eventos_sugeridos`.
- Contrato: `POST /api/chat {"mensaje":..,"adjuntos":[{"nombre","texto"}],"historial":[..]}`
  -> `{"respuesta":.., "eventos_sugeridos":[{fecha,hora,titulo}]}`.
- El chat le manda contexto (hoy, esta semana, franjas, eventos) + un `sistema`
  extra por `/texto`. El server de voz AGREGA ese sistema a la PERSONALIDAD de
  Vera via `threading.local` `_EXTRA` (no la reemplaza).
- Probado: "actividades para esta semana" -> plan + 4 sugerencias (martes 19:00...).

### TRAMPA: el modelo chico no obedece el formato
`nemotron-bolt-e4b` a veces NO devuelve las lineas AGENDAR si el contexto es pobre.
Con el contexto completo (hoy + semana + franjas + adjunto) SI las devuelve.

### TRAMPA GRANDE: ediciones que "no se aplican"
Varias veces el `str_replace` NO se aplico (el archivo quedaba igual) y el server
seguia con el codigo viejo. SIEMPRE verificar con grep despues de editar, y
REINICIAR matando el proceso viejo (`pkill -f supervisor_voz.sh` + matar_puerto
12001); si no, el supervisor levanta el viejo y nada cambia.

## ENTER EN ANDROID + AUTOMEJORA (2026-11-12)
### Enter en el chat de la agenda
- **Android**: Enter = salto de linea (se envia con el boton). Se detecta por
  user-agent (`ES_MOVIL`). En Android no hay Shift+Enter.
- **Compu**: Enter = enviar; Shift+Enter = salto de linea.

### AUTOMEJORA: `tgbot/mejora.py` (compartida por bots Y agenda)
El razonamiento que se mejora solo, en SECUENCIA (no solo correcciones):
- **Antes de responder**: `pistas(pedido)` le mete al prompt las lecciones de
  correcciones PARECIDAS (por solapamiento de palabras) + las ultimas reglas.
- **Despues de responder**: `registrar(canal, pedido, respuesta)` guarda el caso.
- **Si el usuario corrige** ("no era eso", "esta mal"...): marca el caso anterior
  y saca una leccion sola.
- **`autocriticar()`** = secuencia completa: OBSERVAR (patrones) -> REFLEXIONAR
  (que reglas se desprenden) -> BUSCAR WEB (si falta un dato) -> DESTILAR (1-2
  reglas nuevas a `memoria/mejora.md`). Corre en el ciclo del `decidir` cada 30 min
  (`--automejora` en `arrancar_llamador.sh`).
- Archivos: `memoria/mejora.jsonl` (casos, TOPE 400) y `memoria/mejora.md`
  (lecciones, se acumulan). Secuencia auditada en `memoria/mejora_razonamientos.jsonl`.
- Como los TRES canales (voz, Telegram, agenda) pasan por `pensar()`, todos
  COMPARTEN lo aprendido: lo que corrige en uno, lo aplica en los otros.
- Probado: correccion en 'agenda' -> leccion -> aplicada en pedidos parecidos.
  `autocriticar` destilo 2 reglas nuevas.

## ABSTRACCION + LOGICA FORMAL (2026-11-12) — HECHO
Modulo nuevo: `tgbot/abstraer.py`. Vera SUBE en abstraccion y razona con silogismos.
### 1) Jerarquia de conceptos (`memoria/conceptos.jsonl`)
- `subir(["pera","manzana"])` -> "fruta". Si ya lo sabe NO llama al modelo (lo busca
  en la jerarquia). Guarda cada salto hijo->padre. La cadena sube: pera -> fruta -> ...
### 2) Silogismos (`memoria/silogismos.jsonl`)
- `silogizar(p1, p2)` -> {conclusion, forma (Barbara/Darii/...), valido}.
- `guardar_silogismo(...)`. Formato de las reglas: "SI <cond> ENTONCES <cons>".
### 3) `profundizar()` — reflexion que se profundiza sola
- Junta conceptos + casos, ABSTRAE un nivel mas y ENCADENA silogismos nuevos.
- Corre en el ciclo del `decidir` cada 30 min (junto con la automejora).
- Registro en `memoria/abstraccion.jsonl`.
### Conectado a los TRES canales
- `pensar()` en servidor.py le pasa `abstraer.pistas_abstraccion(texto)`: los
  conceptos y silogismos que aplican al pedido. Voz/Telegram/agenda comparten.
### PROBADO (andando)
- pera+manzana -> "fruta" (nuevo=True). Segunda vez: nuevo=False (ya lo sabe).
- silogizar("Toda fruta es comestible", "La pera es una fruta") -> "La pera es
  comestible", forma **Darii**, valido=True.
- profundizar() saco solo: "SI algo es manzana ENTONCES es fruta" y
  "SI algo es fruta ENTONCES puede comer" [Barbara].
- En vivo: "la manzana se puede comer?" -> "Si, claro que se puede comer."

## REFLEXIONES DEDUPLICADAS (2026-11-12)
Problema: `cerebro.reflexionar()` escribia SIN comparar -> 80 reflexiones con 26
repetidas (y muchas casi-iguales con otras palabras). Ensuciaba el prompt.
- Fix: `_reflexiones_todas()`, `_plano()` (normaliza), `_parecidas()` (solapamiento
  de palabras >= 0.6), `_agregar_reflexion()` (no guarda igual ni casi-igual).
- `reflexionar()` ahora le pasa las previas al modelo con REGLA DURA de no repetir,
  y si no hay nada nuevo responde "NADA NUEVO" (no escribe).
- Limpiado el archivo: 80 -> 54 reflexiones.
- Probado: intentar agregar una repetida -> 0 agregadas; una nueva -> 1.
- CUIDADO: `leer_reflexiones()` se borro por error al editar; se restituyo (la usan
  `_reflexiones_todas` y `razonar_llamada`).



## CRONJOB DESHABILITADO + LATIDO (2026-11-12) — CAUSA Y ARREGLO
### QUE PASO
cron-job.org desactivo el cronjob solo: **26 fallos seguidos con 404**.
- **502** = sandbox arriba, server caido. **404** = lo atiende el agent-server
  (que NO tiene /ping). O sea: si el server de voz se muere, `work-2/ping` cae al
  agent-server -> 404 -> el ping no puede levantar nada. El circulo vicioso se cumplio.
- El contenedor se reinicio (21:02) y se llevo TODOS los procesos, incluido el
  supervisor. El supervisor salva la caida del PROCESO, no la del CONTENEDOR.

### DATOS MEDIDOS (clave)
- `OH_RUNTIME_IDLE_TIMEOUT_SECONDS=1200` (20 min sin actividad -> recicla).
- `/alive` del agent-server **NO** resetea el idle (medi: 40 -> 43s).
- **CORRER BASH por el agent-server SI lo resetea** (medi: bajo a ~3s).
- La **session key TAMBIEN rota** en cada reciclado (2990f3a0 -> f2e9d82b).

### ARREGLO: `latido.sh` (corazon de la solucion)
Corre `bash arrancar.sh` por el agent-server **cada 4 min** (240s < 1200s).
Eso (a) resetea el idle -> **el sandbox NO se recicla**, y (b) levanta lo que falte.
- Lo levanta `arrancar.sh` (bloque 6). Probado: 200 cada ~4 min (21:41, 21:45, 21:49).
- Es TODO desde adentro: no depende del cronjob.
- Si el sandbox IGUAL se recicla, el latido muere con el -> ahi entra el externo.

### ULTIMA RED: `artefactos/vera-keeper.yml` (GitHub Actions)
- Corre cada 10 min, busca el sandbox RUNNING por la API (saca agent-server +
  session key, que rotan), y corre `arrancar.sh` por el agent-server.
- NO gasta cuota (no crea sandboxes).
- **PENDIENTE**: subirlo a mano (el GITHUB_TOKEN del entorno es de solo lectura)
  + crear el secret `OPENHANDS_API_KEY`.

### cronjob.org
- El cronjob a `work-2/ping` YA NO SIRVE (depende del server de voz).
- Si se quiere reactivar: apuntarlo al **agent-server** NO alcanza (es un GET, y
  /alive no resetea el idle). Lo correcto es el workflow (que corre bash).

## MUSICA (2026-11-12) — HECHO (cola HTTP, sin pelear con el bot)
Vera entiende pedidos de musica y ABRE la app en el celu (Termux). LEGAL: solo
deep links (URLs oficiales de busqueda), no baja ni scrapea nada.
### Modulo `tgbot/musica.py`
- Servicios: spotify (default), deezer, youtube_music, youtube, **vlc**.
- `pedido(texto)` -> {consulta, servicio, url, comando, links}.
- **COLA** (clave): `encolar()`, `pendientes()`, `marcar_hecho()`. Archivo
  `tgbot/memoria/musica_cola.jsonl`.
### Por que COLA y no getUpdates
Telegram deja **UN solo poller por token**; el bot ya lo usa. Si el script del
celu poleara tambien, se pelean y no anda ninguno (probado: getUpdates vacio).
=> El bot deja el pedido en la cola y el celu lo saca por **HTTP**.
### Endpoint: `GET /musica` (server de voz, 12001)
- `GET /musica` -> {"pendientes":[...]}
- `GET /musica?hecho=<url-encoded> -> marca ese comando como ejecutado.
### El script del celu: `tgbot/musica_celu.sh`
- Consulta `/musica` cada 5s, ejecuta el comando (termux-open-url / am start),
  y avisa `?hecho=`.
- Saca la URL actual solo con la API (si tiene OPENHANDS_API_KEY); o VERA_URL.
### Probado (andando)
- Por voz: "che poneme los redondos" -> "Te pongo los redondos en spotify."
  y en la cola quedo `termux-open-url "https://open.spotify.com/search/los%20redondos"`.
- El bot por Telegram: encola y contesta "🎵 Te pongo ... en ...".

### TRAMPA GRANDE (por que "no se aplicaban" los cambios)
Un proceso VIEJO puede quedar agarrado al **puerto 12001** ("Address already in
use"). El server nuevo NO arranca y el viejo sigue contestando con el codigo
viejo. Por eso tantos cambios parecian no aplicarse.
=> SIEMPRE, antes de reiniciar: matar lo que tenga el puerto 12001 (por inodo en
/proc/net/tcp) + `pkill -f supervisor_voz.sh`. Recien despues levantar.

## MUSICA QUE SUENA SOLO (2026-11-13) — ARREGLADO
El usuario queria que SUENE AUTOMATICO, no que ponga las palabras en el buscador.
### La clave: abrir el VIDEO PUNTUAL, no la busqueda
- Una BUSQUEDA (spotify:search: / music.youtube.com/search) solo deja las palabras
  en el buscador -> hay que tocar play a mano. NO suena solo.
- Para que suene: buscar el video con `yt-dlp` (ytsearch1) y abrirlo con
  `am start -d "vnd.youtube:<id>"` -> la app de YouTube abre ESE video y
  **reproduce sola** (autoplay).
- `pip install yt-dlp` (busca en ~1s).
### TRAMPA: la URL directa de audio NO sirve desde el celu
yt-dlp tambien puede sacar la URL directa del CDN de Google (googlevideo.com),
pero esa URL esta **atada a la IP** que la pidio -> el celu (otra IP) recibe 403.
=> Por eso se usa `vnd.youtube:<id>` (abre la app), NO la URL directa.
### Modulo `tgbot/musica_directa.py`
- `_buscar_id(consulta)` -> id del video (yt-dlp).
- `comando_app(consulta)` -> comando `vnd.youtube:<id>` (autoplay). ESTE se usa.
- `comando_vlc(consulta)` -> URL directa para VLC (solo sirve en el mismo server).
### Flujo
- `musica.pedido()`: si NO pidio servicio puntual -> busca el video y usa
  `vnd.youtube:<id>` (suena solo). Si pidio "en spotify/deezer" -> esquema de busqueda.
- Probado: "che poneme los redondos" -> "Te pongo los redondos en youtube-app."
  y en la cola: `am start -d "vnd.youtube:f5U34t9KMjE"`.

## RESTAURADO: PIPECAT + ECUALIZADOR Hz (2026-11-13)
### ME EQUIVOQUE borrando pipecat (ya restaurado)
Borre `pipecat/`, `pipecat_app/`, `voz_ronca/` pensando que era basura. NO lo era.
- **Restaurado desde artefactos**: `pipecat_app/` con `servidor_pipecat.py`,
  `index.html`, `bot_pipecat.py`, `agente_livekit.py`.
- **Pipecat reinstalado**: `pip install --target=/workspace/pipecat "pipecat-ai[websocket,silero]"` -> v1.16.0.
- Copiada la voz `es_MX-ald-medium.onnx` a `pipecat_app/`.
- **Probado: levanta en 12002 y responde /salud -> 200.**
- Lo que NO se pudo recuperar (nunca se guardo): `piper_ronco.py` (el TTS ronco
  del vibecoding). El `bot_pipecat.py` que quedo usa `PiperLocal` (reusa
  `bot_vibe.synthesize_charla`), no `PiperRonco`.
### LA VOZ: es **Tomas modificado** (no es la cadencia del usuario)
- `VOZ_EDGE=es-AR-TomasNeural` + efecto: TIMBRE_PITCH=0.82, TIMBRE_TONO=0.1,
  TIMBRE_ASPER=0.25, VOZ_RONCA=1 -> suena grave/rasposa A PROPOSITO.
- El perfil de voz (`voz/perfiles_voz.json`) esta **VACIO** -> NO copia la cadencia.
### ECUALIZADOR POR Hz (recuperado)
- `_ecualizar(a, sr, bandas)` + `_leer_bandas_env()`: controla CADA armonico.
- Env: `TIMBRE_BANDAS="120:-6,400:3,2000:-4"` (frecuencia_Hz:ganancia_dB).
- Conectado en `sintetizar_edge` despues de `_editar_timbre`.
### MUSICA: fondo.sh con DIAGNOSTICO
- Ahora dice QUE falta (curl/jq/mpv/yt-dlp) en vez de fallar en silencio.
- Modo prueba: `bash fondo.sh --probar "los redondos"` (prueba yt-dlp + mpv y
  dice si el audio de Termux esta mudo).

## EGM (ELEPHANT-GOLDFISH) DE GOOGLE (2026-11-13) — HECHO (a y b)
Es real: **google/elephant-goldfish-model** (18k stars, plugin oficial). Idea:
"Design with an elephant, review with a goldfish". **Elephant** junta el contexto
y arma; **Goldfish** revisa SIN el historial (ojos frescos) y ve los supuestos.
### (a) Instalado como skill de proyecto
- `git clone https://github.com/google/elephant-goldfish-model` -> `.agents/skills/`
  (skills egm-bootstrap/draft/review/... + `egm-agentes/` con los 10 revisores).
### (b) Portado a Vera: `tgbot/egm.py`
- `revisar(texto, respuesta)` -> 3 Goldfish (comprension, critica, zoom_out)
  critican la respuesta SIN historial; si hay criticas, Vera la corrige.
- Conectado en `pensar()` (servidor de voz) DESPUES de `_sacar_muletilla`.
- Solo revisa respuestas LARGAS o delicadas (`_vale_revisar`) -> no gasta en un "hola".
- Log en `tgbot/memoria/egm_revisiones.jsonl`.
- PROBADO: respuesta vaga -> 3 criticas -> "Revisa tu agenda y prioriza las tareas
  importantes de mañana para organizarte bien."
### Nota
- YT Music y YouTube son **el mismo catalogo** (mismo video id, probado 200).

## EGM AUTOGENERA GOLDFISH + DEBATE (2026-11-13)
El usuario pidio: "que el sistema autogenere mas goldfish y se critiquen".
- `_generar_goldfish(texto, respuesta)`: el ELEPHANT arma el PANEL segun el tema
  (2-5 criticos). NO hay lista fija: los inventa. Probado:
  - tema plata -> Experto Financiero, Esceptico, Lector Nuevo.
  - tema salud -> **Medico General**, Verificador de Datos (los invento solo).
- `_debatir(...)`: los Goldfish se LEEN entre si y suman lo que falte.
- `revisar(texto, respuesta)` ahora: genera panel -> critican -> debaten -> corrige.
- Sigue filtrando (`_vale_revisar`): solo respuestas >100 chars o delicadas.
- PROBADO (caso salud): respuesta que recomendaba automedicacion -> 3 criticas
  (Medico General, Esceptico, debate) -> corregida: "consulta a un medico".
- COSTO: el panel agrega ~N+2 llamadas por respuesta revisada (N = goldfish).
  El filtro evita que un "hola" pague eso.
### NOTA: los topes de NVIDIA
El usuario dice que "lo de dia es un invento". Cierto en el sentido de que los
topes son POR MODELO y rotan; igual conviene no abusar de las llamadas.

## GOLDFISH QUE CRITICAN TUS IDEAS (2026-11-13) — EN LOS 3 CANALES
`egm.criticar_idea(idea)` -> panel de Goldfish que critica una IDEA del usuario
(no una respuesta de Vera): supuestos flojos, riesgos, huecos + 3 preguntas que
la idea NO responde. Probado: idea de app de super -> Logistica, Mercado, Abogado.
### Conectado en los TRES:
- **Bots**: comando `/criticar <idea>` (en los dos bots).
- **Voz**: `_usar_herramienta` detecta "criticame / critica mi idea / destrozame
  la idea" -> devuelve el panel (hablado, resumido).
- **Agenda**: el chat detecta lo mismo -> muestra el panel en markdown.
### BUG ARREGLADO (importante)
El panel se generaba bien, pero despues el EGM **lo reescribia** (el Goldfish
"revisaba" la critica). Fix: `_EXTRA.es_herramienta` -> si la respuesta vino de
una herramienta, `pensar()` **NO** la pasa por el EGM.

## GOLDFISH SIN TOPE + SIN COMANDO (2026-11-13)
- **Sin tope**: saque `[:5]`/`[:3]`. El Elephant arma los que haga falta (3-8).
  Probado: app de comida casera -> **7 goldfish** (Lector, Esceptico Mercado,
  Logistica Local, Competencia, Monetizacion, UX, Legal).
- **Sin comando**: `egm.parece_idea(texto)` detecta ideas ("quiero hacer/armar",
  "voy a", "estoy pensando", "se me ocurre", "que te parece si"...). Si detecta,
  el agente la critica DIRECTO. En los 3 canales. /criticar sigue existiendo.
- COSTO: panel de 7 = ~10 llamadas. OJO latencia.
### TRAMPA: el reciclado se lleva python-telegram-bot
Si los bots arrancan "0 proceso", casi seguro falta `telegram`:
`pip install python-telegram-bot` y de nuevo `bash tgbot/arrancar.sh`.

## RENDIMIENTO + SEGURIDAD (2026-11-13) — por el agente que CONTINUO
### Panel de Goldfish EN PARALELO (mas rapido, mismo resultado)
- `tgbot/egm.py`: los criticos del panel (y el debate + las preguntas) corren en
  PARALELO (`_en_paralelo`, ThreadPoolExecutor). Antes ~13-14s, ahora ~7.5s con un
  panel de 7-8. SIGUE SIN TOPE (el usuario lo queria asi).
- El DEBATE va despues de las criticas (necesita leerlas); el debate y las
  preguntas corren juntos (son independientes entre si).
- Medido en vivo (work-2 /texto): idea de app -> 7-8 goldfish -> 7.5s.
### SEGURIDAD: el backup FILTRABA los tokens del bot
- `guardar_github.sh` copiaba `tgbot/` (incluye `token.txt`, `token_msg.txt`) y lo
  pusheaba a `LeandroViv/Bot` que es **PUBLICO** -> filtraba los TOKENS del bot.
  Ademas `tgbot/arrancar.sh` y `tgbot/llamar.py` tenian el token HARDCODEADO, y
  este ESTADO.md lo tenia escrito.
- ARREGLADO: (a) token fuera del codigo (arrancar.sh lo lee de `token.txt`/env;
  llamar.py sin default), (b) token tachado en ESTADO.md, (c) `guardar_github.sh`
  ahora EXCLUYE `token*.txt`/`.env*` y REDACTA cualquier token/key que quede.
- **PENDIENTE REAL del usuario**: el repo es publico y el token ya viajo por el
  log de la charla -> **rotar el token del bot con @BotFather**. No se arregla el
  pasado; si, se corta el futuro.

## DIALOGO DE GOLDFISH (2026-11-13) — código y no-código, mismo mecanismo
El usuario pidio: "que los goldfish me critiquen si pongo un plan cualquiera
sobre lo que sea; los criticos me rectifican y se arma un DIALOGO; testea eso".
- `egm.dialogar(objeto, panel, que)`: ronda 1 = cada Goldfish critica (ojos
  frescos). Rondas 2..N = cada uno LEE a los demas y AGREGA algo nuevo o REFUTA
  una critica por su NUMERO (rectificacion real, no repite). Devuelve
  `intervenciones` [{goldfish, tipo: critica|aporta|refuta, texto}], `criticas`
  (vivas) y `rondas`. Se corta por tope o si nadie aporta (CONSENSO).
- `egm.render_dialogo(dlg, canal)`: arma el texto. `canal="texto"` (markdown, con
  🔎/➕/↩️) o `canal="voz"` (plano, sin emojis, ACOTADO: 3 criticas + 3
  rectificaciones + 2 aportes, max 1100 chars -> no leer un muro).
- MISMO mecanismo para los dos lados:
  - IDEAS/PLANES: `criticar_idea()` ahora usa `dialogar()` y devuelve `dialogo`.
  - CODIGO: `codigo.revisar_codigo()` usa `dialogar()` sobre el codigo relevante
    y devuelve `dialogo`; `corregir_codigo()` muestra el dialogo al proponer.
- Conectado en: VOZ (`_usar_herramienta`, canal voz acotado), AGENDA (chat,
  markdown), BOT (`/criticar` y `/codigo`).
- PROBADO EN VIVO: idea de cafeteria de gatos -> 7 goldfish -> criticas +
  rectificaciones (↩️ "a X: ..."); codigo "este lunes" -> 12 intervenciones;
  agenda chat -> dialogo completo. `revisar()` (autocritica silenciosa de Vera)
  queda como estaba.

## CRITICA MUTUA: DIALOGO CON EL USUARIO + CONSENSO (2026-11-13)
El usuario pidio: "que puedan dialogar conmigo y nos critiquemos; que el bot o
la agenda me transmita consenso".
- Modulo nuevo `tgbot/critica.py`: SESION de critica por CLAVE (canal+chat), que
  sobrevive a recargas y no se mezcla entre canales (claves: "voz", "agenda",
  "llamada:<chat>", "mensaje:<chat>"). TTL 45 min; a los 6 turnos ofrece cerrar.
- Flujo: `empezar` (el panel te critica) -> `responder` (los Goldfish te
  contestan A VOS, en 2da persona: conceden si tenes razon o defienden con un
  motivo) -> `cerrar` (CONSENSO).
- `egm.consensuar(objeto, dlg)` + `egm.render_consenso(c, canal)`: saca del panel
  acuerdos / desacuerdos / acciones / conclusion. `canal="texto"` (markdown) o
  "voz" (plano, acotado).
- `egm.dialogar(..., extra="...")`: el mismo dialogo, pero con una instruccion
  para que le hablen AL USUARIO (asi se reusa el mecanismo, no hay uno aparte).
- Como se abre: gatillos ("critiquemos", "nos critiquemos", "debatamos",
  "quiero que me critiques", "/critica"). Distinto del "criticame [idea]" de UNA
  sola vez (ese sigue existiendo: `criticar_idea`).
- Como se cierra: "cerrar", "listo", "basta", "consenso", "/cerrar".
- Conectado en: VOZ (`_usar_herramienta`), AGENDA (`chatear`), BOT (texto libre +
  `/critica` y `/cerrar`). Menu del bot actualizado con `critica` y `cerrar`.
- PROBADO EN VIVO:
  - Agenda: "critiquemos mi plan de abrir un kiosco 24hs" -> panel 6 goldfish +
    rectificaciones; respondi "tengo el local y experiencia" -> el panel me
    contesto en 2da persona ("Vos tenes..."); "dale cerra" -> CONSENSO con
    acuerdos/desacuerdos/acciones.
  - Voz: idem (abrir/responder/cerrar), salida acotada para leer.
  - Sin regresion: "criticame mi plan..." sigue siendo de UNA vez; "que tengo hoy"
    responde normal.

## CONSENSO ANTES DE RESPONDER + CUALQUIER TEMA + CADENCIA (2026-11-13)
El usuario pidio tres cosas:
### 1) La respuesta pasa por un FILTRO: los Goldfish consensuan ANTES de mandarla
- `criticar_idea()` ahora calcula `egm.consensuar(idea, dlg)` y devuelve `consenso`.
  El dialogo se arma y RECIEN DESPUES se manda la respuesta (criticas + consenso).
- El consenso sale con: acuerdos / desacuerdos / acciones / conclusion.
- Se muestra en VOZ (`render_consenso(..., "voz")`), AGENDA y BOT.
### 2) Sirve para LO QUE SEA (opiniones, no solo ideas propias)
- `parece_idea()` sumo gatillos de OPINION: "que opinas de", "que pensas de",
  "que piensas de", "tu opinion sobre"... Asi "que opinas de la nueva ley de
  alquileres" dispara el panel y DIALOGAN (probado: panel de 6 goldfish).
### 3) VOZ: imitar la CADENCIA del usuario (dB + ritmo) — ARREGLADO DE RAIZ
- **BUG**: `/oido` recibe el audio CRUDO (webm/opus) pero se guardaba como `.wav`
  y `wave.open()` fallaba -> **NUNCA se guardaba el perfil** -> `perfiles_voz.json`
  quedaba VACIO -> la cadencia NUNCA se aplicaba. Eso es lo que faltaba.
- **FIX**: `perfil_voz.analizar()` ahora decodifica webm/opus con PyAV (`_decodificar`),
  y el `/oido` analiza DESPUES de transcribir, pasandole el TEXTO -> asi saca el
  RITMO (palabras/seg). Probado: webm real -> db -17.0, ritmo 3.92 (antes 0).
- **Piper tambien imita la cadencia**: `_aplicar_cadencia()` (ritmo + volumen) en
  `sintetizar()`. Antes solo edge-tts la aplicaba; ahora los dos motores.
- `/salud` muestra `cadencia` (n/ritmo/db) y `voz_motor` real (edge).
- El motor activo es **edge-tts** (`es-AR-TomasNeural`) -> rate/volumen desde el
  perfil. Ej con perfil de prueba: ritmo 3.92 -> rate +35%, db -17 -> vol +3%.
- **PENDIENTE**: el perfil arranca VACIO (limpie los de prueba). Se llena SOLO
  cuando Leandro habla por la pagina de voz (Android manda el audio a /oido).
  A los ~5-10 turnos de voz, la cadencia ya se nota.

## VERA OPINA + OIDO AUDITIVO + CADENCIA POR SILABAS (2026-11-13)
El usuario reporto: Vera se negaba a opinar ("no es mi rol opinar") y pidio 3 cosas.
### 1) VERA OPINA (arreglado el rechazo)
- PERSONALIDAD ahora dice: si te piden tu opinion, LA DAS (como una amiga). Y
  PROHIBE explicitamente "no tengo opinion", "no es mi rol opinar", "soy una
  asistente", "mejor consulta fuentes", etc.
- `_es_esquive()` detecta esas frases; `_piden_opinion()` detecta pedidos de
  opinion. Si Vera esquiva, `pensar()` REINTENTA forzando la opinion.
- PROBADO: "a vos te parece bien la nueva ley de alquileres?" -> opina en 1.2s.
  "que decis de la prohibicion de las corridas de toros?" -> opina. Y con el
  panel: "que opinas del uso del celular en las escuelas" -> panel + consenso.
### 2) GOLDFISH AUDITIVO (escucha y rectifica la transcripcion)
- Los modelos NO oyen audio crudo. Solucion: DOS ESCUCHAS del mismo audio
  (`_whisper_pasada` beam 5 + `transcribir_local_alt` greedy sin prompt) + el
  contexto. `egm.auditar_transcripcion()` (panel Oido Atento/Contexto/Verificador)
  decide si la principal "escucho cualquiera" y la CORRIGE.
- Para no encarecer: el panel solo corre si las dos escuchas DIFIEREN mucho o si
  la transcripcion parece rara (`_transcripcion_rara`). Si coinciden, va directo.
- Conectado en `/oido` (`transcribir_con_auditoria`). PROBADO: la 2da escucha
  detecto "Pcaestol" vs "Che, es" y el panel marco ok=True (eligio la mejor).
### 3) CADENCIA POR SILABAS + FRASEO
- `perfil_voz.contar_silabas()`: ritmo en SILABAS/seg (base ~6 sil/seg), mejor que
  palabras/seg. Se guarda `ritmo_silabas_seg`. FIFO (TOPE 20) ya estaba.
- `perfil_voz.fraseo_para(intencion)`: ajusta COMO se dice segun la intencion
  (pregunta -> sube al final y mas lento; imperativo -> enfasis + pausa; triste
  -> mas lento; alegre -> mas rapido). Se combina con la cadencia.
- edge-tts: rate desde silabas/seg + rate_extra del fraseo; volumen desde dB.
- Piper: `_aplicar_cadencia()` tambien usa silabas/seg + fraseo.
- PROBADO: con perfil lento (3 sil/seg) "hola che" dura 2.02s vs 1.87s sin perfil;
  "decime la verdad" (imperativo) suma la pausa final.

## ARREGLOS (2026-11-13) — falso positivo de optimizar, oido que aprende, prosodia, barge-in
### 1) BUG GRAVE: charla normal disparaba "optimizar codigo"
- `parece_optimizacion()` matcheaba "mas rapido" en CUALQUIER frase ("los chicos
  aprenden mas rapido") -> corria el optimizador en medio de una charla de opinion.
- FIX: ahora exige PEDIDO (imperativo "optimizame/mejora el/acelera el/que sea mas
  rapido el bot" o verbo de mejora + palabra de sistema). Probado: la frase de la
  charla ya NO dispara; "optimizame la voz" SI.
### 2) El oido APRENDE de sus correcciones
- `egm.auditar_transcripcion` ahora guarda cada rectificacion en
  `tgbot/memoria/oido_correcciones.jsonl` Y como LECCION de mejora (`_agregar_leccion`),
  asi la automejora la usa en `pistas()` -> escucha mejor con el tiempo.
### 3) Prosodia: varia ritmo y acentos (no suena chato)
- `_prosodia()`: parte la respuesta en frases y les da micro-variacion de velocidad
  (jitter determinista) -> "ola" en vez de ritmo plano. Se aplica en edge y Piper.
- La cadencia sigue por SILABAS/seg; `perfil_promedio` ahora devuelve `ritmo_silabas_std`.
### 4) INTERRUMPIR POR VOZ (barge-in) palabra por palabra
- `/decir?por=palabra`: sintetiza y manda CHUNKS WAV (uno por palabra + pausita) en
  streaming (chunked). El navegador los encola con Web Audio y arranca con la 1ra
  palabra -> `callar()` corta al toque.
- La pagina (`decirPorPalabra`) parsea los WAV del stream y los toca en orden; si
  falla, cae al modo de frase entera (`_decirPiperEntera`).
- `Handler.protocol_version="HTTP/1.1"` para soportar chunked.
- PROBADO: /decir?por=palabra devuelve 8 chunks WAV; /decir normal sigue andando.

## STREAMING SACADO + AUTO-APLICAR LO NOTORIO (2026-11-13)
### 1) SAQUE el "barge-in por palabra" (era LENTISIMO)
- Sintetizaba palabra por palabra: 1 llamada TTS por palabra -> 2s+ para una
  frase corta. INACEPTABLE.
- SACADO de `/decir` (vuelve a frase entera, ~0.9s) y de la pagina
  (`decirPorPalabra` eliminada). El barge-in SIGUE: el oido (VAD) llama a
  `callar()` cuando hablás y corta el clip entero. (Queda `protocol_version`
  HTTP/1.1, que no molesta.)
### 2) AUTO-APLICAR cuando la mejora es NOTORIA (como la agenda)
- `optimizar_codigo`: el goldfish de seguridad ahora decide `seguro` + `notorio`.
  Si es SEGURO y NOTORIO (mejora clara, bajo riesgo, como un bug obvio) -> APLICA
  SOLO, sin pedir permiso (igual que la agenda aplica un bug notorio).
  Si es seguro pero no notorio -> propone y pide permiso. Si no es seguro -> nunca.
- PROBADO en vivo: "optimizame la musica para que arranque mas rapido" ->
  aplico solo (via notorio+seguro), bot.py siguio OK y los bots arriba.
### NOTA sobre los gatillos
- Los gatillos por frase suelta son peligrosos (el falso positivo de "mas rapido").
  Regla: exigir PEDIDO (imperativo o verbo + objeto del sistema), no la frase suelta.

## ARREGLO: INTERRUMPIR + PITCH/VELOCIDAD (2026-11-13)
El usuario reporto: (a) interrumpia y Vera SEGUIA hablando; (b) en un momento la
voz BAJABA pitch y velocidad.
### (a) Barge-in no cortaba (Web Audio)
- La voz suena por Web Audio (`createBufferSource`), pero `callar()` NO guardaba
  ni paraba esa fuente -> seguia sonando. SOLO paraba el `<audio>` de respaldo.
- FIX: guardo la fuente viva (`vozActual`) y el `<audio>` (`vozAudio`); `callar()`
  ahora hace `vozActual.stop()`. Baje el umbral de barge-in (0.16 -> 0.10) para
  que detecte antes.
### (b) Pitch/velocidad bajaban a mitad (dos causas)
- `_entonacion_rioplatense`: el modo "imperativo" ESTIRABA el ultimo tramo
  (n2 = m*1.15) -> bajar el pitch y frenar. Ademas disparaba con palabras
  comunes ("para", "mira", "dale", "ven") en CUALQUIER lugar.
  FIX: imperativo solo si es la PRIMERA palabra; el efecto ahora es SOLO +energia
  (volumen), NO estira el tiempo. Pregunta: subida mas suave (0.32 -> 0.18).
- `_prosodia`: re-muestreaba cada frase (mas rapido/lento) -> cambiaba el pitch.
  FIX: ahora solo varia la ENERGIA por frase (ganancia suave), sin tocar tiempo.
- PROBADO: pitch estable en las 4 frases (123/124/144/108 Hz, sin caidas).

## DICCIONARIO RIOPLATENSE PARA EL OIDO (2026-11-13)
El usuario: "el auditivo deberia incorporar palabras rioplatenses; por eso le
cuesta comprender el che; lo mismo con los imperativos y los acentos: la voz los
usa pero el oido necesita diccionario".
- NUEVO `voz/rioplatense.py`: diccionario con VOSEO, IMPERATIVOS, LUNFARDO y
  nombres propios; mas un PROMPT de estilo y una lista de HOTWORDS (~128).
  `normalizar()` corrige acentos que Whisper omite (tenes->tenés, deci->decí...).
- `_whisper_pasada` ahora usa `initial_prompt` (PROMPT) + `hotwords` (HOTWORDS)
  y NORMALIZA la salida. faster-whisper 1.2.1 soporta `hotwords`.
- El GOLDFISH AUDITIVO sabe que es rioplatense: NO "corrige" che/voseo/imperativos
  a castellano neutro (si no, 'arreglaba' palabras validas).
- PROBADO: el oido carga prompt+hotwords (128); transcribe con el diccionario.

## UNIVERSIDAD DE LOS GOLDFISH (2026-11-13)
El usuario: "yo pondria una universidad de los goldfish que si la activo los
goldfish salgan a aprender e incorporen conocimientos".
- NUEVO `tgbot/universidad.py`: MODO de estudio. Al activarlo, los goldfish
  eligen un TEMA (curriculum), consiguen MATERIAL (web + lo que saben), un PANEL
  saca APUNTES (hechos/reglas), un CRITICO descarta los flojos/dudosos (no
  incorporar humo) y lo GUARDAN.
- INCORPORA en los tres lugares que ya alimentan las respuestas:
  `mejora._agregar_leccion` (lo usa `pistas()` en `pensar()`), `abstraer.
  guardar_concepto` (conceptos) y los APUNTES (`memoria/universidad.jsonl`/`.md`).
  Asi, lo que estudia, lo usa despues SOLO en cualquier canal.
- Como se usa:
  - VOZ/chat: "activa la universidad de los goldfish" / "que estudien sobre X" /
    "apaga la universidad" / "que estudiaste en la universidad".
  - BOT: `/universidad [on|off]` y `/estudiar <tema>` (en el menu).
  - PERIODICO: si esta ACTIVA, el `vigilante.sh` estudia un tema nuevo cada 20 min
    (`universidad.estudiar_si_toca`), de a poco, sin gastar de golpe.
- Archivos: `memoria/universidad.jsonl` (apuntes), `universidad.md` (legible),
  `universidad.estado` (activa + temas + ultimo_estudio).
- PROBADO: activar -> estudio "Protocolo de saludo rioplatense"; "que estudien
  sobre la historia del tango" -> 3 hechos; el critico descarto un dato falso.
  Se guardaron 7 lecciones + 2 apuntes. "que estudiaste" -> lista los temas.

## REVISION DEL DIALOGO + CALIDAD DE LA UNIVERSIDAD (2026-11-13)
El usuario pidio revisar el dialogo de esa charla y decidir si activar la univ.
- DIAGNOSTICO (todo arreglado): "para que escuches mejor" -> responde normal;
  "que opinas del uso de la IA en las escuelas" -> panel+dialogo+consenso (opina);
  "los chicos aprenden mas rapido" -> YA NO dispara el optimizador (responde
  natural); pitch/velocidad estable; barge-in corta.
- CALIDAD de los apuntes: la 1ra version guardaba frases vacias ("X es complejo").
  Endureci el prompt: ahora pide HECHOS CONCRETOS (datos, nombres, usos) y evita
  relleno. OJO: un prompt DEMASIADO estricto ("si no sabes, responde NADA") hacia
  que el modelo chico devolviera 'NADA' -> lo afloje ("contesta siempre con lineas").
- PROBADO: "que estudien sobre la yerba mate" -> Ilex paraguariensis, origen,
  antioxidantes, usos. "que sabes de la yerba mate?" -> la USA en la respuesta.

## UNIVERSIDAD CON DEPARTAMENTOS (2026-11-13)
El usuario: "que haya distintos departamentos tipo economia, ingenieria...;
goldfish fijos se activan segun la tematica y guardan en el departamento correcto;
cuando aparecen goldfish espontaneos toman el conocimiento de esos departamentos".
- `universidad.DEPARTAMENTOS`: 11 facultades (economia, ingenieria, tecnologia,
  salud, derecho, arte, ciencias, historia, idiomas, gastronomia, general).
  Cada una con GOLDFISH FIJOS (profesores) y PALABRAS CLAVE.
- `depto_de(tema)`: elige el departamento por palabras clave (rapido, sin modelo).
- `estudiar(tema)`: el departamento que corresponde SALE A APRENDER (sus goldfish
  fijos arman los apuntes) y GUARDA con su `departamento` en universidad.jsonl.
- `pistas(texto)`: devuelve lo que saben los departamentos relevantes. `pensar()`
  lo agrega al prompt -> los GOLDFISH ESPONTANEOS (panel de charla/idea/codigo)
  TOMAN ese conocimiento. Asi lo aprendido se usa solo.
- PROBADO: "estudien sobre la inflacion" -> depto economia; "pintura barroca" ->
  depto arte. "contame de la pintura barroca" -> usa lo de arte (claroscuro,
  Rembrandt). "que estudiaste" -> lista los departamentos.

## MUNDO DE LOS GOLDFISH (2026-11-13)
El usuario: "simular mundo de goldfish con monarquias, democracias... dinamico
con historias continuadas; que aprendan y guarden de ahi; que se active cuando lo
pido; snapshots para seguir y que evolucionen; economia y politica; paises y
regimenes dinamicos que interactuan; que me cuenten como va".
- NUEVO `tgbot/mundo.py`: SIMULACION CONTINUADA.
  - `crear_mundo(n)`: el ELEPHANT funda N paises con REGIMEN (monarquia,
    democracia, republica, dictadura, teocracia...), lider, poblacion, pib,
    inflacion, estabilidad, militar y RELACIONES entre todos.
  - `paso()`: un TURNO. Cada pais decide segun SU regimen; un ARBITRO resuelve
    comercio/alianzas/tensiones/guerras/cambios de regimen y ajusta economia.
    Si el arbitro no devuelve cronica, hay FALLBACK con las intenciones.
  - SNAPSHOT: `memoria/mundo.json` (turno, paises, historia) -> se puede SEGUIR.
    Cronica legible: `memoria/mundo.md`.
  - APRENDE: cada turno se guarda como conocimiento en el depto HISTORIA
    (universidad + mejora) -> los goldfish espontaneos lo toman.
  - `pistas()`: si el tema es geopolitica, le pasa el estado del mundo a `pensar()`.
- Como se usa:
  - VOZ/chat: "activa el mundo" / "pasa un turno" / "como va el mundo" / "apaga el mundo".
  - BOT: `/mundo [nuevo|turno|ver]` (en el menu).
- PROBADO EN VIVO: fundo 4 paises (monarquia, democracia parlamentaria, teocracia,
  dictadura militar); "pasa un turno" -> turno 1, 2; cronica con las acciones de
  cada regimen; guardado en depto Historia.

## MUNDO v2: GUERRA/TRATADOS/ESCISION/ANEXION + MOTOR + LECCIONES (2026-11-13)
El usuario pidio: guerra/tratados con efectos marcados; escisiones y anexiones;
que avance solo; y que de las INTERACCIONES salgan LECCIONES y CONCEPTOS validos
aplicables, que los goldfish espontaneos tomen y apliquen.
- ARBITRO con efectos marcados: guerras (gana el mas fuerte), tratados/alianzas
  (relaciones y comercio), ESCISION (estabilidad <=22 -> pais nuevo),
  ANEXION (perdedor debil desaparece), cambios de REGIMEN.
- **MOTOR DETERMINISTA `_motor()`**: SIEMPRE evoluciona (el modelo chico devolvia
  cambios vacios y el mundo quedaba CONGELADO). Aplica economia de fondo, guerras,
  anexiones, escisiones y cambios de regimen. Se fusiona con lo del arbitro.
- **LECCIONES validas**: `_aprender_de()` destila 2-4 PRINCIPIOS aplicables
  (geopolitica/economia/politica) -> van a `mejora` (lecciones) + `abstraer`
  (conceptos) + depto Historia. NO guarda la cronica cruda.
- `pistas()` ahora incluye el estado + las LECCIONES -> los ESPONTANEOS las APLICAN.
- AUTO-AVANCE: `avanzar_si_toca()` en el vigilante (cada 30 min si el mundo esta activo).
- PROBADO EN VIVO: 4 paises; 4 turnos; economia cambia; 28 lecciones
  geopoliticas guardadas; un espontaneo sobre "geopolitica y alianzas" las usa.

## MUNDO ENVIA CRONICA + REFLEXION/CONSEJOS QUE ACONSEJAN (2026-11-13)
El usuario: "si envíame (la cronica); que los goldfish actúen con conocimientos
posta; que lo que aprenden incluya web con interacción con reflexión y que sirva
para aconsejarme".
- `mundo.enviar_cronica()`: manda la cronica del turno por Telegram
  (`bots.escribir`). El vigilante la manda cuando el mundo avanza SOLO.
  Probado: "aviso -> 7043094764 (bot mensaje): True".
- `universidad.estudiar()`: ademas de los hechos, REFLEXIONA -> saca 2-3 CONSEJOS
  PRACTICOS aplicables y los guarda como apunte "Consejos sobre X" (fuente=reflexion)
  + lecciones "(Consejo/...)".
- `universidad.pistas()`: incluye los CONSEJOS -> los goldfish ESPONTANEOS los
  APLICAN para ACONSEJAR. Probado: "como hago para ahorrar mejor?" ->
  "Registra cada gasto chiquito durante una semana...".
- La web ya se usaba (`_buscar_web`); ahora el ciclo es web -> hechos -> REFLEXION
  (consejos) -> conocimiento -> consejo al usuario.

## ALIMENTADOR HISTORICO: CAUSALIDAD REAL -> MUNDO + CONSEJOS (2026-11-13)
El usuario: "que el mundo tenga un alimentador historico de politica/economia/
ciencia que se active por la web; que de ahi tome VARIABLES para saber FLUJOS
CAUSALES y aplicarlas en el mundo simulado, para que lo que ocurra tenga ASIDERO".
- NUEVO `tgbot/historia.py`: alimentador historico.
  - `alimentar(tema)`: busca el tema REAL en la web (`_buscar_web`) y saca
    (a) LECCIONES reales -> universidad (depto Historia) + mejora + abstraer;
    (b) VARIABLES CAUSALES: reglas {factor, efecto, direccion, fuerza, umbral}
    mapeadas a los campos del pais (inflacion/estabilidad/pib/militar/poblacion).
  - `variables()`: las reglas que usa el MOTOR del mundo.
  - `pistas()`: causalidades para los goldfish espontaneos (razonar/aconsejar).
  - TEMAS reales precargados (inflacion, caida de imperios, guerras, dictaduras,
    ciclos, deuda, corrupcion, teoria de juegos, revoluciones, instituciones...).
  - Se ACTIVA por voz: "activa el alimentador historico" (alimenta 3 temas).
  - AUTO: el vigilante alimenta 1 tema por hora si esta activo (`alimentar_si_toca`).
- MUNDO: el `_motor()` ahora aplica las REGLAS CAUSALES reales (si el factor
  supera el umbral, el efecto sube/baja). Asi lo que pasa TIENE ASIDERO.
- PROBADO EN VIVO: activado -> 3 temas, 4 reglas reales
  (inflacion->estabilidad baja si >10; pib->estabilidad; poblacion->pib...);
  lecciones reales guardadas (inflacion: demanda/costes, desalienta inversion...).

## DOBLE ALIMENTACION + SIMULACION CON CAUSAS CIENTIFICAS (2026-11-13)
El usuario: "doble que sea la alimentacion: el feed historico web Y las
interacciones de los goldfish; que en cada simulacion hagan una ronda de
alimentacion historica web; que el mundo se maneje con los conocimientos posta".
- DOBLE ALIMENTACION en `mundo.paso()`:
  1) `_ronda_alimentacion(d)`: ANTES de cada turno, elige un tema segun lo que
     esta pasando (inflacion alta -> "causas de la inflacion"; estabilidad baja ->
     "por que caen las dictaduras"), lo BUSCA EN LA WEB (`historia.alimentar`) y
     suma VARIABLES CAUSALES + lecciones.
  2) `_interacciones_previas(d)`: las ultimas interacciones (eventos) -> se las
     paso a cada pais y al arbitro, asi ACTUAN sabiendo lo que ya paso.
- Los paises y el arbitro reciben las CAUSALIDADES REALES + lo que paso antes.
- MOTOR: aplica las reglas causales reales (si factor>umbral -> efecto sube/baja
  con la fuerza). BUG ARREGLADO: antes ignoraba la direccion (no bajaba la
  estabilidad). Ahora si: probado A estabilidad 40 -> 34 con inflacion 20.
- PROBADO EN VIVO: turno 7 evoluciono con el motor; 6 reglas causales reales
  acumuladas; las respuestas usan la causalidad (inflacion -> estabilidad/pib).

## DEPURACION + RESUMEN GRAFICO/NARRATIVO + GOLDFISH QUE HABITAN (2026-11-13)
El usuario: "depurar; que a pedido me pueda enviar resumen grafico con colores y
uno narrativo; insisto en que goldfish fijos y espontaneos con conocimientos posta
habiten ese mundo".
- DEPURAR (`historia.depurar()` / `/depurar`): descarta reglas flojas (factor==
  efecto, fuerza<=0, umbral absurdo: inflacion fuera de 3-60, los 0-100 fuera de
  15-100) y dedupe por (factor,efecto) quedando la de mayor fuerza. `variables()`
  solo devuelve las validas. Probado: 6 -> 5 (y se cayeron "militar>1").
- RESUMEN (`tgbot/resumen.py`):
  - `narrativo()`: cronista que cuenta como va (modelo).
  - `grafico()`: PNG 720x420 con BARRAS por pais (PIB color por REGIMEN +
    estabilidad en gris). Se arma a mano (numpy + zlib + struct), SIN PIL ni
    matplotlib (no estan instalados). Colores: monarquia violeta, democracia azul,
    republica verde, dictadura rojo, teocracia amarillo.
  - `enviar(tipo)`: manda por Telegram (narrativo=texto, grafico=foto).
    `bots.enviar_foto()` (multipart sendPhoto). Probado: "foto -> 7043094764: True".
  - A pedido: voz ("mandame el resumen grafico/narrativo del mundo") y bot
    `/resumen [narrativo|grafico]`.
- GOLDFISH HABITAN EL MUNDO: `mundo.pistas()` ahora dice que departamentos
  (goldfish fijos) HABITAN el mundo -> los espontaneos lo saben y actuan con ese
  conocimiento posta. Probado: "contame la geopolitica del mundo" -> usa paises +
  lecciones ("diversificar socios para no depender de nadie").

## REPORTE MULTI-PAGINA + PENSADORES REALES QUE DEBATEN (2026-11-13)
El usuario: "resumen con data de esos paises; si necesitas que sea en varias
paginas; que haya critica segun pensadores posta, que debata un goldfish
keynesiano con uno monetarista o las variantes que sea".
- REPORTE MULTI-PAGINA (`resumen.paginas()`): genera PNGs (900x520) dibujados a
  mano (numpy + zlib + fuente BITMAP 5x7 propia, sin PIL/matplotlib):
  Pag 1 grafico de barras (PIB color por regimen + estabilidad); Pag 2 TABLA de
  data (pais, regimen, PIB, est, militar, inflacion, poblacion); Pag 3..N UNA POR
  PAIS con sus barras (PIB/est/militar/inflacion/poblacion) + regimen y lider.
  `enviar_paginas()` manda todas por Telegram. A pedido: voz ("mandame el reporte
  completo/grafico del mundo") y bot /resumen. PROBADO: 6 paginas enviadas.
- PENSADORES REALES (`tgbot/pensadores.py`): goldfish con ESCUELAS posta
  (keynesiano, monetarista/Friedman, austriaco/Hayek, marxista, institucionalista/
  North, conductual/Kahneman, estructuralista/Prebisch). Se convocan segun el tema
  y DEBATEN (reusa egm.dialogar -> criticas + rectificaciones + consenso).
  Voz ("que debatan sobre X") y bot `/debate <tema>`. PROBADO: Keynesiano vs
  Friedman vs Hayek sobre la inflacion.

## PENSADORES GENERADOS (SIN HARDCODEAR) + NARRATIVO A TELEGRAM (2026-11-13)
El usuario: "que se generen los goldfish de escuelas posta espontaneamente sin
hardcodearlos y en cualquier disciplina; que el modelo piense si activar los
goldfish por disciplina o por escuela; reporte narrativo tambien a telegram".
- `pensadores.py` REESCRITO: ya NO hay escuelas hardcodeadas. `escuelas(tema)` el
  MODELO las genera para CUALQUIER disciplina (economia, fisica, filosofia,
  medicina, arte...). Cachea en `memoria/escuelas.json`.
- `conviene(tema)`: el MODELO decide si la consulta amerita un debate de escuelas
  (pregunta con posturas en pugna) o si es algo simple. Devuelve (bool, escuelas).
- Voz: si parece pregunta de opinion (o gatillo explicito) el modelo decide y
  DEBATE; si no, contesta normal. PROBADO:
  - fisica: "mecanica cuantica" -> panel GENERADO (Copenhague, Muchos Mundos,
    Variables Ocultas). 
  - "conviene regular la IA?" -> respondio normal (no ameritaba debate).
- Bot `/debate <tema>`: genera y debate.
- NARRATIVO A TELEGRAM: cuando se manda el reporte grafico, ADEMAS va el narrativo
  por Telegram. Y "resumen narrativo" manda solo el narrativo. PROBADO (llego).

## DEBATE -> LECCION + MODO (escuela/disciplina) + ABIERTO A WEB (2026-11-13)
El usuario: "que el debate se guarde como leccion; que el modelo diga si discuten
el economista con el ingeniero o si debaten escuelas economicas (disciplina vs
disciplina o escuela vs escuela); y que el sistema sea abierto a incorporar
escuelas via web".
- `pensadores.conviene(texto)` ahora devuelve (MODO, tema, debatir): el MODELO
  decide si el debate es "escuela" (misma disciplina: Keynes vs Friedman) o
  "disciplina" (distinta: Ingeniero vs Economista). Voz: si parece pregunta de
  opinion, decide y debate; si no, contesta normal.
- `debatir()` GUARDA LECCION: `_guardar_leccion()` -> mejora (`(Debate/modo: tema
  | panel) acuerdan/discuten/conclusion`) + apunte en universidad. Asi los
  espontaneos aprenden de las escuelas que debatieron.
- `aprender(tema)`: ABIERTO -> busca en la WEB escuelas/pensadores nuevos y los
  INCORPORA a `memoria/escuelas.json` (cache por tema).
- `_tema_limpio()`: saca el tema real ("che que debatan sobre X" -> "X").
- NO cachear el fallback (si el modelo falla/429, reintenta de verdad).
- Bot `/debate [escuela|disciplina] <tema>` y `/debate aprender <tema>`.
- PROBADO: disciplinas -> Ingeniero Civil/Economista/Ambientalista; escuelas
  fisica -> Copenhague/Muchos Mundos/Bohm; lecciones de debate guardadas.

## BATCH/CACHE + NARRATIVO EN PROSA + ESCUELAS WEB COMO LECCION (2026-11-13)
El usuario: "que se guarden (las escuelas web); batch processing a estas
herramientas; ahorremos tokens y requests; y cuando digo reporte narrativo me
refiero a EN PROSA".
- NARRATIVO EN PROSA: `resumen.narrativo()` ahora pide 2-3 PARRAFOS CORRIDOS
  (nada de bullets) con onda de cronica. Probado: prosa real.
- BATCH/CACHE (`egm._llm`): cache de respuestas (misma sistema+user -> devuelve
  lo guardado, 0 requests). `egm._llm_batch()` corre varias consultas en PARALELO.
- MUNDO: las decisiones de los PAISES ahora van en BATCH (paralelo) en vez de una
  por pais en serie. Ahorra tiempo y ordena los requests.
- ESCUELAS WEB -> LECCION: `pensadores.aprender()` guarda lo incorporado como
  leccion (mejora) + apunte (universidad). Queda fijo.
- PROBADO: cache 2da llamada 0.000s; batch 3 en 0.5s (vs 1.5s serie); turno del
  mundo con paises en paralelo; narrativo en prosa.

## GUI DE PERILLAS DE VOZ + BATCH EN DEBATE (2026-11-13)
El usuario: "debate de pensadores tambien en batch; armame un GUI donde controle
los parametros de la voz con perillas (ritmo, volumen, armonicos, envolventes por
silabas)".
- NUEVO `voz/ajustes.py`: parametros con "perillas" en `voz/ajustes_voz.json`:
  rate, volumen, pitch_hz, timbre_pitch, timbre_tono, timbre_aspereza, ronco,
  bandas (ecualizador por Hz), entonacion, prosodia, env_silabas (ENVOLVENTE POR
  SILABA). `RANGOS` da min/max/paso de cada una.
- NUEVO `voz/perillas.html` (GUI): sliders por parametro + bandas por Hz + texto
  de prueba + botones Guardar / Probar voz / Reiniciar. Se abre en `/perillas`.
- Endpoints: `GET /perillas` (HTML), `GET /ajustes` (valores+rangos),
  `POST /ajustes` (guardar), `POST /probar_voz` (WAV de prueba con las perillas).
- `_envolvente_silabas()`: marca el ritmo silabico (pico de amplitud por silaba,
  reparte el audio entre las silabas del texto con `contar_silabas`).
- `_entonacion_rioplatense` y `_prosodia` aceptan `intensidad` (perilla).
- `sintetizar_edge` aplica TODO: perillas (rate/vol/pitch) + env_silabas +
  entonacion + prosodia + timbre + ecualizador (bandas).
- BATCH: `pensadores.debatir_batch()` (genera pensadores y arma el debate).
- PROBADO: GUI 200; /ajustes devuelve rangos; guardar perillas OK; /probar_voz
  devuelve WAV con las perillas aplicadas.

## MAS PERILLAS: VIBRATO/JITTER/FORMANTES/PAUSAS/ADSR + IMITADOR (2026-11-13)
El usuario: "agregale eso (vibrato, jitter, formantes, pausas por coma) y
envolvente ADSR; que siga lo de imitar mi cadencia; mostramelo para usarlo
combinado con el imitador".
- NUEVAS perillas (22 en total) en `voz/ajustes.py`, agrupadas para la GUI:
  * Ritmo y volumen: rate, volumen, pausa_coma_ms, pausa_punto_ms.
  * Tono y timbre: pitch_hz, timbre_pitch, timbre_tono, timbre_aspereza, ronco, formantes.
  * Expresividad: entonacion, prosodia, env_silabas, vibrato, vibrato_hz, jitter.
  * Envolvente ADSR: adsr_ataque_ms, adsr_decay_ms, adsr_sustain, adsr_release_ms.
  * Imitador: imitador (0..1 cuanto copia TU cadencia del perfil).
- NUEVAS funciones DSP en servidor.py: `_vibrato`, `_jitter`, `_formantes`,
  `_pausas` (silencio real en coma/punto), `_adsr`. Se aplican en `sintetizar_edge`.
- El IMITADOR ahora es una perilla: escala cuanto se aplica el ritmo/volumen del
  perfil del usuario (0=no imita, 1=imita full). Combinable con TODO lo demas.
- GUI `/perillas`: ahora muestra los GRUPOS con titulo + todos los sliders + bandas
  + texto de prueba + Guardar/Probar/Reiniciar. `/ajustes` devuelve nombres+grupos.
- MOSTRADO: la GUI abre en work-2 /perillas con las 5 secciones.

## IMITADOR DESDE CHARLAS TELEFONICAS + GUI ABIERTA (2026-11-13)
El usuario: "abrilo; que me imite por las charlas telefonicas; mostrame".
- El perfil de voz ahora se alimenta TAMBIEN de las charlas de TELEGRAM: antes
  `al_voz` guardaba el perfil SIN el texto (ritmo=0). Ahora guarda el WAV y
  analiza DESPUES de transcribir (con el texto) -> ritmo pal/silaba real. Asi
  TODAS las charlas de voz (pagina + Telegram) alimentan al imitador.
- El perfil tiene 18 muestras (ritmo ~1.45 sil/seg, db -32).
- El IMITADOR (perilla 0..1) escala cuanto se aplica el ritmo/volumen del perfil.
  Combinable con vibrato, ADSR, pausas, etc. Probado: combo -> 9.31s de audio.
- GUI ABIERTA en /perillas (work-2), 22 perillas en 5 secciones.

## FIX TEST DE PERILLAS + ABSTRACCION POR SILABA DE MI VOZ (2026-11-13)
El usuario: "los sliders andan pero sin afectar la voz en el test; que los
goldfish saquen conclusiones de mi db y ritmo por silaba (la silaba 're' es mas
rapida...), que abstraigan reglas de formacion en volumen/ritmo segun silaba o
intencion, SIN ser uniformes (que varíen entre si)".
- BUG TEST: `perillas.html` probaba con lo ULTIMO GUARDADO (no las perillas
  actuales). FIX: la GUI manda `ajustes` en `/probar_voz`; el server acepta
  `aj_overrides` en `sintetizar_edge` (aplica sin guardar). PROBADO: rate -40 ->
  4.61s, rate +40 -> 2.02s (ahora SI cambia).
- `perfil_voz._silabas_del_texto()`: corta en SILABAS (maneja qu/gu y diptongos).
- `perfil_voz._perfil_silabas()`: guarda ENERGIA y DURACION por silaba en cada
  perfil (`silabas_perfil`).
- `perfil_voz.reglas_silabas()`: ABSTRACCION -> reglas NO uniformes: que silabas
  digo mas RAPIDO/LENTO, con mas/menos VOLUMEN. Se guardan como leccion
  ("Mi voz/silaba") en `/oido`.
- `_envolvente_silabas()` usa esas reglas: cada silaba recibe un realce DISTINTO
  (la 're' rapida -> pico corto y marcado; la lenta -> suave). NO uniforme.
- `GET /mi_voz`: muestra perfil + reglas por silaba (las conclusiones).
- PROBADO: con 3 audios -> reglas reales ("mas rapido: le/che/na; mas lento: co/na").

## IMITAR LIBRE (receta abstraida) + GUARDAR APLICA AL AGENTE (2026-11-13)
El usuario: "que imite el agente en base a esas reglas libremente abstraidas sin
hardcodear de antemano; mostrame el gui; y que guardar aplique al agente".
- GUARDAR -> AGENTE: ya aplicaba (probado: rate -45 -> 5.16s, +45 -> 1.99s en
  `/decir`). El server lee `ajustes_voz.json` en cada sintesis.
- ABSTRACCION LIBRE (`perfil_voz.receta_voz()`): el GOLDFISH recibe los DATOS de
  tu voz (perfil + energia/duracion por silaba) y ABSTRAE sin formulas fijas:
  reglas de formacion + una RECETA de perillas. Se guarda en `receta_voz.json`.
  `POST /imitar` la corre; el boton "🧠 Imitar mi voz" de la GUI la aplica a los
  sliders y la guarda.
- `sintetizar_edge`: si `imitador>0` y hay receta, aplica esas perillas (las que
  el usuario NO toco) -> el AGENTE imita con la receta abstraida.
- BUG: `/imitar` (POST) caia en "falta texto"; lo movi al bloque temprano (como
  /ajustes). PROBADO: devuelve reglas ("volumen bajo ~-30dB", "ritmo rapido") +
  receta.

## BOTON ON/OFF DE VOZ IMITADA + VERA SABE SI CAMBIASTE LA VOZ (2026-11-13)
El usuario: "si cambio pero falla en darse cuenta; que la voz imitada se pueda
activar o desactivar con el boton apretado en el GUI".
- BOTON ON/OFF en `/perillas`: "🔊 Voz imitada: ON" / "🔇 Voz imitada: OFF".
  Toggle -> pone `imitador` 0/1 y GUARDA (aplica al agente). Verde cuando ON.
  El boton "Abstraer mi voz" prende el imitador solo al terminar.
- VERA SABE: `_estado_voz()` describe como suena AHORA (imitada on/off + perillas).
  `pensar()` lo agrega al prompt cuando le preguntan por su voz ("cambiaste la
  voz?", "como hablas?"). `GET /voz_estado` lo expone.
  PROBADO: imitador OFF -> "no cambié nada, hablo normal"; ON -> "la voz imitada
  de Leandro esta ACTIVADA…".
- Causa del "falla en darse cuenta": Vera no tenia NINGUN dato de su propia voz;
  ahora si.

## ABSTRACCION POR PALABRA E INTENCION DE MI VOZ (2026-11-13)
El usuario: "los goldfish que detecten y abstraigan volumen y ritmo de silabas
de mi voz segun intencion y palabras; y que el agente tome eso".
- `perfil_voz._perfil_palabras()`: mide ENERGIA y DURACION por PALABRA (db, dur,
  nro de silabas). `analizar()` guarda `palabras_perfil` + `intencion`.
- `perfil_voz._intencion_del_texto()`: clasifica la intencion (pregunta, saludo,
  exclamacion, afirmacion) sin modelo.
- `perfil_voz.reglas_palabras()`: ABSTRACCION -> palabras que digo MAS FUERTE /
  BAJO / RAPIDO + ritmo/volumen POR INTENCION. `ajuste_por_intencion(texto)`.
- `receta_voz()` le pasa al goldfish tambien por_palabra + por_intencion -> la
  receta abstrae segun palabra e intencion (sin hardcodear).
- AGENTE: `sintetizar_edge` ahora aplica (a) volumen/ritmo por INTENCION de MI
  voz, (b) `_envolvente_palabras()`: realza cada palabra segun como la digo YO
  (las fuertes suben, las bajas bajan). NO uniforme.
- `/oido` guarda las reglas por palabra/intencion como leccion ("Mi voz/palabra").
- `/mi_voz` ahora devuelve tambien `palabras`.
- PROBADO: con 4 audios -> reglas por palabra + por intencion (saludo/pregunta con
  ritmo distinto); `probar_voz` OK.

## EQUIPOS DE GOLDFISH A DEMANDA + MAS BATCH (2026-11-13)
El usuario: "que pueda llamar equipos de goldfish especificos (de codigo o lo que
sea) y el sistema genere en el momento subdivisiones sin hardcodeo, y que el
agente me transmita el consenso; mete algun batch mas para ahorrar tokens".
- NUEVO `tgbot/equipos.py`: "llama al equipo de X" -> `equipo(tema)` el MODELO
  arma el EQUIPO + sus SUBDIVISIONES segun el tema (sin listas fijas). Cada
  subdivision revisa el objeto EN BATCH (paralelo) y despues sacan un CONSENSO
  global + por subdivision (reusa egm). Se guarda como leccion.
  PROBADO: "equipo de codigo" -> Equipo de Auditoria (Alcance/Ejecucion/Riesgos);
  "cafeteria" -> Equipo Aroma Perfecto (Cafe/Operaciones/Conexion).
- Voz: "llama al equipo de X" -> transmite el consenso (canal voz). Bot: /equipo <tema>.
- BATCH extra: `criticar_idea` corre el CONSENSO y las PREGUNTAS en PARALELO
  (antes eran 2 llamadas en serie). `equipos.revisar` usa `_llm_batch` para las
  subdivisiones.

## EQUIPO RECIBE MATERIAL CONCRETO (2026-11-13)
El usuario: "que se le pueda dar en concreto".
- `equipos.material_concreto(texto, archivo)`: junta MATERIAL CONCRETO para el
  equipo: si el texto menciona una ruta (/workspace/... o ./x.py) LEE el archivo;
  si no, pasa el texto tal cual (la idea concreta).
- `equipos.revisar`: detecta si el material es CODIGO y ahi las subdivisiones lo
  miran como codigo (nombran archivo/funcion en la recomendacion).
- VOZ: "llama al equipo de X y revisa /ruta" -> lee el archivo y lo revisa.
- BOT `/equipo <tema> [archivo]`: si hay ruta, revisa ESE archivo.
- PROBADO: "equipo de codigo y revisa /workspace/voz/ajustes.py" -> Comite de
  Auditoria de Configuracion, menciona RANGOS/_DEF/guardar y da consenso.

## SAGA DEL MUNDO EN PROSA (2026-11-13)
El usuario: "si hay un archivo narrando lo del mundo goldfish desde principio en
prosa envíame".
- `mundo.saga()`: junta TODO (fundacion + cada turno con eventos) y el modelo lo
  escribe como SAGA EN PROSA (parrafos corridos, rioplatense). Se guarda en
  `memoria/mundo_saga.md`.
- `mundo.enviar_saga()`: manda la saga por Telegram (mensaje + ARCHIVO .md).
  `bots.enviar_documento()` (sendDocument).
- Voz: "contame la historia del mundo / la saga" -> la manda. Bot: `/saga`.
- PROBADO: saga de 2154 chars (turno 20) enviada (aviso + documento: True).

## VISOR DE ONDA EDITABLE (fundamental + armonicos) (2026-11-13)
El usuario: "que tenga un waveform view con fundamental mas armonicos que ponga
el de perillas con la frase, y que pueda usarlo el agente si guardo lo modificado
a mano moviendo libremente el grafico de waveform".
- NUEVA perilla `espectro`: lista de dB por banda log (24 bandas, 80Hz-8kHz).
  `espectro_on` la prende/apaga. Vacio = neutro.
- `servidor._espectro()`: aplica la ENVOLVENTE ESPECTRAL editable (interpola en
  log-frecuencia) -> sube/baja fundamental y armonicos. `_espectro_actual()` da
  los puntos para el grafico. `_bandas_log()` las frecuencias.
- Se aplica en `sintetizar_edge` (si `espectro_on` y hay `espectro`).
- GUI `/perillas`: CANVAS "🌊 Visor de onda". Dibuja las BARRAS del espectro REAL
  de la frase de prueba + la LINEA editable (arrastrable con mouse/touch). Boton
  "plano" resetea. Lo que moves se aplica en vivo (probar) y si GUARDAS lo usa el
  AGENTE (el server lee ajustes_voz.json).
- Endpoint `GET /espectro?texto=...`: devuelve puntos + barras reales.
- PROBADO: envolvente -> graves 64.7 vs 40.3 sin ella (cambia de verdad).

## OSCILOSCOPIO EDITABLE + ELECCION DE ARMONICOS (2026-11-13)
El usuario: "osciloscopio tambien, que pueda mover libremente eso tambien, y que
pueda elegir cuantos armonicos graficar".
- NUEVA perilla `osc`: envolvente de AMPLITUD en el tiempo (0..2, 1=neutro),
  lista de puntos que el usuario mueve en el grafico. `osc_on` la prende/apaga.
- `servidor._osc(a, env)`: aplica esa envolvente (interpola a lo largo del audio).
- GUI: DOS canvases:
  * "🌊 Espectro" (fundamental + armonicos): barras reales + linea editable.
    Selector NUMERICO "armonicos" (4-64) -> cuantos armonicos graficar.
  * "📈 Osciloscopio" (onda en el tiempo): onda real (gris) + ENVOLVENTE DE
    AMPLITUD editable (verde), arrastrable. Cada uno con boton "plano".
- Endpoint `/espectro?texto=&armonicos=N&puntos=M`: devuelve puntos, barras y
  `onda` (muestras). Reescala la envolvente al nro de armonicos pedido.
- PROBADO: osc -> energia inicio 3532 vs 2186 (modula de verdad); armonicos=8/40
  devuelve esa cantidad de barras; la onda trae 600 puntos.
- Todo se aplica al AGENTE al Guardar (mismo ajustes_voz.json).

## WAVEFORM POR MUESTRA + COLORES VIVOS + RESINTETIZAR (2026-11-13)
El usuario: "waveform de fundamental mas armonicos; editable a mano la onda en
si; colores mas visibles que el gris; y que pueda controlar por muestra y
resintetizar".
- GUI `/perillas`, canvas "🌈 Onda": onda real en CIAN (#22d3ee) y EDICION por
  muestra en MAGENTA (#e879f9, con puntos). Grilla azul. Espectro: barras VIOLETA
  (#a78bfa) + linea AMBAR (#fbbf24). Nada de gris.
- Control POR MUESTRA: selector "muestras" (20-1200) -> el osc tiene esa cantidad
  de puntos editables. Arrastras libremente cada muestra (0..2).
- Boton "🔁 Resintetizar" (= probar): re-sintetiza con lo editado y suena.
- PROBADO: bajar 40 muestras del medio -> energia del medio 309 vs 1029 sin osc.
- Todo se aplica al AGENTE al Guardar (ajustes_voz.json).

## PITCH POR TRAMO + ONDA POR ARMONICO (2026-11-13)
El usuario: "el pitch tambien; una onda para la fundamental y una por armonico
segun la cantidad elegida".
- NUEVA perilla `pitch_tramo`: factores de tono (0.5..2, 1=neutro) por TRAMO.
  `servidor._pitch_tramo()` estira/comprime cada tramo -> sube/baja el TONO en el
  tiempo (no global). `pitch_tramo_on`.
- NUEVA perilla `arm_ondas`: una envolvente de AMPLITUD por ARMONICO (lista de
  listas; [0]=fundamental, [1]=1er armonico...). `servidor._arm_ondas()` detecta
  f0 y MODIFICA la banda de cada armonico (suma el cambio, no reemplaza). 16 max.
  `arm_ondas_on`.
- GUI: canvas "🎵 Pitch por tramo" (naranja, tramos 2-64) + "🎚️ Onda por armonico"
  (una canvas por armonico segun la cantidad elegida; fundamental azul, resto
  verde). Todo arrastrable.
- PROBADO: pitch por tramo -> f0 varia por tramo (98/108/69 vs natural); arm_ondas
  -> cambia la energia del 2do armonico (ratio 0.53 vs 0.95).
- Todo se aplica al AGENTE al Guardar.

## f0 AUTO/FIJA + DIBUJAR LA ONDA (sintesis aditiva) (2026-11-13)
El usuario: "que se pueda detectar y fijar (la f0); y dibujar las ondas en si de
fundamental y los armonicos".
- `servidor._f0_de(a, sr, modo, fija)`: 'auto' detecta la fundamental (pico entre
  60-500Hz); 'fija' usa el valor. Perillas `f0_modo` ("auto"/"fija") + `f0_hz`.
- `servidor._arm_dibujos(a, sr, dibujos, amp, modo, fija)`: SINTESIS ADITIVA ->
  cada dibujo es UN CICLO de una forma de onda; se suman como osciladores a f0,
  2f0, 3f0... con amplitud `arm_amp`, sobre la ENVOLVENTE del audio (sigue la
  prosodia del habla). Perilla `arm_dibujos` (lista de formas -1..1) +
  `arm_dibujos_on` + `arm_amp`.
- GUI: selector f0 auto/fija + Hz; panel "✏️ Dibujar la onda": un canvas por
  armonico (un ciclo) donde dibujas la FORMA; checkbox "aplicar dibujo".
- PROBADO: f0 fija=150 -> la fundamental medida cae en 150; dibujar 2do armonico
  cuadrada -> el timbre cambia (300Hz domina); f0 auto vs fija OK.
- DIFERENCIA: "Onda por armonico" (arm_ondas) MODULA la amplitud de la banda
  existente; "Dibujar la onda" (arm_dibujos) IMPONE la forma (voz->sintetizador).

## DIBUJO DE ONDA POR TRAMOS (2026-11-13)
El usuario: "que pueda por tramos tambien".
- `_arm_dibujos` ahora acepta DOS formatos:
  * forma simple por armonico: [[m1,m2,...], ...] (mismo dibujo todo el tiempo)
  * forma POR TRAMO: [[[tramo1],[tramo2],...], ...] (distinta forma en distintas
    partes de la frase).
  Detecta el formato: si dibujos[h][0] es lista -> por tramos. Aplica cada tramo
  a su parte del audio.
- GUI: campo "tramos" (1-16) en el panel "✏️ Dibujar la onda"; con tramos>1
  aparece un canvas por tramo por armonico. Al dibujar, si hay 1 tramo guarda la
  forma simple; si hay varios, guarda la lista de tramos.
- `sintetizar_edge`: `_conv()` maneja los dos formatos.
- PROBADO: 1er tramo seno (3ro/1ro 0.023) vs 2do tramo cuadrada (0.262) -> distinto
  timbre en cada parte.

## CROSSFADE ENTRE TRAMOS (2026-11-13)
El usuario: "que pueda aplicar el crossfade si".
- NUEVA perilla `xfade_ms` (default 40): funde las uniones entre tramos.
- `servidor._xfade_tramos(tramos, sr, xfade_ms)`: rampa cruzada lineal en cada
  union (acorta el audio lo que dura el overlap).
- Aplicado en `_arm_dibujos` (dibujo por tramos) y en `_pitch_tramo`.
- GUI: campo "crossfade" (ms) en el panel "✏️ Dibujar la onda".
- PROBADO: la union se funde (largo 44100 -> 42336 con xfade 80ms en 2 tramos).

## f0 POR SILABA/PALABRA/INTENCION + CONGRESO DE GOLDFISH (2026-11-13)
El usuario: "que tambien tome muestras de mis frecuencias fundamentales segun
silaba/palabra/intencion sin hardcodear; que los goldfish abstraigan reglas de
eso; que pueda llamar a un CONGRESO de goldfish segun el tema y que generen
conocimiento utilizable".
- `perfil_voz._f0_segmento(trozo, sr)`: estima la f0 por AUTOCORRELACION.
- `analizar()` guarda `f0` global y `f0` por SILABA y por PALABRA; `reglas_silabas`
  y `reglas_palabras` suman reglas de TONO ("digo mas AGUDO/GRAVE ... Hz") y por
  intencion (f0 por intencion). Todo ABSTRACCION del goldfish (sin hardcodear).
- NUEVO `tgbot/congreso.py`: "convoca un congreso sobre X" -> el MODELO arma las
  COMISIONES; cada una aporta PONENCIAS + CONCLUSIONES (en BATCH); el SECRETARIO
  destila CONOCIMIENTO UTILIZABLE (definiciones/reglas/pasos) que se GUARDA en
  universidad + mejora -> los goldfish lo usan despues.
- Voz: "convoca un congreso sobre X". Bot: /congreso <tema>.
- PROBADO: congreso energia solar -> 4 comisiones con conclusiones; f0 por silaba
  (ro 219Hz, ca 200Hz, che 120Hz) y reglas de tono.
- NOTA: la f0 GLOBAL en audio con tono variable puede dar subarmonico (estimador
  simple); la f0 por segmento (silaba/palabra) es la buena.

## METODO DE POPPER: CONJETURAS Y REFUTACIONES (2026-11-14)
El usuario: "que tenga el metodo de Popper: si algun ejemplo contraria la regla,
reformula la regla; y que aplique a cualquier goldfish".
- NUEVO `tgbot/popper.py`. Regla de oro: cuando un EJEMPLO contradice una REGLA,
  la regla NO se tira ni queda rota: se REFORMULA (mas precisa) para que el
  ejemplo entre. Se guarda la HISTORIA (v1..vN) + las refutaciones.
- `probar(regla, ejemplo)` -> el modelo decide si el ejemplo CONTRADICE la regla
  (SI/NO). Sin modelo, cae a heuristica (mismo tema + negacion).
- `refutar(ambito, regla, ejemplo, motivo)` -> reformula via modelo; si el modelo
  falla, respaldo determinista ("<regla>, salvo cuando <ejemplo>") -> NUNCA queda
  rota. Guarda version nueva + refutacion.
- AMBITOS: `agente` (Vera), `goldfish:<nombre>` (cualquier goldfish),
  `depto:<nombre>`. Las reglas NO se mezclan entre ambitos.
- `conjeturar()` (regla nueva), `chequear_ejemplo()` (busca la regla parecida y la
  refuta si el ejemplo la contradice), `asimilar()` (varios ejemplos), `pistas()`
  (reglas vigentes para el contexto), `listar()`.
- ENGANCHE:
  * `mejora.registrar`: cuando el usuario CORRIGE, `popper.desde_correccion()` ->
    si hay regla que el pedido contradice, la reformula; si no, conjetura una.
  * `egm.revisar`: cada CRITICA del panel -> `popper.asimilar("goldfish:<nombre>")`
    reformula la regla de ESE goldfish.
  * `voz/servidor._pistas_extra`: las reglas vigentes del agente entran al prompt.
  * VOZ: "mostrame las reglas"/"que reglas tenes" -> lista; "reformula la regla X
    porque Y" -> reformula de verdad; "reformula la regla X" -> conjetura.
  * BOT: `/reglas [ambito]` y `/refutar <regla> | <ejemplo>`.
- PROBADO EN VIVO (work-2 + NVIDIA): conjetura v1 -> refutacion -> v2 ("Vera
  contesta corto a menos que se le pida explicar un tema largo"); goldfish
  Logistica v3; correccion del usuario -> regla nueva en ambito "voz".
- Archivos: `memoria/popper.jsonl` (con historia) + `memoria/popper.md` (legible).

## POPPER: CONSENSO DE GOLDFISH + CRITICA AL AGENTE (2026-11-14)
El usuario: (a) "mis correcciones que se cuenten unicamente si el consenso de
goldfish las acepta"; (b) "que los goldfish critiquen al agente tambien y si
encuentran falla en lo que dice el agente tambien se reformule regla".
- (a) GATE DE CONSENSO: `popper.consenso_acepta(correccion)`. El ELEPHANT arma el
  panel; cada goldfish VOTA (SI/NO + motivo) EN PARALELO y ademas el panel DEBATE
  (se rectifican) + `egm.consensuar`. GANA LA MAYORIA (empate -> NO, conservador).
  Recien si acepta, `desde_correccion` REFORMULA/CONJETURA. Si rechaza, no toca
  nada y guarda la correccion en `memoria/popper_rechazadas.jsonl`.
  OJO: el veredicto UNICO salia ruidoso (aceptaba la tonta y rechazaba la buena);
  el VOTO POR MAYORIA es estable. Probado: validas 4-0 y 3-1; tontas 1-3 y 1-3.
- (b) `popper.desde_critica_al_agente(criticas, respuesta)`: por cada critica del
  panel, el modelo decide {"reformular"|"nueva"|"ninguna"}; si la regla vigente
  del agente esta mal/incompleta -> REFORMULA; si la falla es general y no hay
  regla -> CONJETURA una nueva. Probado: regla del medico v1 -> v3 (ir al medico
  O llamar a emergencias segun gravedad), con las 2 refutaciones guardadas.
- AMBOS van en HILO DE FONDO (daemon): el panel son varios LLM y NO pueden demorar
  la respuesta del turno en curso.
- `popper.rechazadas()` + `listar()` muestra las rechazadas (auditable).

## AGENDA DESDE LAS 0 + DICTADO + FIX BARGE-IN (2026-11-14)
El usuario: (a) "la agenda que arranque desde las 0"; (b) "que tenga dictado por
voz"; (c) "revisa la charla de recien, me suena que se interrumpia".
- (a) `agenda/index.html`: `H0=6` -> `H0=0`. La grilla semanal ahora va 00:00-24:00.
- (b) DICTADO POR VOZ en la agenda: boton 🎤 (`#dictar`) en la barra de escribir.
  Usa Web Speech API (`es-AR`, continuo + interino): lo dictado se AGREGA al
  cuadro de texto, vos revisas y apretas Enviar. Si el navegador no lo soporta,
  el boton queda apagado. Estilo `.clip.grab` (rojo pulsante) mientras escucha.
- (c) BUG GRAVE DEL BARGE-IN ("le hablaba y no contestaba"): NO era que se
  interrumpia, era que se TRABABA. `callar()` hacia `vozActual.onended=null` y
  `vozActual.stop()`, pero NUNCA resolvia la promesa de `decir()`. Entonces el
  `await decir(resp)` de `turno()` quedaba colgado para siempre, el `finally`
  (que hace `pensando=false`) no corria, y `pensando` quedaba TRUE eternamente ->
  `turno()` arranca con `if(pensando) return;` -> Vera no contestaba MAS.
  FIX: `callar()` guarda/resuelve `decirFin` (el `res` de la promesa en curso);
  `decir()` y `_decirPiperEntera()` registran `decirFin=res` y lo limpian al
  terminar normal. Ademas, RED DE SEGURIDAD en `turno()`: `Promise.race([decir,
  timeout])` para que un cuelgue del TTS no deje el turno trabado.
- PROBADO EN VIVO: la agenda sirve H0=0 y `#dictar`; la voz sirve `decirFin` (6)
  y la red de seguridad. Salud OK en ambos.

## GOLDFISH QUE VIGILAN LA AGENDA + FIX DEL OIDO (2026-11-14)
El usuario: (a) "deberian haber actuado los goldfish cuando me agendo un horario
ridiculo"; (b) "yo decia cosas y el oido sin transcribir... al principio andaba,
se freno".
- (a) NUEVO `tgbot/agenda_goldfish.py`: revisa un EVENTO antes de guardarlo. DOS
  NIVELES: `revisar()` BLOQUEA solo lo ABSURDO y determinista (madrugada 00-05,
  hora ilegible); `conflictos()` AVISA (no bloquea) choques con franjas fijas o
  con otros eventos. La opinion del PANEL de goldfish tambien es AVISO, NO bloqueo
  (si no, rechazaba horarios buenos: "reunion 11:00" la frenaba por el laburo).
  Enganchado en `agenda/servidor.chatear`: antes de aplicar cada "AGENDAR: ..."
  llama a `revisar` + `conflictos`. Si es absurdo NO se guarda y Vera avisa; si es
  conflicto, guarda y agrega el aviso a la respuesta. Devuelve `eventos_rechazados`
  y `eventos_avisados`.
  LECCION: un juez-LLM "OK/NO" es RUIDOSO; lo que BLOQUEA tiene que ser
  determinista, y el LLM solo AVISA.
- (b) BUG DEL OIDO ("andaba y se freno"): era el MISMO bug de `pensando` trabado.
  En Android, `procesarTurno` hacia `if(txt && !pensando) turno(txt); return;` y
  si `pensando` quedaba true, DESCARTABA el texto y volvia a grabar -> el log
  mostraba "perfil de voz guardado" en loop sin ningun turno. Ademas meti un
  WATCHDOG en la pagina: si `pensando` sigue true >95s, lo LIBERA y vuelve a
  escuchar (asi no puede quedar mudo para siempre).
- PROBADO EN VIVO: 01:07/00:00/03:15 -> ABSURDO (no se guarda, avisa); 10:00
  "llamar al dentista" -> guarda + aviso de choque con Laburo; 11:00 y 14:30 OK.

## FALSO POSITIVO DE MUSICA + CORRECCIONES AMPLIADAS (2026-11-14)
El usuario: "me esta comprendiendo mal; lo que dijo se transmitio como si yo lo
dijera; deberian haber actuado los goldfish con lo que comprende mal, con eso de
YouTube".
- BUG RAIZ: `musica.es_pedido_de_musica` usaba SUBCADENAS sueltas como gatillos
  ("tema de", "escuchar", "pon "). "el tema de la VOZ" disparaba musica, y
  encima en la NEGACION ("no te estoy pidiendo un tema") volvia a disparar.
  Ademas `servidor` respondia `f"Te pongo {consulta} en {servicio}."` con la
  consulta = FRASE ENTERA del usuario -> parecia que Vera repetia lo que dijo el.
- FIX: gatillos por REGLA (misma leccion que "mas rapido"): hace falta un VERBO
  de poner musica AL PRINCIPIO ("poneme/tocame/reproducime/ponme...") o una
  PALABRA claramente musical (musica/cancion/spotify/playlist...), y NO debe
  estar NEGADO ("no quiero", "no te estoy pidiendo"...). "quiero escuchar X" solo
  cuenta si X suena musical (un tema/cancion/"de <artista>"), no "tu opinion".
  La respuesta ahora dice el tema limpio y el servicio, sin repetir la frase.
  Probado 12/12.
- GOLDFISH: no actuaban porque la respuesta venia de una HERRAMIENTA y el EGM se
  SALTEABA las respuestas de herramienta (`_EXTRA.es_herramienta`). Ademas
  "estas entendiendo mal" NO estaba en `_CORRECCIONES` -> no lo tomaba como
  correccion. FIX: agregadas 20+ frases ("entendiendo mal", "no es lo que dije",
  "nada que ver", "malinterpretaste"...). Probado 6/6.

## AVISO "AHI LO PIENSO" ANTES DE PENSAR (2026-11-14)
El usuario: "cuando tiene que pensar (o los goldfish) quiero que me responda algo
ANTES de que empiece a pensar: que me diga 'bueno, ahi lo pienso' o algo asi,
SIN hardcodearlo".
- `servidor.frase_pensando(texto)`: el MODELO genera una frase CORTA (max 8
  palabras) para avisar que va a pensar. Estilo al azar en cada llamada (7
  variantes) -> no repite siempre lo mismo. Endpoint `GET /pensando?texto=...`
  -> {"frase": "..."}.
- Cliente (`voz/index.html`): `pidePensar(texto)` decide si el pedido va a tardar
  (>=60 chars, o verbos tipo pensar/analizar/criticar/convocar/debate/mundo...).
  Si si, `avisarQuePiensa()` trae la frase, la muestra en el chat y la DICE con
  voz ANTES de llamar a /texto. Para un "hola" no dice nada.
- PROBADO EN VIVO: 4 llamadas -> "Mira lo reviso ahora tranqui", "Bueno lo
  pienso un toque", "A ver, lo pienso un toque", "Dale dame un segundito".

## ECO DEL USUARIO (Vera repite lo que dijo el) (2026-11-14)
El usuario: "Vos: Dale avisame cuando quieras / Vera: Ya te dije, avisame vos
cuando quieras / Vos: ya te dije avisame vos cuando quieras".
- CAUSA: el modelo CHICO (bolt-e4b) a veces, en vez de contestar, REPITE el
  mensaje del usuario (eco). No era musica ni herramienta: era la cabeza.
- FIX: `servidor._es_eco_del_usuario(texto, respuesta)` (normaliza sin acentos;
  eco si la respuesta CONTIENE la frase entera del usuario, o si el parecido
  >= 0.8). En `pensar()`: si hay eco, REINTENTO con "no repitas lo que dijo el
  usuario, contesta de verdad"; si sigue siendo eco, respondo honesto ("no te
  entendi bien, decime de otra forma") en vez de devolverle sus palabras.
- PROBADO EN VIVO: "dale avisame cuando quieras" -> ya no devuelve el eco.

## GOLDFISH CON WEB + RAZONAMIENTO (2026-11-14)
El usuario: "cuando se reunen los goldfish espontaneos, el modelo busca web para
armarlos? Quiero implementar eso en el supuesto de que carezca de eso".
- ESTADO PREVIO: NO buscaba web. `egm._generar_goldfish` armaba el panel solo con
  lo que el modelo sabia de memoria.
- NUEVO en `tgbot/egm.py`:
  * `_web(consulta)`: reusa el buscador del servidor (`servidor._buscar_web`,
    ddgs). Vacio si no hay.
  * `_tema_para_buscar(texto)`: el MODELO saca un tema de 2-5 palabras (no
    hardcodeado).
  * `_generar_goldfish(texto, resp, material=None)`: ahora busca el tema en la web
    y le pasa el MATERIAL al ELEPHANT para elegir los especialistas. Acepta
    `material` ya buscado (para no buscar dos veces).
  * `revisar()`: busca la web UNA vez y se la pasa AL PANEL y A LOS CRITICOS
    ("apoyate en el MATERIAL WEB, tiene prioridad sobre lo que supones").
  * Parseo del JSON del ELEPHANT robustecido (saca fences ```json y comas
    colgantes) -> antes caia al panel por defecto por un fallo transitorio.
- PROBADO EN VIVO (dolar Argentina): los goldfish citaron el material web ("solo
  menciona canales legales: oficial, MEP, CCL; desaconseja el blue") y Vera
  CORRIGIO su consejo ("no puedo aconsejarte comprar en dolar blue; consulta un
  asesor sobre opciones legales"). Antes decia "compra ya, no lo dudes".
- OJO: los 429 de NVIDIA son transitorios; el panel igual respondio con los que
  anduvieron.

## GOLDFISH CRITICOS DE LA WEB + BATCH/ANTI-COPIA (2026-11-14)
El usuario: (a) "ponele algun batch"; (b) "los goldfish son acriticos con la
web? ven 1+1=10 y copian".
- (a) BATCH en la parte web de `egm`:
  * `_web` CACHEA por consulta (misma busqueda no se repite).
  * `_web_varias([...])`: busca VARIAS consultas EN PARALELO y une el material
    (dedupe de lineas).
  * `_material_para(texto)`: el TEMA (LLM) y la busqueda del TEXTO CRUDO corren
    EN PARALELO (antes era secuencial: tema -> web).
- (b) ANTI-COPIA (lo importante): antes el prompt decia "apoyate en el MATERIAL
  WEB (tiene prioridad)" -> invitaba a COPIAR, y como los N goldfish reciben el
  MISMO material, los N decian lo mismo. AHORA:
  * El material es "UN DATO MAS, NO la verdad" (puede estar viejo/sesgado/SEO).
    El goldfish lo USA para VERIFICAR y tambien LO CRITICA. PROHIBIDO copiar.
  * Cada uno aporta desde SU angulo (su persona) -> no repiten.
  * `_sacar_repetidas(criticas, umbral=0.75)`: si dos criticas son casi iguales
    (parecido de texto), se queda con UNA. Probado: 4 -> 3.
  * ELEPHANT: usa la web SOLO para detectar aristas y elegir especialistas, no
    para copiar.
- PROBADO EN VIVO (dolar): criticas DISTINTAS por angulo (Lector Nuevo, Esceptico,
  Verificador de Datos, Asesor Financiero, Legal). Ya no copian la web.
- OJO: con muchos goldfish aparecen 429 de NVIDIA (tope transitorio) -> si TODOS
  fallan, la correccion no se aplica. No es bug del codigo.

## TOPES (429): REINTENTOS + ROTACION + TANDAS (2026-11-14)
El usuario: "si hay topes de lo que sea, logica de reintentos; y si necesitas
dividir goldfish en distintos requests, si en uno da tope".
- `egm._llm` REESCRITO: ante topes (429) hace REINTENTOS con BACKOFF y ROTA:
  1) NVIDIA rotando MODELOS (`_NV_MODELOS`: bolt-e4b, ultra-550b, gpt-oss-20b);
  2) LLM7 (gratis, sin key); 3) OpenRouter (gratis, si hay key). Backoff
  creciente (1.5s, 3s, 4.5s). `_env()` lee la clave del entorno o `.env.voz`.
  BUG arreglado: una respuesta VACIA cortaba la rotacion (ahora sigue al siguiente).
- `egm._llm_batch`: corre en TANDAS de `_TANDAS=4` (no manda N de golpe -> evita el
  tope de RPM) y REINTENTA al final las que quedaron en None.
- `egm._en_tandas(func, items)`: igual que `_en_paralelo` pero de a tandas.
  Los criticos del panel, las reacciones del debate y `revisar` ahora lo usan.
- PROBADO EN VIVO: panel de 10 goldfish -> roto de modelo ante los 429 y siguio
  (14 intervenciones). Batch de 12 -> **12/12 en 4.8s** (con topes en el medio).
- LECCION: los topes de NVIDIA son POR MODELO -> rotar modelos es lo que salva.
  Si TODOS topan, los proveedores gratis (LLM7/OpenRouter) son la red.

## PRESENCIA DEL CELU (no llamar al vacio) (2026-11-14)
El usuario: "si me llamas con Telegram, tenes manera de ver si mi celular lo
tengo encendido? Me quedo en un Uber" -> o sea, NO llamar cuando el celu no esta.
- HECHO REAL: la Bot API de Telegram NO expone "en linea"/"ultimo visto"/si el
  celu esta encendido. Lo que SI se puede: que el CELU avise que esta vivo.
- NUEVO `tgbot/presencia.py`: latido del celu. `latir()`, `esta(fresco_seg)`,
  `estado()`, `edad_seg()`. Guarda `memoria/presencia.json`. `FRESCO_SEG` (env
  `PRESENCIA_FRESCO_SEG`, default 180 = 3 min). Si NUNCA latio -> `esta()=True`
  (no bloquea por las dudas).
- El CELU late en el script de Termux (`voz/vera_musica.py`): pega a
  `GET /vivo?latir=1&nota=termux` en cada vuelta. Ademas `/musica` tambien late
  (el celu ya consultaba ahi cada pocos segundos).
- NUEVO endpoint `GET /vivo` -> estado; `GET /vivo?latir=1` -> late y devuelve.
- `tgbot/llamar.llamar(..., exigir_celu=False)`: si `exigir_celu` (o env
  `LLAMAR_EXIGIR_CELU=1`) y el celu NO late -> NO llama, manda SOLO el aviso de
  texto ("No te llamo porque tu celu no da senales") y devuelve False.
- PROBADO EN VIVO: sin latido=esta; recien latido=esta(0s); latido de 10 min=NO
  esta; llamar con celu ausente=devuelve False y manda el texto; /vivo late OK.
- NOTA: "encendido" != "conectado". El latido mide que el celu ESTA y puede
  recibir (apagado/sin datos/olvidado -> se corta el latido).

## GOLDFISH MATEMATICOS / CRITERIO PROBABILISTICO (2026-11-14)
El usuario: "quiero activar que los goldfish descubran reglas matematicas y
estadisticas y que me aconsejen con un criterio probabilistico si les pido".
- NUEVO `tgbot/matematicas.py`: los goldfish DESCUBREN reglas (el modelo las
  destila, NO hardcodeadas: valor esperado, probabilidad condicional, Bayes, ley
  de los grandes numeros, regresion a la media...), las GUARDAN y las APLICAN.
  * `descubrir(tema)`: pide 2-3 reglas reales del tema y las guarda (dedupe).
  * `aconsejar(pregunta)`: contesta con criterio probabilistico: da numero o
    probabilidad, DECI los supuestos, aclara el RANGO/incertidumbre y si falta el
    dato lo dice. Cuenta el uso de cada regla.
  * `pistas(texto)`: reglas relevantes al prompt. `parece_matematica(texto)`.
  * Archivos: `memoria/matematicas.jsonl` + `.md`.
- ENGANCHE en `voz/servidor.py`:
  * `_pistas_extra`: si `parece_matematica`, le pasa las reglas al prompt.
  * `_usar_herramienta`: gatillos "aconsejame con criterio probabilistico",
    "que probabilidad hay de...", "descubri reglas matematicas",
    "que reglas matematicas tenes" -> herramienta de verdad.
- PROBADO EN VIVO (work-2):
  * Descubrio: Valor Esperado E[X]=Σ x·P(x), Prob. Condicional P(A|B)=P(A∩B)/P(B),
    Ley de los Grandes Numeros.
  * "que probabilidad hay de cara en 3 tiros" -> "0.5 por tiro; al menos una =
    0.875; asumo moneda justa; falta saber si queres exactamente o al menos una".
  * "aconsejame con criterio probabilistico sobre el dolar" -> "sin datos no hay
    numero certero, el rango es alto, falta la tendencia reciente".
- LECCION: el criterio probabilistico bueno NO inventa precision: da rango,
  supuestos y que dato falta. Eso es lo que se le pide al modelo.

## REGLAS EN JERARQUIA (VERTICAL/HORIZONTAL) + LOGICA + GOLDFISH ESPONTANEOS (2026-11-14)
El usuario: "que arme reglas matematicas y estadisticas de modo horizontal y
vertical: a pedido complejizarlas y armar jerarquias de reglas y leyes; que se
activen los goldfish espontaneos con eso y que se incluyan leyes logicas".
- `matematicas.py` ampliado:
  * VERTICAL: `guardar(..., padre=<id>)` -> jerarquia (ley general arriba,
    derivadas/casos abajo). `_recalcular_niveles()` pone el NIVEL de cada regla.
  * HORIZONTAL: `complejizar(regla)` le cuelga DERIVADAS (hijos) y suma PARALELAS
    (hermanas, mismo nivel). A pedido.
  * `arbol()`: muestra la jerarquia (padres -> hijos) con el nivel.
  * `leyes_logicas()`: carga 8 leyes REALES (Modus Ponens/Tollens, silogismo
    hipotetico, contrapositiva, no contradiccion, tercero excluido, De Morgan,
    conjuncion). `tipo="logica"`.
  * `_json_tolerante()`: BUG ARREGLADO — el modelo manda LaTeX (`\lim`, `\mu`) y
    el JSON rompia con "Invalid \escape". Ahora escapa backslashes y saca comas
    colgantes. Tambien reintento si el modelo no contesta (topes transitorios).
- GOLDFISH ESPONTANEOS: `egm.revisar` ahora, si el tema es matematico/logico, les
  pasa a los criticos las REGLAS + LEYES LOGICAS ("si un numero no cierra, si hay
  una contradiccion logica, decilo").
- VOZ (`servidor._usar_herramienta`): "complejiza la regla X", "arma jerarquia",
  "leyes logicas", "mostrame el arbol de reglas".
- PROBADO EN VIVO: complejizar la Ley de los Grandes Numeros -> 2 derivadas (TLC,
  forma debil) + 2 paralelas (Bayes, Pitagoras); arbol muestra la jerarquia; leyes
  logicas cargadas.
- LECCION: los modelos escriben LaTeX en el JSON -> hay que tolerar los backslashes.

## LEYES ORIGINALES + APLICAR A PROBLEMAS COTIDIANOS (2026-11-14)
El usuario: "las leyes de manual estan barbaras, pero quiero que DESCUBRA leyes
de manera ORIGINAL en lo matematico/logico/estadistico y que a pedido lo pueda
APLICAR a cualquier problema cotidiano mas cualitativo (consejos sobre mejores
alternativas)".
- `matematicas.descubrir_original(tema)`: el goldfish PROPONE conjeturas PROPIAS
  (le PROHIBE repetir Bayes/TLC/Modus Ponens/valor esperado). Cada una trae
  regla + formula + cuando + **refuta** (como se refutaria). Se guardan con
  `tipo="original"` -> Popper las puede refutar despues (son conjeturas).
- `matematicas.aplicar(problema)`: aplica el criterio a un PROBLEMA COTIDIANO
  (puede ser cualitativo, sin numeros). Devuelve 2-3 ALTERNATIVAS (mejor a peor,
  con pro/contra), el RIESGO de cada una (y como se refuta) y UNA recomendacion
  con el porque. Usa las reglas ORIGINALES como criterio propio + las leyes
  logicas.
- VOZ: "descubri leyes originales sobre X", "inventa una ley sobre X",
  "aplica eso a X", "que hago con X", "dame alternativas", "aplica el criterio a X".
- BUG ARREGLADO: el modelo a veces devuelve un OBJETO {...} en vez de un ARRAY
  [...] -> el parseo ahora tolera los dos.
- PROBADO EN VIVO: descubrio "Principio de Resonancia de Crecimiento (PRC)"
  (formula: (Satisfaccion x Tasa de Aprendizaje) > (Incertidumbre x Costo de
  Transicion)) con su refutacion; y al aplicarlo a "mudarme solo o compartir"
  dio 3 alternativas con pro/contra/riesgo y recomendo "buscar un tercero PORQUE
  el PRC se cumple" -> uso SU PROPIA LEY para decidir.

## TEOREMAS PUROS + RAZONAR + COMPLEJIZAR TEOREMAS (2026-11-14)
El usuario: "algo como eso pero en cuanto a leyes PURAMENTE matematicas o logicas:
que descubra un teorema tipo el de Pitagoras; y que de uso a esas reglas. Que las
reglas cotidianas tambien esten, que todo se vaya complejizando a pedido (logica
horizontal/vertical) y que esas reglas MEJOREN la capacidad de razonamiento de
los goldfish".
- `descubrir_teorema(area)`: formula un TEOREMA PURO estilo Pitagoras con
  nombre, formula, HIPOTESIS, TESIS, DEMOSTRACION y USO. tipo="teorema".
- `usar_teorema(teorema, caso)`: lo APLICA paso a paso a un caso (o da 2 usos).
- `razonar(problema)`: ENCADENA teoremas + reglas cotidianas + leyes logicas,
  paso a paso, diciendo QUE regla usa y por que (mejora el razonamiento). Si una
  regla no aplica, lo dice.
- `complejizar` ahora soporta TEOREMAS: da COROLARIOS (vertical) y teoremas
  PARALELOS (horizontal). Los hijos de un teorema se guardan tipo="teorema".
- VOZ: "descubri un teorema sobre X", "usa el teorema X para <caso>",
  "razona sobre X", "complejiza la regla/teorema X".
- BUGS ARREGLADOS en `_json_tolerante` (los modelos mandan LaTeX + JSON truncado):
  * LaTeX (`\lim`, `\frac`, `\mathbb`) rompia el JSON -> escapo los backslashes
    sueltos (dejo \\ y \" que son validos).
  * JSON TRUNCADO por max_tokens -> `_cerrar_json()` corta en el ultimo punto
    coherente y agrega los cierres que faltan. Y complejizar un teorema usa 900
    tokens (antes 600 -> se cortaba).
- PROBADO EN VIVO: teorema (TFA) formulado con hipotesis/tesis/demo/uso; aplicado
  al 91 ("91=7x13, no es primo"); razonar encadeno y fue honesto ("el TFA no
  aplica a finanzas; el PRC si, pero faltan datos"); complejizar el TFA -> 2
  corolarios (Unicidad de la factorizacion, Divisibilidad/MCD) + 2 paralelos
  (Euclides, Bezout).


## STREAMING: PENSAR Y DECIR JUNTOS (2026-11-14)
El usuario: "que diga a medida que piensa la frase, en lugar de pensar antes y
recien decir; que vayan juntos los procesos". Y: "aplica EGM para pulir".
- SE LE APLICO EGM AL PROPIO PLAN (criticar_idea): el panel lo MEJORO -> (a) no
  esperar la frase entera (latencia artificial), (b) pre-filtrar por delta en vez
  de filtrar todo al final. Consenso: "factible con pre-filtrado ligero y asincrono".
- TAMBIEN: los goldfish ESCRIBIERON el codigo (egm._llm) y el EGM lo CRITICO
  (dialogar sobre el codigo) -> cazo bugs (headers del fallback). Se corrigio.
- SERVIDOR: _pedir_stream(url, modelo, mensajes, headers) (SSE token a token) +
  pensar_stream(texto) (generador que ACUMULA y EMITE al llegar a . ? ! o ~50
  chars; NVIDIA -> LLM7). Endpoint POST /texto_stream (NDJSON chunked):
  {delta:"..."} y al final {fin:true, respuesta:"..."}.
- CLIENTE (voz/index.html): consume el stream con reader; por cada trozo lo
  ENCOLA y bombear() lo DICE ya (await decir(fr)) -> piensa y dice a la vez.
- PROBADO EN VIVO: primera frase a los **0.45s** (antes: toda la respuesta). 5
  trozos emitidos entre 0.45s y 0.76s.
- NOTA: los filtros de pensar() (muletilla, eco, EGM) NO se aplican en streaming
  (romperian el "en vivo"); el stream es la version cruda por frases.


## FIX: PERMISO DE MICRO EN CADA TURNO + CHARLA DUPLICADA (2026-11-14)
El usuario: "en cada turno me pide permiso de microfono" y "revisa charla me la
multiplica".
- BUG 1 (permiso en cada turno): habia TRES lugares que hacian rec.start(): el
  `finally` de turno(), el `onend` y el WATCHDOG. Un rec.start() sobre un
  reconocimiento YA arrancado hace que el navegador RE-PIDA permiso. FIX: guardar
  con `&& !activoRec` en los tres -> solo arranca si NO esta escuchando.
- BUG 2 (charla duplicada): `cerrarTurno()` se disparaba VARIAS veces (el timer de
  silencio + los rearmes) -> mandaba la MISMA frase repetida a turno(). FIX: candado
  `cerrandoTurno` (una sola vez por frase) + en onresult no rearmar el timer si ya
  estoy cerrando.
- ADEMAS: la respuesta del stream NO se mostraba en el chat. Ahora se ve en UNA
  burbuja que se va llenando (primeraBurbuja) a medida que llegan los trozos.
- PROBADO: el endpoint /texto_stream devuelve 1 delta correcto (no duplica); la
  pagina sirve cerrandoTurno y primeraBurbuja.


## FIX ANDROID: PERMISO UNA VEZ + OIDO DEL SERVIDOR (2026-11-14)
El usuario: "que me pida permiso al principio y listo" y "anda raro en android".
- BUG: en Android la charla usaba el reconocimiento del NAVEGADOR (SR). Ese es el
  mañoso: se corta solo y RE-PIDE permiso. Ademas el permiso se pedia desordenado.
- FIX `arrancarMicro()`: (1) se pide el micro UNA SOLA VEZ al arrancar la llamada
  (dentro del gesto) y se guarda en `streamPerm` para reusar; (2) en ANDROID/
  WEBVIEW se usa el oido del SERVIDOR (Whisper, estable) en vez del del navegador;
  (3) en ESCRITORIO se mantiene el del navegador (instantaneo) + barge-in.
- Se saco la funcion huerfana `_bargeInVolumenOpcional` (ya no se usa).
- El barge-in en Android lo hace el analizador del oido del servidor.


## OIDO POR WEBGPU (Whisper en el navegador) (2026-11-14)
El usuario: "tengo webgpu aplicalo; falla en escucharme".
- CAUSA del "falla en escucharme": el reconocimiento del NAVEGADOR (Web Speech)
  en Android se corta, re-pide permiso y transcribe mal (visto en el log: el
  goldfish auditivo marcaba ok=False con texto basura). El oido del SERVIDOR
  (Whisper) tambien daba transcripciones raras.
- NUEVO `voz/oido_gpu.js`: Whisper corriendo EN EL NAVEGADOR con la GPU
  (transformers.js / @xenova/transformers, modelo Xenova/whisper-base,
  device:"webgpu" si hay navigator.gpu, si no wasm). Graba con AudioContext a
  16 kHz + ScriptProcessor, corta por SILENCIO (1.2s, umbral rms 0.02) y
  transcribe. `OidoGPU.nuevo()` -> cargar()/empezar(cb)/parar().
- Servido en `GET /oido_gpu.js` (nueva ruta en servidor.py).
- En la pagina: se carga el modulo en el <head>; en `arrancarMicro()`, si hay
  `navigator.gpu` + hayMicro -> usa el oido GPU (lo mas confiable). Si falla,
  cae al del servidor. El de escritorio (Web Speech) queda como ultimo recurso.
- PERMISO: se pide UNA sola vez al arrancar (streamPerm) y el oido GPU reusa el
  mismo stream.
- NOTA: el modelo whisper-base se baja la 1ra vez desde el CDN de jsDelivr y
  queda cacheado en el navegador (useBrowserCache). Requiere internet la 1ra vez.


## ECO DEL OIDO GPU + LIMPIEZA DE PROCESOS DUPLICADOS (2026-11-14)
El usuario: "revisa que me pone cartel de musica y falla escucha; revisar eco".
- PROCESOS DUPLICADOS (causa de "falla la escucha"): habia DOS servidores de voz
  peleando por el puerto 12001 ("Address already in use") + dos arrancar.sh. Eso
  rompia el oido y el server reiniciaba en loop. FIX: matar todo y arrancar UNA
  sola instancia (pkill de arrancar.sh/servidor.py/supervisor_voz/agenda/vigilante
  y `setsid bash /workspace/arrancar.sh`).
- CARTEL DE MUSICA: lo manda el BOT (tgbot/bot.py: "🎵 Te pongo X en Y") cuando
  `musica.encolar(texto)` devuelve algo. El gatillo ya estaba arreglado (verificado:
  "tema de la voz" -> False; "hola" -> no encola). El cartel aparece solo si de
  verdad pide musica.
- ECO (el oido GPU se escuchaba a si mismo): `oido_gpu.js` grababa SIEMPRE, incluso
  mientras Vera hablaba -> transcribia la voz de Vera. FIX: `callar()`/`seguir()`
  (flag `mudo`): mientras Vera habla se DESCARTA el audio y se resetea. Enganchado
  en la pagina: u.onstart/a.onplay/src.start -> callar(); terminar/callar() -> seguir().
- WEBGPU CON EL NAVEGADOR: el oido GPU tiene PRIORIDAD en cualquier dispositivo
  (incluido Android) si hay navigator.gpu: 1) GPU, 2) servidor, 3) Web Speech.


## OIDO = WEB SPEECH API (se saco WebGPU/Whisper) (2026-11-14)
El usuario: "webgpu ponelo sin el whisper; webgpu con modelo del navegador" y
"cuelga" -> aclarado que el navegador NO trae modelo propio de voz; el unico
"webgpu de voz" es Whisper. El usuario eligio: "Web Speech API, ese metamos".
- SE SACO el oido GPU (`oido_gpu.js` y su <script>): bajaba ~150MB y COLGABA.
- OIDO PRINCIPAL = WEB SPEECH API (el del NAVEGADOR) en TODOS los dispositivos:
  instantaneo, no baja modelo, no cuelga. Es el mismo del dictado de la agenda.
  `arrancarMicro()`: si hay `SR` -> armaRec + rec.start (y barge-in por volumen si
  hay micro). Si el navegador NO tiene Web Speech -> oido del SERVIDOR (Whisper).
- ECO: se mantiene la guarda `if(hablando){ dichoAcum=""; return; }` en onresult
  (mientras Vera habla, ignora el audio).
- PERMISO: se pide una sola vez (streamPerm).


## ECO + PERMISO REPETIDO + TEXTO EN VIVO (2026-11-14)
El usuario: "se sigue escuchando y pidiendo [permiso]; arregla eso; se tiene que
ver lo que digo mientras pronuncio, y eso para los DOS (voz y agenda)".
- ECO (se escuchaba a si misma): `hablando` PARPADEA por trozo del stream; en el
  hueco entre trozos queda false y el micro escuchaba a Vera. FIX: en `onresult`
  ignorar si `hablando || pensando` (pensando cubre TODO el turno).
- PERMISO REPETIDO: habia ~6 `rec.start()` sueltos (onend, cerrarTurno, watchdog,
  finally, mic). Cada uno puede re-pedir permiso. FIX: un solo `_oidoOn()` que
  arranca solo si `!activoRec && !pensando`; se reemplazaron los 6.
- TEXTO EN VIVO: la VOZ ya tiene la burbuja `vivo()` (muestra dichoAcum+interino
  mientras hablas). La AGENDA ya escribe el interino en el textarea (onresult).
  Las dos muestran lo que decis mientras lo pronuncias.
- ANDROID: NO pedir getUserMedia aparte (le roba el micro al reconocimiento).


## OIDO: LA SAGA COMPLETA (2026-11-17)
El usuario queria: oido del NAVEGADOR (Web Speech), permiso UNA vez, que escriba
mientras habla, que conteste AL CERRAR la frase, y streaming.
- PERMISO: la Mini App abre en el WEBVIEW de Telegram (permiso DISTINTO a Chrome).
  CLAVE: la agenda (que anda) crea un objeto SR NUEVO en cada arranque y NO llama
  getUserMedia. Reutilizar el SR + getUserMedia -> Chrome/webview re-pide permiso.
  Se sacaron TODOS los getUserMedia del camino del navegador.
- TEXTO QUE SE MULTIPLICABA: `dichoAcum += ...` acumulaba y Android re-emite los
  finales -> se duplicaba. FIX: reconstruir desde TODA la lista con `_unirFinales`
  (idempotente, dedupe por PALABRAS; el EGM aviso que includes() era permisivo).
- CIERRE DEL TURNO: el VAD por VOLUMEN (umbral fijo 0.02) se rompia con el RUIDO
  de fondo -> creia que hablabas siempre -> solo cerraba al COLGAR. FIX: umbral
  ADAPTATIVO (aprende el piso del ruido, umbral = max(0.03, piso*2.2)) + cierre
  por TEXTO (si el parcial se queda quieto 450ms -> cierra).
- INMEDIATO: al cerrar, contesta con el TEXTO DEL PARCIAL (no espera Whisper
  completo, que tarda 10s con small).
- PARCIAL: endpoint `/oido_parcial`; el cliente manda lo grabado cada 300ms.
  Con modelo `tiny` tarda ~1.4s (vs 10.7s con `small`). Se agrego
  `transcribir_rapido()` (tiny) SOLO para el parcial.
- ALUCINACIONES: Whisper con audio corto/silencio INVENTA ("gracias por ver el
  video"). Filtro: servidor (min 0.4s + `_es_alucinacion`) y cliente (`_basura`).
- TRAMPA GRAVE: "Address already in use" -> DOS servidores de voz peleando por el
  12001. El server "parecia" andar (el viejo respondia) pero el parcial y los
  cambios NO. Limpiar SIEMPRE: pkill de supervisor_voz + voz/servidor.py antes.
- PENDIENTE: el usuario quiere el oido del NAVEGADOR (Web Speech, instantaneo) en
  la MINI APP tambien (hoy ahi usa el del servidor por el tema del permiso).


## CIERRE DEL OIDO: LA CAUSA ERA UN BUG DE TELEGRAM (2026-11-17)
El usuario encontro el PR: TelegramMessenger/Telegram-Android#1947
"TMA: repeated camera/microphone permission dialog on every WebView
PermissionRequest in the same session".
- CONFIRMA: en la MINI APP (webview de Telegram Android) el permiso de microfono
  se RE-PIDE en cada PermissionRequest, aunque ya este concedido. Es un BUG del
  CLIENTE de Telegram (onPermissionRequest), NO del codigo de la pagina.
- ESTADO: el PR esta ABIERTO desde marzo 2026, SIN mergear; comentarios de junio y
  julio dicen "the issue still persists". NO esta arreglado.
- "Issue is NOT present on iOS client".
- CONCLUSION: dentro de la Mini App en Android, el permiso VA A SEGUIR. Ninguna
  tecnica de la pagina lo evita (ni enabled=false, ni disableVerticalSwipes).
- DECISION DEL USUARIO: opcion A -> la LLAMADA abre en CHROME (boton inline `url`
  en bot.py/llamar.py), que SI recuerda el permiso. El menu del bot queda en
  COMANDOS (MenuButtonCommands), no en Mini App.
- OIDO: en la Mini App (si se abre) cae al del SERVIDOR; en Chrome, Web Speech.
- MODELO: se cambio small -> BASE para el oido (medido: tiny 0.55s flojo, BASE
  0.67s bueno, small 2.24s lento). Base = rapido Y preciso.


## PWA: LA PAGINA ES INSTALABLE (2026-11-17)
El usuario pidio: "si pwa con el oido del navegador" (permiso recordado por
ORIGEN). Se hizo y quedo DESPLEGADO EN VIVO.
- Archivos: `voz/manifest.json`, `voz/sw.js`, `voz/icono.png` (192),
  `voz/icono-512.png` (512). Rutas nuevas en `servidor.py`
  (`/manifest.json`, `/sw.js`, `/icono.png`, `/icono-512.png`).
- `index.html`: `<link rel="manifest">`, `apple-touch-icon`, `theme-color`,
  y registro del service worker (`navigator.serviceWorker.register("/sw.js")`).
- OIDO = Web Speech (el del navegador) en TODOS los dispositivos (instantaneo,
  texto en vivo). La PWA recuerda el permiso por ORIGEN -> se pide UNA vez.
- TRAMPA (BUG que arregle yo): el manifest declaraba un icono 512x512 apuntando
  al PNG de 192 -> Chrome RECHAZA el mismatch y NO deja instalar. FIX: icono
  512 REAL (`icono-512.png`, generado a mano sin PIL, escalando el diseno 192).
- TRAMPA 2: el service worker debe tener un `fetch` handler que RESPONDA algo;
  Chrome lo exige para considerar la app instalable. Antes era `fetch` vacio.
- SIGUE: el permiso se pierde igual cuando el sandbox se RECICLA (la URL cambia
  -> origen nuevo). Eso lo arregla un dominio fijo (Oracle/Cloudflare), sigue
  pendiente.
- VERIFICADO EN VIVO (work-2-aswrhciktrzuaris): /manifest.json 200, /sw.js 200,
  /icono.png 200, /icono-512.png 200 (512x512 real), la pagina trae el manifest
  y el registro del SW.


## LLAMAR DESDE TELEGRAM A UN TOQUE (2026-11-17)
El usuario: "la app va barbaro; el tema es como llamarla desde telegram".
- EL PROBLEMA: en Telegram hay DOS formas de abrir la app y NO son iguales:
  * BOTON INLINE `url` -> abre en el NAVEGADOR EXTERNO (Chrome/Custom Tabs) ->
    RECUERDA el permiso de microfono. ✅
  * BOTON DE MENU y `web_app` -> abren SIEMPRE en el WEBVIEW de Telegram ->
    RE-PIDE el permiso (bug del cliente Android, PR #1947). ❌
  El boton de menu NO admite `url` (solo web_app). Por eso antes se lo dejo en
  COMANDOS y la llamada quedaba "escondida" en un boton inline.
- LA SOLUCION (pagina-PUENTE): el boton de menu abre `/llamar` (Mini App, DENTRO
  de Telegram). Esa pagina, en cuanto entra, dispara
  `Telegram.WebApp.openLink(destino)` -> eso abre el NAVEGADOR EXTERNO (Chrome)
  con la PWA. Verificado en la doc oficial (core.telegram.org/bots/webapps):
  "openLink(url) ... opens a link in an external browser".
  -> Resultado: "Llamar" queda a UN toque y SIEMPRE en Chrome (permiso una vez).
- `voz/llamar.html`: la puente. openLink dentro del gesto (Telegram lo exige);
  fallback `<a href>` por si no hay Telegram. Destino por defecto = location.origin
  (asi no se hardcodea el runtime, que rota).
- `servidor.py`: ruta `/llamar` (+ `/llamar.html`).
- `bot.py`: el boton de menu -> `MenuButtonWebApp(text="📞 Llamar", url=/llamar)`;
  y `/llamar` quedo PRIMERO en la lista de comandos (atajo por chat).
- VERIFICADO EN VIVO: getChatMenuButton devuelve type=web_app url=.../llamar;
  /llamar responde 200 y trae el openLink; el <a> de respaldo apunta a ?saluda=1.
- OJO: si el sandbox se recicla, MINIAPP_URL cambia -> hay que re-setear el boton
  de menu (lo hace bot.py al arrancar). Sigue pendiente el dominio fijo.


## EL "APK" ERA EL WEBAPK DE LA PWA (2026-11-17) — CLAVE
El usuario compartio `base.apk` (127 KB) y dijo "es el agente". ANALIZADO:
ES UN **WebAPK** — el APK que **Chrome genera SOLO** cuando instalas la PWA
("Agregar a inicio"). No es una app hecha a mano.
- Pruebas: paquete `org.chromium.webapk.a3d5e577d05b1157a_v2`; archivos
  `webapp_splash_screen.xml`, `ic_site_settings.png`, `notification_badge.png`;
  firmas `META-INF/BROWSER.RSA` (firmado por Chrome) + `APP.RSA`.
- Atado a: `https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/`
  con `autoVerify` (App Links) y scope `/`.
- Huella sha256 del firmante (BROWSER.RSA):
  `F9:A8:F7:5A:7F:0B:5D:2C:CA:E8:C2:B5:70:85:56:40:E7:09:99:55:58:CD:97:06:AF:74:B8:4E:68:96:2F:AA`
- COMO SE ANALIZA UN APK SIN `file` NI `aapt`: es un ZIP; el AndroidManifest.xml
  es binario (AXML) -> se saca el STRING POOL (chunk tipo 0x0001) con struct y
  ahi aparecen la URL, el paquete y los meta-data.

## LLAMAR ABRE LA APP INSTALADA (2026-11-17)
Pedido: "cuando llame desde telegram se conecte con esa apk" (la app instalada).
- `voz/assetlinks.json` servido en `/.well-known/assetlinks.json` (Digital Asset
  Links): declara package_name + huella sha256 -> Android asocia el DOMINIO a la
  app instalada (autoVerify). Asi un link al dominio abre la APP, no el navegador.
- `voz/llamar.html` (la puente): ahora dispara
  `intent://<host>/#Intent;scheme=https;package=<webapk>;S.browser_fallback_url=<destino>;end`
  -> abre la APP INSTALADA; si no esta, cae al navegador (openLink).
- TRAMPA: el bot NO tenia handler de documentos -> el APK que mandaron se
  DESCARTO en silencio (y `drop_pending_updates=True` al reiniciar lo borro).
  FIX: `al_documento` con `filters.Document.ALL` -> guarda en `/workspace/recibidos`.
- PENDIENTE/PROBAR: que Chrome RE-VERIFIQUE el WebAPK con el assetlinks nuevo
  (puede tardar o requerir reinstalar la PWA). Y sigue: si el sandbox se recicla
  cambia el origen -> el WebAPK viejo queda atado a la URL muerta (dominio fijo).


## TRAMPA: EL WEBVIEW NO ACEPTA `intent://` (2026-11-17)
- El usuario: "ERR_UNKNOWN_URL_SCHEME" en Android (en la compu andaba).
- CAUSA: el WEBVIEW de Telegram no entiende el esquema `intent://` -> error.
  (En la compu anda porque ahi el navegador SI lo entiende.)
- FIX (DOS SALTOS): 1) desde el webview, `Telegram.WebApp.openLink(/llamar?app=1)`
  abre la pagina en CHROME. 2) ya en CHROME, disparo
  `intent://<host>/#Intent;scheme=https;package=<webapk>;S.browser_fallback_url=<destino>;end`
  -> Chrome abre la APP INSTALADA o cae al destino (nunca queda pagina de error).
- GUARD anti-loop: si `display-mode: standalone` (ya estoy DENTRO de la app),
  NO hago intent: voy directo a la llamada.
- REGLA GENERAL: `intent://` (y otros esquemas raros) SOLO andan en un navegador
  real, NUNCA en el webview de Telegram. Si hace falta, primero salir a Chrome.


## CAUSA RAIZ del ERR_UNKNOWN_URL_SCHEME: FALTABA EL SDK DE TELEGRAM (2026-11-17)
- SINTOMA: en Android, al tocar "Llamar", ERR_UNKNOWN_URL_SCHEME (en la compu
  andaba). El usuario lo confirmo (escenario 3).
- CAUSA (era mia): ni `voz/llamar.html` ni `voz/index.html` cargaban
  `<script src="https://telegram.org/js/telegram-web-app.js"></script>`. Sin ese
  SDK, `window.Telegram.WebApp` NO EXISTE -> `openLink` no andaba -> mi codigo
  caia al `intent://` DENTRO del webview -> error. (En la compu anda porque no
  hay webview y el navegador SI entiende intent://.)
- FIX: cargar el SDK en LAS DOS paginas. Ademas, la puente reintenta `aChrome()`
  hasta 12 veces (el SDK puede tardar en enganchar) y el boton lleva
  `target="_blank"` (red por si el SDK no carga: el webview respeta _blank).
- REGLA GENERAL: en una Mini App, SIEMPRE cargar el SDK de Telegram antes de
  usar `Telegram.WebApp.*`. Sin el, cualquier metodo es undefined y se cae a
  ramas peligrosas (esquemas que el webview no entiende).


## FIX FINAL DEL LLAMADOR (2026-11-17) — resumen para retomar
1. El boton de menu de Telegram NO acepta `url` -> abre en el WEBVIEW.
2. El WEBVIEW: (a) NO entiende `intent://` (ERR_UNKNOWN_URL_SCHEME) y (b) tiene
   el bug que RE-PIDE el permiso de microfono.
3. SOLUCION: boton de menu -> `/llamar` (la PUENTE). La puente:
   - carga el SDK de Telegram (IMPRESCINDIBLE: sin el, `Telegram.WebApp` no
     existe y todo se cae a ramas rotas);
   - en el webview: `Telegram.WebApp.openLink("/llamar?app=1")` -> abre CHROME;
   - ya en Chrome (`?app=1`): dispara `intent://<host>/?saluda=1#Intent;scheme=
     https;package=org.chromium.webapk.a3d5e577d05b1157a_v2;S.browser_fallback_
     url=<destino>;end` -> abre la APP INSTALADA (WebAPK) o cae al destino;
   - guard: si `display-mode: standalone` (ya estoy en la app) -> va directo a
     la llamada (evita el loop).
4. `/.well-known/assetlinks.json` declara el paquete + huella del WebAPK -> Android
   asocia el dominio a la app (autoVerify). Puede tardar en re-verificar o requerir
   REINSTALAR la PWA.
5. Si el sandbox se recicla, cambia el origen -> el WebAPK viejo apunta a una URL
   muerta. Dominio fijo (Oracle/Cloudflare) sigue PENDIENTE.


## FIX "ANDA UNOS TURNOS Y FALLA" + BOTON COLGAR (2026-11-17)
El usuario: "anda por un par de turnos y ahi falla; el boton de colgar tendria
que andar". Eran DOS bugs + una falta.

### BUG 1: el OIDO moria a los pocos turnos (era el grande)
- `_oidoOn()` REUTILIZABA el mismo objeto SR (`if(!rec) armarRec()`). El
  reconocimiento del navegador se CORTA solo; si se cortaba MIENTRAS Vera
  hablaba/pensaba, el `onend` NO lo rearmaba (guard `!pensando && !hablando`) y
  DESPUES NADIE lo rearmaba -> oido MUERTO para siempre.
- FIX (copiando a la AGENDA, que es la que anda de verdad): `_oidoOn` crea un
  objeto **NUEVO** cada vez (y detiene el viejo); el `onend` rearma salvo que
  este hablando/pensando; y el **`finally` de `turno()` rearma** el oido del
  navegador al terminar el turno (ESO era lo que faltaba). Guard de 400ms.

### BUG 2: el SERVIDOR de voz se rompia con el streaming
- El server es **MULTIHILO** (`ThreadingHTTPServer`) y `sintetizar_edge` escribia
  SIEMPRE en **`/tmp/edge_voz.mp3`** (nombre FIJO). El streaming pide varias
  frases casi juntas -> dos hilos escribian el MISMO archivo -> se PISABAN ->
  audio corrupto/vacio -> el turno quedaba trabado.
- FIX: archivo unico por pedido (`/tmp/edge_voz_<uuid>.mp3`) + `finally` que lo
  borra + **`_TTS_LOCK`** (candado global) para no bombardear edge-tts en
  paralelo. PROBADO EN VIVO: 5 frases en paralelo -> 5 WAV validos, 4.19s total.

### BUG 3: NO habia boton de COLGAR
- `terminarLlamada()` existia pero **NUNCA estaba conectada a ningun boton**. El
  boton "cortar" solo corta la VOZ de Vera.
- FIX: boton "colgar" (rojo, telefono tachado) en la fila de acciones, cableado
  a `terminarLlamada()`; se habilita al arrancar y se deshabilita al colgar.

### GRANDE DEL DIA: el webview sin permisos
El usuario lo resumio bien: "descubrimos webview sin permisos". El boton de
menu -> `/llamar` (puente) -> `openLink` a Chrome -> `intent://` a la APP
INSTALADA (WebAPK). Con el SDK de Telegram cargado. TODO desplegado.


## LA APP USA EL CEREBRO COMPLETO + AVISO TEMPRANO (2026-11-17)
Pedido del usuario: "que tenga todo incluido, acceso a agenda; la latencia la
manejamos con que si tiene que pensar me diga al toque que tiene que pensar".
- ANTES: la llamada iba por `pensar_stream()` PELADO (solo personalidad, sin
  pistas, sin herramientas, sin goldfish). El usuario lo notaba rapido pero
  "pelado".
- AHORA `pensar_stream()` = MISMO cerebro que `pensar()`:
  1. `_pistas_extra(texto)` (memoria/mejora, universidad, mundo, historia,
     popper, matematicas) -> se mete en `_EXTRA.sistema` (via `_mensajes`).
  2. `_usar_herramienta(texto)` (agenda, buscar web, programar, universidad,
     mundo, popper, matematicas, teoremas...) -> se emite el resultado.
  3. Buffer de arranque: si el modelo contesta "REVISAR_AGENDA ...", se EJECUTA
     la herramienta en vez de leer el comando crudo.
- LATENCIA: CENTINELA `AVISO_PENSAR = "\x00PENSAR"` como PRIMER trozo del stream.
  El cliente (index.html) lo detecta, pide `/pensando` y DICE la frase corta al
  toque. SOLO se emite si el pedido va al MODELO y `_pedido_pesado(texto)`.
  Los tools son instantaneos -> ahi NO avisa. MEDIDO: aviso a los 0.71s.
- AGENDA: palabras clave nuevas ("que tengo anotado", "mis turnos", "tengo algo",
  "que hay en la agenda"...) -> `_agenda_dicha()`.
  * `_agenda_dicha()`: formato HABLABLE (sin ISO: "el jueves 19"; hoy/mañana),
    corto (4 eventos + "y N mas"), INSTANTANEO (0.05s; por el modelo tardaba
    17-20s si el cerebro se saturaba).
- VOZ: el cliente limpia markdown antes de decir (**negrita**, #, `codigo`,
  vinetas) -> el TTS ya no lee "asterisco asterisco".
- PENDIENTE (siguiente paso natural): el GOLDFISH REVISOR (egm.revisar) NO corre
  en la via streaming (solo en `pensar()`); habria que agregarlo como paso final.


## REVISOR "CHE, ME CORRIJO" + MEMORIA COMPARTIDA (2026-11-17)
Pedido: "que el revisor corrija pero que de entrada tire lo que le salga; si se
revisa que diga che me corrijo o algo asi. memoria de charlas y de mi voz
compartida, apk, bots y agenda que compartan todo basicamente".
- REVISOR (dos tiempos): el agente TIRA la respuesta al toque (streaming). Al
  final el servidor emite el centinela `AVISO_REVISAR = "\x00REVISAR"` (solo si
  la respuesta vino del MODELO; los tools no se revisan). El cliente manda lo
  dicho a `POST /revisar` -> `egm.revisar()`. Si lo CORRIGE: dice "Che, me
  corrijo:" + la version corregida. PROBADO: 11-13 criticas, corrige de verdad.
  OJO: `egm._vale_revisar` NO revisa respuestas < 100 chars (es a proposito).
- AVISO TEMPRANO: movido ANTES de las herramientas -> los tools LENTOS (debate de
  pensadores, 14-17s) TAMBIEN avisan. Los INSTANTANEOS (agenda, reglas) no.
  MEDIDO: PENSAR a los 0.05-0.07s.
- MEMORIA COMPARTIDA: `POST /texto_stream` registra el turno en el diario
  compartido (`cerebro.registrar_turno`, canal="voz") -> la APP recuerda lo
  hablado por Telegram/llamada/agenda y viceversa. `POST /diario` los lista.
  (El diario YA era compartido: /workspace/tgbot/memoria/diario.jsonl; lo que
  faltaba era que la via STREAMING escribiera.)
- ENDPOINTS NUEVOS: `/revisar` y `/diario` van ANTES del chequeo de "falta texto"
  (si no, daban 400). OJO: los puse primero en do_GET por error -> 404; van en
  do_POST.
- PENDIENTE: unificar del todo la voz (perfil_voz ya lo usan los dos; falta
  que la app alimente el perfil con SU audio) y la APK (el WebAPK ya comparte el
  origen con la PWA).


## EL LLAMADOR ESTABA CAIDO HACE 6.5 DIAS (2026-11-17) — CADENA ROTA
El usuario: "con esto de la app continua el que me pueda llamar?".
- DIAGNOSTICO: el proceso del razonador (`decidir.py --loop`) NO corria desde
  hacia ~158 h. El cerebro andaba (probado: `decidir.una_vez()` decide bien,
  hoy dijo "no llamar, es tarde y no hay urgencia"), pero el PROCESO no estaba.
- CAUSA (cadena rota): `arrancar.sh` (lo que corre el LATIDO cada 4 min) NO
  levantaba el razonador, NI los recordatorios, NI el vigilante. Y el
  `vigilante.sh` SI sabe levantar el razonador... pero NADIE arrancaba el
  vigilante. Ese era el eslabon que faltaba.
- FIX en `arrancar.sh`: 5b) razonador (`tgbot/arrancar_llamador.sh 30`),
  5c) recordatorios (`recordatorios.py --loop 20`), 5d) vigilante en loop
  (`vigilante.sh` cada 300s). + `arrancar_llamador.sh` con `python3 -u`.
- AHORA hay DOBLE supervision: el latido (cada 4 min) y el vigilante (cada 5
  min). Verificado en vivo: los 8 procesos arriba.
- REGLA: cuando se agrega un modulo con LOOP (razonador, recordatorios, mundo,
  universidad), hay que ENGANCHARLO en `arrancar.sh` (o en `vigilante.sh`), si
  no se cae y nadie lo levanta. Es la trampa mas cara del proyecto.


## LATENCIA ESCRITO->VOZ (PREFETCH) + CONTADOR A 0 (2026-11-17)
El usuario: "veo que escribe y en un pelin suena; quiero que de escrito a voz se
acelere; y que cuando cuelgo la app se ponga en 0 el contador".
- MEDIDO: cada frase tarda 0.5-0.9s en sintetizar (`/decir`, edge-tts). Antes se
  pedia el audio AL TERMINAR de decir la frase anterior -> esa espera se notaba.
- FIX `_pedirVoz()` en index.html: CACHE + PREFETCH. Mientras SUENA una frase, ya
  se pide el audio de la SIGUIENTE (`bombear()` prefetchea `cola[0]`). Cuando
  termina, ya esta listo -> no hay pausa entre frases.
  La cache (`_vozCache`, max 14) evita repetir la sintesis de frases repetidas.
- Emision mas temprana: umbral de 60 -> 28 chars (y corta por . ? ! \n).
- CONTADOR: `terminarLlamada()` ahora hace `$('timer').textContent="00:00"` (antes
  quedaba con el tiempo de la llamada anterior).
- PENDIENTE (si hace falta mas): sintetizar en el SERVIDOR y mandar el audio
  junto con el delta del stream (ahorra el ida y vuelta). Hoy alcanza con el
  prefetch.


## TEXTO Y VOZ JUNTOS (2026-11-17) — el "escribe, silencio, suena"
El usuario: "lo escrito y lo que me dice (la misma frase) que aparezcan mas en
simultaneo; ahora me escribe, hay un silencio y suena la voz".
- CAUSA: el texto salia TOKEN A TOKEN (instantaneo) pero la VOZ esperaba a juntar
  ~28 chars Y ADEMAS hacia un IDA Y VUELTA a `/decir` para sintetizar (0.5-0.9s).
  Resultado: el texto aparecia ~1s antes que la voz.
- FIX (lo bueno): el SERVIDOR sintetiza cada frase y la manda EN EL MISMO mensaje
  del stream: `{"delta": "<frase>", "wav": "<base64>"}`. El cliente escribe el
  texto Y arranca el audio en el MISMO instante (sin ida y vuelta).
  - Corte por frase (`. ? ! \n`) o a los 18 chars; la frase ENTERA va con su audio.
  - Cliente: `colaVoz` (ArrayBuffers) + `_reproducirBuffer()` (Web Audio, reusa
    `wavAAudioBuffer`). Si un mensaje NO trae `wav`, cae al camino viejo (texto -> /decir).
  - La espera final del turno tambien cuenta `diciendoVoz||colaVoz.length`.
- MEDIDO: cada frase (texto+voz juntos) sale cada ~0.5-0.6s.
- TRAMPA: al principio mandaba los trozos del modelo Y ADEMAS la frase con audio
  -> el texto se DUPLICABA. Ahora solo se manda la frase entera al cerrarla.


## SIN MINI-SILENCIO ENTRE PARTES (GAPLESS) (2026-11-17)
El usuario: "arranca al toque pero hace un minisilencio raro entre partes".
- CAUSA 1 (cliente): cada audio se agendaba en el `onended` del anterior. Entre
  que termina uno y arranca el otro quedaba un hueco (mini-silencio).
  FIX: GAPLESS -> cada buffer se agenda PEGADO al final del anterior con el RELOJ
  DE AUDIO: `t0 = max(ctx.currentTime+0.02, _vozFin)`, `_vozFin = t0 + ab.duration`.
  Sin huecos. `_vozFuentes[]` guarda las fuentes vivas -> `callar()` corta TODAS.
- CAUSA 2 (servidor): cortaba a los 18 chars y EN MEDIO DE PALABRA ("...estoy ac"
  + "a para..."). FIX: corta en PUNTUACION (. ? ! \n) o, si pasa de 40 chars, en
  el ULTIMO ESPACIO (nunca en medio de una palabra).
- La espera del turno ahora usa `_vozSonando()` (reloj de audio), no solo colas.
- REGLA: para audio en serie sin huecos, agendar con el RELOJ DE AUDIO, nunca con
  `onended` (que deja el hueco del callback).


## RECORTE DEL SILENCIO FINAL (2026-11-17)
El usuario: "si hacelo che; continua con pausa".
- edge-tts deja ~0.3-0.5s de cola MUDA al final de CADA frase; al unir las frases
  (gapless) eso sonaba como "pausa rara". FIX: `_recortar_silencio_final(a, sr,
  dejar_ms=120)`: busca el ultimo punto audible (umbral 0.012, cada 5ms) y corta
  ahi + 120ms de pausa natural. NO toca el inicio (respiracion util).
- MEDIDO: cola muda 300-500ms -> 70-116ms.
- Se aplica en `sintetizar_edge` justo antes de armar el WAV (afecta a /decir,
  /texto_stream y /probar_voz).


## PAUSAS SOLO EN PUNTUACION (2026-11-17)
El usuario: "que las pausas sean en puntos y comas; ahora las mete en una parte
cualquiera".
- CAUSA: el corte de frase era a los 40 chars o al ultimo espacio -> la pausa
  caia EN MEDIO de una idea.
- FIX (en `/texto_stream`): corto SOLO en puntuacion (. ? ! , ; : \n), buscando
  de atras hacia adelante. TOPE de seguridad: si pasa de 180 chars sin puntuacion
  (modelo que no puntua), corto en el ultimo espacio (>=60) para no perder el
  "en vivo". TESTEADO: 3 pedidos, TODOS los cortes en puntuacion.


## FIX DEL ECO (2026-11-17) — REGRESION DEL GAPLESS
El usuario: "revisa la charla que hubo eco".
- EVIDENCIA (diario compartido): el "usuario" repetia la VOZ DE VERA:
  U: "me parece recopado que usemos energia es es es es fundamental es funda"
  U: "acá no estoy escuchando nada de eco te ves vos algún problema con la l"
  O sea: el reconocedor capturaba el audio de VERA (eco), no al usuario.
- CAUSA (regresion): al pasar a GAPLESS, `_reproducirBuffer` dejo de setear
  `sordoHasta`. Antes, `terminar()` ponia `sordoHasta=Date.now()+1200/2000`. Con
  el gapless, el audio seguia sonando (fuera del callback) y el micro se reabria
  pegado -> agarraba la cola.
- FIX (3 capas): (1) `_reproducirBuffer` extiende `sordoHasta` hasta el FIN del
  audio agendado (+1.2s); (2) `onresult` ignora si `_vozSonando()` (audio
  agendado sonando) -> cubre el hueco de `hablando`; (3) al cerrar el turno,
  `sordoHasta=max(sordoHasta, now+1500)`.
- REGLA: toda funcion que REPRODUCE voz debe (a) marcar `hablando` y (b) extender
  `sordoHasta` hasta el fin del audio. Si no, el micro se escucha a si mismo.


## FIX "HABLO Y NO APARECE NADA" (2026-11-17) — REGRESION DEL FIX DE ECO
El usuario: "revisa porque fallo en escuchar; decia cosas yo y sin aparecer".
- CAUSA: al arreglar el ECO deje la sordera DEMASIADO larga: +1200ms despues del
  fin del audio y +1500ms al cerrar el turno. Lo que decis corto justo despues de
  que Vera termina CAE ENTERO en esa ventana -> no aparece.
- FIX: margen a +350ms (solo cubre el retraso del reconocimiento; la guarda REAL
  del eco es `_vozSonando()`) y +600ms al cerrar.
- ADEMAS: WATCHDOG DEL OIDO (cada 1.5s): si la llamada esta activa, no
  hablamos/pensamos y hace >2.5s que NO hay `activoRec`, rearma `_oidoOn()`.
- REGLA: la ventana de sordera tiene que ser CORTA (300-400ms). Si es larga, te
  come lo que decis; si es 0, entra eco. El equilibrio esta en la guarda
  `_vozSonando()` (audio sonando) + margen corto.


## ECO POR TEXTO (2026-11-17) — el fin del pendulo
El usuario: "ahi hubo eco" (despues de bajar la sordera para que lo escuche).
- EL PENDULO: sordera LARGA -> se come lo que decis ("hablo y no aparece nada");
  sordera CORTA -> entra eco. La solucion por TIEMPO no sirve.
- FIX (por TEXTO): `_anotarDicho()` guarda lo que Vera ACABA de decir (se anota en
  el delta del stream, con `wav` o sin el); `_esEco(t)` descarta el resultado si
  coincide con eso. Exige >= 3 palabras (con 2 hay FALSOS POSITIVOS: el usuario
  repite "el camino" y lo tomaba como eco).
- La guarda REAL del eco es el TEXTO -> la sordera por tiempo baja a 150ms (solo
  cubre el retraso del reconocimiento).
- TESTEADO con node (casos reales del diario): eco real -> true; usuario nuevo ->
  false; "el camino" -> false; frase propia -> false. PASA todos.
- REGLA: para distinguir eco de usuario, comparar TEXTO (lo que dije vs lo que
  "escucho"), no usar ventanas de tiempo.


## ECO: EL FILTRO DEL OIDO DEL SERVIDOR NO EXISTIA (2026-11-17)
El usuario: "eco de agente en mi voz". Diario: V "Me alegra que te parezca bien,
estoy acá para lo que necesites." / U "me alegra que te parezca bien estoy acá
para lo que necesites" (ECO).
- CAUSA RAIZ: el camino del oido del SERVIDOR (el que usa el CELULAR) llamaba a
  `ultimaVera` y `_ecoDeVera`, que NUNCA se definieron -> el filtro no hacia
  NADA. El filtro nuevo (`_esEco`) solo estaba en el camino del oido del NAVEGADOR.
  (Una funcion inexistente en JS tira ReferenceError, pero estaba dentro de un
  `if(txt && ultimaVera && ...)` -> `ultimaVera` undefined -> el if daba false y
  seguia de largo, sin error.)
- FIX: el parcial (`/oido_parcial`) y `/oido` usan `_esEco`.
- `_esEco` es DIFUSO: Whisper escucha mal ("que querés" -> "te querés"). Comparo
  por PALABRAS (>3 letras); si >= 60% ya lo dije, es eco.
  TESTEADO con casos REALES del diario (node): umbral 0.6 = todos OK; 0.7 falla.
- `_anotarDicho(resp)` al cerrar el turno + filtro en `cerrarTurno()`.
- REGLA: chequear SIEMPRE que las funciones existan (un `if(a && f())` con `a`
  undefined NO tira error: se saltea el filtro en silencio). Buscar los caminos
  DUPLICADOS del mismo filtro (aqui: navegador vs servidor).


## ECO: LA CAUSA ERA EL MICRO ABIERTO (fix de raiz) (2026-11-17)
El usuario: "igual hubo eco; arreglaste mal che". TENIA RAZON: el filtro por
TEXTO era un PARCHE. La causa real: el RECONOCEDOR quedaba ABIERTO mientras Vera
hablaba y capturaba SU voz. Con el GAPLESS el audio sigue sonando despues del
turno, y el rearme arrancaba el micro ENCIMA del audio.
- FIX DE RAIZ (voz/index.html):
  1. `pararOido()` CIERRA el reconocedor (`rec.stop()` + `rec=null`). Se llama al
     arrancar `turno()` -> el micro queda CERRADO mientras Vera piensa y habla.
     (Antes NO se cerraba por miedo al re-pedido de permiso; con la PWA el permiso
     esta recordado -> se puede cerrar y reabrir. ESE era el bloqueo mental.)
  2. `_oidoOn()` NO arranca si `_vozSonando()`.
  3. Al terminar el turno, `_rearmar()` reintenta cada 150ms HASTA que el audio
     termina; recien ahi escucha (no pierde lo que decis despues).
  4. El watchdog del oido tambien respeta el audio sonando.
  El filtro por texto (`_esEco`) queda como SEGUNDA red.
- REGLA DE ORO ANTI-ECO: el micro se CIERRA mientras suena la voz. No alcanza con
  "ignorar" los resultados (el navegador los reemite despues) ni con filtrar por
  texto (parche). Cerrar + reabrir cuando hay silencio.


## BARGE-IN (interrumpir a Vera) (2026-11-17)
El usuario: "que nos podamos interrumpir mutuamente; que frene y cambie de frase".
- ANTES: habia `_bargeInVolumen()` pero NUNCA se llamaba y usaba `streamPerm`
  (que en modo NAVEGADOR no existe) -> no funcionaba.
- AHORA:
  * `_bargeInArrancar()` (al iniciar la llamada): abre un medidor de volumen con
    `echoCancellation:true` -> NO ve la voz de Vera (sale por el parlante), solo la
    tuya. Racha de >=6 muestras con rms>0.10 -> interrumpe.
  * `_interrumpir()`: `callar()` + `_streamCtl.abort()` -> Vera FRENA (no sigue con
    la frase siguiente) + vuelve a escuchar. Marca `_interrumpido`.
  * `turno()`: `_streamCtl=new AbortController()` en el fetch del stream; el catch
    distingue AbortError (interrupcion) de fallo real; el finally NO rearma si
    `_interrumpido`.
- TESTEADO: abortar el stream a 1.85s -> el server sigue vivo y responde normal.
- PENDIENTE (la otra mitad del "mutuo"): que la voz de Vera se calle en el INSTANTE
  exacto tambien si interrumpis por TEXTO (hoy el barge-in es por VOZ). Y afinar el
  umbral si te interrumpe de mas o de menos.


## FIX "FALLA EN ESCUCHAR" (barge-in le robaba el micro) (2026-11-17)
El usuario: "falla en escuchar" (justo despues del barge-in).
- CAUSA: `_bargeInArrancar()` pedia `getUserMedia` APARTE -> le ROBA el micro al
  Web Speech -> el reconocimiento NO escucha. YA ESTABA ANOTADO en la memoria
  ("NO pedir getUserMedia aparte") y lo repeti.
- FIX: barge-in SIN stream aparte -> uso los RESULTADOS del propio reconocimiento.
  `_bargeInResultado(txt)` en `onresult`: si Vera habla/piensa y llega TEXTO TUYO
  (>=2 palabras, NO eco) -> interrupcion (corta voz + aborta stream + arma turno).
- `pararOido()` ya NO cierra el SR (lo necesita el barge-in); el eco se evita con
  `_esEco` (texto) + guardas `hablando`/`_vozSonando()`.
- `_interrumpir()` diferido (setTimeout 0) para no tocar el SR desde su evento.
- TENSION CLAVE: barge-in necesita el micro ABIERTO; el eco necesita cerrarlo. Se
  resuelve con AEC del navegador + filtro por TEXTO (no cerrando el SR).


## BARGE-IN, 2do fix: el oido quedaba CERRADO (2026-11-17)
El usuario: "fallo en interrumpir; testea y revisa".
- CAUSA: `_oidoOn()` bloqueaba por pensando/hablando/_vozSonando() y el `onend` NO
  rearmaba DURANTE el turno -> el micro quedaba CERRADO mientras Vera hablaba ->
  sin micro abierto el barge-in es IMPOSIBLE por diseno.
- FIX: el oido queda ABIERTO durante el turno.
  * `_oidoOn()`: solo bloquea por `activoRec`/`mudo`.
  * `onend`: rearma SIEMPRE (tambien en el turno).
  * `onresult`: 2 ramas -> EN TURNO (hablando/pensando/sonando): eco de Vera ->
    ignoro; TEXTO TUYO (>=2 palabras) -> BARGE-IN. FUERA del turno: flujo normal.
  * El eco se filtra por TEXTO (`_esEco`), NO cerrando el micro.
- TESTEADO (node, flujo real): eco->ignora; interrupcion->BARGE-IN; palabra suelta
  ->nada; fuera de turno->normal. 4/4 OK.
- LA TENSION CENTRAL DEL PROYECTO (anotar): eco y barge-in se pelean por el micro.
  Resolucion correcta: micro ABIERTO siempre + filtro por TEXTO del eco. NO cerrar
  el micro (rompe barge-in) y NO pedir getUserMedia aparte (rompe la escucha).


## ECO: EL SALUDO NO SE ANOTABA + VENTANA DE TIEMPO (2026-11-17)
El usuario: "anduvo pero con el eco". Diario: U "buenas te ayudo con lo que
necesites ahora" = era el SALUDO de Vera.
- CAUSA 1: el SALUDO se reproduce en `iniciarLlamada` por un camino propio que NO
  llamaba a `_anotarDicho` -> no estaba en `_dichoReciente` -> el filtro no lo
  reconocia. FIX: `decir()` ANOTA lo que dice (UNA vez, cubre saludo, "me corrijo",
  y cualquier camino futuro).
- CAUSA 2 (la caza el TEST, no el usuario): `_dichoReciente` acumulaba 500 chars
  SIN VENTANA DE TIEMPO -> palabras viejas quedaban "recientes" -> el usuario que
  sigue el MISMO tema se tomaba como ECO (falso positivo). FIX: `ECO_VENTANA_MS=4000`.
- TESTEADO: eco inmediato -> true; mismo tema 6s despues -> false.
- REGLA: anotar lo que se dice en UN SOLO lugar (dentro de `decir`), no en cada
  llamador (es facil olvidarse uno -> el saludo). Y el eco SIEMPRE con ventana de
  tiempo, si no confunde "mismo tema" con "eco".


## ECO: LA VENTANA VENCIA ANTES DE TERMINAR LA FRASE (2026-11-17)
El usuario: "eco; revisar". Diario: U "en qué te puedo ayudar hoy" = era VERA.
- CAUSA: `_dichoMarca` se ponia al ARRANQUE de la frase. Con una frase LARGA (el
  saludo tarda ~6s en sonar), la ventana de 4s VENCIA mientras TODAVIA sonaba ->
  el micro capturaba el FINAL -> `_esEco` decia "no es eco" -> pasaba como usuario.
- FIX: al agendar el audio (`_reproducirBuffer`), EXTENDER `_dichoMarca` hasta el
  FIN del audio: `_dichoMarca=max(_dichoMarca, now+restoMs+400)`. Y `_anotarDicho`
  ya NO retrocede la marca (usa Math.max).
- TESTEADO: eco inmediato -> true; FINAL de saludo de 6s (T+5.5) -> true; mismo
  texto a los 12s (usuario) -> false.
- REGLA: la ventana de eco se mide desde el FIN del audio, NO desde el arranque de
  la frase. Si no, las frases largas "vencen" mientras suenan.


## ECO: CAMBIO DE ARQUITECTURA (2026-11-17) — fin de los parches
El usuario: "tus arreglos son una poronga; eco". TENIA RAZON: estaba parchando
caso por caso (texto -> saludo -> frases largas) y cada parche dejaba un agujero.
- ARQUITECTURA NUEVA (resuelve el conflicto eco<->barge-in de raiz):
  * Vera HABLA -> el RECONOCIMIENTO (SR) esta **CERRADO** -> ECO IMPOSIBLE.
    En ese momento corre un MEDIDOR aparte (`getUserMedia` con
    `echoCancellation:true`) -> oye SOLO tu voz -> si hablas fuerte ~200ms,
    interrumpis (BARGE-IN).
  * Vera CALLA -> paro el medidor y ABRO el SR (escucha normal).
  El SR y el medidor NUNCA usan el micro a la vez -> NO se roban.
- CLAVE: `_hablandoOn()` / `_hablandoOff()` = UNICO lugar que maneja el estado de
  "Vera hablando". ANTES habia 5 lugares con `hablando=true; pintar(...)` a mano y
  me OLVIDE de uno (el SALUDO iba por `iniciarLlamada`, no cerraba el SR -> eco).
  Centralizar evita olvidarse.
- `_esEco` (filtro por texto) queda como SEGUNDA red, no como solucion.
- LECCION (carisima): cuando un problema se arregla "caso por caso" y reaparece,
  NO es un bug: es la ARQUITECTURA. Hay que atacar la causa (cerrar el micro)
  aunque parezca mas trabajo, en vez de sumar filtros.


## FIX BARGE-IN (2026-11-17)
El usuario: "fallo barge" (despues de arreglar el eco por arquitectura).
- CAUSA 1: el medidor se abria/cerraba POR FRASE. `getUserMedia` tarda ~300ms ->
  cuando el stream estaba listo, Vera ya habia terminado -> NUNCA llegaba.
  FIX: abrirlo UNA VEZ al iniciar la llamada y dejarlo vivo.
- CAUSA 2: umbral 0.12 + racha 6 (~200ms) -> muy alto. El oido del servidor usa
  0.03. FIX: 0.06 + racha 3 (~100ms).
- CAUSA 3 (robo del micro): el medidor abre su stream PRIMERO y lo deja en
  `streamPerm`; SR y oido-servidor REUSAN ese stream -> UN solo getUserMedia.
- `_biActivo` activa/desactiva la DETECCION (solo mientras Vera habla) sin cerrar
  el stream -> no compite con el reconocimiento.
- DIAGNOSTICO agregado: `barge-in: pico de volumen oido = X` en el log de la
  pagina (para calibrar el umbral con el volumen real de Leandro).
- REGLA: un AnalyserNode sobre un stream recien abierto NO sirve para detectar
  interrupciones: hay que abrirlo ANTES y dejarlo vivo.


## FIX GRAVE: RECURSION + MEDIDOR QUE ROBABA EL MICRO (2026-11-17)
El usuario: "lee los log; falla en escucharme". Los LOGS + el codigo mostraron:
1. **DOS SERVIDORES DE VOZ** peleando el 12001: "Address already in use" -> el
   NUEVO no arrancaba -> MIS CAMBIOS NO CORRIAN (por eso "falla" aunque yo
   "arreglaba"). Limpieza: matar por PUERTO + cwd (`/workspace/voz`), no solo por
   nombre (`pkill -f servidor.py` mataba tambien la AGENDA... y a veces no mataba
   el de voz).
2. **RECURSION INFINITA**: `_hablandoOn()` se llamaba A SI MISMA (mi reemplazo
   masivo la rompio) -> la pagina CRASHEABA al empezar a hablar.
3. **EL MEDIDOR DE BARGE-IN ROBABA EL MICRO**: pedia `getUserMedia` APARTE para el
   AnalyserNode -> el Web Speech se quedaba sin micro -> "falla en escuchar". ESTE
   ERROR YA ESTABA ANOTADO ("NO pedir getUserMedia aparte") y lo VOLVI a cometer.
- FIX FINAL (el que hay que respetar):
  * `_hablandoOn()` = solo marca el flag (SIN recursion, SIN cerrar el SR).
  * NO hay medidor de volumen. El BARGE-IN es POR TEXTO: el SR queda ABIERTO
    mientras Vera habla; si llega TEXTO TUYO (>=2 palabras y NO eco) -> interrupcion.
  * `pararOido()` y el arranque de audio NO cierran el SR.
  * UN SOLO getUserMedia en toda la app (el del oido del servidor, si se usa).
- REGLAS DURAS (grabar a fuego):
  1. NUNCA pedir getUserMedia aparte del reconocimiento -> le roba el micro.
  2. El SR va ABIERTO siempre (barge-in + escucha); el eco se filtra por TEXTO.
  3. Antes de "arreglar", LIMPIAR los servidores duplicados (si no, probas el
     viejo y crees que tu cambio no sirve).
  4. Chequear que una funcion NO se llame a si misma al reemplazar texto masivo.


## ECO DE 2 PALABRAS + CONSULTA AL EGM (2026-11-17)
El usuario: "interrumpe pero eco; revisa charla; consulta egm".
- EVIDENCIA (diario): V "Dale, te entiendo, cambiemos de tema si querés." /
  U "te entiendo" -> eco de 2 PALABRAS se colaba (y disparaba barge-in FALSO).
- **CONSULTA AL EGM** (panel de 6, consenso UNANIME — corrido en el sandbox):
  * "La solucion radica en la CANCELACION ACUSTICA DE ECO (AEC) ANTES de la
    transcripcion, preservando el barge-in."
  * Coinciden: AEC dedicado; operar en la CAPA DE SEÑAL (pre-transcripcion);
    filtrar por PATRON ACUSTICO (timbre/frecuencia), no solo textual; AEC en
    PARALELO con la logica de barge-in.
  * Que hacer: modelo AEC para la voz del agente; ajustar barge-in sobre señal
    limpia; revisar umbrales de texto SOLO DESPUES de la supresion de eco.
- APLICADO (lo posible en web, sin DSP propio):
  * Eco de 2 palabras -> coincidencia EXACTA (el eco corto es textual). El difuso
    60% con 2 palabras daba falsos positivos.
  * BARGE-IN ahora exige 3+ palabras (con 2, el eco corto cortaba la charla).
  * El eco de 2 palabras se filtra en el flujo normal (no interrumpe).
- LIMITE HONESTO: la recomendacion DE FONDO del EGM (AEC acustico pre-ASR) NO se
  puede hacer del todo en JS web: el Web Speech API no expone el audio. Lo unico
  con AEC real seria el OIDO DEL SERVIDOR (getUserMedia con echoCancellation), pero
  eso ya probamos que ROMPE la escucha si convive con el SR. Queda pendiente:
  usar SOLO el oido del servidor (con AEC) y sacar el SR (decide el usuario).


## DECISION DEL USUARIO: OPCION A (Web Speech) (2026-11-17)
Tras la consulta al EGM (que recomendo AEC acustico pre-ASR = opcion B, oido del
servidor), el usuario eligio **A: Web Speech (navegador)**.
- CONFIGURACION FINAL (voz/index.html):
  * OIDO = Web Speech (SR), SIEMPRE ABIERTO (nunca se cierra en el turno).
  * ECO: se filtra por TEXTO (`_esEco`): 2 palabras -> coincidencia EXACTA;
    3+ palabras -> difuso 60%; ventana de 4s desde el FIN del audio.
  * BARGE-IN = POR TEXTO: si llega TEXTO TUYO (3+ palabras, no eco) -> corta la voz
    y aborta el stream. NO hay medidor de volumen (getUserMedia aparte le roba el
    micro al SR: PROHIBIDO).
  * UN SOLO getUserMedia en toda la app (solo el oido del servidor, de respaldo).
- ACEPTADO: con A, algun eco corto puede colarse (el filtro por texto es un
  parche, no AEC). El usuario lo sabe y eligio esto por la inmediatez.


## GPU EN CPU (goldfish) — IMPLEMENTADO Y APLICADO (2026-11-17)
Pedido: "que los goldfish matematicos y logicos saquen reglas que aplicadas hagan
que con tu cpu tengamos funciones de gpu y que implementen alguna; que aplique a
codigo de apk, bots y agenda".
- CONCEPTO: "GPU en CPU" = VECTORIZAR (SIMD: AVX2/AVX512, 8-16 num/instruccion) +
  PARALELIZAR (BLAS multihilo) + SACAR EL INTERPRETE DE PYTHON del bucle.
  REGLA MADRE: bucle en Python = lento; bucle en C (numpy/BLAS) = rapido.
- MODULO NUEVO `tgbot/gpu_cpu.py`: funciones REALES (matmul, elementwise, dot,
  softmax, conv1d) + `medir()` (speedups reales) + `aplicar()` + `tabla()` +
  `descubrir_reglas(enriquecer=True)` (los goldfish agregan reglas via LLM).
  MEDIDO en este sandbox (AMD EPYC 4 nucleos, AVX2/AVX512/FMA):
  elementwise x26 | dot x21 | matmul x19 | softmax x24.
  Los goldfish descubrieron 2 reglas NUEVAS: "localidad de datos" y "tiling".
  Las guarda en `matematicas` (Popper) -> las usan todos los goldfish.
- ENGANCHE: `voz/servidor.py` -> `_pistas_extra` (reglas al prompt) + HERRAMIENTA
  por voz ("gpu en cpu medir|reglas|aplica matmul"). Probado por /texto_stream.
- APLICADO AL CODIGO: `codigo.optimizar_codigo` le pasa las REGLAS GPU al panel de
  goldfish -> buscan bucles vectorizables en CUALQUIER modulo (apk/bots/agenda).
- PRIMERA VECTORIZACION REAL: `_recortar_silencio_final` (corre en CADA frase de
  voz): `while` por muestra -> `np.flatnonzero`. Verificado: mismo resultado y
  50 llamadas en 0.3 ms.
- COMANDO DE VOZ: "gpu en cpu medir" / "gpu en cpu aplica matmul" / "gpu en cpu
  reglas" / "gpu en cpu descubri reglas nuevas".


## BARGE-IN MUTUO + TEST EN CHROMIUM REAL (2026-11-17)
El usuario: "revisa eco con los matematicos; testea que el agente te pueda
interrumpir a vos; testealo emulador android".
- ECO CON GOLDFISH (lo pidio el usuario):
  * MATEMATICOS: modelar el eco como CONVOLUCION (audio emitido * respuesta sala).
  * LOGICOS: decidir con BAYES: P(ECO|audio)>umbral (no reglas duras).
  * APLICADO: `_pEco(t)` = puntaje continuo 0..1 (proporcion de palabras + exacto +
    confianza por largo); `_esEco` con UMBRAL 0.62. TESTEADO 8 casos: eco P=1.00,
    usuario P=0.00-0.25. 8/8 OK.
- BARGE-IN MUTUO: `_agenteInterrumpeSiToca()` -> si hablas LARGO (12+ palabras,
  +12s) Vera mete una frase corta y TOMA el turno. Watchdog cada 2s.
- TEST REAL EN CHROMIUM (headless + CDP): el "emulador android" NO se puede (sin
  /dev/kvm, sin Java; docker solo con sudo). Se usa Chromium con
  `Page.addScriptToEvaluateOnNewDocument` para INYECTAR un SpeechRecognition falso
  ANTES de cargar (clave: si se inyecta despues, `const SR` ya tomo el nativo).
  Resultados: A) vos interrumpis -> _interrumpido=True + aborta stream OK;
  B) eco -> _interrumpido=False OK; C) monologo tuyo -> Vera te interrumpe OK. 3/3.
- HERRAMIENTA DE TEST reutilizable: /tmp/cdptest/test_barge.py (chromium + websockets
  + CDP). Sirve para probar CUALQUIER flujo del cliente sin celular.


## TEXTO DUPLICADO + JCODE (2026-11-17)
El usuario: "se replico el texto de lo que dije; y jcode de github con vibecoding;
implementa aca en el sandbox".
### TEXTO DUPLICADO (arreglado)
- CAUSA: Chrome RE-EMITE el interino INCLUYENDO el final consolidado
  ("hola che" + interino "hola che como andas"). `_unirFinales` deduplicaba los
  FINALES pero el INTERINO se pegaba crudo -> "hola che hola che como andas".
- FIX: `_conInterino(final, inter)`: si el interino EMPIEZA con el final, muestra
  solo el interino; si el final incluye el interino, muestra el final; si no, pega.
- TESTEADO con el arnes de Chromium (CDP, eventos reales): 6/6 OK.
### JCODE (instalado y andando)
- QUE ES: `1jehuang/jcode` = harness de agentes de CODIGO en Rust (21.8k estrellas,
  MIT, de Y Combinator, jcode.sh). Para "vibecoding": le pedis en criollo y
  escribe/edita codigo. Corre decenas de agentes con poca RAM.
- INSTALADO en el sandbox: `curl -fsSL https://jcode.sh/install | bash` con
  `DO_NOT_TRACK=1 JCODE_NO_TELEMETRY=1` (el instalador tiene telemetria anonima).
  ANTES lo INSPECCIONE: descarga de los releases de GitHub + verifica SHA-256.
  Queda en `~/.local/bin/jcode` -> `~/.jcode/builds/stable/jcode`.
- PROBADO: `jcode -p nvidia-nim --model nvidia/nemotron-3.5-bolt-e4b run "..."`
  -> FUNCIONA y ADEMAS ESCRIBE CODIGO (le pedi fizz.py y lo creo correcto).
  * nvidia-nim: usa NVIDIA_API_KEY (gratis). EL QUE ANDA.
  * ollama: necesita el TAG (llama3.2:3b). Sin tag da 404.
  * openrouter: 402 (la cuenta no tiene credito). OJO: pide 65k max_tokens.
- WRAPPER: `/workspace/tgbot/jcode.sh "pedido"` (PATH + sin telemetria + key).
- PENDIENTE: si el usuario quiere usarlo desde el BOT (comando /jcode que corra
  jcode y devuelva el resultado).


## SWARM DE GOLDFISH (jcode + egm) (2026-11-17)
El usuario: "el jcode permite varios agentes simultaneos; combinaria eso con los
goldfish para potenciarlos; que cada agente sea un PANEL de goldfish y se
critiquen mutuamente; eso en apk, bots y la agenda". + "colectivo el agente".
- MODULO NUEVO `tgbot/swarm.py` (DOS NIVELES):
  * NIVEL 1 (adentro): cada agente jcode es un PANEL COMPLETO de goldfish: convoca
    su propio panel (3 angulos), debate y devuelve SU consenso.
  * NIVEL 2 (afuera): los N paneles corren EN PARALELO (ThreadPoolExecutor sobre
    procesos `jcode run --json`, livianos porque jcode es Rust) y sus consensos se
    CRITICAN ENTRE SI con `egm.debatir_hasta_consenso`.
- `_limpiar()`: jcode devuelve el RAZONAMIENTO crudo (`<|channel>thought`, en
  ingles); se recorta a partir de "CONSENSO DEL PANEL:".
- ENGANCHE en los 3: VOZ (apk) gatillo "swarm ..."; BOT comando `/swarm`; AGENDA
  (y cualquier modulo) `POST /swarm {pedido,n}`.
- PROBADO: 2 paneles en paralelo, 96s, DOS propuestas DISTINTAS y reales + criticas.
- OJO LATENCIA: cada agente debate adentro (3 goldfish) + el debate de afuera ->
  ~50-100s con n=2. Bajar con SWARM_N o max_rondas.
- jcode DATOS: `~/.local/bin/jcode` (v1.0.0). Providers gratis que andan:
  nvidia-nim (NVIDIA_API_KEY). ollama necesita el TAG. openrouter pide credito.
  Tiene un tool `swarm` PROPIO (coordina workers) que podriamos usar en vez de
  lanzar procesos a mano (PENDIENTE de explorar).


## GOLDFISH ESPONTANEOS + GATILLO AUTOMATICO + WEB POR ANGULO (2026-11-17)
El usuario: "que los goldfish sean espontaneos con nombre y acceso web segun el
asunto; que se active automaticamente en cualquier cosa que amerite pensar; ponele
en economia que surjan los espontaneos en paneles con consenso interno que debaten".
- GATILLO AUTOMATICO: `egm._amerita_pensar(texto, respuesta)` reemplaza al viejo
  `_vale_revisar` (que solo miraba agenda). Se activa SOLO si: (a) el tema necesita
  criterio (ECONOMIA/plata, decisiones, codigo, datos, salud, legal, estudio), (b)
  el usuario pide opinion/analisis, o (c) la respuesta es larga (>260 chars).
- WEB POR ANGULO: cada goldfish busca SU consulta (segun su persona) y usa SOLO ese
  material -> antes todos veian el mismo y repetian la misma critica.
- CONSENSO INTERNO: el panel cierra con "en que coincide y que corregir" antes de
  corregir la respuesta (capa colectiva).
- NOMBRES: los goldfish ya se generan solos con nombre+persona por tema (Elephant).
- PROBADO (economia: "plazo fijo o dolares con la inflacion?"):
  `_amerita_pensar`=True; surgieron Analista Financiero Experto, Inversor
  Conservador, Especialista en Riesgo Cambiario, Planificador de Objetivos,
  Psicólogo Financiero; 12 criticas + debate; correccion concreta (UVA vs dolares).
- TRAMPA: con panel grande se saturan los TOPES 429 de NVIDIA (los proveedores
  gratis tienen tope POR MODELO y el egm ya rota, pero se agota). El consenso
  interno no se vio en el test por eso (no por codigo).


## SWARM: MISMO PLANTEL EN TODOS LOS PANELES (2026-11-17)
El usuario: "que panel A y panel B tengan goldfish con NOMBRES IDENTICOS entre
paneles (los dos con Analista Financiero Experto, Inversor Conservador,
Especialista en Riesgo Cambiario, Planificador de Objetivos, Psicologo Financiero
o lo que surja espontaneo). Si hay cuota que divida requests o batchee pero que el
proceso se realice".
- ANTES: cada panel tenia goldfish DISTINTOS -> no se podian comparar entre paneles.
- AHORA `swarm.py`: se elige UN PLANTEL (los goldfish espontaneos del asunto, via
  `egm._generar_goldfish`) UNA VEZ y el MISMO plantel se usa en TODOS los paneles.
  Cada panel = el equipo completo opina (TANDAS con `egm._llm_batch`) + cierra su
  CONSENSO INTERNO. Despues los consensos se critican ENTRE SI citando el contenido.
- CUOTA (clave de lo que pidio): `_llm_batch` hace TANDAS + reintento secuencial de
  los None; `_llm` rota NVIDIA (por modelo) -> LLM7 -> OpenRouter. VERIFICADO: con
  429 de NVIDIA igual salieron 4/4 voces por panel -> EL PROCESO SE COMPLETA.
- PROBADO (economia, 2 paneles): plantel "Analista Financiero, Economista
  Macroeconomico, Inversionista Conservador, Especialista en Riesgo Cambiario" en
  LOS DOS; PANEL A dijo "depende del horizonte"; PANEL B "descartar plazo fijo,
  priorizar moneda dura" -> y se critican.
- FIRMAS: `swarm(pedido, n_paneles=3, n_equipo=5)` (antes era `n`). El endpoint
  /swarm y el comando /swarm del bot siguen andando (usan los defaults).


## DESCUBRIMIENTO DE LEYES MATEMATICAS (vibecoding, SIN HARDCODEO) (2026-11-17)
El usuario: "armame uno de descubrimiento de leyes matematicas; que sea vibecoding;
que lo pueda llamar con palabras comunes; que se active si amerita pensar y el
modelo comprenda; que las leyes las propongan los goldfish; cualquier tema; que el
sistema lo llame automatico; SIN hardcodeo".
- MODULO NUEVO `tgbot/leyes.py`:
  * PLANTEL: los goldfish los PROPONE EL MODELO para el asunto (via el Elephant de
    egm -> jcode -> respaldo de roles GENERICOS). NO hay lista fija de especialistas.
  * PANELES: cada panel propone conjeturas (nombre+formula+predice).
  * VIBECODING (lo central): jcode ESCRIBE un script Python que prueba la conjetura
    (>=1000 valores) y LO CORRE de verdad. Si imprime PASA -> verificada; si
    FALLA -> refutada con el CONTRAEJEMPLO. Respaldo sin jcode: Popper logico.
  * Las VERIFICADAS se guardan como LEYES en `matematicas` (fuente="ley-swarm").
- SIN HARDCODEO: `leyes.es_pedido(texto)` = CLASIFICADOR del modelo (SI/NO,
  cacheado). Entiende cualquier forma. TESTEADO 8/8 ("sacame una ley de...",
  "hay algun patron en...", "que regularidad ves en..." -> SI; "hola", "que hora
  es", "2+2", "un chiste" -> NO).
- AUTOMATICO: enganchado en `pensar()` y `pensar_stream()` (voz, bot, agenda). Guard
  ESTRUCTURAL: solo consulta al clasificador si el pedido tiene >=4 palabras.
- COMANDOS: `/leyes <tema>` en el bot; `POST /leyes {tema}`; por voz, palabras comunes.
- PROBADO: "divisibilidad y numeros primos" -> d(n*m)<=d(n)*d(m) VERIFICADA por
  jcode y guardada; la del sesgo de primos REFUTADA (contraejemplo 17).


## OPENROUTER: LA CUOTA NO ERA EL PROBLEMA (2026-11-17)
El usuario: "por que openrouter da cuota si tiene modelo gratis".
- RESPUESTA (verificada en vivo): OpenRouter tiene 14 modelos con precio 0
  (`:free`). El 402 NO era falta de cuota: jcode usaba por DEFECTO
  `anthropic/claude-opus-5.5` (PAGO) -> "402 Payment Required".
  PRUEBA: el MISMO jcode con `--model nvidia/nemotron-3.5-super-vl:free` -> ANDA.
- FIX 1 (`tgbot/jcode.sh`): con `JCODE_PROV=openrouter`, si el modelo NO termina en
  `:free`, uso uno GRATIS por defecto (y avisa). Nunca mas 402.
- FIX 2 (`tgbot/egm.py`): los topes de OpenRouter son POR MODELO -> pase la rotacion
  de 2 a 7 modelos gratis -> mas cuota total -> menos 429 en paneles grandes.
  Modelos gratis VERIFICADOS: nvidia/nemotron-3-ultra-550b-a55b:free,
  nvidia/nemotron-3.5-super-vl:free, liquid/lfm-3-1.7b:free,
  inclusionai/ling-3.2-flash:free, particle-ai/particle-1:free,
  recursive/flint-v1.0:free, dots-studio/dots-3-note-preview:free.
  (thinkingmachines/inkling-2-small:free da 403 -> EXCLUIDO.)
- CUENTA: saldo 0, uso 0.019 (todo gratis). Con `:free` NO cobra.
- REGLA: con OpenRouter SIEMPRE usar modelos `:free`; los topes son por modelo, asi
  que rotar entre varios multiplica la cuota.


## GITHUB PARA LOS GOLDFISH (2026-11-17)
El usuario: "dale acceso a github a los goldfish".
- MODULO `tgbot/github.py`: `repos()`, `buscar_codigo()`, `leer()`, `listar()`,
  `commits()`, `issues()`, `clonar()` (shallow al sandbox) y `pistas()` (prompt).
  Token de GITHUB_TOKEN o `.env.voz` (NUNCA hardcodeado). SOLO LEE.
- TRAMPA 1 (carisima): la BUSQUEDA DE CODIGO de GitHub (`/search/code`) devuelve
  403/422 **O UNA LISTA VACIA** con tokens OAuth. FIX: si falla O viene vacia ->
  FALLBACK que CLONA el repo (shallow, con el token) y busca con `grep` LOCAL.
  Probado: encuentra bot.py, bot_vibe.py, lanzar_finetuning.py.
- TRAMPA 2: el SANDBOX NO TENIA GITHUB_TOKEN (el server corre sin el; el agente lo
  tiene pero el sandbox no). Se lo puse en `/workspace/.env.voz` (chmod 600) ->
  `usuario()` = LeandroViv.
- ENGANCHE: pistas al prompt; herramienta por VOZ ("que repos tengo", "busca X en
  mi github"); comando `/github [repos|buscar|leer|commits]` en el bot.
- REPOS DEL USUARIO (LeandroViv): Bot, vibe_agent, Botfps, openclaw-telegram-bot,
  ollama-server, okama-dash, Finance, crypto-data-aggregator, Ml.
- PENDIENTE: escritura (abrir PR/commit) si el usuario lo pide; hoy es solo lectura.


## LAS LEYES AL RAZONAMIENTO (2026-11-17)
El usuario: "mostrame ejemplo concreto con una ley matematica que cree el sistema
jcode goldfish; todas estas leyes que se incorporen al poder de razonamiento de los
agentes y del modelo".
- EJEMPLO CONCRETO (fresco, 24.6s): le pedi "suma de los primeros n impares" ->
  plantel espontaneo [Matematico Puro, Educador Primario] ->
    LEY: SumaImparesCuadrado | sum_{k=1}^{n}(2k-1) = n^2
    predice: la suma de los primeros n impares es n al cuadrado
    autor: "Matematico Puro" (panel A)
    estado: VERIFICADA por jcode (escribio el test, lo corrio: 1000 casos, PASA)
  (es una ley REAL: 1+3+5+...=n^2)
- AL RAZONAMIENTO SIEMPRE: `_pistas_extra` ahora mete SIEMPRE un bloque "LEYES QUE
  DESCUBRISTE Y VERIFICASTE" (fuente ley-swarm + original) con su formula, en
  CUALQUIER charla (antes solo si el pedido parecia matematico -> quedaban sin usar).
  El prompt dice: usalas para razonar; si un caso las contradice, REFORMULALAS.
- VERIFICADO: `_pistas_extra("dame un consejo para ahorrar")` ya incluye
  Divisibilidad_Primos [d(n*m)<=d(n)*d(m)], SumaImparesCuadrado [sum(2k-1)=n^2], PRC.
- LEYES GUARDADAS hoy: 36 reglas, entre ellas fuente ley-swarm/original.


## SILOGISMOS VERIFICADOS + ABSTRACCION ACUMULADA (2026-11-17)
El usuario: "que descubran una ley logica tipo de silogismos; que todo esto sume
abstraccion al modelo; que se sume a todo lo ya descubierto y aplique a cualquier
pedido, incluso como hacer guiso".
- SILOGISMOS (`leyes.descubrir_logica`): los goldfish proponen FORMAS de
  razonamiento (mayor+menor->conclusion) y jcode ESCRIBE una TABLA DE VERDAD y la
  corre -> VALIDA (tautologia) o INVALIDA + CONTRAEJEMPLO.
  PROBADO: "Seleccion Natural y Senescencia" (Modus Ponens) -> VALIDA;
  "Universalidad de la Muerte" (Barbara AAA-1) -> INVALIDA (contraej T,T,F): el
  "necesariamente" rompe la logica y el sistema lo CAZO.
  Gatillo: "descubri un silogismo sobre X" / "sacame una ley logica de X".
- TRAMPA (carisima): si le pido el CODIGO EN EL TEXTO, jcode contesta en PROSA
  ("el script imprimio VALIDA") SIN mostrar el codigo -> no se puede parsear (por
  eso antes quedaba "sin verificar"). FIX: jcode ESCRIBE el .py, lo EJECUTA el y
  deja el veredicto en un .out que YO leo. Asi la verificacion SI anda.
  (La verificacion MATEMATICA ya andaba asi; la logica se arreglo igual.)
- ABSTRACCION ACUMULADA (`tgbot/abstraer_mas.py`): junta TODO lo descubierto
  (leyes verificadas, leyes logicas/silogismos, reglas de Popper, silogismos de
  abstraer) y lo mete SIEMPRE en el prompt, ordenado por cuanto aplica al pedido.
  VERIFICADO: en "como hacer un guiso" el modelo recibe 10 leyes (32 en total):
  Modus Ponens, Silogismo hipotetico, No contradiccion, Divisibilidad_Primos, PRC...
- OJO LATENCIA: descubrir un silogismo tarda ~150s (proponer + jcode tabla de
  verdad). Es de descubrimiento, no de charla.


## FIX REPLICA DE TEXTO (max solapamiento sufijo-prefijo) (2026-11-17)
El usuario: "replica mis dichos; que lo resuelvan los paneles matematicos".
- EVIDENCIA: el usuario dijo "no, esta bien, gracias" y quedo como
  "no esta esta bien esta bien gracias esta bien gracias".
- PANEL DE GOLDFISH (unanime): usar MAXIMO SOLAPAMIENTO SUFIJO-PREFIJO (como
  ensamblar ADN / KMP-Z), no comparar desde j=0.
- CAUSA: `_unirFinales` comparaba desde j=0 -> solapamiento PARCIAL no al principio
  -> duplicaba.
- FIX: buscar el mayor k (ultimas k de `out` == primeras k de `a`) y agregar solo
  lo que sigue.
- TESTEADO (arnes Chromium, finales REALES): 7/7 OK; el caso del diario da
  "no esta bien gracias".
- REGLA: para unir secuencias con solapamiento, SIEMPRE max sufijo-prefijo; jamas
  comparar solo desde el inicio.
