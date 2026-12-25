

## Voz (flujo tipo charla) - diagnóstico de latencia
Ya existe `voz_web.py` (dentro del bot, puerto 12002) con VAD -> Whisper -> LLM -> Piper,
página en `/voz/` (proxy de la agenda). Endpoint `/turno_stream` = NDJSON por frase.
Medido en el sandbox (CPU, 4 cores, todo corriendo junto):
- STT: con `deepdml/...large-v3-turbo` ~7s. Con preset **rapido (small)** ~2s.
  Se cambió `whisper_state.json` a `{"preset":"rapido"}`.
- LLM: `llama3.2:3b` en caliente, prompt corto: 1er token ~0.1s, total 2-3s.
  Con el prompt/historial reales de voz sube a ~8-11s (eval del prompt + generación).
- TTS Piper: ~2s por frase.
Cuello de botella real = **el LLM local**, no el medio (telefonía/WebRTC no ayuda).
Para "sentir" charla hace falta: STT streaming + frases cortas + TTS por frase
(ya está el streaming) y bajar el prompt/historial de voz.
