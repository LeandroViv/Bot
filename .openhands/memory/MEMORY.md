# MEMORY — bot de voz "Vera" (proyecto de Leandro)

## PARA CONTINUAR: leer `_memoria/ESTADO.md` (indice completo) y `_memoria/CONTINUAR.md`.
- El proyecto vive EN VIVO en el sandbox `48TdJIi3TKxeH7PnRlvuAl` (runtime
  `aswrhciktrzuaris`), en `/workspace`. Los links ROTAN (`bash /workspace/urls.sh`).
- Se edita/proba por el agent-server (bash + /api/file/download|upload).

## Arquitectura (todo $0)
| Etapa | Motor |
|---|---|
| Oido | Whisper local (faster-whisper) + DICCIONARIO rioplatense (prompt+hotwords) |
| Cerebro | cascada NVIDIA (bolt) -> LLM7 -> Ollama -> OpenRouter |
| Voz | edge-tts `es-AR-TomasNeural` (con perillas /perillas) o Piper |

## Módulos clave (2026-11-13)
- `egm.py`: panel Goldfish (dialogo+consenso), CACHE de LLM, `_llm_batch`,
  oido auditivo, lecciones del mundo.
- `universidad.py`: departamentos con goldfish fijos; estudiar (web+reflexion).
- `mundo.py`: simulacion de paises/regimenes/economia (motor causal, snapshot).
- `historia.py`: alimentador historico (causalidades reales de la web).
- `pensadores.py`: escuelas GENERADAS (escuela vs disciplina), debate->leccion.
- `resumen.py`: reporte multi-pagina PNG + narrativo EN PROSA.
- `voz/ajustes.py` + `voz/perillas.html`: GUI `/perillas` de la voz.
- `voz/rioplatense.py`: diccionario del oido.

## Comandos bot
/critica /cerrar /universidad /estudiar /mundo /resumen /debate /depurar
/criticar /codigo /optimizar /id

## Reglas aprendidas (caras de descubrir)
- NO usar frases sueltas como gatillos ("mas rapido" disparaba optimizar).
- Cambiar el TIEMPO re-muestreando SIEMPRE cambia el pitch (usar energia).
- El server era HTTP/1.0 -> `protocol_version="HTTP/1.1"` para chunked.
- No cachear fallbacks (un 429 envenena la cache).
- Sin PIL/matplotlib -> PNG a mano (IHDR+IDAT) + fuente bitmap 5x7.
- El barge-in de Web Audio: hay que guardar la fuente y `.stop()`.
- El token del bot quedo expuesto -> ROTAR con @BotFather.
