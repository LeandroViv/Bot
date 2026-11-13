# COMO CONTINUAR ESTA CHARLA

## Que decirme
> "Leé `ESTADO.md` de `.openhands/memory/`, y seguí desde ahí."

Con eso arranco sabiendo todo.

## Los links (rotan: sacarlos de nuevo si no andan)
- Voz: https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/
- Agenda: https://work-1-aswrhciktrzuaris.prod-runtime.all-hands.dev/calendar
- Telegram: **@lv_vibebot** (el único fijo)

## Como levantar todo
```bash
bash /workspace/arrancar.sh
cd /workspace/ollama2 && OLLAMA_MODELS=/workspace/ollama2/models ./bin/ollama serve
pkill -9 -f 'bot\.py'; bash /workspace/tgbot/arrancar.sh
pip install piper-tts   # si falta
```

## Pendientes por valor
1. Conectar el oido de OVH a la pagina (el endpoint `/oido` ya anda).
2. Voz de OVH: falta el nombre exacto de la voz en espanol.
3. **Estabilidad**: Oracle Always Free (VM 24/7 gratis) — el sandbox se recicla.
4. Rotar las keys de OVH y xAI (quedaron en el log).
