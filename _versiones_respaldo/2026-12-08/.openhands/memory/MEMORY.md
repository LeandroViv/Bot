# MEMORY — bot de voz "Vera" (proyecto de Leandro)

Detalle historico en esta carpeta: `2026-11-30.md`, `2026-12-01.md`.
Esto de aca es solo el indice.

## SANDBOX ACTUAL: `4KCd5GHChOecIxZU7YYB2w` / runtime `hnpniskyspmekcyb`
- **Links (rotan con cada sandbox)**:
  - agenda: `https://work-1-hnpniskyspmekcyb.prod-runtime.all-hands.dev`
  - voz:    `https://work-2-hnpniskyspmekcyb.prod-runtime.all-hands.dev`
- Proyecto: `/workspace/project/210c4e3e4acb4bc0a2e7a3818404dcd2`.
  Los scripts usan `$AQUI`; el guardian usa `VERA_PROYECTO` o ese path.
- Arrancar: `bash arrancar.sh` (crea los symlinks /workspace/<n> -> proyecto).
  `/salud, /perillas, /ajustes` = WORK-2 (12001); agenda = WORK-1 (12000).
- Sandboxes viejos MUERTOS: `35CpDXuFyw` (30/11), `39Zv84` (9/11),
  `2gS8hoyvOH`, `48TdJIi3TK`. Sus conversaciones ya no sirven para nada.

## QUE HAY Y ANDA
- `agenda/servidor.py` + `index.html`: calendario, /api/eventos, franjas, dia,
  mes, lote, comentario, chat, /agenda.ics. Datos en `eventos.json`/`franjas.json`.
- `voz/servidor.py` + `index.html`: PWA (dictado Web Speech, chat, audio, radio,
  reproductor, mapa). /radio por relay entrega audio real.
- `voz/radio_live.py`, `dsp_voz.py`, `perillas*`, `tgbot/musica3.py`,
  `termux_musica2.sh` (mpv + SimpMusic), `tgbot/bot.py` (@lv_message_bot).
- `agenda/reglas.py` (logica/matematica para todo razonamiento),
  `agenda/acervo.py` (leyes/silogismos/abstracciones con nivel),
  `tgbot/oido.py` (aprende del dictado), `tgbot/vibecoding.py` (/auto),
  `cerebro_llm.lote()`.

## CEREBRO
- Cascada `VOZ_LLM=openhands,nvidia` (en `.env.voz`).
  - `openhands` (DeepSeek free por el proxy): **muerto**, el proxy contesta
    403 "not available for this API key" a la clave gestionada.
  - `nvidia`: `nvidia/nemotron-3.5-bolt-e4b`, ~0.4-1.0 s. Es el que contesta.
  - `agente` (nuevo 01/12): DeepSeek free pedido a la conversacion del agente.
    Anda (1-6 s) pero NO esta activado porque cada turno suma ~40k tokens.
    Para probarlo: `VOZ_LLM=agente,nvidia`.
- Cortacircuitos del harness en `~/.config/vera/llm_salto.json` (15 min).

## AGENTE Y CLASIFICADOR (01/12: reestablecidos)
- Conversaciones nuevas en el sandbox actual, `openhands/deepseek-v4.1-flash`:
  - agente: `cca82c822b3f41ee943ed4acb4541813`
  - clasificador: `bd3eb75212654c678cbd58e693fdf04c`
  Guardadas en `tgbot/memoria/agente_conv.json` (`id` y `clasificador`).
  Las viejas (`f7a22f37`, `7bf4ef3c`) tenian mas de 1M de tokens y su sandbox
  ya no existe.
- `tgbot/agente_general.py` (faltaba): `_clave()`, `_base()`, `_ev()`,
  `pedir()`, `resolver()`, `clasificar()`. `agente_llm.preguntar()` va al
  clasificador, con cache.
- `agente_conv` rota la conversacion sola al llegar a 600k tokens (crea otra
  dentro del MISMO sandbox).
- OJO: una conversacion llena NO se puede vaciar (no hay condensador). Si
  aparece `400 prompt is too long`, hay que crear otra.

