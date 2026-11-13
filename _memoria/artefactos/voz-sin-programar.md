# Voz prompteable, gratis, sin programar — lo que encontré

## Lo que pedís (como Dopppel pero con voz y prompt propio)
Un chat de voz donde escribís quién querés que sea y hablás. Sin tocar código.

## OPCION 1 (la que más se parece): HF Realtime Voice — YA ANDA, GRATIS
**https://smolagents-hf-realtime-voice.hf.space/**

- Es una UI de chat por voz en el navegador. Tiene un campo **Instructions**
  (placeholder: "You are a friendly voice assistant...") -> ahí escribís el prompt
  y la persona.
- Botón **Connect**, después **Start**, y hablás. Tiene detección de voz (VAD) y
  podés interrumpir.
- Corre en la infraestructura GRATIS de HuggingFace (CPU basic). Los modelos son
  de ellos: VAD (Silero) -> STT (Parakeet) -> LLM (Qwen3) -> TTS (Kokoro).
- **Verificado**: la página responde 200, el campo Instructions existe, el backend
  está RUNNING. Es usable AHORA, sin instalar nada.
- El código es open source: https://github.com/huggingface/speech-to-speech

**Ojo**: es un demo público. Si mucha gente lo usa a la vez, puede estar lento o
caerse. Y tus conversaciones pasan por su server.

## OPCION 2: correrlo vos (mismo software, gratis, sin tope)
Si querés que sea tuyo y sin límites:
```bash
pip install speech-to-speech
speech-to-speech serve --tts kokoro --stt parakeet-tdt
```
- Corre entero local, **sin API key y sin nube**. Un comando.
- El prompt se cambia con `"instructions": "..."` (protocolo OpenAI Realtime).
- **Problema**: pide 24GB de VRAM si querés GPU, o CPU (lento). Nuestro sandbox
  tiene 4 cores sin GPU y el disco al 96%. NO entra acá.
- En TU máquina con GPU, sí. En una Mac con Apple Silicon, también (16GB unif.).

## OPCION 3: apps tipo Dopppel (hospedadas, con voz)
- **talkie-ai.com** — chat con personajes, tiene voz. Gratis con límites.
- **polybuzz.ai** — parecido. Gratis con límites.
- character.ai / janitorai / chub.ai — dan 403 a curl, pero existen; tienen voz
  en la app.
- No tienen "prompt libre": elegís un personaje del catálogo (o creás uno).

## OPCION 4: Open WebUI (self-hosted, MUY completo)
https://github.com/open-webui/open-webui (157K estrellas)
- UI de chat con **voz (STT + TTS + llamadas)**, **system prompt por modelo**,
  presets, herramientas. Es lo más parecido a "ChatGPT propio".
- Se instala con Docker. **Pero**: el disco del sandbox está al 96% y el daemon
  de Docker no corre. No entra acá. En tu máquina sí.

## LA POSTA
Para PROBAR YA, gratis y sin programar: **la Opción 1** (el Space de HF). Abrís,
escribís el prompt, tocás Connect y hablás.

Para que sea TUYO y sin tope: **la Opción 2** en tu máquina con GPU, o
**Open WebUI** (Opción 4) si querés una UI completa.

Lo que NO se puede: correr cualquiera de estos DENTRO de este sandbox. No hay GPU
y el disco está al 96%. Ese es el límite real, no el software.
