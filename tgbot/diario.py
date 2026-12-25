"""DIARIO COMPARTIDO: lo que pasa por la voz, el bot y la agenda.

Una sola libreta para todos: el agente de voz anota lo que se habló, el bot de
Telegram lo mismo, y la agenda guarda sus respuestas. El cerebro lee las
últimas entradas como contexto, así no repite ni se contradice.

Vive en el servidor de agenda (WORK-1, :12000) -> `agenda/diario.jsonl`.
Si la agenda no contesta, se cae a un archivo local del tgbot (no se pierde).
"""
import json
import os
import urllib.parse
import urllib.request

AGENDA = os.environ.get("AGENDA_URL", "http://127.0.0.1:12000")
LOCAL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memoria", "diario.jsonl")


def _post(datos, timeout=6):
    cuerpo = json.dumps(datos).encode()
    req = urllib.request.Request(AGENDA + "/api/diario", data=cuerpo,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def _get(limite=20, timeout=6):
    url = "%s/api/diario?limite=%d" % (AGENDA, int(limite))
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.load(resp)


def anotar(quien, texto, tipo="charla"):
    """Agrega una línea al diario. Nunca levanta excepción."""
    texto = (texto or "").strip()
    if not texto:
        return None
    try:
        return _post({"quien": quien, "texto": texto[:2000], "tipo": tipo})
    except Exception:  # noqa: BLE001
        fila = {"cuando": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
                "quien": quien, "tipo": tipo, "texto": texto[:2000]}
        try:
            os.makedirs(os.path.dirname(LOCAL), exist_ok=True)
            with open(LOCAL, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
        except OSError:
            pass
        return fila


def ultimas(limite=10):
    """Ultimas entradas del diario (de la agenda o del archivo local)."""
    try:
        return _get(limite).get("entradas") or []
    except Exception:  # noqa: BLE001
        filas = []
        try:
            with open(LOCAL, encoding="utf-8") as fh:
                for linea in fh:
                    linea = linea.strip()
                    if linea:
                        try:
                            filas.append(json.loads(linea))
                        except ValueError:
                            pass
        except OSError:
            pass
        return filas[-int(limite):]


def contexto(limite=8, para=None):
    """Texto listo para meter en el prompt: qué se habló hace poco."""
    filas = ultimas(limite)
    if not filas:
        return ""
    lineas = []
    for f in filas:
        quien = f.get("quien") or "?"
        if para and quien == para:
            quien = "vos"
        lineas.append("%s: %s" % (quien, (f.get("texto") or "")[:300]))
    return "DIARIO (ultimas conversaciones, compartido con el bot y la agenda):\n" + "\n".join(lineas)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        print(anotar("cli", " ".join(sys.argv[1:])))
    print(contexto())
