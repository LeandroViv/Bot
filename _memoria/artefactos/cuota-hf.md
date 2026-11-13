# La cuota del Space de HF: qué es y qué pasa al llegar a 0

## El mensaje "Free · 3:50 left today · Upgrade to PRO"
Es del **Space `smolagents/hf-realtime-voice`**, no de HuggingFace en general.
El Space trae su propio medidor de tiempo de charla (archivo `limiter.py`).

## Los límites EXACTOS (del código, no estimados)
| Tier | Cuánto por día |
|---|---|
| **Anónimo** (sin cuenta HF) | **300 s = 5 min** |
| **Free** (con cuenta HF, sin PRO) | **600 s = 10 min** |
| **PRO** (pago) | **ilimitado** |
| **Org** (miembro de una org allow-listed) | **ilimitado** |

- Se mide **tiempo de charla**, no cantidad de mensajes.
- Se resetea por **día UTC** (no a medianoche tuya).
- Se descuenta de a **trozos de 10 s** (reserva por adelantado).
- Si no te registrás, te identifica por **IP + cookie** (y toma el mayor de los
  dos, para que borrar la cookie no te resetee).

## ¿Qué pasa cuando llega a 0?
1. El server reporta `expired` en el siguiente heartbeat.
2. **El cliente corta la sesión solo** y aparece el modal:
   **"That's a wrap for now"** ("por hoy, hasta acá").
3. **No se puede seguir hasta el próximo día UTC.** No hay forma de "recargar"
   sin PRO ni sin cuenta.
4. Al día siguiente arranca de cero automáticamente (no hay que hacer nada).

## Ojo: el proxy de HF también tiene su propia cuota
Aparte del límite del Space, HuggingFace mete su cuota de infraestructura. Si el
Space está muy usado, podés ver una cola o un error de HF antes de llegar a los
10 minutos.

## Cómo estirarla (legítimo)
1. **Crearte cuenta gratis de HF y loguearte** -> pasás de 5 min a **10 min/día**.
   Es lo único que duplica el límite sin pagar.
2. **Esperar al día UTC siguiente** -> se resetea solo.
3. **PRO** (~$9/mes) -> ilimitado en este Space.
4. **Correrlo vos** (mismo software, gratis, sin tope):
   ```bash
   pip install speech-to-speech
   speech-to-speech serve --tts kokoro --stt parakeet-tdt
   ```
   Corre local, sin cuota, sin cuenta. Pide GPU (24GB VRAM) o CPU (lento).

## La cuenta honesta
El Space es para **probar**, no para uso diario: 10 minutos por día se van rápido
en una charla. Si lo querés de verdad, o pagás PRO, o lo corrés vos.
