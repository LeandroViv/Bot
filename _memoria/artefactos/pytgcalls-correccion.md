# CORRECCIÓN: PyTgCalls 3.0 SÍ hace llamadas privadas 1 a 1

Estado: **me equivoqué antes y esto lo corrige** (2026-11-07).
Verificado instalando la librería (`py-tgcalls 3.0.0` + `ntgcalls 3.0.6`).

## LO QUE DIJE MAL
Dije que "PyTgCalls es solo para chats de voz grupales" y que "las funciones
receive_audio/send_audio/on_custom_update no existen". **Eso era de la version
vieja (2.x) y de los tutoriales viejos. En la 3.0 ya NO es asi.**

## LO QUE ES VERDAD EN LA 3.0 (comprobado con `dir()` sobre la libreria real)
La clase `PyTgCalls` tiene, entre otros:
```
play, record, send_frame, mute, unmute, pause, resume, leave_call,
change_volume_call, get_participants, on_update, start, run, calls,
private_calls, group_calls
```
Y existen **dos configs distintas**:
- `CallConfig`        -> **llamada privada 1 a 1** (p2p)
- `GroupCallConfig`   -> chat de voz grupal

El codigo de `play()` lo dice literal: `is_p2p = chat_id > 0`, y si es p2p usa
`CallConfig`. Hay un ejemplo oficial: `example/p2p_example/example_p2p.py`, que
contesta llamadas entrantes:
```python
@call_py.on_update(fl.chat_update(ChatUpdate.Status.INCOMING_CALL))
async def incoming_handler(_, update):
    await call_py.play(update.chat_id, stream)
```
Y los estados incluyen: `INCOMING_CALL`, `DISCARDED_CALL`, `BUSY_CALL`,
`INCOMING_CONFERENCE_CALL`, `MIGRATE_TO_CONFERENCE_CALL`.

## LO QUE SI ES VERDAD (lo que sigue siendo cuello de botella)
1. **NO es la Bot API.** PyTgCalls corre sobre **MTProto** con **Pyrogram** y una
   **cuenta personal** (api_id/api_hash de my.telegram.org). O sea: userbot.
2. **Es contra los ToS.** Telegram prohibe automatizar cuentas de usuario. La
   cuenta puede ser baneada. (Verificado en telegram.org/tos: "Failure to comply
   with the Terms of Service may result in a temporary or permanent ban".)
3. **Los nombres del ejemplo que circula (receive_audio / send_audio /
   on_custom_update) NO EXISTEN.** Los reales son `record()` (para recibir) y
   `send_frame()` (para mandar), con `on_update(...)` + filtro `stream_frame`.
   Asi que el codigo de ese texto de Google **no correria tal cual**, aunque la
   idea (agente de voz en llamada privada) SI es posible.
4. El audio en vivo va por **frames PCM16** (`send_frame`, `StreamFrames`), no por
   `async for ... receive_audio()`. Hay que armar el puente a mano.

## Entonces: se puede armar un agente de voz en una llamada privada de Telegram?
**Tecnicamente SI, en la 3.0.** El camino seria:
- Pyrogram con una cuenta personal (api_id/api_hash).
- `on_update(chat_update(INCOMING_CALL))` -> atender.
- `record()` para capturar el audio del que llama; `StreamFrames` para recibir
  los frames en vivo.
- Mandar esos frames a un STT + cerebro + TTS y devolver con `send_frame()`.
- `play(chat_id, MediaStream(ExternalMedia.AUDIO, AudioParameters(...)))` para
  abrir el canal de salida.

**Los dos riesgos que NO se van con nada:**
- **Baneo de la cuenta** (userbot = contra ToS). Con un numero secundario el
  riesgo baja pero no desaparece.
- **Latencia**: el STT local tarda ~1-3s y el TTS otro tanto; sumado al viaje por
  MTProto, no es una charla "telefonica" fluida como LiveKit. Para eso hace falta
  un STT/TTS de streaming (Groq, Gemini Live) y ahi ya se paga o se depende de key.

**Conclusion honesta**: posible si, gratis y sin riesgo no. Si el objetivo es la
sensacion de llamada, sigue siendo mejor la pagina de voz del navegador (ya
funcionando) o un numero real (Twilio). Si quiere probar el userbot, se puede,
con una cuenta secundaria y sabiendo el riesgo.
