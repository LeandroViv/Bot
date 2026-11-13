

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
