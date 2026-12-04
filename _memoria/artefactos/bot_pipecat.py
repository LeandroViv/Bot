# -*- coding: utf-8 -*-
"""bot_pipecat.py - charla por voz en streaming, con Pipecat sobre WebSocket.

Por que Pipecat y no LiveKit: LiveKit usa WebRTC y necesita un puerto de MEDIA
que este sandbox no puede exponer. Pipecat tiene transporte WebSocket puro, que
viaja entero por UN puerto HTTP: eso si pasa por el proxy.

Reusa lo que ya tiene el bot: Whisper (oido), Piper (voz) y el cerebro
(deepseek free via ask_agent). Sin tope de minutos ni costo por minuto.

Arranca con:  python3 bot_pipecat.py
"""
import asyncio
import os
import sys
import time

sys.path.insert(0, "/workspace/Bot")
sys.path.insert(0, "/workspace/pipecat")
sys.path.insert(0, "/workspace/Bot/vendor")
sys.path.insert(0, "/workspace/pylibs")

from pipecat.frames.frames import (LLMFullResponseEndFrame,
                                   LLMFullResponseStartFrame, TextFrame)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineParams, PipelineTask
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.serializers.base_serializer import FrameSerializer
from pipecat.services.tts_service import TTSService as lk_tts_base
from pipecat.services.whisper.stt import WhisperSTTService
from pipecat.transports.websocket.server import (
    SingleClientWebsocketServerParams, SingleClientWebsocketServerTransport)

import bot_vibe as bot

PUERTO = int(os.environ.get("PIPECAT_PORT") or 12003)
VOZ = os.environ.get("VOZ_CHARLA_VOICE") or "/workspace/Bot/voices/es_MX-claude-high.onnx"
SISTEMA = bot.SISTEMA_VOZ


class Cerebro(FrameProcessor):
    """El cerebro del bot como procesador de Pipecat.

    Pipecat espera el ciclo completo del LLM: `LLMFullResponseStartFrame` ->
    texto -> `LLMFullResponseEndFrame`. Sin los delimitadores el TTS no sabe
    que hay un turno nuevo y no genera audio. Por eso se emiten los tres.
    """

    def __init__(self):
        super().__init__()
        self.historial = []

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if type(frame).__name__ == "TranscriptionFrame":
            texto = (getattr(frame, "text", "") or "").strip()
            if texto:
                bot.log(f"🎤 pipecat: {texto[:70]!r}")
                resp = await asyncio.to_thread(self._pensar, texto)
                if resp:
                    bot.log(f"🎧 pipecat: {resp[:70]!r}")
                    await self.push_frame(LLMFullResponseStartFrame())
                    await self.push_frame(TextFrame(text=resp))
                    await self.push_frame(LLMFullResponseEndFrame())
                return
        await self.push_frame(frame, direction)

    def _pensar(self, texto):
        """Bloqueante: OpenHands free, con Ollama de respaldo."""
        partes = [SISTEMA, ""]
        for m in self.historial[-(bot.VOZ_HIST or 4):]:
            quien = "Leandro" if m["role"] == "user" else "Vos"
            partes.append(f"{quien}: {m['content']}")
        partes.append(f"Leandro: {texto}")
        partes.append("Vos:")
        resp = None
        try:
            resp = bot._oh_ask("\n".join(partes))
        except Exception as exc:  # noqa: BLE001
            bot.log(f"⚠️ pipecat: OpenHands fallo ({exc!r}), uso Ollama")
        if not resp:
            try:
                _, resp = bot.correr_agente(
                    0, texto, lambda ev: None, historial=[], sistema=SISTEMA,
                    modelo=bot.VOZ_MODELO, num_predict=bot.VOZ_NPRED, max_historial=2)
            except Exception as exc:  # noqa: BLE001
                bot.log(f"⚠️ pipecat: Ollama tambien fallo ({exc!r})")
                return None
        if not resp:
            return None
        self.historial.append({"role": "user", "content": texto})
        self.historial.append({"role": "assistant", "content": resp})
        del self.historial[:-(bot.VOZ_HIST or 4)]
        return bot._limpiar_para_voz(resp)


