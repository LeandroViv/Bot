# MEMORY — bot de voz "Vera" (proyecto de Leandro)

## 26/11 — EL SANDBOX ACTUAL (el de aswrhciktrzuaris MURIO)
- Runtime **`cggskukbpfpfmajs`**, repo en **`/workspace/project/46f8fa06c9da45968718351458471c11`**
  (NO en `/workspace`; solo hay symlinks de agenda/tgbot/voz).
  Agenda `https://work-1-cggskukbpfpfmajs...` / voz `https://work-2-cggskukbpfpfmajs...`.
- Arrancar TODO: `bash <repo>/arrancar.sh` (recrea symlinks + instala deps).
  Voz sola: `bash <repo>/reinstalar/arrancar_voz_v3.sh`.
- **/salud, /perillas, /ajustes = WORK-2 (12001); agenda = WORK-1 (12000).**
- Bugs del reciclado y como se arreglaron: `.openhands/memory/2026-11-26.md`.
- Reglas que siguen valiendo: bot.py se llama `python3 -u bot.py` (pgrep con
  `tgbot/bot.py` NO lo ve -> duplicados -> `Conflict`); la key NVIDIA esta en
  `~/.config/vera/nvidia.env` con prefijo `export `; `laut.fm/blues` NO es blues
  (usar `listen.181fm.com/181-blues_128k.mp3`); para temas en RiPlay el ID lo
  resuelve EL CELU (`yt-dlp ytsearch1`) y se manda `watch?v=` (autoplay);
  `/search?q=` no matchea el manifest.

## PARA CONTINUAR: leer `_memoria/ESTADO.md` (índice) y `_memoria/CONTINUAR.md`.

## Arquitectura (todo $0)
| Etapa | Motor |
|---|---|
| Oido | Whisper local + DICCIONARIO rioplatense (prompt+hotwords) |
| Cerebro | cascada NVIDIA (bolt) -> LLM7 -> Ollama -> OpenRouter |
| Voz | edge-tts `es-AR-TomasNeural` (GUI /perillas) o Piper |

## Módulos clave
egm (panel+dialogo+consenso, cache/batch), equipos (equipos a demanda),
pensadores (escuelas), universidad (departamentos), mundo (simulacion+saga),
historia (alimentador web), resumen (reporte PNG+prosa), ajustes/perillas (GUI),
perfil_voz (imitar tu cadencia), rioplatense (oido), congreso (comisiones),
popper (conjeturas y refutaciones: si un ejemplo contradice una regla, se
REFORMULA; aplica al agente y a CUALQUIER goldfish).

## GUI /perillas
ritmo, volumen, tono, timbre, formantes, vibrato, jitter, ADSR, ESPECTRO
(armonicos editables), ONDA POR MUESTRA, PITCH POR TRAMO, ONDA POR ARMONICO
(f0 auto/fija), DIBUJAR LA ONDA (por tramos + crossfade), IMITAR MI CADENCIA.
Todo se aplica al AGENTE al Guardar.

## Comandos bot
/critica /cerrar /universidad /estudiar /mundo /saga /resumen /debate /equipo
/depurar /criticar /codigo /optimizar /id /congreso /reglas /refutar

## OIDO (lo que ANDA)
Web Speech API del navegador, arrancado SINCRONICO dentro del gesto. En Android
NO pedir getUserMedia aparte (le roba el micro al reconocimiento). WebGPU/Whisper
COLGABA -> sacado. Eco: ignorar en onresult si `hablando || pensando`. Un solo
`_oidoOn()` (no re-pedir permiso).

## Reglas aprendidas
- No frases sueltas como gatillos. Re-muestrear cambia el pitch.
- HTTP/1.1 para chunked. No cachear fallbacks (429). PNG a mano (sin PIL).
- Token del bot expuesto -> ROTAR (@BotFather).
- Harness: comandos largos/multilinea fallan -> escribir por pedazos chicos.
- Verificar md5sum local vs live + curl a la pagina (el upload falla silencioso).

## PARA CONTINUAR (2026-11-18)
- Leer `_memoria/CONTEXTO.md` (leyes/modulos/oido/trampas) y `_memoria/CONTINUAR.md`.
- OIDO: TODOS los bugs de replica/eco/burbuja-doble ARREGLADOS hoy. Reglas de oro en
  CONTINUAR.md. PROBAR en el celular.
- NUEVO GRANDE: `leyes.py` (goldfish+jcode descubren leyes y SILOGISMOS, verificados
  por codigo), `abstraer_mas.py` (todo lo descubierto -> al prompt SIEMPRE),
  `swarm.py` (paneles con el mismo plantel), `github.py`, `gpu_cpu.py`, `jcode.sh`.
- Test del cliente SIN celular: Chromium + CDP (`/tmp/cdptest/*.py`).
