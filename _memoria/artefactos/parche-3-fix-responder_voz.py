p = "/workspace/Bot/bot_vibe.py"
s = open(p, encoding="utf-8").read()

viejo = '''    if VOZ_LLM == "openhands":
        resp = _responder_voz_oh(texto)
        if resp is not None:
            return resp
        log("\u26a0\ufe0f voz: OpenHands no respondi\u00f3, sigo con Ollama local")
    _, respuesta = correr_agente(_CHAT_VOZ, texto, lambda ev: None,
                                 historial=_HIST_VOZ, sistema=SISTEMA_VOZ,
                                 modelo=VOZ_MODELO, num_predict=VOZ_NPRED,
                                 max_historial=VOZ_HIST)
    return _limpiar_para_voz(respuesta)'''

nuevo = '''    # Camino sin streaming (lo usa /voz/texto): OpenRouter primero, con la
    # misma lista de modelos que el streaming. Antes, con VOZ_LLM=openrouter,
    # caia directo a Ollama y el modelo free nunca se usaba.
    if VOZ_LLM == "openrouter" and OPENROUTER_API_KEY:
        resp = _responder_voz_oh(texto)
        if resp is not None:
            return resp
        log("\u26a0\ufe0f voz: OpenRouter no respondi\u00f3, sigo con Ollama local")
    elif VOZ_LLM == "openhands":
        resp = _responder_voz_oh(texto)
        if resp is not None:
            return resp
        log("\u26a0\ufe0f voz: OpenHands no respondi\u00f3, sigo con Ollama local")
    _, respuesta = correr_agente(_CHAT_VOZ, texto, lambda ev: None,
                                 historial=_HIST_VOZ, sistema=SISTEMA_VOZ,
                                 modelo=VOZ_MODELO, num_predict=VOZ_NPRED,
                                 max_historial=VOZ_HIST)
    return _limpiar_para_voz(respuesta)'''

assert viejo in s, "no encontre el bloque en _responder_voz"
s = s.replace(viejo, nuevo, 1)
open(p, "w", encoding="utf-8").write(s)
print("_responder_voz: ahora usa OpenRouter cuando VOZ_LLM=openrouter")
