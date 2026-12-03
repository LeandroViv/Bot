# Despertar el sandbox: lo que FUNCIONA y lo que NO

## Lo que NO funciona (medido el 29/11, no supuesto)
El cronjob le pegaba a `/ping` **cada 5 minutos, puntual**:

```
08:10:05
08:15:04
08:20:04
08:25:03
08:30:07
08:35:03   <- ultimo
```

Y el container arrancó de cero a las **10:09**. O sea: **1 hora 34 minutos sin
servicio aunque el cron estaba andando**.

**`/ping` NO despierta un sandbox pausado.** Solo funciona con el sandbox
despierto: cuando se pausa, la URL pública devuelve **502** y ningún proceso de
adentro puede hacer nada (están todos muertos, incluido `latido.sh`).

La documentación anterior (`cron_ping.md.viejo`) decía que `/ping` "evita que se
pause". Es cierto **mientras el sandbox está vivo**, pero no sirve como red de
seguridad: si se pausa por cualquier motivo (inactividad, reciclado del runtime),
el ping pega contra un 502 y no pasa nada.

## Lo que SÍ funciona
La **API de OpenHands** puede mandar el `resume` al runtime:

```bash
curl -X POST -H "Authorization: Bearer $OPENHANDS_API_KEY" \
  "https://app.all-hands.dev/api/v1/sandboxes/35CpDXuFywkAhCicgP9sSs/resume"
# -> {"success":true}   (verificado: 200 en 2.3 s)
```

Es idempotente: si ya está RUNNING devuelve 200 igual.

## El script
**`despertar_sandbox.sh`** (en la raíz del repo). Hace:

1. Pregunta el estado por API (`/sandboxes/search`).
2. Si está **PAUSED** → `POST /resume` (tarda ~40 s).
3. Espera a que pase a **RUNNING** (hasta 3 min).
4. Recién ahí le pega a `/ping`, que levanta el stack de adentro.
5. Verifica y deja constancia en `despertador.log`.

```bash
OPENHANDS_API_KEY=... bash despertar_sandbox.sh
```

## Cómo programarlo (esto es lo que falta del lado de Leandro)
El problema es que cron-job.org **no puede correr scripts**, solo pegarle a
URLs. Hay dos opciones:

### Opción A — un runner externo (recomendada)
Cualquier lugar que ejecute un script cada 5 minutos:
- **GitHub Actions** (cron `*/5 * * * *`) con el token en un secret.
- Una PC/Raspberry siempre prendida con `cron`.
- Un VPS chico.

```cron
*/5 * * * * OPENHANDS_API_KEY=xxx bash /ruta/despertar_sandbox.sh >> /tmp/despertar.log 2>&1
```

### Opción B — si solo se puede pegarle a una URL
Hace falta que **algo fuera del sandbox** reciba el 502 y reaccione.
cron-job.org no lo hace. Un servicio tipo "healthchecks.io + webhook" tampoco,
porque el que tiene que despertar es el sandbox, y para eso hace falta el token
de la API.

## Cómo saber si está andando
- `despertador.log` tiene que tener una línea nueva cada 5 min.
- Si dice `estado: PAUSED -> mando resume`, es que el despertador está
  trabajando de verdad.
- Si dice `estado: RUNNING` siempre, el sandbox no se está pausando.

## Si cambia el RUNTIME_ID o el SANDBOX_ID
- `SANDBOX_ID` → lo saca de la API: `GET /api/v1/sandboxes/search`.
- `RUNTIME_ID` → `bash /workspace/urls.sh` (o el campo `exposed_urls` de la API).

El script los acepta por variable de entorno:
```bash
SANDBOX_ID=xxx RUNTIME_ID=yyy bash despertar_sandbox.sh
```

## OJO: el sandbox se recicla, no solo se pausa
Además de pausarse, el runtime **recicla el container**: los procesos mueren y
`/tmp` se vacía. Eso pasó el 29/11 (`uptime` 1 min, sin `/tmp/voz.log`). Después
de un reciclado hay que correr `arrancar.sh` (el `/ping` lo hace, porque llama a
`vigilante.sh`, que levanta lo que falte).
