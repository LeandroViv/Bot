# QUE HACE QUE SE "RECICLE" EL SANDBOX

## LA RESPUESTA CORTA
**El timeout de inactividad: 20 minutos.** En el entorno del contenedor vive:
```
OH_RUNTIME_IDLE_TIMEOUT_SECONDS=1200     # 1200 s = 20 min
```
Si pasan **20 min sin actividad** (sin eventos de conversacion, sin llamadas al
agent-server, sin ping), la plataforma **apaga el pod**. Cuando vuelve a haber
actividad, **crea un pod NUEVO y limpio**.

## QUE SOBREVIVE Y QUE NO
| Cosa | Sobrevive al reciclado? |
|---|---|
| **Archivos** (`/workspace`, el PVC) | **SI** — es un disco persistente |
| **Procesos** (voz, agenda, bot, ollama) | **NO** — el pod es nuevo, arranca vacio |
| **El ID del sandbox y la URL** | **SI** (ver abajo) |
| **La cuota** | No aplica: no es un sandbox nuevo, es el mismo |

## LA PRUEBA (medida hoy)
```
sandbox "creado":     2026-11-06 04:09   (hace ~5 dias)
contenedor (PID 1):   uptime 67 min      (arranco a las 19:55)
ultima actividad:     19:16:44           (evento de conversacion)
hueco siguiente:      19:16:44 -> 20:21  (64 min sin nada)
server_info:          uptime 4038 s, idle_time 0.0 s
```
=> El contenedor tiene **67 minutos** de vida, pero el sandbox **5 dias**.
   El pod se reinicio; el disco quedo. Eso es el "reciclado".

## CORRECCION IMPORTANTE: la URL NO cambia al reciclarse
Antes dije que las URLs "rotan en cada reciclado". **Es impreciso.** Hay que
distinguir DOS eventos distintos:

| Evento | Que pasa | Cambia la URL? |
|---|---|---|
| **Reciclado por inactividad** (20 min) | se apaga y recrea el POD | **NO**. Mismo ID (`aswrhciktrzuaris`), misma URL |
| **Sandbox perdido/borrado** | desaparece el sandbox entero | **SI**. ID nuevo, URL nueva |

Evidencia de que el ID aguanta: `RUNTIME_ID=aswrhciktrzuaris` es el mismo desde
el **06/11** (5 dias), con huecos de 3 dias sin actividad en el medio. El viejo
`39Zv84` si cambio de ID -> eso fue un sandbox distinto, no un reciclado.

## ENTONCES: QUE HACE FALTA REALMENTE
1. **Que los procesos no se mueran** -> el ping cada 5 min (< 20 min de idle)
   los mantiene vivos. **Esto es lo que resuelve cron-job.org.**
2. **Que el sandbox no se pierda del todo** -> ahi si hay que consultar y sacar
   la URL nueva (con `bash /workspace/urls.sh`).

O sea: cron-job.org no solo "mantiene despierto" — **evita el reciclado entero**,
porque mientras haya un ping cada 5 min nunca se cumplen los 20 min de inactividad.
