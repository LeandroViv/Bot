# ESTADO 26/11 — lo que anda y lo que NO

## URLs
- Agenda: https://work-1-cggskukbpfpfmajs.prod-runtime.all-hands.dev/
- Voz/radio: https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/
- La vieja (aswrhciktrzuaris) MURIO. Si algo apunta ahi, no anda.

## ANDA (verificado con curl)
- Cerebro NVIDIA nemotron-bolt (key en ~/.config/vera/nvidia.env)
- Voz edge-tts (cresta 6.21, no robotica)
- Eco 99.78% (900 casos)
- Radio en vivo Icecast (30 s de audio real)
- Agenda con OpenHands (agente.py -> conv 6f6aec25)
- Goldfish/paneles/arbol
- Silencio / reanudar / reiniciar

## NO CONFIRMADO
- TEMAS puntuales por RiPlay. Ultimo fix (comillas) SIN PROBAR.

## RiPlay
- paquete: it.fast4x.riplay
- comando: am start -a android.intent.action.VIEW -d "https://music.youtube.com/watch?v=<id>"
- SIN -p, SIN force-stop (eso lo rompia)
- El script se sirve en /termux_musica2.sh (v2026-11-26-riplay15)

## Arrancar
bash /tmp/arrancar_voz_v3.sh    # o reinstalar/arrancar_voz_v3.sh
