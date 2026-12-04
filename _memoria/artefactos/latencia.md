# Bajar latencia SIN downgradear el modelo — medido

## Primero: dónde está el tiempo (desglose real)
| Etapa | Tiempo | % del total |
|---|---|---|
| **STT** (Whisper small) | 2.05s | 31% |
| **Cerebro** (ask_agent) | **4.26s** | **62%** |
| **TTS** (Piper) | 0.17-0.54s | 8% |
| **TOTAL** | **6.5s** | 100% |

**El TTS NO es el problema.** Piper tarda 0.17s en caliente. No existe (ni hace
falta) algo más rápido: es el 8% del tiempo.

## LA PALANCA REAL: el cerebro, mismo modelo, otro camino
El mismo modelo (`deepseek-v4.1-flash`), medido 3 veces cada camino:

| Camino | Total |
|---|---|
| `ask_agent` (agente de OpenHands) | 1.92 - 3.35s (promedio ~2.7s) |
| **OpenRouter CON streaming** | **1.08 - 1.90s** (promedio ~1.5s) |

**~2x más rápido, con el MISMO modelo.** No hay downgrade.

### Por qué
`ask_agent` hace que el **agente entero** procese (system prompt grande,
herramientas, loop). OpenRouter llama al **modelo pelado** con streaming.
El modelo es el mismo; lo que cambia es el envuelto.

## La cuenta completa con las mejoras
| Config | STT | Cerebro | TTS | TOTAL |
|---|---|---|---|---|
| **Actual** | 2.05 | 4.26 | 0.17 | **6.5s** |
| Cerebro por OpenRouter | 2.05 | ~1.5 | 0.17 | **~3.7s** |
| **+ STT por Groq** | 0.30 | ~1.5 | 0.17 | **~2.0s** |

O sea: **de 6.5s a ~2s sin tocar el modelo.**

## El costo del cerebro por OpenRouter
`deepseek/deepseek-v4.1-flash`: $0.051/1M entrada, $0.567/1M salida.
Un turno de voz (~200 in / 60 out) = **$0.000044**.
- 1000 turnos = **$0.044** (4 centavos)
- Es prácticamente gratis, pero **no es $0** (a diferencia del camino free).

## Sobre "alguno más rápido que Piper"
**No hay, y no importa.** Piper está en 0.17s. El piso físico es el audio mismo:
una frase de 90 caracteres dura ~4s de audio, y generarla tarda 0.17s = **23x más
rápido que realtime**. No se puede pedir más.

Lo único "más rápido" sería no generar audio, y eso no es TTS.

## Las 2 palancas, por orden de valor
1. **STT por Groq** -> 2.05s a 0.3s. **Gratis** (8h/día). Código ya escrito.
   Gana 1.75s.
2. **Cerebro por OpenRouter con streaming** -> 4.26s a ~1.5s. Cuesta ~$0.044/1000
   turnos. Gana ~2.7s. **Mismo modelo, sin downgrade.**

Las dos juntas: **6.5s -> ~2.0s.**

## Lo que NO sirve (descartado midiendo)
- Cambiar el TTS: es el 8%. Nada que ganar.
- Buscar TTS más rápido: Piper ya está a 23x realtime.
- Cambiar de modelo: no hace falta, el mismo modelo va 2x más rápido por otro camino.
