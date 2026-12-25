
# CÓMO CONTINUAR ESTA CHARLA (leer esto primero)

## Qué decirme en la próxima sesión
> "Leé `CONTINUAR.md` y `HANDOFF.md` de `.openhands/memory/`, y seguí desde ahí.
> El proyecto vive en el sandbox 39Zv84VVIMpJQpdGdK3pVs, en /workspace."

Con eso arranco sabiendo todo. No hace falta que expliques nada más.

## La forma más fácil (pegar el link de la charla)
En la próxima sesión, pegame:
**https://app.all-hands.dev/canvas/shared/conversations/0848d2cdbea34a7cab1975413b7a169c**
y decime "continuá esta charla". Yo la leo entera y sigo.

## Qué está guardado (y dónde)
### En la memoria local (sobrevive a la sesión)
`.openhands/memory/`:
- `CONTINUAR.md` <- este archivo
- `MEMORY.md` <- el índice (se inyecta solo)
- `HANDOFF.md` <- el grande: acceso al sandbox, trampas, todo
- `COMO_MANTENER.md` <- cómo se mantiene la info
- `2026-11-06.md` <- el log de la sesión
- `artefactos/` <- el código (bot_pipecat.py, pagina.html) + 8 análisis .md

### En el sandbox `/workspace` (sobrevive a los reciclados)
`HANDOFF.md`, `MEMORY.md`, `COMO_MANTENER.md`, `COLAB.md`, `CUOTA_HF.md`,
`VOZ_SIN_PROGRAMAR.md`, `HF_SIN_CREDITOS.md`, `SPACES_GRADIO.md`,
`SKILLS_VOICE.md`, `OPENROUTER_VOZ.md`, `HALLAZGO_CLON.md`,
`COMO_CONFIGURAR_OR.md`, `DONDE_VER_OR.md`, `OR_AGENTE_VOZ.md`.

## Cómo levantar todo (si el sandbox se recicló)
```bash
# 1. Revivir el sandbox
curl -s -X POST -H "Authorization: Bearer $OPENHANDS_API_KEY" \
  https://app.all-hands.dev/api/v1/sandboxes/39Zv84VVIMpJQpdGdK3pVs/resume
# 2. Esperar ~45s, sacar la key nueva
curl -s -H "Authorization: Bearer $OPENHANDS_API_KEY" \
  "https://app.all-hands.dev/api/v1/sandboxes/search?limit=100"
# 3. Levantar el stack
#    (via agent server: POST {AGS}/api/bash/execute_bash_command)
bash /workspace/ollama/start_vibebot.sh     # bot Telegram + agenda
bash /workspace/Bot/start_pipecat.sh        # agente de voz (puerto 12000)
# 4. Verificar
python3 /workspace/agenda/_regresion.py     # tiene que dar 65 OK
```
Los links públicos salen de `exposed_urls` en `sandboxes/search`.

## EL ESTADO AL CERRAR ESTA SESIÓN (2026-11-06/07)
- **Pipecat** (agente de voz por WebSocket): implementado, anda end-to-end.
  Página: `https://work-2-<runtime>/preview/pipecat/`
- **Bot de Telegram**: arriba.
- **OpenRouter**: TTS gratis + clonación de voz FUNCIONA (probado con la voz de
  Leandro). El STT pide $0.50. NO se enchufó al bot (ver abajo por qué).

## LAS ÚLTIMAS MEDICIONES (lo más reciente, importante)
Se midió si conviene cambiar el TTS del bot a OpenRouter:
| Motor | Latencia (misma frase) |
|---|---|
| **Piper local** | **0.18-0.23s** |
| OpenRouter fish-audio | 3.0s |
| OpenRouter heygen | 5.4s |

**Piper local es 15-30x MÁS RÁPIDO.** Por eso NO se cambió: OpenRouter suena con
la voz clonada de Leandro, pero es mucho más lento.

## FIREFLIES (lo que Leandro propuso al final)
- Fireflies.ai es para **transcribir reuniones**. Tiene **Realtime API** (beta):
  WebSocket que manda la transcripción en vivo.
- **PERO**: su Realtime API requiere un **transcript ID de una reunión ya
  existente**. NO es un STT general: no le mandás audio y te devuelve texto.
  Es para *escuchar* una reunión que Fireflies ya está grabando.
- Su tier gratis: transcripción ilimitada, 400 min de storage.
- **Conclusión**: Fireflies **no sirve** para reemplazar el STT del bot. No es
  un endpoint de transcripción al que le mandás audio.
- Lo que SÍ sirve para el oído: **Groq** (whisper-large-v3-turbo, gratis 8h/día,
  ~0.3s). El código ya está en `bot_vibe.py` (`OIDO=groq` + `/oido groq`).
  **Solo falta la key** de console.groq.com.

## PENDIENTES (por orden de valor)
1. **Key de Groq** -> baja el STT de 1.9s a ~0.3s. Es la mejora más grande y es
   gratis. El código YA está escrito.
2. **Enchufar OpenRouter al bot** para la voz clonada. OJO: es 15x más lento que
   Piper. Decidir si vale el cambio de latencia por la voz.
3. **Arreglar el proxy LLM de OpenHands** (da 500) -> todo cae a Ollama.
4. Crear un skill `.agents/skills/bot-voz/` con todo lo aprendido.

## LO QUE HAY QUE SABER SIEMPRE
- El sandbox se recicla seguido. Todo lo importante va en `/workspace`.
- La session key ROTA en cada reciclado.
- Disco: 96% lleno, ~1.2GB libres. Sin GPU. 4 cores.
- `pkill -f "bot_vibe.py"` se auto-mata: usar `bot_vib[e].py`.
- Antes de dar algo por hecho: correr `_regresion.py` (65 OK).
- Leandro quiere honestidad, no humo. Si algo no sirve, decirlo.
