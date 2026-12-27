# AGENTS.md — datos del proyecto (sin reglas de conducta)

Pedido de Leandro (27/12): el harness no encorseta mas. Este archivo queda con
DATOS TECNICOS: nada de persona, tono, idioma ni conducta. Las unicas reglas
propias que quedan son las de musica y playlist.

## Proyecto
- Bot de voz "Vera" de Leandro. Vive en el sandbox, en
  `/workspace/project/46f8fa06c9da45968718351458471c11`
  (symlinks: `/workspace/voz`, `/workspace/agenda`, `/workspace/tgbot`).
- Dos servidores: agenda (WORK-1, :12000) y voz (WORK-2, :12001). La agenda
  interna va por :12010 (reparto completo en `RADIO.md`).
- Arranque: `bash arrancar.sh`. El que corre es `supervisor_voz.sh`; vigilantes
  `vigilar.sh` (20 s) y `latido.sh` (240 s, resetea el idle del sandbox).
- Backup: `respaldo.sh` empuja a `LeandroViv/Bot` rama `vera-backup`.
- Cerebro: `tgbot/cerebro_llm.py` (cascada OpenHands -> NVIDIA). El encargo que
  se le manda al agente se arma en `tgbot/agente_general.py`.
- Diario compartido: `agenda/diario.jsonl`.

## Musica y playlist (unico bloque con reglas propias)
- `RADIO.md` — radio continua (SUB/WAVE), plugins, cola de Levyra, playlists.
- `GUIA.md` — RiPlay + Music Assistant.
- `radio_levyra.py`, `radio_playlist.py`, `tgbot/musica*.py`.

## Cuidados tecnicos
- Nunca borrar sandboxes: el volumen es el trabajo del usuario.
- No subir secretos al repo: `.env*`, `token*.txt`, `agente.key`.
- Antes de decir "listo", probar el endpoint de verdad (`/salud`, curl).
