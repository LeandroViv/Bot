# CÓMO SEGUIR ESTE PROYECTO (bot de voz "Vera" de Leandro)

## Lo primero
- El proyecto vive EN VIVO en el sandbox de trabajo `48TdJIi3TKxeH7PnRlvuAl`
  (runtime `aswrhciktrzuaris`), en `/workspace`. Los links ROTAN: sacarlos con
  `sandboxes/search` o `bash /workspace/urls.sh`.
- Leé **`_memoria/ESTADO.md`** (el índice completo, MUY largo) — ahí está TODO.
- Este archivo es el resumen de continuidad.

## Cómo editar/probar en vivo (desde otra conversación)
- Datos: `GET /api/v1/app-conversations?ids=<id>` -> `session_api_key` + `conversation_url`.
- Bash: `POST <agent_server>/api/bash/execute_bash_command` (header X-Session-API-Key).
- Archivos: `GET /api/file/download?path=<abs>` y `POST /api/file/upload?path=<abs>`
  (multipart `file=@...`).
- Recargar código del server de voz: reiniciar el SUPERVISOR
  (`pkill -9 -f supervisor_voz.sh; pkill -9 -f voz/servidor.py` y relanzarlo).

## Módulos nuevos (2026-11-13)
| Módulo | Qué hace |
|---|---|
| `tgbot/egm.py` | Panel Goldfish (dialogo+consenso), CACHE de LLM, `_llm_batch`, `auditar_transcripcion`, `_aprender_de` |
| `tgbot/universidad.py` | DEPARTAMENTOS con goldfish fijos; estudiar (web+reflexion->consejos) |
| `tgbot/mundo.py` | Simulacion: paises/regimenes/economia; MOTOR causal; snapshot; cronica |
| `tgbot/historia.py` | Alimentador historico: causalidades reales de la web (+depurar) |
| `tgbot/pensadores.py` | Escuelas GENERADAS (escuela vs disciplina), debate->leccion, aprender web |
| `tgbot/resumen.py` | Reporte multi-pagina (PNG a mano) + narrativo EN PROSA |
| `voz/ajustes.py` + `voz/perillas.html` | GUI `/perillas`: perillas de voz (ritmo, volumen, armonicos, env por silaba) |
| `voz/rioplatense.py` | Diccionario para el oido (prompt+hotwords+normalizar) |

## Comandos del bot
`/critica /cerrar /universidad /estudiar /mundo /resumen /debate /depurar /criticar /codigo /optimizar /id`

## Pendientes / ideas
- Reporte: sumar alianzas/ranking de poder al grafico.
- Cache de LLM persistente en disco (hoy en memoria).
- Ronda web del mundo cada 2-3 turnos (hoy todos: lento).
- Rotar token del bot (quedo expuesto en logs viejos).
