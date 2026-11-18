# MEMORY — bot de voz "Vera" (proyecto de Leandro)

## PARA CONTINUAR: leer `_memoria/ESTADO.md` (índice) y `_memoria/CONTINUAR.md`.
- Vive EN VIVO en el sandbox `48TdJIi3TKxeH7PnRlvuAl` (runtime `aswrhciktrzuaris`),
  en `/workspace`. Links rotan (`bash /workspace/urls.sh`). Si esta PAUSED, resumir
  y correr `arrancar.sh`.
- Se edita/proba por el agent-server (bash + /api/file/download|upload).
- **/salud, /perillas, /ajustes = WORK-2 (12001); agenda = WORK-1 (12000).**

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
