# DIAGNOSTICO 2026-11-11: perfil + lentitud + ringtones

## 1) POR QUE "no adapta el ritmo": el perfil estaba CORRUPTO
- `voz/perfiles_voz.json` estaba **truncado a 61 bytes** (JSON invalido):
  ```
  [ { "archivo": "el_inocente.wav", "dur": 15.64, "db":     <- cortado aca
  ```
- `_leer()` atrapa el `ValueError` y devuelve `[]` -> `perfil_promedio()` devuelve
  `None` -> **el rate/volumen NUNCA se aplicaba**. El codigo estaba bien; los datos no.
- **Causa raiz**: `_guardar()` hacia `json.dump(l, open(PERFILES,"w"))` **sin cerrar**.
  Si el proceso muere a mitad (reciclado a los 20 min), el archivo queda truncado.
- **ARREGLADO**:
  1. `perfiles_voz.json` -> `[]` (valido).
  2. `_guardar()` ahora escribe **atomico**: tmp + fsync + `os.replace`.
- El `el_inocente.wav` era basura de `muestras_rio/` (alguien corrio `perfil_voz.py`
  con un wav de ahi). No era la voz del usuario.

## 2) POR QUE "lo noto lento": DOS llamadas LLM por turno
`pensar()` hace:
1. `_usar_herramienta()` -> `_interpretar()`: **1 llamada LLM** solo para CLASIFICAR
   la intencion (charlar / buscar_web / agenda / ...). ~1.2s.
2. Si es "charlar", **otra llamada** para responder.

Y la cascada de CHARLA intenta primero `nemotron-3.5-bolt-e4b` (0.4s, anda bien),
pero si ese falla/da 429 salta a `nemotron-3-ultra-550b-a55b` (**5.4s, razona**) ->
de ahi los turnos de 7s, 19s. La cascada tiene timeouts de 20/40/60s: un turno
lento se arrastra.

### Medicion
| Turno | Tiempo |
|---|---|
| 1 | 1.4s |
| 2 | 1.8s |
| 3 | 1.7s |
| 4 | **7.3s** |
| 5 | 4.9s |
| (uno anterior) | **19.2s** |

### Ideas para bajar la latencia (sin tocar gratis)
1. **Saltar `_interpretar` cuando el texto es corto/simple.** Hoy clasifica TODO.
   Un heuristo barato (o cachear la clasificacion de saludos) ahorra 1 de las 2 llamadas.
2. **Sacar el ultra-550b de la cascada de charla** (5.4s). Que caiga directo a Ollama
   local o a LLM7 en vez del modelo que "razona".
3. **Bajar los timeouts** (20/40/60s) para que un cerebro lento no arrastre el turno.
4. `edge_tts` NO esta instalado -> la voz cae a Piper (igual vuela: 0.16s).

## 3) LOS DOS RINGTONES: SI SE PUEDE
Son dos cosas distintas:
- **Ring de la Mini App**: lo reproduce el NAVEGADOR dentro de la Mini App
  (`/ringtone.ogg`, `index.html` linea ~684). El bot lo controla 100%.
- **Sonido del mensaje comun de Telegram**: lo maneja **Telegram/Android**, NO el bot.
  El bot solo puede ENTREGAR el archivo (`/tono`) para que lo asignes a mano.
  **Limite de Telegram: <= 5s y <= 300 KB.** El bot no puede asignarlo por API.

=> **Dos ringtones distintos**: SI. Se generan dos archivos y se sirven en dos rutas
   (`/ringtone.ogg` para la Mini App, `/tono.ogg` para el mensaje). Falta hacerlo.