class PcmRaw(FrameSerializer):
    """Serializador PCM crudo: audio pelado, sin protobuf.

    El default de Pipecat es protobuf, que obliga a un cliente complicado. Con
    esto el navegador manda int16 mono pelado y recibe lo mismo: el cliente es
    media docena de lineas de JS.
    """

    def __init__(self, sample_rate=16000):
        super().__init__()
        self._sr = sample_rate

    async def serialize(self, frame):
        from pipecat.frames.frames import OutputAudioRawFrame
        if isinstance(frame, OutputAudioRawFrame):
            return frame.audio
        return None

    async def deserialize(self, data):
        from pipecat.frames.frames import InputAudioRawFrame
        if isinstance(data, str):
            return None
        if not data:
            return None
        return InputAudioRawFrame(audio=data, sample_rate=self._sr, num_channels=1)


class PiperLocal(lk_tts_base):
    """TTS con el Piper que YA tiene el bot (no descarga voces).

    Pipecat trae un `PiperTTSService` que baja voces de internet y da 404. Aca
    reusamos `bot.synthesize_charla` y le entregamos el audio con
    `_stream_audio_frames_from_iterator`, que es el helper de Pipecat para
    resamplear y armar los frames correctos (si no, el audio no llega al
    transporte).
    """

    def __init__(self, sample_rate=24000):
        # push_stop_frames=True: sin esto Pipecat no emite el TTSStoppedFrame y
        # el audio queda en el buffer del transporte SIN salir nunca.
        super().__init__(sample_rate=sample_rate, push_stop_frames=True)
        self._sr = sample_rate

    async def run_tts(self, text, context_id):
        datos = await asyncio.to_thread(bot.synthesize_charla, text)
        if not datos:
            return
        pcm = await asyncio.to_thread(_ogg_a_pcm, datos, self._sr)
        if not pcm:
            return
        await self.start_ttfb_metrics()

        async def gen():
            paso = 4800  # 100 ms a 24k
            for i in range(0, len(pcm), paso):
                yield pcm[i:i + paso]

        async for frame in self._stream_audio_frames_from_iterator(
                gen(), in_sample_rate=self._sr, context_id=context_id):
            await self.stop_ttfb_metrics()
            yield frame


def _ogg_a_pcm(datos, sr):
    """OGG/Opus -> PCM int16 mono al sample rate pedido."""
    import io
    try:
        import av
        src = av.open(io.BytesIO(datos))
        res = av.AudioResampler(format="s16", layout="mono", rate=sr)
        out = bytearray()
        for frame in src.decode(audio=0):
            for f in res.resample(frame):
                out += bytes(f.planes[0])[: f.samples * 2]
        for f in res.resample(None):
            out += bytes(f.planes[0])[: f.samples * 2]
        return bytes(out)
    except Exception as exc:  # noqa: BLE001
        bot.log(f"⚠️ pipecat: no pude convertir a PCM ({exc!r})")
        return b""


async def main():
    bot.log(f"🐍 pipecat: arrancando en el puerto {PUERTO}")
    bot._warm_whisper()
    bot._warm_piper()

    transporte = SingleClientWebsocketServerTransport(
        SingleClientWebsocketServerParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            add_wav_header=False,
            # Lista VACIA = acepta cualquier origen (Pipecat no interpreta "*").
            allowed_origins=[],
            serializer=PcmRaw(sample_rate=16000),
            audio_in_stream_on_start=True,
        ),
        host="0.0.0.0", port=PUERTO)

    from pipecat.audio.vad.silero import SileroVADAnalyzer
    from pipecat.processors.audio.vad_processor import VADProcessor
    stt = WhisperSTTService(model=bot.active_whisper()[0], language="es")
    # El VAD va como procesador ANTES del STT: sin el, Pipecat no sabe cuando
    # terminaste de hablar y el STT nunca recibe el turno cerrado.
    vad = VADProcessor(vad_analyzer=SileroVADAnalyzer(sample_rate=16000))
    tts = PiperLocal(sample_rate=24000)
    cerebro = Cerebro()

    pipeline = Pipeline([transporte.input(), vad, stt, cerebro, tts, transporte.output()])
    tarea = PipelineTask(pipeline, params=PipelineParams(
        audio_in_sample_rate=16000, audio_out_sample_rate=24000,
        allow_interruptions=True))
    await PipelineRunner().run(tarea)


if __name__ == "__main__":
    asyncio.run(main())