## BACKUP (regla que no se negocia)
- El codigo vive SOLO en el sandbox: `guardar_github.sh` lo empuja a la rama
  `vera-backup` de `LeandroViv/Bot`; `respaldo.sh` lo corre cada 15 min.
- **DOS TOKENS, NO CONFUNDIR**: el `GITHUB_TOKEN` del sandbox es un OAuth de
  la app de OpenHands (`ghu_...`) y es de SOLO LECTURA (403 al pushear). El que
  escribe es `GH_TOKEN` (`ghp_...`) en `.env.voz`. `guardar_github.sh` ahora lo
  carga solo; `respaldo.sh` ya lo hacia. `respaldo.sh` respalda cada 15 min.
- Vars de GitHub Actions ya apuntan al sandbox vivo:
  `VERA_SANDBOX_ID=4KCd5GH...`, `VERA_CONVERSATION_ID=cca82c82...`.
- En `main` del repo, `guardia_externa.py` tenia `MATAR_SOBRANTES=1` (borraba
  sandboxes pausados CON su volumen): corregido a 0 el 01/12.
- `guardia_externa.py` NO borra sandboxes (MATAR_SOBRANTES desactivado).

## MUSICA (01/12)
- Importar una playlist NO toca la cola: se guarda en
  `tgbot/memoria/playlists/<id>.json` con su nombre real de YouTube Music.
  En la PWA, "Mis listas": ▶ la carga en la cola, ＋ la agrega, ✕ la borra.
  Endpoints: `GET /playlists`, `GET /playlist/lista?id=`, `POST /playlist/lista`.
- La cola se guarda con tope de 500 temas (antes 100: agregar una lista
  grande borraba calladito los primeros).

## MAPA (01/12)
- `agenda/mapa.html` + `/mapa` en voz (WORK-2). Desde/Hasta con lista
  desplegable (paradas del GTFS primero, con sus lineas).
- Subte (BA) y metro (Madrid) van POR FRECUENCIA: si alguna linea no aparece,
  correr `python3 tgbot/gtfs_frec.py ba` o `... madrid` (parchea el indice).
- Las combinaciones se buscan por cercania (<=350 m), no por stop_id.

## MIROFISH COMPLETO SIN DOCKER (03/12)
- `tgbot/mirofish/` es un PAQUETE (antes era `mirofish.py`, se perdio y solo
  quedaba el .pyc). Replica el flujo entero del original 666ghj/MiroFish:
  ingesta (`texto.py`), ontologia + extraccion (`ontologia.py`), grafo
  GraphRAG en SQLite/FTS5 (`grafo.py`, reemplaza Zep+Neo4j), personas OASIS
  twitter/reddit (`personas.py`), simulacion dual con memoria y variables
  inyectadas (`simulacion.py`), ReportAgent con herramientas (`informe.py`),
  corridas persistidas (`almacen.py`) y render para voz (`render.py`).
- UI propia sin Vue ni build: `voz/mirofish.html` (canvas, grafo, agentes,
  feed, informe, charla). Entradas: `/mirofish` (pagina), `GET /mirofish?texto=`
  (lanza async), `POST /mirofish`, `/mirofish/lista|estado|grafo|feed|informe|
  detalle|charla|inyectar`.
- `simular()` sigue existiendo (sincronica) para compatibilidad; ahora corre
  el pipeline completo. Voz y bot usan `crear()` (async) y contestan al toque.
- Datos en `tgbot/memoria/mirofish/<run>/` (proyecto.json, grafo.db,
  agentes.json, simulacion.jsonl, informe.md/html).
- Pruebas: `python3 -m unittest discover -s tests -p "test_mirofish*.py"`
  (15 OK; la de integracion usa el LLM real y se saltea sin clave).
- Medido: 4 agentes x 2 rondas x 2 plataformas = ~35 s con informe.
- **MODO MASIVO (miles de agentes, 03/12)**: `personas.generar_masivo` hace 6
  referentes con LLM y el resto procedural (sin costo). `simulacion.correr_masivo`
  hace UNA llamada al LLM por plataforma y ronda (en paralelo entre plataformas)
  para los "que piensan" (`llm_por_turno`, default 10); el resto actua en
  `turnos`/oleadas con `_regla` (opinion propia + contagio + 30% busca discutir)
  y `_engagement` (alcance por influencia). El costo del LLM NO crece con n.
  Medido: 2000 agentes x 1 ronda = 33 s, 1765 acciones, 801 agentes activos.
  En la UI: Modo (auto/masivo/chico), "Piensan por ronda", "Oleadas" y feed
  paginado ("Cargar mas").

