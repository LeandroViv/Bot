
# CÓMO CONTINUAR ESTA CHARLA (leer esto primero)

## Qué decirme en la próxima sesión
> "Leé `CONTINUAR.md` y `HANDOFF.md` de `.openhands/memory/`, y seguí desde ahí.
> El proyecto vive en el sandbox 39Zv84VVIMpJQpdGdK3pVs, en /workspace."

Con eso arranco sabiendo todo. No hace falta que expliques nada más.

## La forma más fácil (pegar el link de la charla)
En la próxima sesión, pegame:
**https://app.all-hands.dev/canvas/shared/conversations/0848d2cdbea34a7cab1975413b7a169c**
y decime "continuá esta charla". Yo la leo entera y sigo.

## Qué está guardado (y dónde)
### En la memoria local (sobrevive a la sesión)
`.openhands/memory/`:
- `CONTINUAR.md` <- este archivo
- `MEMORY.md` <- el índice (se inyecta solo)
- `HANDOFF.md` <- el grande: acceso al sandbox, trampas, todo
- `COMO_MANTENER.md` <- cómo se mantiene la info
- `2026-11-06.md` <- el log de la sesión
- `artefactos/` <- el código (bot_pipecat.py, pagina.html) + 8 análisis .md

### En el sandbox `/workspace` (sobrevive a los reciclados)
`HANDOFF.md`, `MEMORY.md`, `COMO_MANTENER.md`, `COLAB.md`, `CUOTA_HF.md`,
`VOZ_SIN_PROGRAMAR.md`, `HF_SIN_CREDITOS.md`, `SPACES_GRADIO.md`,
`SKILLS_VOICE.md`, `OPENROUTER_VOZ.md`, `HALLAZGO_CLON.md`,
`COMO_CONFIGURAR_OR.md`, `DONDE_VER_OR.md`, `OR_AGENTE_VOZ.md`.

## Cómo levantar todo (si el sandbox se recicló)
```bash
# 1. Revivir el sandbox
curl -s -X POST -H "Authorization: Bearer $OPENHANDS_API_KEY" \
  https://app.all-hands.dev/api/v1/sandboxes/39Zv84VVIMpJQpdGdK3pVs/resume
# 2. Esperar ~45s, sacar la key nueva
curl -s -H "Authorization: Bearer $OPENHANDS_API_KEY" \
  "https://app.all-hands.dev/api/v1/sandboxes/search?limit=100"
# 3. Levantar el stack
#    (via agent server: POST {AGS}/api/bash/execute_bash_command)
bash /workspace/ollama/start_vibebot.sh     # bot Telegram + agenda
bash /workspace/Bot/start_pipecat.sh        # agente de voz (puerto 12000)
# 4. Verificar
python3 /workspace/agenda/_regresion.py     # tiene que dar 65 OK
```
Los links públicos salen de `exposed_urls` en `sandboxes/search`.

## EL ESTADO AL CERRAR ESTA SESIÓN (2026-11-06/07)
- **Pipecat** (agente de voz por WebSocket): implementado, anda end-to-end.
  Página: `https://work-2-<runtime>/preview/pipecat/`
- **Bot de Telegram**: arriba.
- **OpenRouter**: TTS gratis + clonación de voz FUNCIONA (probado con la voz de
  Leandro). El STT pide $0.50. NO se enchufó al bot (ver abajo por qué).

## LAS ÚLTIMAS MEDICIONES (lo más reciente, importante)
Se midió si conviene cambiar el TTS del bot a OpenRouter:
| Motor | Latencia (misma frase) |
|---|---|
| **Piper local** | **0.18-0.23s** |
| OpenRouter fish-audio | 3.0s |
| OpenRouter heygen | 5.4s |

**Piper local es 15-30x MÁS RÁPIDO.** Por eso NO se cambió: OpenRouter suena con
la voz clonada de Leandro, pero es mucho más lento.

## FIREFLIES (lo que Leandro propuso al final)
- Fireflies.ai es para **transcribir reuniones**. Tiene **Realtime API** (beta):
  WebSocket que manda la transcripción en vivo.
