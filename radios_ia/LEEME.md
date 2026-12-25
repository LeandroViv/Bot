
# Radio de música generada por IA

## Qué es

Música **generada por un modelo de IA** (MusicGen de Meta), servida como radio
continua desde el servidor de Vera. Sin servicios externos, sin costo, y se
diseña escribiendo texto.

**URL:** https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/ia

## La respuesta a la pregunta original

¿Hay alguna radio de música IA gratis que se pueda diseñar? **No.**

- **Mubert** era la única con streams públicos. Hoy su API exige token
  (`"application not empty needed"`) y las URLs viejas (`stream.mubert.com/v2/...`)
  dan 404. El host real es `streamers.mubert.com` pero sirve HTML, no audio.
- **Suno, Udio, Riffusion, Stable Audio, Soundraw, Beatoven, Boomy, AIVA**: son
  webs con login y cuota. Ninguna expone un stream público.
- Las "radios de IA" que aparecen en los directorios son radios comunes con la
  etiqueta "ai" en los tags (verificado en radio-browser.info: 81 resultados,
  ninguno es música generada).

**Lo que sí se puede**: generarla nosotros. Eso es lo que hay acá.

## Cómo se diseñan las estaciones

En `/workspace/radios_ia/radio_ia_core.py`, el dict `ESTACIONES`. Cada estación
es un prompt en inglés (el modelo se entrenó así):

```python
"lofi": {"nombre": "Lo-fi para estudiar",
         "prompt": "lofi hip hop instrumental, mellow piano, warm vinyl crackle, 80 bpm",
         "seg": 30},
```

Agregar una estación = agregar una línea. El nombre puede ser cualquiera; el
prompt es lo que define cómo suena. Después de editarlo hay que reiniciar el
servidor de voz (`bash /workspace/reiniciar_voz.sh`) y borrar los bloques viejos
de `/tmp/radio_ia_pistas/` si se quiere que regenere.

## Cómo funciona (y su límite)

Medido en este sandbox (4 núcleos, sin GPU):

| | valor |
|---|---|
| audio generado por segundo de CPU | 0.13 s |
| 1 minuto de música | ~8 minutos de CPU |
| primer bloque (30 s) | ~4 minutos |

**No alcanza para generar en vivo.** Por eso se **pre-genera**: mientras suena
el bloque N, el servidor fabrica el N+1 en un hilo aparte. El oyente no nota la
diferencia. Los bloques se guardan en `/tmp/radio_ia_pistas/` y se reusan si ya
existen.

Si se reinicia el sandbox, `/tmp` se vacía y hay que volver a generar (el primer
bloque tarda ~4 min).

## Endpoints

- `GET /ia` — página para elegir estación y escuchar
- `GET /ia?lista=1` — JSON de estaciones
- `GET /ia?est=lofi` — stream MP3 continuo (esto se pega en VLC)
- `GET /ia?estado=1&est=lofi` — qué está sonando y cuántos bloques hay

## Verificación

`verificar_musical.py` mide si el audio es música de verdad o ruido:

| archivo | tonal | estabilidad | pulso |
|---|---|---|---|
| generado por IA | 9/12 | 0.87 | 39x @160 bpm |
| música real (SomaFM) | 8/12 | 0.86 | 17x @105 bpm |

Valores comparables: el audio generado es música tonal con pulso, no ruido.

## Lo que también quedó (y no es IA)

`radio_ia.py` es un **sintetizador procedural** (osciladores + acordes +
envolventes). Suena a música ambiental pero **no es IA**: no hay modelo, son
reglas. Se deja como alternativa instantánea (68x más rápido que el reloj), útil
si no hay CPU para el modelo. Está medido: tonal 7/12, estable, pero con menos
aire que la música real.
