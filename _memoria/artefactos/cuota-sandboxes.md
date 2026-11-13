# La cuota de sandboxes: qué la llena y cómo evitarlo

## LO IMPORTANTE (leelo primero)
**Cada corrida de una automatizacion = 1 sandbox NUEVO.** No importa que el
script sea un simple GET sin LLM. El servicio de automatizaciones, antes de
correr el `entrypoint`, te levanta un sandbox para ejecutarlo ahi.

- Tope: **20 sandboxes por dia** (por usuario). Al llegar, las corridas quedan
  `SKIPPED` con `kind: daily_sandbox_limit`.
- Los sandboxes NO se borran solos: quedan **PAUSED** para siempre. Se acumulan.
- El 2026-11-11 habia **57 sandboxes** (55 PAUSED, 1 RUNNING, 1 MISSING).
  **54 estaban VACIOS** (0 conversaciones): los creo la automatizacion cada 2 h
  entre el 26/10 y el 06/11. Eso es lo que agotaba la cuota.

## LAS DOS AUTOMATIZACIONES QUE LO CAUSABAN
| Nombre | Cron | Corridas/dia | Que hacia |
|---|---|---|---|
| **Ping del bot de voz** | `*/15 * * * *` | **96** | GET a `work-2.../ping` -> `vigilante.sh` |
| **Telegram Bot Keepalive** | `0 */2 * * *` | 12 | despertaba el sandbox `39Zv84` y arrancaba `telegram_oh_bot.py` |

- La del ping sola ya revienta el tope de 20/dia (~5 de la mañana).
- La keepalive apuntaba a un **proyecto MUERTO**: la charla `ddb3e1f0...` vive
  en el sandbox viejo `39Zv84` (perdido) y arrancaba `telegram_oh_bot.py` +
  `start.sh`, que **no existen en ningun lado del disco**. Nunca podia funcionar.
- Las dos quedaron **DESHABILITADAS** (`enabled=false`, `state=INACTIVE`) el
  2026-11-11. Backup de la config en `automations-backup.json`.
- Los scripts originales: `automatizacion-ping.py`, `automatizacion-keepalive.py`.

## ¿SE PUEDE QUE SIGAN SIN GENERAR SANDBOXES? — NO
La automatizacion **siempre** corre dentro de un sandbox nuevo: es la unica
forma que tiene el servicio de ejecutar el script (necesita un entorno con
Python). El `entrypoint` corre adentro del sandbox, no en la infra del servicio.
No hay opcion `sandboxless` ni reuso de sandbox entre corridas.

Lo unico que se puede hacer:
1. **Bajar la frecuencia** (menos corridas = menos sandboxes). `0 */6 * * *` = 4/dia.
2. **No usarlas para lo que no hacen falta.** Ver alternativas abajo.
3. **No depender de un sandbox que ya no existe** (la keepalive apuntaba a uno muerto).

## ALTERNATIVAS QUE NO GASTAN CUOTA
| Que se quiere | Como, sin automatizacion |
|---|---|
| Que el stack no se caiga | **Un proceso `vigilante.sh` en loop DENTRO del sandbox actual** (el que ya vive). El reciclado se lleva el proceso, pero no la cuota. |
| Ping externo | El sandbox actual ya tiene URL publica; un **cron de GitHub Actions** (repo publico, gratis) pega la URL y no toca la cuota de OpenHands. |
| Recordatorios del bot | `tgbot/recordatorios.py --loop` y `decidir.py --loop`, ya corriendo adentro. |

## LA LECCION
**Automatizacion = sandbox nuevo, y los sandboxes no se limpian solos.**
Antes de crear una, preguntarse: ¿de verdad necesita el servicio de
automatizaciones, o alcanza con un proceso en loop adentro del sandbox actual?
Para el bot de voz, **alcanza con el vigilante adentro**.

## COMO SE LIMPIO (script reusable)
`limpiar_sandboxes.py`: lista los sandboxes + las conversaciones, y borra los
PAUSED/MISSING que **no tienen ninguna conversacion** (nunca toca el RUNNING).
```bash
python3 /workspace/_memoria/artefactos/limpiar_sandboxes.py
```
API: `DELETE https://app.all-hands.dev/api/v1/sandboxes/{id}` con
`Authorization: Bearer $OPENHANDS_API_KEY` -> `{"success":true}`.
Listar: `GET /api/v1/sandboxes/search?limit=100`.
Automatizaciones: `GET|PATCH /api/automation/v1` (Bearer), `{"enabled": false}`.
