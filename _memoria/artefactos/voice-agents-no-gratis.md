# CORRECCIÓN: Fireflies Voice Agents NO es gratis

## Lo que dije antes (mal)
Dije "Get Started for free" -> parecía gratis. **Me equivoqué.** Ese botón
significa "creá una cuenta gratis", no "la función es gratis".

## Lo que dice la tabla de planes de Fireflies (de su propio HTML)
Saqué esto del JSON de su página de precios:

```json
{"title": "Voice Agents", "values": {
   "free":       "",     <- VACÍO = NO incluido
   "pro":        "*",    <- SÍ
   "business":   "*",
   "enterprise": "*"
}}
```

En su tabla, `"*"` = incluido y `""` = **no incluido**.
(Verificado: "Comment & bookmarks" tiene `free:"*"`, y "Expand summary notes"
tiene `free:""` -> misma lógica.)

## El precio real
**Voice Agents está en el plan Pro:**
- **$18/seat/mes** (mensual)
- **$10/seat/mes** (anual)

## Qué SÍ es gratis en Fireflies
Del plan Free ($0 para siempre):
- **Unlimited transcription** ✅
- 400 mins de storage
- 20 AI credits
- AskFred (limitado), AI summaries (limitadas)
- **Fireflies Talk** (el dictado) ✅ gratis e ilimitado
- **API access**: ❌ NO (es Pro)

## Conclusión corregida
| Función de Fireflies | ¿Gratis? |
|---|---|
| **Fireflies Talk** (dictado) | ✅ sí, ilimitado |
| **Voice Agents** (agente de voz) | ❌ **no, es Pro ($10-18/mes)** |
| API access | ❌ no, es Pro |

## O sea
**Voice Agents no te cierra gratis.** Son $10/mes por asiento.

Lo único gratis de Fireflies para voz es **Talk** (el dictado), que es una app de
escritorio/móvil, sin API.

## Y entonces volvemos a lo mismo
El "Dopppel gratis con GPU y prompteable" **no existe**. Fireflies Voice Agents
era el candidato más fuerte, pero **es pago**.

Lo que queda gratis y completo: **Pipecat + Groq + deepseek + Piper** (ya armado,
falta la key de Groq).
