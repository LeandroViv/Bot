# Instrucciones para cualquier agente de OpenHands que trabaje en este repo

## Idioma
- **Pensá y mostrá el proceso de razonamiento en castellano rioplatense.**
  Nada de razonar en inglés y contestar en español: el usuario quiere ver el
  "por qué" en castellano, con voseo, sin vueltas.
- Los mensajes al usuario también en castellano, cortos y directos.
- El código, nombres de variables y commits pueden quedar en inglés técnico,
  pero los comentarios van en castellano (como ya está el proyecto).

## Proyecto
- Bot de voz "Vera" de Leandro. Vive en el sandbox, en `/workspace/project/<id>`.
- Dos servidores: agenda (WORK-1, :12000) y voz (WORK-2, :12001).
- Arranque: `bash arrancar.sh`. Vigilantes: `vigilar.sh` (20 s) y `latido.sh`
  (240 s, resetea el idle del sandbox).
- Backup: `respaldo.sh` empuja a `LeandroViv/Bot` rama `vera-backup` cada 15 min.
- Cerebro: `tgbot/cerebro_llm.py` (cascada OpenHands -> NVIDIA, con cortacircuitos
  si el harness encorseta). Diario compartido en `agenda/diario.jsonl`.
- Acervo y reglas: `agenda/acervo.py` (niveles, se complejiza) y
  `agenda/reglas.py` (lógica/matemática aplicadas a cualquier razonamiento).

## Cuidados
- **UN clasificador y UN agente** (regla de Leandro). Clasificar es UN pedido
  al modelo chico local (`servidor._clasificar_todo`); el AGENTE (la
  conversacion de OpenHands) solo resuelve pedidos. Nunca crear una
  conversacion dedicada al clasificador ni rotarla: eso generaba
  "Clasificador de Vera" a mansalva y sumaba segundos por frase.
- **Nunca borrar sandboxes** (el volumen es el trabajo del usuario).
- No subir secretos al repo: `.env*`, `token*.txt`, `agente.key`.
- Antes de decir "listo", probar el endpoint de verdad (`/salud`, curl).
