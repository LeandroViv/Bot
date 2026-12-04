p = "/workspace/Bot/bot_vibe.py"
s = open(p, encoding="utf-8").read()

# ---- 1) _openrouter_chat: recorrer la lista ----
viejo_chat = '''    if not OPENROUTER_API_KEY:
        return None
    cuerpo = json.dumps({
        "model": OPENROUTER_MODELO,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": OPENROUTER_MAXTOK,
        "stream": False,
    }).encode()
    req = urllib.request.Request(
        f"{OPENROUTER_BASE}/chat/completions", data=cuerpo, method="POST",
        headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}",
                 "Content-Type": "application/json"})
    try:
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=timeout or OPENROUTER_TIMEOUT) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        msg = (d.get("choices") or [{}])[0].get("message") or {}
        texto = (msg.get("content") or "").strip()
        log(f"\u26a1 openrouter: {time.time() - t0:.1f}s -> {texto[:60]!r}")
        return texto or None
    except urllib.error.HTTPError as exc:
        try:
            det = exc.read().decode("utf-8", "replace")[:150]
        except Exception:  # noqa: BLE001
            det = ""
        log(f"\u26a0\ufe0f openrouter HTTP {exc.code}: {det}")
        return None
    except Exception as exc:  # noqa: BLE001
        log(f"\u26a0\ufe0f openrouter fallo ({exc!r})")
        return None'''

nuevo_chat = '''    if not OPENROUTER_API_KEY:
        return None
    for modelo in OPENROUTER_MODELOS:
        cuerpo = json.dumps({
            "model": modelo,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": OPENROUTER_MAXTOK,
            "stream": False,
        }).encode()
        req = urllib.request.Request(
            f"{OPENROUTER_BASE}/chat/completions", data=cuerpo, method="POST",
            headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}",
                     "Content-Type": "application/json"})
        try:
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=timeout or OPENROUTER_TIMEOUT) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
            msg = (d.get("choices") or [{}])[0].get("message") or {}
            texto = (msg.get("content") or "").strip()
            if texto:
                log(f"\u26a1 openrouter [{modelo}]: {time.time() - t0:.1f}s -> {texto[:60]!r}")
                return texto
            log(f"\u26a0\ufe0f openrouter [{modelo}]: respuesta vacia, pruebo el siguiente")
        except urllib.error.HTTPError as exc:
            try:
                det = exc.read().decode("utf-8", "replace")[:150]
            except Exception:  # noqa: BLE001
                det = ""
            log(f"\u26a0\ufe0f openrouter [{modelo}] HTTP {exc.code}: {det}")
        except Exception as exc:  # noqa: BLE001
            log(f"\u26a0\ufe0f openrouter [{modelo}] fallo ({exc!r})")
    return None'''

assert viejo_chat in s, "no encontre el bloque de _openrouter_chat"
s = s.replace(viejo_chat, nuevo_chat, 1)

# ---- 2) _openrouter_stream: recorrer la lista (sin duplicar audio) ----
viejo_str = '''    cuerpo = {
        "model": OPENROUTER_MODELO,
        "messages": [{"role": "user", "content": "\\n".join(partes)}],
        "max_tokens": OPENROUTER_MAXTOK,
        "stream": True,
    }
    req = urllib.request.Request(
        f"{OPENROUTER_BASE}/chat/completions",
        data=json.dumps(cuerpo).encode(), method="POST",
        headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}",
                 "Content-Type": "application/json"})
    trozos_txt = []
    try:
        with urllib.request.urlopen(req, timeout=OPENROUTER_TIMEOUT) as resp:
            for raw in resp:
                linea = raw.decode("utf-8", "replace").strip()
                if not linea.startswith("data: "):
                    continue
                try:
                    ev = json.loads(linea[6:])
                except Exception:
                    continue
                trozos = ev.get("choices") or []
                if not trozos:
                    continue
                delta = (trozos[0].get("delta") or {}).get("content")
                if delta:
                    trozos_txt.append(delta)
                    emit_delta(delta)
    except urllib.error.HTTPError as exc:
        cuerpo_err = ""
        try:
            cuerpo_err = exc.read().decode("utf-8", "replace")[:200]
        except Exception:
            pass
        log(f"\u26a0\ufe0f voz OpenRouter HTTP {exc.code}: {cuerpo_err}")
        return None
    except Exception as exc:
        log(f"\u26a0\ufe0f voz OpenRouter fallo ({exc!r})")
        return None'''

nuevo_str = '''    prompt = "\\n".join(partes)
    trozos_txt = []
    for modelo in OPENROUTER_MODELOS:
        cuerpo = {
            "model": modelo,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": OPENROUTER_MAXTOK,
            "stream": True,
        }
        req = urllib.request.Request(
            f"{OPENROUTER_BASE}/chat/completions",
            data=json.dumps(cuerpo).encode(), method="POST",
            headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}",
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=OPENROUTER_TIMEOUT) as resp:
                for raw in resp:
                    linea = raw.decode("utf-8", "replace").strip()
                    if not linea.startswith("data: "):
                        continue
                    try:
                        ev = json.loads(linea[6:])
                    except Exception:
                        continue
                    trozos = ev.get("choices") or []
                    if not trozos:
                        continue
                    delta = (trozos[0].get("delta") or {}).get("content")
                    if delta:
                        trozos_txt.append(delta)
                        emit_delta(delta)
        except urllib.error.HTTPError as exc:
            cuerpo_err = ""
            try:
                cuerpo_err = exc.read().decode("utf-8", "replace")[:200]
            except Exception:
                pass
            log(f"\u26a0\ufe0f voz OpenRouter [{modelo}] HTTP {exc.code}: {cuerpo_err}")
        except Exception as exc:
            log(f"\u26a0\ufe0f voz OpenRouter [{modelo}] fallo ({exc!r})")
        if trozos_txt:
            break  # ya emitimos audio: no reintentar (se escucharia dos veces)
        log(f"\u26a0\ufe0f voz OpenRouter: {modelo} no respondio, pruebo el siguiente")'''

assert viejo_str in s, "no encontre el bloque de _openrouter_stream"
s = s.replace(viejo_str, nuevo_str, 1)

open(p, "w", encoding="utf-8").write(s)
print("fallback aplicado en las 2 funciones")
