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

# MODELO/PROVEEDOR: por defecto NVIDIA NIM (gratis, ya anda). Para OpenRouter hay
# que pasar SIEMPRE un modelo ':free' -> si no, jcode usa claude-opus (PAGO) y da
# 402 aunque tengas saldo 0. Ej: JCODE_PROV=openrouter
#     JCODE_MODEL=nvidia/nemotron-3.5-super-vl:free
MODELO="${JCODE_MODEL:-nvidia/nemotron-3.5-bolt-e4b}"
PROV="${JCODE_PROV:-nvidia-nim}"
# TRAMPA: con OpenRouter, si el modelo NO termina en ':free', es PAGO -> 402.
if [ "$PROV" = "openrouter" ]; then
  case "$MODELO" in
    *:free) ;;
    *) MODELO="${JCODE_OR_FREE:-nvidia/nemotron-3.5-super-vl:free}"
       echo "(openrouter: uso el modelo GRATIS $MODELO; para otro, pasá --model X:free)" >&2 ;;
  esac
fi
exec jcode -p "$PROV" --model "$MODELO" "$@"
