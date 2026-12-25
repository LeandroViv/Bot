#!/usr/bin/env python3
"""Baja las charlas de OpenHands Cloud a disco, en texto legible.

Por que existe: los sandboxes se reciclan y con ellos se va /workspace, pero
las trayectorias de las conversaciones quedan guardadas en la nube. Este
script las pide por la API (no depende de que el sandbox siga vivo) y arma:

    charlas/<id>/crudo/*.json   eventos tal cual vienen (por pagina)
    charlas/<id>/charla.md      transcripcion legible
    charlas/<id>/meta.json      titulo, fecha, sandbox, costo

Uso:
    python3 tools/traer_charlas.py                # todas
    python3 tools/traer_charlas.py <id> [...]     # solo esas
    python3 tools/traer_charlas.py --solo-faltantes

Necesita OPENHANDS_API_KEY en el entorno.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = "https://app.all-hands.dev"
ORG = "ea799285-9214-402d-8578-0e3ebad5636b"
AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALIDA = os.path.join(AQUI, "charlas")
TOKEN = os.environ.get("OPENHANDS_API_KEY", "")


def api(url, intentos=4):
    for n in range(intentos):
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {TOKEN}"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and n < intentos - 1:
                time.sleep(2 * (n + 1))
                continue
            raise
    raise RuntimeError("sin respuesta")


def lista_charlas():
    charlas, pagina = [], 1
    while True:
        d = api(f"{BASE}/api/organizations/{ORG}/conversations?limit=100&page={pagina}")
        charlas += d["items"]
        if pagina >= d["total_pages"]:
            return charlas
        pagina += 1


def eventos(cid):
    """Todos los eventos, en orden.

    `page_id` es un DESPLAZAMIENTO, no un numero de pagina: con limit=100 los
    page_id van 1, 101, 201... Como el total se sabe de antemano, se piden
    todas las tandas en paralelo (una charla grande son 200+ pedidos).
    """
    total = api(f"{BASE}/api/v1/conversation/{cid}/events/count")
    total = total if isinstance(total, int) else total.get("count", 0)
    saltos = list(range(1, total + 1, 100)) or [1]

    def traer(salto):
        return api(
            f"{BASE}/api/v1/conversation/{cid}/events/search"
            f"?limit=100&page_id={salto}&sort_order=TIMESTAMP"
        )["items"]

    with ThreadPoolExecutor(max_workers=6) as pool:
        tandas = list(pool.map(traer, saltos))
    salida = [e for tanda in tandas for e in tanda]
    salida.sort(key=lambda e: e.get("timestamp") or "")
    return salida


def texto(bloques):
    if not bloques:
        return ""
    if isinstance(bloques, str):
        return bloques
    partes = []
    for b in bloques:
        if isinstance(b, str):
            partes.append(b)
        elif isinstance(b, dict):
            partes.append(b.get("text") or b.get("image_url") or "")
    return "".join(partes)


def render(cid, evs):
    lineas = [f"# Charla {cid}", ""]
    for e in evs:
        k = e.get("kind", "")
        ts = (e.get("timestamp") or "")[:19].replace("T", " ")
        if k == "MessageEvent":
            m = e.get("llm_message") or {}
            rol = m.get("role") or e.get("source")
            cuerpo = texto(m.get("content")).strip()
            if not cuerpo:
                continue
            lineas += [f"## {rol} · {ts}", "", cuerpo, ""]
        elif k == "ActionEvent":
            a = e.get("action") or {}
            nombre = e.get("tool_name") or a.get("kind", "accion")
            razon = (e.get("reasoning_content") or "").strip()
            detalle = a.get("command") or a.get("path") or json.dumps(a, ensure_ascii=False)
            if len(detalle) > 2000:
                detalle = detalle[:2000] + " […]"
            lineas += [f"### {nombre} · {ts}", ""]
            if razon:
                lineas += [f"> {razon}", ""]
            lineas += ["```", detalle, "```", ""]
        elif k == "ObservationEvent":
            obs = e.get("observation") or {}
            cuerpo = texto(obs.get("content")).strip()
            if len(cuerpo) > 4000:
                cuerpo = cuerpo[:4000] + "\n[…]"
            lineas += [f"#### salida · {e.get('tool_name', '')} · {ts}", "", "```", cuerpo, "```", ""]
        elif k == "AgentErrorEvent":
            lineas += [f"#### ERROR · {ts}", "", "```", str(e.get("error", ""))[:2000], "```", ""]
        elif k in ("CondensationSummaryEvent", "Condensation"):
            cuerpo = texto(e.get("summary") or e.get("value") or "")
            if cuerpo:
                lineas += [f"#### resumen de contexto · {ts}", "", cuerpo, ""]
    return "\n".join(lineas)


def bajar(c):
    cid = c["id"].replace("-", "")
    destino = os.path.join(SALIDA, cid)
    os.makedirs(os.path.join(destino, "crudo"), exist_ok=True)
    evs = eventos(cid)
    with open(os.path.join(destino, "crudo", "eventos.json"), "w", encoding="utf-8") as f:
        json.dump(evs, f, ensure_ascii=False)
    meta = {k: c.get(k) for k in ("id", "title", "created_at", "updated_at", "sandbox_id",
                                  "sandbox_status", "execution_status", "accumulated_cost")}
    meta["eventos"] = len(evs)
    with open(os.path.join(destino, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    with open(os.path.join(destino, "charla.md"), "w", encoding="utf-8") as f:
        f.write(render(cid, evs))
    return len(evs)


def main(argv):
    if not TOKEN:
        sys.exit("falta OPENHANDS_API_KEY")
    todas = lista_charlas()
    pedidas = [a for a in argv if not a.startswith("-")]
    if pedidas:
        quiero = {p.replace("-", "") for p in pedidas}
        todas = [c for c in todas if c["id"].replace("-", "") in quiero]
    elif "--solo-faltantes" in argv:
        todas = [c for c in todas
                 if not os.path.exists(os.path.join(SALIDA, c["id"].replace("-", ""), "charla.md"))]
    os.makedirs(SALIDA, exist_ok=True)
    for i, c in enumerate(todas, 1):
        cid = c["id"].replace("-", "")
        print(f"[{i}/{len(todas)}] {cid} {(c.get('title') or '')[:50]}", flush=True)
        try:
            n = bajar(c)
            print(f"    {n} eventos", flush=True)
        except Exception as e:
            print(f"    FALLO: {e}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
