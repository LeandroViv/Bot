# CÓMO SEGUIR (bot de voz "Vera" de Leandro) — ACTUALIZADO 2026-11-18

## LEER PRIMERO
1. `_memoria/CONTEXTO.md`  <- leyes, modulos, oido, trampas (lo mas nuevo)
2. `_memoria/ESTADO.md`    <- indice historico (MUY largo)
3. Este archivo            <- estado actual + pendientes

## DONDE VIVE
- Sandbox `48TdJIi3TKxeH7PnRlvuAl` (runtime `aswrhciktrzuaris`), `/workspace`.
- Agent-server `https://aswrhciktrzuaris.prod-runtime.all-hands.dev`.
- Key fresca: `GET /api/v1/app-conversations?ids=2e0bc76346c744adb827ce7fa147bb7c`
  -> `session_api_key`. (Si da 401, sacar la key de nuevo; rota al reciclar.)
- Bash: `POST <AS>/api/bash/execute_bash_command` (X-Session-API-Key).
- Archivos: `GET/POST /api/file/download|upload?path=<abs>`.
- **/salud /perillas /ajustes = WORK-2 (12001). agenda = WORK-1 (12000).**

## OJO: ESTA SESION (d004e4ac) corre en OTRO sandbox
- El repo local (aca) es `/workspace/project/46f8fa06c9da45968718351458471c11`.
- Los archivos se editan ACA y se SUBEN al sandbox 48TdJIi3 con /api/file/upload.

## ESTADO DEL OIDO (mucho trabajo hoy) — leer `_memoria/CONTEXTO.md`
El usuario reporto (en orden): replica de texto (crece y se multiplica), eco, y
"burbujas dobles de Vos". TODOS arreglados:
1. `onresult` iteraba DESDE 0 -> al cerrar el turno RE-ARMABA la frase entera
   (burbuja doble). FIX: `for(i=ev.resultIndex...)` + ACUMULAR.
2. Interinos: usar SOLO EL ULTIMO (join concatenaba).
3. `_colapsar()`: repeticiones adyacentes de n-gramas.
4. `_unirFinales`: saltar finales ya dichos + MAX solapamiento sufijo-prefijo.
5. ECO del principio (saludo): extender `_dichoMarca`/`sordoHasta` al FIN del audio
   en TODOS los caminos (Piper y navegador).
6. Barge-in: TIME-GATING (5+ palabras mientras suena el audio de Vera).

## REGLAS DE ORO DEL OIDO (grabar)
- OIDO = Web Speech, SIEMPRE ABIERTO. NUNCA cerrar el SR ni pedir getUserMedia aparte.
- TODO camino que reproduce voz DEBE extender `_dichoMarca` hasta el FIN del audio.
- Al unir texto: usar `ev.resultIndex` (solo nuevos) + max solapamiento + colapsar.

## LO NUEVO GRANDE (leyes + vibecoding)
- `tgbot/leyes.py`: descubrir leyes MATEMATICAS y SILOGISMOS. Los goldfish proponen
  y **jcode ESCRIBE el test .py, lo EJECUTA y deja el veredicto en .out** (vibecoding).
  Sin hardcodeo: `es_pedido()` = clasificador del modelo.
- `tgbot/abstraer_mas.py`: junta TODO lo descubierto y lo mete SIEMPRE al prompt.
- `tgbot/swarm.py`: N paneles con el MISMO plantel (se comparan entre si).
- `tgbot/jcode.sh`: jcode con nvidia-nim; openrouter SOLO `:free`.
- `tgbot/github.py`: leer/buscar/clonar tus repos (usuario LeandroViv).
- `tgbot/gpu_cpu.py`: "GPU en CPU" (SIMD/BLAS) x26 medido.

## PENDIENTES
1. El usuario debe PROBAR el oido en el celular (replica/eco) tras estos fixes.
2. NCC real (lo pidio el panel) NO se puede con Web Speech -> requeriria el oido del
   servidor (getUserMedia+AEC), que el usuario no quiso por latencia.
3. Dominio fijo (Oracle/Cloudflare) para que el permiso no se pierda al reciclar.
4. jcode tiene su propio tool `swarm` (explorar para reemplazar procesos manuales).

## TRAMPAS DE ENTORNO (caras)
- Comandos largos/multilinea fallan intermitente -> escribir por pedazos chicos.
- El sandbox se PAUSEA: resume + sacar key + `bash /workspace/arrancar.sh`.
- Procesos DUPLICADOS de voz pelean el 12001 -> limpiar por PUERTO, no por nombre.
- Verificar SIEMPRE md5sum local vs live + curl a la pagina.

## PENDIENTE URGENTE (18/11): DESPLEGAR lo nuevo + el sandbox perdio auth
- El sandbox 48TdJIi3 quedo en ERROR al resumir; ahora dice RUNNING pero el
  AGENT-SERVER da **401 en TODO** (perdio las sesiones). No se pudo desplegar.
- LO QUE FALTA DESPLEGAR (ya commiteado en el repo local):
  1. `tgbot/guardian.py` (guardian de secretos) + `/guardian` en el bot.
  2. `tgbot/automejora.py` (auto-mejora: lee logs, propone fix con jcode) +
     `/automejora [aplicar]` + el vigilante lo corre en modo reporte.
  3. `swarm.py` superador + acervo, `voz/index.html` (fixes de replica difusa).
- COMO DESPLEGAR: subir esos archivos con /api/file/upload al sandbox y reiniciar
  el stack (`arrancar.sh`). OJO: la key rota al resumir -> sacarla fresca.
- SI EL 401 PERSISTE: el sandbox quedo roto; probar resumirlo de nuevo o esperar a
  que el harness lo recree. El trabajo NO se pierde: esta en el repo + en git.
