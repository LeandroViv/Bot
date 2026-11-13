# SI: se puede procesar voz en el serverless (Cloudflare Workers AI)

## El hallazgo
Cloudflare Workers AI tiene modelos de VOZ, incluidos en el plan gratis.
Verificado en su catalogo:

| Modelo | Que hace | Precio |
|---|---|---|
| @cf/openai/whisper | OIDO (STT) | $0.0005/min |
| @cf/openai/whisper-large-v3-turbo | oido, mejor | $0.0005/min |
| @cf/myshell-ai/melotts | VOZ (TTS) | $0.0002/min |
| @cf/deepgram/aura-2-es | voz (espanol) | $0.03/1k chars |
| @cf/deepgram/nova-3 | STT (mas rapido) | $0.0052/min |
| @cf/pipecat-ai/smart-turn-v2 | DETECCION DE TURNO | $0.0003/min |

Ojo con esto ultimo: Cloudflare tiene hasta el modelo de turnos de Pipecat.
O sea, se puede hacer un agente de voz completo, serverless.

## LA CUENTA: alcanza el tier gratis?
Tier gratis de Workers AI: 10.000 neuronas por dia.

| | Neuronas |
|---|---|
| Whisper (oido) | 41.14 por minuto de audio |
| MeloTTS (voz) | 18.63 por minuto de audio |
| Un turno de 10s (5s oido + 5s voz) | ~10 neuronas |

10.000 / 10 = ~1.000 TURNOS DE VOZ POR DIA, GRATIS.

Comparado:
- Groq: 480 min de audio/dia (mas generoso para STT puro)
- Cloudflare: 243 min de audio/dia solo de oido, o ~1000 turnos completos

## La arquitectura serverless completa
Telegram -> Cloudflare Worker
              |-> Workers AI Whisper  (oido, gratis)
              |-> OpenRouter deepseek (cerebro, ~$0.044/1000 turnos)
              |-> Workers AI MeloTTS  (voz, gratis)
           -> Telegram (audio)

Todo serverless. Sin sandbox. Sin que se caiga. Casi gratis.

## Como se llama (dentro del Worker)
```js
// Oido: Whisper
const audioArray = [...new Uint8Array(await request.arrayBuffer())];
const r = await env.AI.run("@cf/openai/whisper", { audio: audioArray, language: "es" });
const texto = r.text;

// Voz: MeloTTS
const audio = await env.AI.run("@cf/myshell-ai/melotts", {
  prompt: "Che, te paso el resumen.", lang: "es",
});
```
env.AI es el binding: se activa en wrangler.toml con:
```toml
[ai]
binding = "AI"
```

## Detalles a verificar al implementar
1. El binding AI hay que declararlo. No es API key: es un binding del Worker.
2. El tier gratis (10.000 neuronas/dia) es compartido con TODO Workers AI.
3. MeloTTS es multilingue (tiene lang). Ver si suena bien en espanol rioplatense.
4. Aura-2-es de Deepgram es especifico de espanol pero MUCHO mas caro
   ($0.03/1k chars = 2727 neuronas). El tier gratis se va en ~3 frases.
5. Telegram manda el audio como OGG/Opus: hay que convertirlo o pasar bytes crudos.

## Conclusion
SI, se puede. Cloudflare Workers AI da oido y voz, gratis, dentro del mismo
Worker. El agente de voz completo queda 100% serverless.
El unico costo: el cerebro por OpenRouter (~$0.044/1000 turnos, centavos).
