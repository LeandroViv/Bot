# MEMORY — datos del bot de voz de Leandro

Los documentos de conducta/harness (CONSTITUCION.md, CONDUCTA.md, CONTINUAR.md,
RELATO.md) salieron de la raiz el 27/12: quedaron en
`_versiones_respaldo/harness-20261227/`. No se inyectan mas.

## Documentos que SI valen
- **RADIO.md** — radio/playlist (unico bloque con reglas propias)
- **GUIA.md** — RiPlay + Music Assistant
- **AGENTS.md** — datos tecnicos del proyecto

## Lo minimo
- Proyecto vivo: `/workspace/project/46f8fa06c9da45968718351458471c11`
  (symlinks `/workspace/voz`, `/workspace/agenda`, `/workspace/tgbot`).
- Puertos: 12000 = work-1 (agenda/Caddy), 12001 = work-2 (voz), 12010 = agenda
  interna, 11434 = Ollama, 60000 = agent server.
- Levantar: `bash arrancar.sh`. Verificar: `curl 127.0.0.1:12001/salud`.
- Detalle tecnico completo: `.openhands/memory/MEMORY.md`.

## NO BORRAR (01/01)
- `_versiones_respaldo/harness-20261227/` SE MANTIENE. Leandro: *"eso lo quiero mantener"*.
  Son los .md y modulos del harness viejo (CONSTITUCION, CONDUCTA, CONTINUAR, RELATO,
  politica.py, conducta.py, agente_general/cerebro_llm/servidor viejos). No se inyectan
  al prompt, pero NO se borran.

## COMANDOS DE VOZ (02/01)
- Prueba: `python3 tests/test_comandos_voz.py` (sin celular y sin modelo).
  Cubre acciones del celu, cadenas de pasos, confirmacion, silencio/pausa/volumen,
  mapa y el orden del stream: los comandos NO le llegan al agente.
- Bug arreglado: `_celu_pedido` tiraba `UnboundLocalError` con una confirmacion
  pendiente -> todo comando caia al modelo ("no tengo manos"). Ahora el pendiente
  solo come respuestas cortas (si/no) y cualquier otro pedido sigue su camino.
- `pensar_stream` (la PWA/APK) corria el AGENTE antes que `_comando_directo`:
  "abri Ajustes y activa el modo avion" lo contestaba el LLM. Ahora los comandos van
  primero, despues de navegar/transporte/mapa.