- **PERO**: su Realtime API requiere un **transcript ID de una reunión ya
  existente**. NO es un STT general: no le mandás audio y te devuelve texto.
  Es para *escuchar* una reunión que Fireflies ya está grabando.
- Su tier gratis: transcripción ilimitada, 400 min de storage.
- **Conclusión**: Fireflies **no sirve** para reemplazar el STT del bot. No es
  un endpoint de transcripción al que le mandás audio.
- Lo que SÍ sirve para el oído: **Groq** (whisper-large-v3-turbo, gratis 8h/día,
  ~0.3s). El código ya está en `bot_vibe.py` (`OIDO=groq` + `/oido groq`).
  **Solo falta la key** de console.groq.com.

## PENDIENTES (por orden de valor)
1. **Key de Groq** -> baja el STT de 1.9s a ~0.3s. Es la mejora más grande y es
   gratis. El código YA está escrito.
2. **Enchufar OpenRouter al bot** para la voz clonada. OJO: es 15x más lento que
   Piper. Decidir si vale el cambio de latencia por la voz.
3. **Arreglar el proxy LLM de OpenHands** (da 500) -> todo cae a Ollama.
4. Crear un skill `.agents/skills/bot-voz/` con todo lo aprendido.

## LO QUE HAY QUE SABER SIEMPRE
- El sandbox se recicla seguido. Todo lo importante va en `/workspace`.
- La session key ROTA en cada reciclado.
- Disco: 96% lleno, ~1.2GB libres. Sin GPU. 4 cores.
- `pkill -f "bot_vibe.py"` se auto-mata: usar `bot_vib[e].py`.
- Antes de dar algo por hecho: correr `_regresion.py` (65 OK).
- Leandro quiere honestidad, no humo. Si algo no sirve, decirlo.

---

# 2026-12-30 — estado y contexto (leer esto primero)

## Canal de deploy (no depende de la sesión de OpenHands)
`Deploy Vera` (`.github/workflows/deploy_vera.yml`, en **main** porque GitHub sólo
dispara `workflow_dispatch` de workflows de la rama por defecto):

```
POST /repos/LeandroViv/Bot/actions/workflows/deploy_vera.yml/dispatches {"ref":"main"}
```

