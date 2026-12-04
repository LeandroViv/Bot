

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
