# CÓMO SEGUIR ESTE PROYECTO (bot de voz "Vera" de Leandro)

## Lo primero
- El proyecto vive EN VIVO en el sandbox de trabajo `48TdJIi3TKxeH7PnRlvuAl`
  (runtime `aswrhciktrzuaris`), en `/workspace`. Los links ROTAN: sacarlos con
  `sandboxes/search` o `bash /workspace/urls.sh`.
- Leé **`_memoria/ESTADO.md`** (índice completo, muy largo) — ahí está TODO.
- Si el sandbox esta PAUSED: resumirlo con `POST /api/v1/sandboxes/<id>/resume`
  y correr `bash /workspace/arrancar.sh` (los procesos mueren al reciclar).

## Cómo editar/probar en vivo (desde otra conversación)
- Datos: `GET /api/v1/app-conversations?ids=<id>` -> `session_api_key` + `conversation_url`.
- Bash: `POST <agent_server>/api/bash/execute_bash_command` (header X-Session-API-Key).
- Archivos: `GET /api/file/download?path=<abs>` y `POST /api/file/upload?path=<abs>`
  (multipart `file=@...`).
- Recargar código del server de voz: reiniciar el SUPERVISOR
  (`pkill -9 -f supervisor_voz.sh; pkill -9 -f voz/servidor.py` y relanzarlo).
- **OJO con el host**: `/salud`, `/perillas`, `/ajustes` viven en **WORK-2 (12001)**;
  la agenda en **WORK-1 (12000)**; el agent-server es otra URL (puerto 60000).

## Módulos (todos en /workspace)
| Módulo | Qué hace |
|---|---|
| `tgbot/egm.py` | Panel Goldfish (dialogo+consenso), CACHE de LLM, `_llm_batch`, oido auditivo |
| `tgbot/equipos.py` | Equipos de goldfish a demanda (subdivisiones generadas al vuelo) |
| `tgbot/pensadores.py` | Escuelas generadas (escuela vs disciplina), debate->leccion |
| `tgbot/universidad.py` | Departamentos con goldfish fijos; estudiar (web+reflexion) |
| `tgbot/mundo.py` | Simulacion de paises/regimenes (motor causal, snapshot, SAGA en prosa) |
| `tgbot/historia.py` | Alimentador historico (causalidades reales de la web) |
| `tgbot/resumen.py` | Reporte multi-pagina PNG + narrativo en prosa |
| `voz/ajustes.py` + `voz/perillas.html` | GUI `/perillas`: TODAS las perillas de voz |
| `voz/perfil_voz.py` | Perfil de tu voz (dB, ritmo, silabas/palabras/intencion) + receta |
| `voz/rioplatense.py` | Diccionario del oido (prompt+hotwords+normalizar) |

## GUI /perillas (todo aplica al agente al Guardar)
- Ritmo/volumen, tono/timbre, formantes, vibrato, jitter, ADSR.
- **Espectro** (fundamental+armonicos, envolvente editable, nro de armonicos).
- **Onda por muestra** (osciloscopio editable, colores cian/magenta).
- **Pitch por tramo** (curva de tono).
- **Onda por armonico** (envolvente por armonico; f0 auto/fija).
- **Dibujar la onda** (sintesis aditiva: forma por armonico, POR TRAMOS, crossfade).
- **Imitar mi cadencia** (ON/OFF; abstrae tu voz y la aplica).

## Comandos bot
/critica /cerrar /universidad /estudiar /mundo /saga /resumen /debate /equipo
/depurar /criticar /codigo /optimizar /id

## Reglas aprendidas (caras de descubrir)
- NO usar frases sueltas como gatillos ("mas rapido" disparaba optimizar).
- Re-muestrear SIEMPRE cambia el pitch; para variar prosodia usar energia.
- HTTP/1.1 (`protocol_version`) para streaming chunked.
- NO cachear fallbacks (un 429 envenena la cache).
- Sin PIL/matplotlib -> PNG a mano (IHDR+IDAT) + fuente bitmap 5x7.
- El token del bot quedo expuesto en logs -> ROTAR con @BotFather.
