# deepseek SIN el envoltorio de agente: NO se puede desde acá

## Lo que probé (todo verificado)
| Camino | Resultado |
|---|---|
| **Proxy directo** `llm-proxy.app.all-hands.dev/v1/chat/completions` | **403** `PermissionDeniedError: Request rejected by proxy policy` |
| `GET /v1/models` en ese proxy | ✅ 200, ve los 2 deepseek (`deepseek-v4-flash`, `deepseek-v4.1-flash`) |
| **Agent server local** `/v1/chat/completions` | **404** para TODOS los nombres (no tiene modelos cargados) |
| `/api/llm/models` del agent server | lista 4274 modelos, pero **ninguno se puede usar** por `/v1/chat/completions` |
| `/api/llm/models/verified` | lista claude/gpt/gemini/deepseek-chat... pero **todos dan 404** |
| **Ollama directo** (sin agente) | ✅ **funciona**, pero 10.6s (CPU) |

## La causa exacta
El proxy **deja listar** el modelo (`/v1/models` da 200) pero **bloquea la llamada**
(`chat/completions` da 403 por "proxy policy"). Es una decisión de ellos, no un bug.

**Esto ya lo había descubierto el bot viejo.** En `/workspace/project/fastllm.py`
está escrito textual:
> "Llamando al mismo modelo (deepseek-v4.1-flash) por el proxy de LLM, la respuesta
> llega en menos de un segundo."
> "El proxy rechaza la llamada directa al LLM con 403 (politica del proxy, no
> nuestra). Cuando eso se destrabe, la charla vuelve a ser sub-segundo."

Y hay un watchdog esperando: `FAST_CHAT_WATCH=1` (en `telegram_oh_bot.py`), que
prueba cada 30 min si el proxy se destrabó. **Sigue trabado.**

## Lo que SÍ funciona sin envoltorio: OpenRouter
El **mismo modelo** (`deepseek/deepseek-v4.1-flash`), por OpenRouter, SIN agente:
| Camino | Tiempo |
|---|---|
| ask_agent (con envoltorio) | 1.9 - 3.4s |
| **OpenRouter directo con streaming** | **1.1 - 1.9s** |

~2x más rápido. Y SÍ se puede usar sin el envoltorio.

## Conclusión
- **deepseek free por el proxy de OpenHands**: bloqueado (403). No hay forma.
- **deepseek por OpenRouter**: funciona, ~1.5s, sin envoltorio. Cuesta ~$0.044/1000 turnos.
- **Ollama directo**: funciona sin envoltorio pero es lento (10s en CPU).

**La única forma de tener deepseek "pelado" (sin agente) es por OpenRouter.**
