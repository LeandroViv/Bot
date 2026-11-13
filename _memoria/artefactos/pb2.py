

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
