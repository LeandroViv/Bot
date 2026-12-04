# Colab para el bot de voz — análisis concreto

## La idea
Correr Whisper (o el LLM) en la GPU gratis de Colab y que el bot le pegue por HTTP.
El STT bajaría de ~1.9s a ~0.2s.

## Por qué NO sirve (verificado, no supuesto)
1. Las sesiones se mueren: idle ~90 min, tope ~12h. Si cerrás la pestaña, chau.
2. La URL del túnel CAMBIA en cada reconexión -> el bot queda apuntando a un túnel
   muerto. Hay que reconectar a mano.
3. No siempre te da GPU (a veces CPU), sin garantía.
4. Va contra el uso previsto de Colab: no es para hostear un server siempre
   encendido. Te pueden cortar la sesión.
5. El túnel no pasa bien el streaming de audio (latencia variable).

O sea: para probar un rato, sí. Para un bot que ande cuando hablás, no — vas a
estar arreglando el túnel en vez de charlando.

## Lo que SÍ funciona, por orden de esfuerzo

### 1. Groq STT (el más fácil, GRATIS) — código ya listo
- whisper-large-v3-turbo en la GPU de ellos. ~0.3s vs 1.9s local.
- Tier gratis: 20 req/min, 2.000 req/día, 8h de audio/día.
- El código YA está en bot_vibe.py (OIDO=groq + /oido groq).
- SOLO FALTA LA KEY de console.groq.com (gratis, sin tarjeta).

### 2. Modal.com (GPU serverless, ~$30/mes de crédito gratis)
- Corrés faster-whisper en una GPU de ellos, con endpoint HTTP estable.
- Siempre encendido (serverless), sin túnel que se caiga.

### 3. Cargar créditos en OpenRouter
- Te baja el 402 y podés usar el modelo pago con streaming.
- Ojo: el tier gratis tiene 1 solo proveedor por modelo -> 429 seguido.

### 4. Mudar el bot a una máquina tuya con GPU
- Ahí sí Whisper en GPU baja a <0.3s. Pero es infra propia.

## Recomendación
Empezá por Groq (5 minutos, gratis, y el código ya está). Si querés GPU propia
de verdad, Modal. Colab, solo para experimentar un rato.
