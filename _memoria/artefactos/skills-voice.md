# ¿Hay algún skill de "voice agent"? — RESPUESTA: NO

## Los 72 skills disponibles (verificado uno por uno)
Ninguno es de voice agent. Los 3 que matchean "voice/audio" son FALSOS POSITIVOS:

| Skill | Por qué matcheó | Qué es en realidad |
|---|---|---|
| `simplified-technical-english` | dice "**active voice**" (voz gramatical) | escribir claro |
| `plain-english-content` | dice "**active voice**" (voz gramatical) | escribir claro |
| `skill-creator` | menciona hooks, no voz | crear skills |

La palabra "voice" ahí es **"voz activa"** (gramática), no voz de audio.

## Lo que SÍ existe y se le parece
Estos no son de voz, pero son los que usarías para CONSTRUIR algo de voz:

| Skill | Para qué sirve acá |
|---|---|
| `openhands-sdk` | construir agentes con el SDK (la base del cerebro) |
| `agent-sdk-builder` | workflow guiado para armar agentes |
| `agent-creator` | crear sub-agentes como archivos Markdown |
| `openhands-api` | delegar a conversaciones nuevas por API |
| `openhands-automation` | cron/webhooks para automatizar |
| `canvas-extension-api` | hacer apps dentro de Agent Canvas |

## ¿Y en el proyecto? Tampoco
- No hay `.agents/skills/` en `/workspace`.
- Lo que hay es **código de voz** (no skills): `voz_web.py`, `voice_fx.py`,
  `bot_pipecat.py`, `voices/*.onnx`, `Bot/vendor/piper/`.
- Dentro de `pipecat/` hay un `.agents/skills/fastapi` pero es del paquete de
  FastAPI que vino con el SDK, no del proyecto.

## Conclusión
**No hay ningún skill de voice agent** ni acá ni en el proyecto. Lo de voz que
tenés es **código propio que ya construimos** (Pipecat + Whisper + Piper), no un
skill reutilizable.

Si quisieras que exista uno, se puede crear con el skill `skill-creator`: un
skill que documente cómo levantar y usar el bot de voz (los puertos, los
comandos, las trampas). Eso sí tendría sentido, porque lo aprendido fue caro.
