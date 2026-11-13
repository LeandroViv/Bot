# CEREBRO LOCAL CON OLLAMA (sin topes)

Estado: APLICADO (2026-11-08). El servidor de voz usa Ollama local primero.

## Por que
Nemotron (OpenRouter) es gratis pero tiene TOPE: 50 pedidos/dia. Ollama local
NO TIENE TOPES: corre en la CPU propia, nadie cuenta los pedidos.

## La clave: think:false
qwen3 es de RAZONAMIENTO: gasta tokens pensando antes de contestar.
Medido: 8.6s normal vs 0.5s con think:false. 17x mas rapido.
Por eso el servidor manda "think": False en la llamada a Ollama.

## Modelos probados (sandbox: 4 cores, SIN GPU)
| Modelo | Velocidad | Calidad |
|---|---|---|
| qwen3:1.7b (pensando) | 8.6s | buena |
| qwen3:1.7b (think:false) | 0.5-1.5s | FLOJA (se equivoca, neutro) |
| llama3.2:3b | 2.3-3.4s | buena (rioplatense, coherente) |
Elegido: llama3.2:3b.

## Arquitectura del cerebro
1. Ollama local (llama3.2:3b) -> primero, sin topes
2. OpenRouter (nemotron) -> respaldo si Ollama falla

## Instalacion
- Binario: /workspace/ollama2/bin/ollama
- Modelos: /workspace/ollama2/models
- Servir: OLLAMA_MODELS=/workspace/ollama2/models ./bin/ollama serve
- El reciclado se lleva el PROCESO, no los archivos.

## Trampa de la descarga
El .tgz de ollama.com da 404. Usar:
https://github.com/ollama/ollama/releases/download/v0.40.15/ollama-linux-amd64.tar.zst
1.5 GB, formato zstd (pip install zstandard; no hay binario zstd en el sistema).

## Medido en /texto
- "che como va" 2.3s | "que me recomendas para cenar" 2.9s | chiste 3.5s
- La cuota de OpenRouter NO subio: confirma que usa Ollama.
