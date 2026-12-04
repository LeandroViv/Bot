"""Bot de Telegram que escucha notas de voz, las entiende con Gemini y contesta.

Esto SI se puede hacer, es gratis (cuota de Google AI Studio) y no te arriesga la
cuenta. Es el "agente de voz por Telegram" de verdad: mandas una nota de voz y te
vuelve otra nota de voz.

OJO: esto NO es una llamada telefonica. Telegram no deja que un bot reciba llamadas
(ver NOTAS al final del archivo). Es el flujo "walkie-talkie": hablas, sueltas, y te
contesta. Es lo mas parecido a una llamada que se puede hacer gratis y sin riesgo.

Puesta en marcha (3 pasos):
  1. Token de Telegram: hablale a @BotFather -> /newbot -> copia el token.
  2. Key de Gemini (gratis): https://aistudio.google.com/apikey
  3. pip install python-telegram-bot google-genai
     (y ffmpeg instalado en el sistema: apt install ffmpeg / brew install ffmpeg)

Despues:
  export TELEGRAM_TOKEN="..."
  export GEMINI_API_KEY="..."
  python3 bot_voz_gemini.py
"""

import asyncio
import os
import subprocess
import tempfile

from telegram import Update
from telegram.ext import Application, ContextTypes, MessageHandler, filters

from google import genai
from google.genai import types

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

# El modelo que ENTIENDE audio (entrada multimodal). Rapido y con cuota gratis.
MODELO_OIDO = os.environ.get("GEMINI_OIDO", "gemini-2.5-flash")
# El modelo que HABLA. Los nombres cambian con el tiempo: si falla, se prueba el
# siguiente de la lista. Ver https://ai.google.dev/gemini-api/docs/speech-generation
MODELOS_VOZ = [
    "gemini-2.5-flash-preview-tts",
    "gemini-3.8-flash-tts",
    "gemini-2.5-pro-preview-tts",
]
VOZ = os.environ.get("GEMINI_VOZ", "Kore")  # Kore, Puck, Charon, Fenrir, Aoede...

PERSONALIDAD = (
    "Sos un asistente argentino, directo y sin vueltas, que habla en rioplatense. "
    "Contestas corto, como en una charla de voz: 1 o 2 frases. Nada de listas ni "
    "markdown, porque tu respuesta se va a escuchar en voz alta, no se lee."
)

cliente = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None


def _ffmpeg(args):
    """Corre ffmpeg. Devuelve True si salio bien."""
    return subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args]).returncode == 0


def ogg_a_wav(entrada, salida):
    """Telegram manda OGG/Opus; Gemini lee mejor WAV. 16 kHz mono."""
    return _ffmpeg(["-i", entrada, "-ar", "16000", "-ac", "1", salida])


def pcm_a_ogg(pcm: bytes, salida, sr=24000):
    """Convierte el PCM crudo de Gemini a OGG/Opus (lo que usa Telegram)."""
    with tempfile.NamedTemporaryFile(suffix=".pcm", delete=False) as f:
        f.write(pcm)
        crudo = f.name
    try:
        return _ffmpeg([
            "-f", "s16le", "-ar", str(sr), "-ac", "1", "-i", crudo,
            "-c:a", "libopus", "-b:a", "32k", salida,
        ])
    finally:
        os.unlink(crudo)


def entender_y_responder(wav_path):
    """Manda el audio a Gemini y devuelve el texto de la respuesta."""
    with open(wav_path, "rb") as f:
        audio = f.read()
    resp = cliente.models.generate_content(
        model=MODELO_OIDO,
        contents=[
            types.Part.from_bytes(data=audio, mime_type="audio/wav"),
            "Escucha este mensaje y contestalo como indica tu personalidad.",
        ],
        config=types.GenerateContentConfig(system_instruction=PERSONALIDAD),
    )
    return (resp.text or "").strip()


def decir(texto, ogg_salida):
    """Genera la voz de la respuesta y la guarda como OGG/Opus."""
    ultimo_error = None
    for modelo in MODELOS_VOZ:
        try:
            resp = cliente.models.generate_content(
                model=modelo,
                contents=texto,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=VOZ)
                        )
                    ),
                ),
            )
            pcm = None
            for parte in resp.candidates[0].content.parts:
                if parte.inline_data and parte.inline_data.data:
                    pcm = parte.inline_data.data
                    break
            if not pcm:
                raise RuntimeError("Gemini no devolvio audio")
            return pcm_a_ogg(pcm, ogg_salida)
        except Exception as exc:  # noqa: BLE001
            ultimo_error = exc
    raise RuntimeError(f"ningun modelo de voz anduvo: {ultimo_error}")


async def al_recibir_voz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat.id
    msg = update.message
    await context.bot.send_chat_action(chat_id=chat, action="typing")

    with tempfile.TemporaryDirectory() as tmp:
        ogg_in = os.path.join(tmp, "in.ogg")
        wav_in = os.path.join(tmp, "in.wav")
        ogg_out = os.path.join(tmp, "out.ogg")

        archivo = await msg.voice.get_file()
        await archivo.download_to_drive(ogg_in)

        try:
            if not ogg_a_wav(ogg_in, wav_in):
                await msg.reply_text("No pude leer el audio, che.")
                return
            texto_resp = await asyncio.to_thread(entender_y_responder, wav_in)
            if not texto_resp:
                await msg.reply_text("Te escuche pero no se me ocurrio nada.")
                return
            await asyncio.to_thread(decir, texto_resp, ogg_out)
            with open(ogg_out, "rb") as voz:
                await msg.reply_voice(voice=voz)
        except Exception as exc:  # noqa: BLE001
            print(f"fallo: {exc!r}")
            await msg.reply_text("Uy, se me trabo. Proba de nuevo.")


def main():
    if not TELEGRAM_TOKEN or not GEMINI_API_KEY:
        raise SystemExit(
            "Faltan credenciales. Necesito TELEGRAM_TOKEN y GEMINI_API_KEY en el entorno."
        )
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(MessageHandler(filters.VOICE, al_recibir_voz))
    print("Bot de voz andando. Mandale una nota de voz a tu bot en Telegram.")
    app.run_polling()


if __name__ == "__main__":
    main()

# NOTAS (lo que averigue, para que no te vendan humo):
#
# 1) LLAMADAS NATIVAS DE TELEGRAM: no se pueden con un bot.
#    - La Bot API no tiene NINGUN metodo de llamadas ni WebRTC (0 menciones).
#      Solo "video chat", que es para grupos/canales.
#    - PyTgCalls sirve para chats de VOZ GRUPALES (los bots de musica). NO hace
#      ni recibe llamadas privadas 1 a 1. La funcion receive_audio/send_audio y el
#      decorador on_custom_update que aparecen en esos ejemplos NO existen.
#    - Con una cuenta personal (userbot) Telegram prohibe automatizar; te la puede
#      BANEAR. Y aun asi las llamadas privadas no estan soportadas por las librerias.
#    Conclusión: el "agente telefonico en Telegram" es un cuento. Lo mas parecido
#    de verdad es este flujo de notas de voz, o un numero de telefono real (Twilio).
#
# 2) LOS NOMBRES DE MODELO CAMBIAN. El ejemplo que circula usa "gemini-2.0-flash"
#    con response_modalities=["AUDIO"], que ya no aplica. Hoy los que hablan son
#    los modelos ...-tts (gemini-2.5-flash-preview-tts, etc.). Por eso aca hay una
#    lista con fallback en vez de un nombre fijo.
