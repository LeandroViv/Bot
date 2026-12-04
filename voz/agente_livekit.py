"""Agente de voz para LiveKit Cloud.

LiveKit Cloud es hosteado: el agente se conecta hacia afuera (WebRTC saliente),
asi que NO necesita puerto entrante ni UDP. Es justo lo que el sandbox no podia
hacer con LiveKit self-hosted.

Correr:
    export LIVEKIT_URL=wss://....livekit.cloud
    export LIVEKIT_API_KEY=...
    export LIVEKIT_API_SECRET=...
    export OPENROUTER_API_KEY=...
    export GROQ_API_KEY=...          # opcional pero recomendado
    python3 agente_livekit.py dev
"""

import os

from livekit import agents
from livekit.agents import Agent, AgentSession, RoomInputOptions
from livekit.plugins import openai, silero

LIVEKIT_URL = os.environ.get("LIVEKIT_URL", "").strip()
GROQ_KEY = os.environ.get("GROQ_API_KEY", "").strip()
OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()

INSTRUCCIONES = (
    "Sos Vera, una asistente argentina que atiende por voz. Hablas en rioplatense, "
    "directa y calida. Contestas CORTO: una o dos frases, como en una llamada real. "
    "Nada de listas, markdown ni emojis, porque se escucha en voz alta. Si no "
    "entendes algo, pedis que te lo repitan."
)


def stt():
    """Oido: Groq (whisper) por API, compatible OpenAI."""
    if GROQ_KEY:
        return openai.STT(
            base_url="https://api.groq.com/openai/v1",
            api_key=GROQ_KEY,
            model="whisper-large-v3-turbo",
        )
    return "whisper"


def tts():
    """Voz: Groq TTS por API si hay key."""
    if GROQ_KEY:
        return openai.TTS(
            base_url="https://api.groq.com/openai/v1",
            api_key=GROQ_KEY,
            model="playai-tts",
            voice="Fritz-PlayAI",
        )
    return "cartesia"


def cerebro():
    """Cerebro: modelo gratis de OpenRouter (nemotron), compatible OpenAI."""
    if not OPENROUTER_KEY:
        raise SystemExit("Falta OPENROUTER_API_KEY en el entorno.")
    return openai.LLM(
        base_url="https://openrouter.ai/api/v1",
        api_key=OPENROUTER_KEY,
        model="nvidia/nemotron-3-ultra-550b-a55b:free",
    )


class Vera(Agent):
    def __init__(self):
        super().__init__(instructions=INSTRUCCIONES)

    async def on_enter(self):
        self.session.generate_reply(
            instructions="Saluda corto, presentate como Vera y pregunta en que ayudas."
        )


async def entrada(ctx: agents.JobContext):
    sesion = AgentSession(
        vad=silero.VAD.load(),
        stt=stt(),
        llm=cerebro(),
        tts=tts(),
    )
    await sesion.start(
        room=ctx.room,
        agent=Vera(),
        room_input_options=RoomInputOptions(),
    )


if __name__ == "__main__":
    if not LIVEKIT_URL:
        raise SystemExit("Falta LIVEKIT_URL en el entorno.")
    agents.cli.run_app(
        agents.WorkerOptions(
            entrypoint_fnc=entrada,
            ws_url=LIVEKIT_URL,
            api_key=os.environ.get("LIVEKIT_API_KEY", ""),
            api_secret=os.environ.get("LIVEKIT_API_SECRET", ""),
        )
    )
