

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