## CONVOCAR: equipos con habilidades (03/12)
- `tgbot/convocar.py`: un pedido -> equipo correcto. Tipos: matematica, logica,
  cuantica, codigo, consejo, opinion, meta, general.
  - math/logica: goldfish proponen -> SYMPY/Z3 VERIFICAN (`metodo_verificar`,
    con reparacion automatica del script si falla) -> leyes al acervo.
  - cuantica: `tgbot/cuantica.py` simula circuitos con numpy (Bell, H, CNOT,
    RY...), da probabilidades y entrelazamiento; sin qiskit ni hardware.
  - codigo: `vibecoding.proponer` + panel; si no hay archivo, genera uno nuevo
    y verifica sintaxis.
  - consejo/opinion/general/meta: DOS EQUIPOS distintos (panel vs arbol o
    enjambre) que se critican y un "rector" sintetiza la mejora.
  - universidad + congreso + autocritica EGM + Popper (conjetura -> contraejemplo
    -> reformulacion) + web profunda.
  - `meta`: goldfish + personas de MiroFish revisan ESTE flujo (mapa de modulos)
    y proponen mejoras; con `aplicar` genera archivo nuevo.
- Endpoints: voz `/convocar` (sync con esperar=1 o async con id), `/arbol`,
  `/panel`, `/mirofish`; agenda `/api/convocar`, `/api/panel`, `/api/arbol`,
  `/api/mirofish`; bot texto libre -> voz `/api/chat` + `/convocar`, `/mirofish`,
  `/panel`, `/arbol`, `/acervo`.
- ACERVO COMPARTIDO: `tgbot/acervo_compartido.py` (lock fcntl). Tipos nuevos:
  mirofish, panel, arbol, cuantica. Personas, simulacion e informe LEEN el
  acervo; `convocar` filtra solo piezas relevantes (`relevante`).

## ESPONTANEIDAD Y FUENTES (03/12)
- Personas sin listas fijas: `mirofish/espontaneas.py` (nombres por silabas,
  arquetipos que salen del material, frases por corrida). Dos corridas dan
  gente distinta.
- `egm._generar_goldfish` FALTABA (swarm siempre caia al plantel fijo): ahora
  genera nombres/angulos del tema guiados por fuentes de expertos.
- Universidad: departamento `goldfish` dinamico (mismo plantel que los paneles);
  `_material` rankea fuentes (edu/gov/paper/informe arriba, wikipedia/blog abajo);
  `pistas()` entrega hechos con `[fuente: ...]`.
- Cuota: `mirofish/llm.lote` y `egm._llm_batch` reintentan por tandas mas chicas
  cuando hay 429/tope, hasta completar el pedido.

## REPUBLICA DE VERA (03/12)
- `tgbot/politica.py`: constitucion + partidos + parlamento/rey + judicial.
  Sistemas: republica_parlamentaria, republica_presidencialista,
  monarquia_constitucional, monarquia_absoluta, consejo_goldfish.
- Proyecto -> control de constitucionalidad -> debate -> voto -> sancion. Las
  leyes traen `efecto` (verificar, dos_equipos, web, autocritica, popper,
  rondas, profundo) y `convocar` las aplica via `politica.flujo()`.
- Articulos NO reformables (art-1 verificacion, art-2 fuentes expertas, art-6
  acervo): el judicial rechaza leyes que los contradigan.
- `auditar()`: cada efecto apunta a un modulo/funcion REAL
  (`IMPLEMENTACION`); el estado y el MD muestran OK/FALTA.
- `CONSTITUCION.md` en la raiz (y `tgbot/memoria/politica/constitucion.md`)
  con articulos, leyes, partidos, poderes, flujo e implementacion. Endpoints:
  voz `/politica`, `/politica.md`; agenda `/api/politica`; bot `/politica`
  (y `/politica sistema <x> [decreto]`).
