# Telegram tiene agente de voz NATIVO? Verificado. Respuesta: NO.

## Lo que verifique (contra la API real de Telegram)

### 1. La Bot API NO tiene transcripcion ni sintesis de voz
Busque en la Bot API completa (587 metodos) las palabras clave:

| Palabra | Menciones |
|---|---|
| `speech` | **0** |
| `transcri` | **0** |
| `speech_to_text` | **0** |
| `recognize` | **0** |
| `text_to_speech` | **0** |

**Cero.** Telegram no expone STT ni TTS a los bots.

### 2. Lo que SI tiene (solo transporte)
| Metodo | Que hace |
|---|---|
| `sendVoice` | manda una nota de voz (vos le pasas el OGG/Opus ya listo) |
| `sendAudio` | manda un archivo de audio (musica) |
| `sendVideoNote` | manda un video-mensaje |
| `getFile` | baja el archivo que te mando el usuario |

O sea: **Telegram transporta el audio, no lo procesa.** Te da los bytes; vos tenes
que transcribirlos y sintetizarlos. Es exactamente lo que hace el bot hoy.

### 3. La transcripcion que VES en la app es del CLIENTE, no de la API
Telegram tiene "voz a texto" en la app (la funcion que usas para leer un audio
sin escucharlo). Pero:
- Es una funcion del **cliente** (la app de Telegram), no de la Bot API.
- **No se puede invocar desde un bot.** No hay metodo ni webhook para eso.
- En la app, ademas, es el usuario quien toca "transcribir": el bot no puede
  pedirlo.

### 4. "Voice chats" y llamadas: no son para bots
Telegram tiene voice chats y video chats en grupos/canales. Pero:
- Son para **grupos y canales**, no para bots.
- La Bot API no puede **participar** de un voice chat (no hay metodo para hablar
  en uno). Solo recibe eventos de que empezo/termino.
- No hay forma de que un bot atienda una llamada o hable en un voice chat.

### 5. "Business" (245 menciones): es para cuentas business, no bots de voz
Lo de "Telegram Business" es para gestionar mensajes de una cuenta comercial
(respuestas automaticas, horarios). **No incluye voz.**

## La conclusion
**Telegram NO tiene agente de voz nativo.** Ni STT, ni TTS, ni forma de que un bot
participe de una llamada.

Es **transporte puro**: te entrega el audio y le pasas el audio. El cerebro (STT +
LLM + TTS) **lo pones vos** — que es justo lo que ya hace el bot.

## Lo que esto significa para tu proyecto
- No hay atajo: el bot tiene que transcribir y sintetizar por su cuenta.
- Por eso usamos Whisper (oido) + Piper (voz). No hay "nativo" que los reemplace.
- **El "nativo" que SI existe es de la app**, y es solo para que vos leas tus
  audios. No es programable.

## Y entonces, que SI hay
| Quien da voz "nativa" | Como |
|---|---|
| **OpenAI Realtime** | WebSocket voz-a-voz (pago) |
| **Gemini Live** | WebSocket voz-a-voz (pago) |
| **Cloudflare Workers AI** | Whisper + TTS por binding (gratis, 10k neuronas/dia) |
| **Groq** | Whisper por API (gratis, 8h/dia) |
| **Telegram** | **solo transporta** |
