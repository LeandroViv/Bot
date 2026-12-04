# Batchear requests en charla por voz: medido, y NO conviene

## Que es batchear
Agrupar varios pedidos en UNO solo. Ej: en vez de transcribir 4 audios por
separado, unirlos y transcribir una vez. O en vez de 4 llamadas al TTS, una.

## LA TRAMPA (el concepto que importa)
Batchear SUBE el THROUGHPUT (cuantos pedidos por segundo aguanta el server)
pero EMPEORA la LATENCIA (cuanto tarda UN pedido).

En una charla de voz lo que importa es la LATENCIA del primer sonido, no el
throughput. O sea: el batching apunta al objetivo equivocado.

## Las mediciones (reales, en el sandbox)

### STT (Whisper) — aca el batch SI mejora el total
| | Audio | Tiempo | Velocidad |
|---|---|---|---|
| 1x1 (4 audios) | 26.27s | 10.34s | 2.54x realtime |
| Batcheado (1 vez) | 26.3s | 4.86s | 5.41x realtime |

El batch DUPLICA el throughput (5.4x vs 2.5x realtime). PERO: en una charla cada
turno es UN audio, no 4. No hay nada que batchear.

### TTS (Piper) — aca el batch EMPEORA
| | 1er sonido | Total |
|---|---|---|
| Por frase (como esta) | 0.222s | 0.687s |
| Batcheado (1 llamada) | 0.613s | 0.613s |

El batch hace que el primer sonido tarde 2.8x mas (0.61s vs 0.22s). Porque para
batchear hay que ESPERAR a que la respuesta entera este lista antes de sintetizar
nada. Eso mata la sensacion de charla.

El bot ya hace lo CONTRARIO del batch, y esta bien: parte la respuesta en frases
y sintetiza cada una apenas esta lista, para que el navegador empiece a sonar ya.

## Por que en voz no hay nada que batchear
En un turno de charla por voz:
1. Un audio de entrada (no 4). El STT procesa uno solo.
2. Una llamada al LLM. No hay paralelismo.
3. El TTS ya se parte por frase, que es lo opuesto al batch, y es lo correcto.

El batching sirve cuando tenes MUCHOS pedidos simultaneos (un server con miles de
usuarios). En una charla con UNA persona, no aplica.

## Donde SI serviria el batch (pero no es esto)
- Procesar audios offline (transcribir 100 grabaciones de una): ahi el batch
  duplica la velocidad. Es el caso de muestras_voz/ o de un archivo largo.
- Un bot con miles de usuarios a la vez: ahi el throughput importa. No es tu caso.

## La conclusion
Batchear en charla por voz NO conviene. El bot ya esta optimizado para latencia:
- STT: un audio por turno (no hay nada que agrupar)
- LLM: una llamada
- TTS: partido por frase (lo contrario del batch, y lo correcto)

Lo que SI baja la latencia (y ya sabemos que funciona):
1. STT por Groq -> 2.14s a 0.3s
2. Cerebro por OpenRouter -> 4.26s a 1.26s (YA APLICADO)
