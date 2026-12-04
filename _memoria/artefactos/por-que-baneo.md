# POR QUE TE PUEDEN BANEAR con un userbot (fuente: Telegram, textual)

## LA CITA EXACTA (core.telegram.org/api/obtaining_api_id)
> "If you use the Telegram API for flooding, spamming, faking subscriber and
>  view counters of channels, you will be **banned forever**."
>
> "Due to excessive abuse of the Telegram API, **all accounts that log in using
>  unofficial Telegram API clients are automatically put under observation** to
>  avoid violations of the Terms of Service."

Y de los ToS generales (telegram.org/tos, seccion 4.1):
> "Failure to comply with the Telegram Terms of Service may result in a
>  **temporary or a permanent ban** from Telegram or some of its services."

## QUE SIGNIFICA EN CRIOLLO
1. **No te banean POR usar la API.** Te banean por *abuso* (flood, spam, inflar
   contadores). Un agente de voz personal NO es abuso.
2. **PERO** cualquier cuenta que entra con un cliente NO oficial (Pyrogram,
   Telethon, TDLib = "userbot") queda **"under observation" automaticamente**.
   O sea: te ponen el ojo encima desde el minuto uno.
3. Y si despues haces algo que el sistema tome como raro (muchos pedidos, muchos
   logins, comportamiento repetitivo, mensajes a desconocidos), **el baneo es
   permanente y sin apelacion automatica** — hay que escribir a
   recover@telegram.org y esperar que un humano te lea.
4. **El numero es lo que se banea, no el "bot".** Si te banean, perdes ESA cuenta
   (chats, contactos, historial). No hay "volver a intentar" con el mismo numero.

## LOS TRES RIESGOS REALES PARA TU CASO
1. **La cuenta bajo observacion**: por correr Pyrogram. Es automatico, no hay
   forma de evitarlo. La mayoria de las veces no pasa nada; el riesgo es que
   coincida con un patron que les guste marcar.
2. **La API ID compartida**: si publicas el codigo con tu api_id/api_hash, otros
   lo usan, lo banean, y la observacion cae sobre TU numero.
3. **La IP del sandbox**: es una IP de datacenter, compartida y que rota. Muchos
   abusos salen de IPs asi. Entrar a una cuenta personal desde una IP de
   datacenter es justo el patron que levanta sospecha (aunque para Telegram no es
   prueba de nada, si suma "señales").

## COMO BAJAR EL RIESGO (no eliminarlo)
- **Cuenta secundaria**: un numero nuevo, solo para esto. Si lo banean, no perdes
  nada. Es LA medida que importa.
- **No tocar nada mas** con esa cuenta: no mandar mensajes a desconocidos, no
  unirse a grupos, no reenviar. Solo el agente de voz.
- **Volumen bajo**: que conteste llamadas, no que llame. Y no muchas por dia.
- **No publicar el api_id/api_hash**.
- **No usar el numero principal.** (Ya lo dije, pero es lo que evita el dolor.)

## LA ALTERNATIVA SIN RIESGO
- **Bot API (BotFather)**: los bots oficiales NO se banean por existir, y tienen
  reglas claras. Pero no pueden recibir llamadas. Para voz: notas de voz (ya
  funciona) o la pagina del navegador.
- **Twilio/numero real**: tampoco te arriesga la cuenta de Telegram.
