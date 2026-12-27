
# MEMORY — bot de voz de Leandro

## PARA CONTINUAR: leer [CONTINUAR.md](CONTINUAR.md)
Ahí está: qué decirme en la próxima sesión, qué está guardado, cómo levantar
todo, y los pendientes por orden de valor.

## Documentos
- **[CONTINUAR.md](CONTINUAR.md)** — cómo seguir esta charla (leer primero)
- **[HANDOFF.md](HANDOFF.md)** — acceso al sandbox, qué se hizo, trampas
- **[COMO_MANTENER.md](COMO_MANTENER.md)** — cómo se mantiene la info
- `2026-11-06.md` — log de la sesión larga
- `artefactos/` — código + 9 análisis (openrouter, fireflies, colab, hf, skills...)

## Lo mínimo
- El workspace local es un **git vacío**. El proyecto vive en el sandbox
  `39Zv84VVIMpJQpdGdK3pVs`, en `/workspace`. La key ROTA en cada reciclado.
- Puertos: 12000 = Pipecat (work-1), 12001 = agenda + /voz/ + /preview/ (work-2),
  60000 = agent server, 12002 = voz_web, 11434 = Ollama.
- **Disco 96% lleno, sin GPU, 4 cores.**
- Levantar: `bash /workspace/ollama/start_vibebot.sh` +
  `bash /workspace/Bot/start_pipecat.sh`. Verificar: `_regresion.py` (65 OK).

## Estado al cerrar
Pipecat (agente de voz por WebSocket) y el bot de Telegram: ARRIBA.
OpenRouter: TTS gratis + clonación FUNCIONA, pero **15-30x más lento que Piper
local** (3-5.4s vs 0.18s) -> NO se cambió el motor de voz.
Fireflies: NO sirve como STT (su Realtime API necesita un transcript de reunión).
Pendiente #1: la key de Groq para bajar el STT (código ya escrito).
