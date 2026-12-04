# VOZ CORRIENDO EN EL NAVEGADOR (todo en el aparato del usuario)

Estado: **FUNCIONA end-to-end** (probado 2026-11-07).
Pagina: `https://work-2-<runtime>/preview/vozapp/`
Archivo: `/workspace/Blog/preview/vozapp/index.html`

## La idea
El **oido** (Whisper) y la **voz** (Piper) corren DENTRO del navegador del usuario
(WebGPU si hay, si no WASM). El servidor solo recibe TEXTO y devuelve TEXTO.
Resultado: el sandbox (4 cores, sin GPU, disco 96%) deja de ser el cuello de botella
del STT/TTS, y no hace falta Groq ni ninguna key.

## Lo que se probo (numeros reales, backend WASM sin GPU)
| Etapa | Tiempo | Donde corre |
|---|---|---|
| Oido (Whisper base, 1.5s de audio) | ~3.2s | navegador |
| Cerebro | ~2.5s | servidor (deepseek via OpenRouter) |
| Voz (Piper, frase) | ~2.2s | navegador |
| **TOTAL** | **~8s** | |

Con WebGPU (en el celular/compu del usuario) el oido y la voz bajan ~3-5x.
OJO: el sandbox headless NO tiene adaptador GPU, asi que ahi siempre cae a WASM.

## Como se arma (las piezas)
1. **Oido**: `@huggingface/transformers@3.5.0` (transformers.js) + modelo
   `onnx-community/whisper-base`. `device:"webgpu"` o `"wasm"`.
2. **Voz**: `@diffusionstudio/vits-web@1.0.3` (Piper en el navegador).
   Voces es: `es_MX-claude-high` (la de siempre), `es_ES-davefx-medium`,
   `es_ES-sharvard-medium`, `es_ES-carlfm-x_low`.
   - IMPORTANTE: importarlo por **esm.sh** (`https://esm.sh/@diffusionstudio/vits-web@1.0.3`),
     porque usa el bare specifier `onnxruntime-web` y con el CDN directo no resuelve.
3. **Cerebro**: `POST {agenda}/voz/texto` con `{"texto":"..."}` -> `{"respuesta":"..."}`.

## LO QUE SE CAMBIO EN EL PROYECTO (y por que)
### `Bot/voz_web.py`
- Nuevo endpoint **`POST /texto`**: recibe JSON `{"texto"}` y devuelve `{"respuesta"}`.
  Es el cerebro solo-texto que usa la pagina (el oido/voz van en el cliente).
- Nuevo **`do_OPTIONS`** (preflight CORS) y `Access-Control-Allow-Origin: *` en `_enviar`.

### `agenda/servidor.py`
- Nuevo **`do_OPTIONS`** en la clase de la agenda (el proxy /voz/* no lo tenia).
- **CORS** (`Access-Control-Allow-Origin: *`) en las 3 respuestas de `_proxy_voz`
  (200 / exc.code / 502). Sin esto el navegador bloquea el POST cross-host.

## TRAMPAS (costaron la sesion)
1. **kokoro-js NO sirve para espanol**: solo expone 28 voces inglesas. Las es
   (`ef_dora`, `em_alex`, `em_santa`) existen en el modelo ONNX pero la lib
   hardcodea `["en"]` en su phonemizer. Y `tts.voices` es un objeto NO extensible
   -> `TypeError: Cannot add property ef_dora, object is not extensible`.
   **Alternativa que SI anda: vits-web (Piper en el navegador).**
2. **CORS**: la pagina (work-1) llama al cerebro (work-2). Sin preflight OPTIONS
   y sin `Access-Control-Allow-Origin`, el navegador bloquea y el fetch queda
   colgado sin error visible. Se arreglo en los DOS servidores.
3. **esm.sh para vits-web**: el CDN directo (jsdelivr) no resuelve `onnxruntime-web`.
4. **El sandbox headless no tiene adaptador GPU**: `navigator.gpu` existe pero
   `requestAdapter()` -> null. Siempre cae a WASM aca. En el celular real usa WebGPU.
5. **MMS-TTS** (`Xenova/mms-tts-spa`) tambien anda y es mas liviano (VITS chico),
   pero la voz de Piper suena mejor y ya es "la de siempre". Queda como alternativa.

## Como verificar
```bash
curl -s https://work-2-<runtime>/preview/vozapp/            # la pagina (200)
curl -s -X POST https://work-2-<runtime>/voz/texto \
  -H 'Content-Type: application/json' -d '{"texto":"hola che"}'   # {"respuesta":"..."}
python3 /workspace/agenda/_regresion.py                     # 65 OK
```
