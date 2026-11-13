# CEREBRO DE VOZ -> NEMOTRON GRATIS (aplicado al bot que ya existe)

Estado: **APLICADO Y ANDANDO** (2026-11-07). Regresion 65 OK.

## Lo que se hizo
En vez de armar un bot nuevo (y tocar tokens), se le cambio el modelo al bot que
YA existe (`/workspace/Bot/bot_vibe.py`). Antes el camino de voz por OpenRouter
usaba **deepseek, que es pago**. Ahora usa **nemotron, gratis**.

### Lista de modelos con fallback (lo nuevo)
```python
OPENROUTER_MODELOS = [
    "nvidia/nemotron-3-ultra-550b-a55b:free",   # principal
    "nvidia/nemotron-3.5-super-vl:free",        # respaldo
    "deepseek/deepseek-v4.1-flash",             # ultimo (de pago, por si cargan)
]
```
Se puede forzar desde el entorno: `OPENROUTER_MODELOS="a:free,b:free"`.
Si un modelo falla (HTTP error) o devuelve vacio, **pasa al siguiente solo**.

### Las 2 funciones que se tocaron
- `_openrouter_chat()` — camino sin streaming. Recorre la lista.
- `_openrouter_stream()` — camino de voz (streaming). Recorre la lista, PERO si ya
  emitio audio NO reintenta (se escucharia dos veces).

### BUG que se encontro y se arreglo
Con `VOZ_LLM=openrouter`, el camino **sin streaming** (`_responder_voz`, el que usa
`/voz/texto`) caia directo a **Ollama** — el modelo de OpenRouter nunca se usaba.
Ahora usa OpenRouter primero, igual que el streaming.

## Mediciones (reales, en el bot)
| Camino | Modelo | Tiempo |
|---|---|---|
| streaming (voz) | nemotron-ultra :free | 1.6 - 2.9s |
| sin streaming (/voz/texto) | nemotron-ultra :free | 2.0s |

## Verificado
- El fallback anda: modelo roto -> cae al siguiente y responde.
- Modelo que devuelve `content:null` -> cae al siguiente.
- Streaming del nemotron: primer delta a 0.56s, texto limpio (sin fuga de
  razonamiento).
- Regresion: 65 OK, 0 fallas.
- Bot y agenda arriba. Las paginas responden.

## Backups (por si hay que volver atras)
- `/workspace/Bot/bot_vibe.py.bak.nemotron`
- `/workspace/Bot/.env.bak.nemotron`
- Copia del nuevo: `/workspace/bot_vibe.py.nemotron`

## OJO: EL TOKEN NO SE CANCELA
Generar un bot nuevo con `/newbot` en @BotFather **NO cancela** los anteriores.
Se pueden tener 20 bots vivos a la vez. Lo que cancela es `/revoke` (revocar el
token a proposito). Lo unico que rompe: dos procesos con el MISMO token (se pelean
por los updates). Con tokens distintos, cero problema.
