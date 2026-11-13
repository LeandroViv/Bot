# Mantener el stack vivo con cron-job.org (SIN gastar cuota)

## LA IDEA EN UNA LINEA
cron-job.org pega cada 5 min a la URL publica `/ping` del sandbox actual.
Eso (a) mantiene despierto el sandbox y (b) dispara `vigilante.sh` adentro, que
levanta lo que se haya caido. **0 sandboxes, 0 cuota.**

## POR QUE FUNCIONA (verificado)
- El `/ping` corre DENTRO del sandbox -> no crea sandbox nuevo.
- La automatizacion del ping (`*/15`) pegaba a `work-2.../ping`, o sea a **este**
  sandbox (`48TdJIi3`). Por eso lleva 5 dias RUNNING sin pausarse: el ping
  externo lo mantiene despierto. cron-job.org hace exactamente lo mismo.
- **`resume` NO gasta cuota** (probado: despertar un PAUSED no sube el contador).
  Lo que gasta cuota es **CREAR** un sandbox nuevo (tope 20/dia).

## RECETA EN cron-job.org (paso a paso)
1. Entrar a https://cron-job.org y crear cuenta (gratis).
2. **Create cronjob**:
   - **Title**: `Vera - mantener vivo`
   - **URL**: `https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/ping`
     (OJO: la URL **cambia** si el sandbox se recicla -> hay que actualizarla aca.
     Sacarla con `GET /api/v1/sandboxes/search` -> `exposed_urls` WORKER_2.)
   - **Schedule**: cada **5 minutos** (`*/5`). Con 5 min alcanza; 1 min tambien anda.
   - **Request method**: GET
   - **Enable "Save responses in history"**: si (util para debug)
   - **Notifications**: activar aviso por email cuando falle (asi te enteras si el
     sandbox se durmio o cambio la URL).
3. Guardar. Listo.

## QUE PASA EN CADA CASO
| Situacion | Respuesta | Que hacer |
|---|---|---|
| Sandbox vivo, servicios OK | `200 {"ok":true,"ping":"vigilante lanzado"}` | nada |
| Sandbox vivo, algo caido | `200` y el vigilante lo levanta | nada |
| Sandbox pausado | `502` | cron-job.org te manda mail -> despertar (ver abajo) |

## DESPERTAR EL SANDBOX (si se pauso)
El ping externo **no puede** despertar un sandbox pausado (la URL da 502).
Para despertarlo hace falta la API de OpenHands:

```bash
curl -X POST -H "Authorization: Bearer $OPENHANDS_API_KEY" \
  https://app.all-hands.dev/api/v1/sandboxes/48TdJIi3TKxeH7PnRlvuAl/resume
# -> {"success":true}   y NO gasta cuota
```

### ⚠️ NO le des el token a cron-job.org
`OPENHANDS_API_KEY` da acceso **total** a la cuenta. cron-job.org es un tercero:
si le pones el Bearer en un header, le estas entregando la cuenta. **No lo hagas.**

Para automatizar el despertar de forma segura: **GitHub Actions** con el token en
**Secrets** (queda en tu repo, no en un tercero). Ver `github-actions-resume.yml`.

## RESUMEN DE LO QUE GASTA Y LO QUE NO
| Accion | Gasta cuota? |
|---|---|
| Crear un sandbox (automatizacion, conversacion nueva) | **SI** (1 de 20/dia) |
| Ping HTTP a la URL publica | NO |
| `resume` de un sandbox pausado | NO |
| Borrar un sandbox | NO (pero **tampoco devuelve** la cuota ya usada) |
