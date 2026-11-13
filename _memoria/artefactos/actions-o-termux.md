# GITHUB ACTIONS o TERMUX para el bot de voz? (verificado 2026-11-08)

## GITHUB ACTIONS

### Lo que SI tiene
- Repos **PUBLICOS**: minutos **ILIMITADOS** y gratis. (En privados: 2000 min/mes
  en Free, que se expresan como US$12 de credito.)
- Corre en runners Linux x64 reales, con root y Docker.

### LAS TRAMPAS (todas verificadas en los docs)
1. **Tope de 6 HORAS por job.** Si llega al limite, el job se MATA y falla.
   -> Un bot always-on NO entra: hay que re-lanzarlo cada 6h (o menos).
2. **No es un servidor.** No tiene URL publica propia. No puede ESCUCHAR.
   No se puede conectar un cliente (Telegram usa long-polling, eso zafa; pero
   SIP/Zoiper necesita que el servidor sea alcanzable -> imposible).
3. **Los runners son efimeros**: cada corrida arranca de cero. Se borra todo
   (hay que usar cache/artifacts para el estado).
4. **PROHIBIDO POR CONTRATO.** Los Terminos dicen que Actions es SOLO para
   "production, testing, deployment, or publication of the software project
   associated with the repository". Un bot de chat personal NO es eso. Y sigue:
   "GitHub may monitor your use... Misuse may result in termination of jobs,
   restrictions, ... disabling of repositories, or suspension". Tambien prohibe
   explicitamente cryptomining.
   -> Usarlo como hosting de un bot de voz es abuso de los ToS. Te pueden cerrar
      el repo y la cuenta.
5. Latencia: arrancar un runner tarda 20-60s. Para voz es demasiado.

**Veredicto Actions**: sirve para TAREAS PERIODICAS (ej: mandarte el mensaje
proactivo una vez por dia), NO para un bot always-on ni para voz. Y como hosting
de bot viola los ToS.

## TERMUX (Android)

### Lo que SI tiene
- Es Linux real en el celular, con root de paquete (`pkg install`), 3027 paquetes.
- Tiene lo que hace falta para el OIDO y la VOZ:
  - `python`, `ffmpeg`, `portaudio`, `pulseaudio`, `libopus`, `opus-tools`,
    `espeak`, `python-tflite-runtime`.
- Puede correr: faster-whisper (oido), edge-tts (voz), el bot de Telegram
  (long-polling, no necesita puerto entrante). Es la parte que SI funciona.

### LAS TRAMPAS
1. **NO hay asterisk, freeswitch, pjsua ni baresip** en el repo de Termux
   (los busque en el indice: 0 resultados). O sea: **SIP no se puede** en Termux
   sin compilar a mano, y compilar pjsua2 en Android es un dolor.
   -> Zoiper/Linphone + Termux: no.
2. **El celular se suspende.** Android mata procesos en segundo plano (Doze).
   Un bot 24/7 necesita `termux-wake-lock` + desactivar la optimizacion de
   bateria. Igual es fragil.
3. **La IP del celular cambia** (datos moviles) y no tiene puerto publico.
   -> No puede ser servidor. Solo cliente (long-polling si, escuchar no).
4. Bateria y datos: un bot always-on con STT/TTS te come la bateria.

**Veredicto Termux**: SI sirve como **cliente/servidor local del bot** (oido+voz+
Telegram), y es gratis. NO sirve para SIP/Zoiper. Y es fragil para 24/7.

## COMPARACION RAPIDA
| | GitHub Actions | Termux (celular) | Sandbox actual |
|---|---|---|---|
| Always-on | No (6h max, efimero) | Fragil (Doze) | Se recicla |
| Puerto entrante | No | No | Si (4 HTTP) |
| SIP/Zoiper | No | No (no hay libs) | No (no hay UDP) |
| Oido (Whisper) | Si | Si | Si |
| Voz (edge-tts/Piper) | Si | Si | Si |
| Telegram bot | Si (por turnos) | Si | Si |
| Contra los ToS | **Si (abuso)** | No | No |
| Gratis | Si (repo publico) | Si | Si |

## LO QUE YO HARIA
- **Bot de Telegram (notas de voz)**: en el celular con **Termux** (gratis, tuyo,
  no depende del sandbox) o en una **VM Oracle Always Free** (mas estable, 24/7,
  gratis para siempre). NO en Actions.
- **Voz por "llamada"**: la pagina del navegador (`/preview/vozapp/`), que ya
  anda. SIP/Zoiper necesita un PBX en la nube (VM), no Actions ni Termux.
- **Actions**: solo para tareas programadas (el mensaje diario), no como hosting.