- Cambio de sistema: reforma con mayoria agravada; desde monarquia absoluta el
  rey puede decretar.

## CONDUCTA PERSONAL (03/12)
- `tgbot/conducta.py` es OTRO modulo, separado de la republica: elementos
  (proyecto/meta/restriccion/preferencia/tema), reglas personales derivadas,
  prioridades (ejes) y `evaluar()` para consejos.
- Archivos: `CONDUCTA.md` (raiz) y `tgbot/memoria/conducta/*.jsonl`.
- `convocar` tipo `conducta` y suma tus reglas al material de consejo/general;
  `politica.elecciones` y `_voto_partidos` mezclan tus prioridades.
- Endpoints: voz `/conducta`, agenda `/api/conducta`, bot `/conducta`
  (`/conducta evaluar ...`).
- La republica (`politica.py`) y la conducta NO se pisan: archivos y funciones
  distintos.

## RELATO Y DINAMICA (03/12)
- `RELATO.md` (raiz): cronica narrativa de rondas, leyes, elecciones, alianzas,
  cambios de opinion, rebeliones, escisiones y guerra civil.
- `politica.ronda()`: elecciones (random walk), leyes, alianzas tacticas/
  estrategicas, deriva de opinion, grupos rebeldes con cohesion y escisiones,
  guerra civil (3 rondas max, final: gobierno/rebeldes/paz).
- `politica.elecciones()`: comicios populares por cargo (parlamento/jefe) o
  referendo por tema; el humor sale de una simulacion MiroFish. Solo en
  sistemas democraticos.
- Reforma constitucional: cualquier articulo se puede tocar si se pide
  explicitamente y sale con mayoria agravada; si no, el judicial bloquea.

## MICROFONO / PERMISO (03/12)
- La PWA pide el micro UNA vez (primer toque), lo guarda en localStorage
  (`veraMicOk`) y REUSA el mismo `SpeechRecognition` (antes `new Recon()` por
  turno). Boton "Habilitar micrófono" y aviso si `not-allowed`.
- El permiso es POR ORIGEN: si cambia la URL del sandbox, se pide de nuevo.
  Para que no pase, usar dominio fijo (tunel/DDNS), no la URL que rota.
- El WebView de Telegram no conserva bien el permiso: el boton de la llamada
  es `url` (no `web_app`), asi la PWA se abre en el navegador; el menu del bot
  va en COMANDOS. La APK usa micro nativo.
- La PWA con `?ring=1` saluda y queda en MANOS LIBRES automaticamente; tambien
  hace Telegram.WebApp.ready/expand/disableVerticalSwipes.
- Llamada ESPONTANEA: la PWA ya abierta consulta `/ring?ver=1` cada 20 s y
  saluda sola (dedupe por `cuando`, no repite el mismo ring).

## LEVYRA / AUDIO FOCUS (03/12)
- `termux_musica2.sh`: `--levyra` guarda PLAYER=levyra; `--focus` (default)
  pausa/reanuda Levyra mirando `/audio_estado` (`cmd media_session dispatch
  pause/play`, fallback KEYCODE 127/126). `--play` reanuda a mano.
- `atender_ring` pausa Levyra y NO reanuda sola (EN_LLAMADA=1) hasta `--play`.
- Kreate no se usa: si `PLAYER=kreate` quedo viejo, pasa a levyra y avisa.

## ARRANQUE (03/12)
- `arrancar.sh` llamaba a `tgbot/arrancar.sh`, que NO existe: el bot nunca
  arrancaba. Ahora levanta `vigilar.sh` (que sabe leer token.txt/token_msg.txt).

## PENDIENTE
1. `voz/servidor.py`: falta el pipeline fino (whisper, streaming por oracion,
   eco, DSP de perillas, HLS, imitar cadencia). El TTS es edge-tts.
2. `agenda`: el agente con modelo (hoy /api/chat contesta reglas).
3. `voz/radio_hls.py` no existe (el /radio por relay SI anda).
4. Deps: `pip install edge-tts faster-whisper piper-tts python-telegram-bot ddgs`.
5. Nada pendiente de infra (vars y guardian al dia).
