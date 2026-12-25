
#!/bin/bash
# JCODE (https://github.com/1jehuang/jcode) — agente de codigo en Rust, para
# "vibecoding" (le pedis en criollo y escribe/edita el codigo).
#
# Instalado en el sandbox: ~/.local/bin/jcode (v1.0.0, MIT, de Y Combinator).
# PROVEEDORES que andan SIN pagar:
#   * nvidia-nim  -> usa NVIDIA_API_KEY (gratis, 40rpm/10k dia). EL QUE ANDA.
#   * ollama      -> local, gratis (ojo: el nombre del modelo necesita el tag).
#   * openrouter  -> pide credito (402 sin saldo).
#
# USO:
#   bash /workspace/tgbot/jcode.sh "crea un script que ordene una lista"
#   bash /workspace/tgbot/jcode.sh -C /workspace/voz "agregale un boton a index.html"
#
# SIN TELEMETRIA (JCODE_NO_TELEMETRY=1). El binario ya esta instalado.
set -u
export PATH="$HOME/.local/bin:$PATH"
export JCODE_NO_TELEMETRY=1
[ -f /workspace/.env.voz ] && set -a && . /workspace/.env.voz && set +a

MODELO="${JCODE_MODEL:-nvidia/nemotron-3.5-bolt-e4b}"
PROV="${JCODE_PROV:-nvidia-nim}"
exec jcode -p "$PROV" --model "$MODEL" "$@"
