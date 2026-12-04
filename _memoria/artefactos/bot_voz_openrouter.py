"""Agente de voz para Telegram: notas de voz -> texto -> razona -> contesta con voz.

Cerebro: OpenRouter, modelo NVIDIA nemotron GRATIS (nvidia/nemotron-3-ultra-550b-a55b:free).
Oido:   faster-whisper local (gratis, no gasta cuota ni key).
Voz:    edge-tts (voces neuronales es-AR de Microsoft, gratis, sin key).

Es el flujo "walkie-talkie": mandas una nota de voz, te contesta con otra nota de
voz. NO es una llamada telefonica -- Telegram no deja que un bot reciba llamadas
(ver NOTAS al final).

Instalar:
    pip install python-telegram-bot faster-whisper edge-tts av
    (NO hace falta ffmpeg: la conversion de audio la hace PyAV, que viene con
     faster-whisper.)

Correr:
    export TELEGRAM_TOKEN="..."          # de @BotFather
    export OPENROUTER_API_KEY="sk-or-..."  # de openrouter.ai/keys
    python3 bot_voz_or.py

Variables opcionales:
    WHISPER_MODEL=tiny|base|small   (default tiny: rapido, ~40 MB)
    VOZ=es-AR-TomasNeural           (o es-AR-ElenaNeural)
    OR_MODELOS=modelo1:free,modelo2:free  (default: nemotron ultra + super-vl)
"""

import asyncio
import io
import json
import os
import subprocess
import tempfile
import time
import urllib.request
import wave

import numpy as np
from telegram import Update
from telegram.ext import Application, ContextTypes, MessageHandler, filters

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "")

# Modelos de cerebro en OpenRouter, GRATIS, con fallback en orden.
#   ultra-550b: el mas confiable de los gratis (probado 3/3 OK, 1.7-3.2s).
#   super-vl:   respaldo, tambien gratis (3/3 OK).
# Los ":free" tienen cuota diaria; si se agota, cae al siguiente.
OR_MODELOS = [m.strip() for m in os.environ.get(
    "OR_MODELOS",
    "nvidia/nemotron-3-ultra-550b-a55b:free,"
    "nvidia/nemotron-3.5-super-vl:free",
).split(",") if m.strip()]
WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "tiny")
VOZ = os.environ.get("VOZ", "es-AR-TomasNeural")
VOZ_FALLBACK = os.environ.get("VOZ_FALLBACK", "es-AR-ElenaNeural")

PERSONALIDAD = (
    "Sos un asistente argentino, directo y sin vueltas, que habla en rioplatense. "
    "Contestas corto, como en una charla de voz: una o dos frases. Nada de listas "
    "ni markdown, porque tu respuesta se escucha en voz alta, no se lee."
)

_whisper = None


# ---------------------------------------------------------------- OIDO (local)
def _modelo_whisper():
    global _whisper
    if _whisper is None:
        from faster_whisper import WhisperModel
        _whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
    return _whisper


def _decodificar_a_16k(ruta):
    """Decodifica cualquier audio (ogg/opus de Telegram, mp3, wav) a float32 16k mono.

    Usa PyAV (viene con faster-whisper), asi NO hace falta ffmpeg instalado.
    """
    import av
    contenedor = av.open(ruta)
    partes = []
    sr = contenedor.streams.audio[0].rate
    for cuadro in contenedor.decode(audio=0):
        partes.append(cuadro.to_ndarray())
    contenedor.close()
    if not partes:
        return None
    audio = np.concatenate(partes, axis=1).mean(axis=0).astype(np.float32)
    if sr != 16000:
        idx = (np.arange(int(len(audio) * 16000 / sr)) * sr / 16000).astype(int)
        audio = audio[idx]
    return audio


def transcribir(ruta):
    """Devuelve el texto de la nota de voz, o None si no se entiende nada."""
    audio = _decodificar_a_16k(ruta)
    if audio is None or len(audio) < 1600:
        return None
    segmentos, _ = _modelo_whisper().transcribe(audio, language="es", beam_size=1)
    texto = " ".join(s.text for s in segmentos).strip()
    return texto or None


