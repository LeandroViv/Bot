# ¿Una llamada continua cuenta como UN request? NO. Cada turno = 1 request.

## MEDIDO (no es teoria)
Rafaga de 5 turnos seguidos contra nemotron :free:
```
antes:      used=9
  turno 1..5
t+0s:       used=9    (el contador va con retraso)
t+30s:      used=9
t+60s:      used=14   <-- 9 + 5 = 14
t+120s:     used=14
```
**Cada turno consume exactamente 1 request.** 5 turnos = 5 requests.
El contador de OpenRouter se actualiza con ~1 minuto de retraso (por eso parece
que no sube al principio).

## Que significa en la practica (con el cupo gratis de 50/dia)
| Escenario | Requests | Entra en 50/dia? |
|---|---|---|
| Charla de 10 turnos | 10 | Si (5 charlas asi) |
| Charla de 30 turnos (una "llamada" larga) | 30 | Solo 1 por dia |
| Charla de 50 turnos | 50 | Se agota en UNA charla |
| Una charla de 5 min hablando (20-40 turnos) | 20-40 | 1-2 por dia |

**Conclusion: una llamada continua NO es un solo request.** Es 1 request por
turno. Una charla hablada normal de 5 minutos te come media cuota diaria.

## Ademas hay tope POR MINUTO: 20 requests/minuto
Si hablas muy rapido (mas de 20 turnos por minuto) empezas a recibir 429 aunque
te quede cupo diario. En una charla normal no se llega (1 turno cada ~10s = 6/min).

## Opciones para que rinda
1. **Cargar US$10** en OpenRouter -> 1000 requests/dia (20x). Los `:free` siguen
   costando $0; los $10 son solo el "umbral" para subir el tope.
2. **Cerebro local (Ollama)** para la voz -> ilimitado y gratis, pero mas lento
   (6-20s por respuesta vs 1-2s). Es el fallback que el bot ya tiene.
3. **Otro proveedor gratis**: Groq tiene tier gratis generoso y es rapidisimo.
   Gemini free tambien. Sirve para el cerebro.
4. **No hacer "llamada continua"**: el flujo de notas de voz de Telegram gasta
   menos porque solo llama cuando vos mandas algo.

## Como ver la cuota
Comando `/cuota` en el bot (agregado hoy). O:
`curl -H "Authorization: Bearer $KEY" https://openrouter.ai/api/v1/key`
  -> data.free_model_daily_requests {used, limit, remaining}
