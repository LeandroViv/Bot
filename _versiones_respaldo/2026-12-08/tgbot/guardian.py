
"""GUARDIAN DE SECRETOS: antes de pushear, que los goldfish CUIDEN el repo.

IDEA: el proyecto se respalda en un repo PUBLICO (LeandroViv/Bot). Un token que se
cuele ahi = token filtrado. Este modulo ESCANEA los archivos por SECRETOS (tokens
de Telegram, keys de NVIDIA/OpenRouter/OpenAI, claves privadas, etc.) y usa los
GOLDFISH (+ jcode) para VERIFICAR si es un secreto REAL o un FALSO POSITIVO
(ej: "your-key-here", "<KEY-BORRADA>", un ejemplo en un README).

USO:
    python3 guardian.py [ruta]     # escanea (default /workspace)
Devuelve: {"hallazgos":[{archivo,linea,tipo,trozo}], "limpio":bool, "veredicto":"..."}
"""
import json
import os
import re
import sys

sys.path.insert(0, "/workspace/tgbot")

# PATRONES de secretos comunes (lo que NUNCA debe ir a un repo publico).
PATRONES = [
    ("telegram", re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_-]{30,}\b")),
    ("nvidia", re.compile(r"\bnvapi-[A-Za-z0-9_-]{20,}\b")),
    ("openrouter", re.compile(r"\bsk-or-v1-[A-Za-z0-9]{20,}\b")),
    ("openai", re.compile(r"\bsk-[A-Za-z0-9]{32,}\b")),
    ("anthropic", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("github", re.compile(r"\b(ghp|gho|ghu|ghs)_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{30,}\b")),
    ("aws", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("google", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("clave_privada", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("bearer", re.compile(r"Bearer\s+[A-Za-z0-9._-]{30,}")),
]
# RUTAS que NO se escanean (basura, cache, binarios).
EXCLUIR = (".git", "__pycache__", "node_modules", "ollama2", ".pyc", ".onnx",
           ".wav", ".mp3", ".ogg", ".png", ".so", "site-packages")


def _es_texto(p):
    return not any(p.endswith(x) or x in p for x in EXCLUIR)


def escanear(raiz="/workspace", maxn=200):
    """Escanea los archivos y devuelve los CANDIDATOS a secreto (sin verificar)."""
    out = []
    for dp, dn, fn in os.walk(raiz):
        dn[:] = [d for d in dn if not any(x in d for x in EXCLUIR)]
        for f in fn:
            p = os.path.join(dp, f)
            if not _es_texto(p):
                continue
            try:
                if os.path.getsize(p) > 2_000_000:
                    continue
                txt = open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            for ln, linea in enumerate(txt.splitlines(), 1):
                for tipo, pat in PATRONES:
                    m = pat.search(linea)
                    if m:
                        out.append({"archivo": p.replace(raiz, "").lstrip("/"),
                                    "linea": ln, "tipo": tipo,
                                    "trozo": m.group(0)[:20] + "..."})
                        if len(out) >= maxn:
                            return out
    return out


def _verificar_goldfish(hallazgos):
    """Los GOLDFISH revisan si cada hallazgo es un secreto REAL o un falso positivo.

    Un token real hay que ROTARLO y borrarlo. Un falso positivo (ej: "your-key-here"
    o "<KEY-BORRADA>" en un doc) se ignora. Asi no llena el repo de ruido.
    """
    if not hallazgos:
        return hallazgos, ""
    try:
        import egm as _eg
        lineas = "\n".join(f"{i+1}. [{h['archivo']}:{h['linea']}] tipo={h['tipo']} "
                           f"valor~{h['trozo']}" for i, h in enumerate(hallazgos[:12]))
        r = _eg._llm(
            "Sos un AUDITOR DE SEGURIDAD. Te doy CANDIDATOS a secreto hallados en un "
            "repo. Para CADA uno decí si es un SECRETO REAL (hay que rotarlo/borrarlo) "
            "o un FALSO POSITIVO (placeholder tipo 'your-key-here', '<KEY-BORRADA>', "
            "un ejemplo en un README). Responde SOLO un JSON: "
            '[{"n":1,"real":true|false,"por":"1 linea"}]',
            lineas, max_tokens=500)
        m = re.search(r"\[.*\]", r or "", re.S)
        if m:
            for v in json.loads(re.sub(r",\s*([}\]])", r"\1", m.group(0))):
                i = int(v.get("n", 0)) - 1
                if 0 <= i < len(hallazgos):
                    hallazgos[i]["real"] = bool(v.get("real"))
                    hallazgos[i]["por"] = str(v.get("por", ""))[:120]
        return hallazgos, (r or "")[:400]
    except Exception as exc:  # noqa: BLE001
        return hallazgos, f"(no pude verificar con goldfish: {exc!r})"


def revisar(raiz="/workspace"):
    """Escanea + VERIFICA con goldfish. Devuelve el veredicto."""
    hs = escanear(raiz)
    if not hs:
        return {"hallazgos": [], "limpio": True,
                "veredicto": "LIMPIO: no encontre secretos. Podes pushear tranquilo."}
    hs, _ = _verificar_goldfish(hs)
    reales = [h for h in hs if h.get("real", True)]   # si no verifico, asumo real
    limpio = len(reales) == 0
    if limpio:
        v = (f"LIMPIO: {len(hs)} candidato(s) y TODOS son falsos positivos "
             "(placeholders/ejemplos). Podes pushear.")
    else:
        v = (f"OJO: {len(reales)} SECRETO(S) REAL(ES) en el repo. NO pushees: "
             "rota el token y borralo del archivo.")
    return {"hallazgos": hs, "reales": reales, "limpio": limpio, "veredicto": v}


def render(r):
    if not r:
        return "No pude revisar."
    out = ["\U0001F6E1 GUARDIAN DE SECRETOS", r["veredicto"]]
    for h in r.get("hallazgos", [])[:15]:
        est = "REAL" if h.get("real", True) else "falso positivo"
        out.append(f"- [{est}] {h['archivo']}:{h['linea']} ({h['tipo']}) {h.get('por','')[:70]}")
    return "\n".join(out)


if __name__ == "__main__":
    raiz = sys.argv[1] if len(sys.argv) > 1 else "/workspace"
    print(render(revisar(raiz)))
