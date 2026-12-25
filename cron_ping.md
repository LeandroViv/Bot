
# Cron externo: lo UNICO que despierta un sandbox PAUSADO

## Por que hace falta
Cuando el sandbox se pausa (sintoma: **"Bad Gateway"** / HTTP 502 en las URLs
publicas), **todos los procesos de adentro mueren**, incluido `latido.sh`. Un
proceso interno NO puede resucitar un sandbox pausado. Hace falta algo de AFUERA.

Sintoma tipico: `curl -sL .../vera_musica.js -o vera_musica.js` guarda un archivo
que empieza con "Bad Gateway", y Node tira `SyntaxError: Unexpected identifier
'Gateway'`. **El archivo NO se bajo**: revisar siempre el contenido.

## Configuracion (cron-job.org, gratis)
Crear UN job:

- URL:      https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/ping
- Cada:     5 minutos
- Metodo:   GET
- Timeout:  30 s
- Guardar respuesta: si (para poder ver el historial)

`/ping` hace dos cosas: levanta lo que falte del stack y reinicia el contador de
inactividad del sandbox (por eso ademas de levantar, EVITA que se pause).

## Como saber si el cron esta andando
- `GET /ping` guarda cada llamada en `voz/pings.log` del lado del servidor.
- En el cron-job.org se ve el historial: si hay 502 seguidos, el job no alcanza
  a despertarlo y hay que bajar el intervalo a 1-2 minutos.

## Si el RUNTIME_ID cambia
Las URLs llevan el RUNTIME_ID adentro (`work-2-<id>.prod-runtime...`). Si cambia,
hay que editar la URL del cron. Para saber el actual, en el sandbox:
    bash /workspace/urls.sh
