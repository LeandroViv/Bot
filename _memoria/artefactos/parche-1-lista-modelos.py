p = "/workspace/Bot/bot_vibe.py"
s = open(p, encoding="utf-8").read()

# 1) lista de modelos con fallback (en vez de uno solo)
viejo = 'OPENROUTER_MODELO = os.environ.get("OPENROUTER_MODELO", "deepseek/deepseek-v4.1-flash")'
nuevo = (
    '# Modelos de OpenRouter, en orden. El primero que responda gana.\n'
    '# Los ":free" (nemotron) no cuestan nada; deepseek quedo de ultimo por si\n'
    '# algun dia se cargan creditos. Se puede forzar con OPENROUTER_MODELO.\n'
    '_OR_MODELOS_ENV = os.environ.get("OPENROUTER_MODELOS") or ""\n'
    'OPENROUTER_MODELOS = [m.strip() for m in _OR_MODELOS_ENV.split(",") if m.strip()] or [\n'
    '    "nvidia/nemotron-3-ultra-550b-a55b:free",\n'
    '    "nvidia/nemotron-3.5-super-vl:free",\n'
    '    "deepseek/deepseek-v4.1-flash",\n'
    ']\n'
    '# Compatibilidad: el nombre viejo apunta al primero de la lista.\n'
    'OPENROUTER_MODELO = os.environ.get("OPENROUTER_MODELO") or OPENROUTER_MODELOS[0]'
)
assert viejo in s, "no encontre OPENROUTER_MODELO"
s = s.replace(viejo, nuevo, 1)
open(p, "w", encoding="utf-8").write(s)
print("lista de modelos agregada")