Corre bash **dentro** del sandbox de Vera con el secret `OPENHANDS_API_KEY` del
repo. No crea sandboxes. Sirve cuando el token de la sesión da 401.
Trampa: si el YAML no parsea, el dispatch da 422 ("does not have workflow_dispatch
trigger") y el workflow aparece con el nombre del archivo. Validar con pyyaml.

## Qué quedó andando (verificado 30/12)
- **Música**: `COLA_BUFFER=5` en `/workspace/.env.voz`; una sola fuente (`cola`);
  `_colaTick` desactivado (no corta por silencio); pedido inmediato al terminar el
  tema + ciclo de 5 s; el agregado lo hace media3 (`addMediaItem`) desde
  `ServicioCola` (foreground service, notificación fija).
- **Levyra**: `/pendiente` acepta a Levyra sin `?v=2` (User-Agent `levyra` o
  `?levyra=1`); la APK vieja sigue recibiendo `vieja`.
- **Nada se dispara sin pedido**: `arranque()` vence a los 120 s; la página sólo
  genera/abre si `arranque.hay`; `_quizasGuardar` y `_colaChequear` neutralizados
  por JS desde la APK.
- **Llamadas**: `tgbot/llamar_contenido.py` genera 2-3 frases del tema y las usa
  como motivo (antes leía el TÍTULO de la tarea).
- **Mapas**: Edimburgo→Glasgow 73,6 km / 64 min. Transporte por Overpass (814
  puntos) con espejos + cache + precalentado en `/geo`. `_paradas_overpass` con 2
  pasadas y cache de 1 h (probado: 2 paradas en Edimburgo).
- **APK**: release `vera-apk`; la firma cambia por build → desinstalar antes.

## Pendiente
1. **GTFS/TXC de Escocia**: no hay feed público. BODS (data.bus-data.dft.gov.uk)
   es **sólo Inglaterra** y entrega TransXChange (XML), no GTFS. Traveline TNDS
   devuelve 403 sin registro. `traveline.app` es la app (no datos) y
   `traffic.gov.scot` es DATEX II de tráfico. Lectores YA listos:
   `tgbot/gtfs.py` y `tgbot/txc.py`; falta el archivo → `GTFS_FEED=` / `TXC_FEED=`.
2. Panel "🚏 Transporte cerca": `/paradas`, `/cerca`, `/transporte_cerca` → 404.
   Falta ver qué ruta pide (`grep -i parada /tmp/requests.log`).
3. Agenda: guard por puerto + supervisor propio (se cayó 3 veces; corre en 12000
   y 12010).

## Trampas aprendidas (caro)
- No editar con heredocs que lleven comillas o triples comillas: rompió
  `servidor.py`, `radio_levyra.py`, `mapas.py` y `llamar.py`. Editar por índice de
  línea o con file_editor, y **compilar antes de reiniciar**; si falla, restaurar
  el archivo del commit bueno con `curl raw.githubusercontent.com/.../<sha>/...`.
- `pkill -f <patrón>` se mata a sí mismo si el patrón está en el propio comando.
- El shell del agent-server es **dash**: no usar `<<<`.
- `/tmp` del runtime del agente se borra seguido: recrear helpers y refrescar la
  lista de sandboxes.
- `work-N` puede dar 502/503 aunque por dentro esté todo 200: es el ruteo público.

## Punto 2 RESUELTO (30/12): panel "🚏 Transporte cerca"
- El panel vive en **`agenda/mapa.html`**, pero lo sirve la **VOZ** en `/mapa.html`
  (mismo archivo). Llama a `GET /transporte?lat=&lon=[&texto=&dlat=&dlon=&ciudad=]`
  y espera `{paradas:[{nombre,tipo,lat,lon,lineas}], fuente}`. El server devolvía
  `{ok,linea,puntos}` -> `d.paradas` vacío -> "No encontré paradas cerca".
- **Hecho**: `/transporte` ahora tiene **modo paradas** (usa
  `mapas._paradas_overpass`, con 2 reintentos y cache de 1 h) y el modo trazado
  (`?o=&d=`) sigue igual.
- En `agenda/mapa.html` se agregó un wrapper de `fetch` (marca `ACA_VA_A_VOZ`) que
  manda `/transporte /direccion /geo /mapa /sugerir /quehacer /navegar …` al host
  de la voz cuando la página se abre desde la agenda (work-1 -> work-2). La voz
  manda `Access-Control-Allow-Origin: *`.
- **Cuidado**: si Overpass está en 504, `paradas` viene vacío (probado: 2 paradas
  cuando responde). Para que sea determinístico hace falta el feed GTFS/TXC local.
- Se disparó `Respaldo Vera` (workflow) para que el estado del sandbox quede en
  **`vera-backup`**.

## GTFS de UK rail ANDANDO (30/12)
- **Fuente**: `catenarytransit/uk-rail-gtfs-hosted` -> release `gtfs_atoc.zip` (111 MB)
  bajado a **`/workspace/gtfs/uk_rail.zip`** y `GTFS_FEED` en `/workspace/.env.voz`.
  Se encontró buscando en GitHub "gtfs uk" (las fuentes oficiales piden registro:
  BODS es sólo Inglaterra y TNDS da 403).
- `tgbot/gtfs.py` elige el **servicio más directo** (menor extensión) y
  **precarga** el feed en segundo plano. El arranque de la precarga se agregó en
  `voz/servidor.py` **antes** de `if __name__ == "__main__"` (si va después, no
  corre) y usa `import sys as _syp` (no hay `sys` global en ese archivo).
- **Medido**: `[gtfs] feed cargado: 2797 paradas, 565565 viajes, 14284 trazas`;
  `GET /transporte.json?o=Edimburgo&d=Glasgow` -> **0,185 s** y 855 puntos
  (`Edinburgh Rail Station -> Glasgow Queen Street`). Antes: 51 s (y el proxy
  cortaba a los 30 -> "Bad Gateway").
- **Cuidado**: el feed vive en `/workspace/gtfs/` (sobrevive reciclados), pero
  **no** está en el repo por tamaño. Si se pierde, se vuelve a bajar del release.
- **Recuperación tras reciclado del sandbox** (pasó hoy): `/tmp` se borra y no
  queda nada corriendo. `bash /workspace/arrancar.sh` levanta **voz pero no la
  agenda**; la agenda del 12000 se levanta aparte:
  `cd /workspace/agenda && setsid env PUERTO=12000 python3 servidor.py &`
  y hay que relanzar `bash /workspace/latido.sh` (si no, nada se auto-repara).

## Cascada del cerebro (30/12) — pedido: "openhands chat agente"
- Orden: **`openhands,agente,nvidia,ollama`** (`tgbot/cerebro_llm.py`, default del
  `responder()` y del `estado()`). `/salud` lo muestra como
  `openhands(chat)->agente(openhands-deepseek)->nvidia->llm7->ollama->openrouter`.
- **Estado medido**: `quien_contesta()` -> `['agente','ollama']` (openhands no
  figura: no hay clave del proxy). Al pedir una respuesta, `openhands` no
  contesta, `agente` devuelve **vacío** ("[agente] respondio vacio", el proxy de
  DeepSeek en 402) y contesta **ollama** (llama3.2:3b). O sea: el orden es el
  pedido, pero la calidad la está dando el modelo local.
- Para que `openhands`/`agente` contesten hace falta crédito en el proxy o
  `VOZ_OH_MODELO` apuntando a un modelo con fallback (`qwen3-coder-480b`,
  `glm-4.5`).

## El chat del agente tiraba 400 (30/12) — RESUELTO
- Error: `400 maximum context length is 1048576 tokens ... requested about 2914244`.
  No era OpenRouter ni la cuenta: la conversación del agente (creada el 28/12)
  tenía **11.032.496 prompt tokens acumulados** y cada turno mandaba todo el
  historial.
- Dos causas en `tgbot/agente_conv.py`:
  1. `_token()` leía `os.environ["OPENHANDS_API_KEY"]`, que el server **no hereda**
     -> `_meta()` devolvía `(None,0)` -> "no pude verificar" -> nunca rotaba.
     Ahora cae a `/workspace/.env.voz` (ojo: la línea es `export OPENHANDS_API_KEY=`,
     hay que sacar el `export`).
  2. El tope miraba sólo `per_turn_token` (210k) e ignoraba el **acumulado**.
     Se agregó `TOPE_ACUM` (2M por defecto) y se rota si cualquiera se pasa.
- Rotado el 30/12: `d9565a861730` -> **`b132e27adf5d`** (misma sandbox, sin crear
  otra). Medido después: `agente_general.resolver()` contesta 100 chars y
  `cerebro_llm.responder()` -> `[cerebro] contesta: agente`.

## "🚏 Transporte cerca" — AHORA ANDA (30/12)
- El panel (`agenda/mapa.html`, servido por la voz en `/mapa.html`) pide
  `GET /transporte?lat=&lon=` y espera `{paradas:[...], fuente}`.
- **Antes**: caía a Overpass (504) → `paradas: []` → "No encontré paradas cerca".
- **Ahora**: `/transporte` en modo paradas usa **primero el GTFS local**
  (`gtfs.Gtfs.stops`, radio 1,5 km, tipo "tren") y sólo si no hay nada va a
  Overpass. `fuente` lo dice en el panel: `(gtfs)` u `(overpass)`.
- `gtfs.py`: `stop_times.txt` (565k viajes) es **perezoso** (`_st()`), así el modo
  paradas responde al instante; `cargar()` tiene **candado** para que la precarga
  y un pedido no carguen dos veces; la precarga de `voz/servidor.py` calienta
  paradas+shapes y después `stop_times` en segundo plano.
- **Medido tras reiniciar**: `panel t:0,003 s | fuente:gtfs | paradas:2`
  (Edinburgh Rail Station, Princes Street Gardens) y
  `trazado t:0,397 s | 855 puntos`.
- Trampa: el atributo es **`Gtfs.stops`** (no `.paradas`) y el `getattr` también
  lo pedía mal (quedaba muerto y caía siempre a Overpass).