# ------------------------------------------------------------ CEREBRO (OpenRouter)
def pensar(texto, historial=None):
    """Le pide la respuesta al modelo gratis de OpenRouter. Devuelve el texto.

    Prueba los modelos en orden; si uno falla o devuelve vacio, pasa al siguiente.
    """
    mensajes = [{"role": "system", "content": PERSONALIDAD}]
    if historial:
        mensajes.extend(historial[-6:])
    mensajes.append({"role": "user", "content": texto})
    ultimo_error = None
    for modelo in OR_MODELOS:
        cuerpo = json.dumps({
            "model": modelo,
            "messages": mensajes,
            # Los modelos de razonamiento gastan tokens "pensando" antes de
            # contestar; con max_tokens chico se cortan y devuelven content=null.
            "max_tokens": 400,
            "temperature": 0.7,
        }).encode()
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=cuerpo,
            headers={"Authorization": f"Bearer {OPENROUTER_KEY}",
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                datos = json.load(r)
            respuesta = (datos["choices"][0]["message"].get("content") or "").strip()
            if respuesta:
                return respuesta
            ultimo_error = f"{modelo}: respuesta vacia"
        except Exception as exc:  # noqa: BLE001
            ultimo_error = f"{modelo}: {exc!r}"
    print(f"cerebro: ningun modelo anduvo ({ultimo_error})")
    return None


# ---------------------------------------------------------------- VOZ (edge-tts)
async def _edge_a_mp3(texto, voz, destino):
    import edge_tts
    await edge_tts.Communicate(texto, voz).save(destino)


def _mp3_a_ogg_opus(mp3, ogg):
    """MP3 -> OGG/Opus con PyAV. No necesita ffmpeg instalado.

    Telegram quiere OGG/Opus para mostrar la burbuja de voz nativa.
    """
    import av
    entrada = av.open(mp3)
    salida = av.open(ogg, "w", format="ogg")
    flujo_in = entrada.streams.audio[0]
    flujo_out = salida.add_stream("libopus", rate=48000)
    resampler = av.AudioResampler(format="s16", layout="mono", rate=48000)
    for cuadro in entrada.decode(flujo_in):
        for remuestreado in resampler.resample(cuadro):
            for paquete in flujo_out.encode(remuestreado):
                salida.mux(paquete)
    for paquete in flujo_out.encode(None):
        salida.mux(paquete)
    salida.close()
    entrada.close()


def decir(texto, salida_ogg):
    """Genera la voz de la respuesta en OGG/Opus. Devuelve la ruta o None."""
    mp3 = salida_ogg.rsplit(".", 1)[0] + ".mp3"
    try:
        asyncio.run(_edge_a_mp3(texto, VOZ, mp3))
    except Exception:  # noqa: BLE001
        asyncio.run(_edge_a_mp3(texto, VOZ_FALLBACK, mp3))
    try:
        _mp3_a_ogg_opus(mp3, salida_ogg)
        return salida_ogg
    except Exception:  # noqa: BLE001
        return mp3  # sin conversion: se manda como audio normal


# ------------------------------------------------------------------- TELEGRAM
async def al_recibir_voz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    chat = update.effective_chat.id
    await context.bot.send_chat_action(chat_id=chat, action="typing")

    with tempfile.TemporaryDirectory() as tmp:
        ogg_in = os.path.join(tmp, "in.oga")
        ogg_out = os.path.join(tmp, "out.ogg")
        mp3_out = ogg_out.rsplit(".", 1)[0] + ".mp3"

        archivo = await msg.voice.get_file()
        await archivo.download_to_drive(ogg_in)

        try:
            t0 = time.time()
            texto = await asyncio.to_thread(transcribir, ogg_in)
            if not texto:
                await msg.reply_text("No te entendi el audio, che.")
                return
            t_oido = time.time() - t0

            t1 = time.time()
            respuesta = await asyncio.to_thread(pensar, texto)
            t_cerebro = time.time() - t1
            if not respuesta:
                await msg.reply_text("Te escuche pero no se me ocurrio nada.")
                return

            t2 = time.time()
            ruta_voz = await asyncio.to_thread(decir, respuesta, ogg_out)
            t_voz = time.time() - t2

            print(f"[{chat}] oido {t_oido:.2f}s | cerebro {t_cerebro:.2f}s | "
                  f"voz {t_voz:.2f}s | dicho: {texto!r}")

            if ruta_voz and ruta_voz.endswith(".ogg"):
                with open(ruta_voz, "rb") as f:
                    await msg.reply_voice(voice=f)
            elif ruta_voz:
                with open(ruta_voz, "rb") as f:
                    await msg.reply_audio(audio=f)
            else:
                await msg.reply_text(respuesta)
        except Exception as exc:  # noqa: BLE001
            print(f"fallo: {exc!r}")
            await msg.reply_text("Uy, se me trabo. Proba de nuevo.")


def main():
    if not TELEGRAM_TOKEN or not OPENROUTER_KEY:
        raise SystemExit(
            "Faltan credenciales: necesito TELEGRAM_TOKEN y OPENROUTER_API_KEY.")
    print(f"calentando el oido ({WHISPER_MODEL})...")
    _modelo_whisper()
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(MessageHandler(filters.VOICE, al_recibir_voz))
    print("Bot de voz andando. Mandale una nota de voz.")
    app.run_polling()


if __name__ == "__main__":
    main()


# ------------------------------------------------------------------ NOTAS
# LO QUE PEDISTE ("sacale deepseek que es pago y ponele el nemotron"): hecho.
#   - El CEREBRO es NVIDIA nemotron por OpenRouter, GRATIS:
#       nvidia/nemotron-3-ultra-550b-a55b:free  (principal, 3/3 OK, 1.7-3.2s)
#       nvidia/nemotron-3.5-super-vl:free       (respaldo, 3/3 OK)
#     Con fallback en cadena: si uno falla o da cuota agotada, pasa al otro.
#   - Los ":free" tienen cuota diaria. Si se agota, agregá otro ":free" a OR_MODELOS.
#
# POR QUE EL OIDO Y LA VOZ NO SON DE OPENROUTER (probado contra la API real):
#   - deepseek NO acepta audio: 404 "No endpoints found that support input audio".
#   - CUALQUIER modelo con audio (incluido el nemotron-omni :free) pide $0.50 de
#     saldo MINIMO: 402 "This request requires at least $0.50 in balance for audio".
#     Es una regla de OpenRouter para audio, no del modelo.
#   - Solo 2 modelos de 460 en OpenRouter devuelven audio: openai/gpt-audio y
#     openai/gpt-audio-mini (los dos de pago).
#   Por eso: oido con Whisper local (gratis, 0.98s medido) y voz con edge-tts
#   (voces es-AR de Microsoft, gratis, sin key). El cerebro es nemotron gratis.
#
# TRAMPA de los modelos de razonamiento (deepseek y nemotron-lightning): gastan
#   tokens "pensando" ANTES de contestar. Con max_tokens chico se cortan a mitad
#   de camino y devuelven content=null. Por eso max_tokens=400.
#   (nemotron-3.5-lightning:free dio null seguido -> no se uso.)
#
# SI ALGUN DIA PONES $0.50 EN OPENROUTER:
#   podes usar openai/gpt-audio-mini y hacer oido+voz en una sola llamada
#   (modalities=["audio","text"]). Cambia `pensar` y `decir` por una sola funcion.
#
# LLAMADAS TELEFONICAS DE TELEGRAM: NO SE PUEDE con un bot.
#   - La Bot API no tiene NINGUN metodo de llamadas ni WebRTC (0 menciones).
#   - PyTgCalls es para chats de VOZ GRUPALES (bots de musica). No hace ni recibe
#     llamadas privadas 1 a 1: receive_audio/send_audio y on_custom_update que
#     aparecen en los ejemplos que circulan NO EXISTEN en la libreria.
#   - Con una cuenta personal (userbot) Telegram prohibe automatizar y te la puede
#     banear; y igual las llamadas privadas no estan soportadas.
#   Lo mas parecido de verdad es este flujo, o un numero real (Twilio + Gemini Live).
