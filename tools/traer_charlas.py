#!/usr/bin/env python3
"""Archiva las charlas de OpenHands a disco, sin borrar nada.

POR QUE EXISTE: los sandboxes se reciclan y con ellos se va /workspace, pero las
trayectorias de las conversaciones quedan en la nube. Esto las baja a disco para
no depender de la nube (y para poder leerlas si el sandbox se pierde).

NUNCA BORRA: no poda, no recorta, no sobrescribe lo que ya bajo.

MEMORIA (importante): una charla grande tiene ~31.000 eventos y pesa ~2,4 GB si
se carga entera en RAM. Eso TUMBABA el sandbox (se reiniciaba solo a mitad de la
descarga). Por eso ahora:
  * se pide de a UNA pagina (100 eventos),
  * cada pagina se escribe al crudo y se convierte a markdown EN EL MOMENTO,
  * y se suelta: nunca hay mas de una pagina en memoria.

Salida:
    charlas/<id>/charla.md          transcripcion legible (se agrega por pagina)
    charlas/<id>/crudo/NNNNN.json   eventos tal cual vinieron, por pagina
    charlas/<id>/meta.json          titulo, fecha, sandbox, cantidad de eventos

Uso:
    python3 tools/traer_charlas.py                 # todas las que falten
    python3 tools/traer_charlas.py <id> [<id>...]  # solo esas
    python3 tools/traer_charlas.py --todas         # rehace tambien las bajadas
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = "https://app.all-hands.dev"
ORG = "ea799285-9214-402d-8578-0e3ebad5636b"
AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALIDA = os.path.join(AQUI, "charlas")
TOKEN = os.environ.get("OPENHANDS_API_KEY", "").strip()
PAGINA = 100
# El crudo (eventos tal cual) pesa ~1000x mas que el markdown: la charla mas
# grande son 2 GB de JSON y 2,9 MB de markdown. Por defecto NO se guarda; el
# markdown tiene todo lo que hace falta para leerla. Con --crudo se guarda.
CRUDO = "--crudo" in sys.argv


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
        if pagina >= d.get("total_pages", 1):
            return charlas
        pagina += 1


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


def recortar(s, tope):
    s = s or ""
    return s if len(s) <= tope else s[:tope] + "\n[…]"


def render(evs):
    """Markdown de UNA pagina de eventos."""
    lineas = []
    for e in evs:
        k = e.get("kind", "")
        ts = (e.get("timestamp") or "")[:19].replace("T", " ")
        if k == "MessageEvent":
            m = e.get("llm_message") or {}
            cuerpo = texto(m.get("content")).strip()
            if cuerpo:
                lineas += [f"## {m.get('role') or e.get('source')} · {ts}", "", cuerpo, ""]
        elif k == "ActionEvent":
            a = e.get("action") or {}
            nombre = e.get("tool_name") or a.get("kind", "accion")
            razon = (e.get("reasoning_content") or "").strip()
            detalle = a.get("command") or a.get("path") or json.dumps(a, ensure_ascii=False)
            lineas += [f"### {nombre} · {ts}", ""]
            if razon:
                lineas += [f"> {recortar(razon, 1500)}", ""]
            lineas += ["```", recortar(detalle, 2000), "```", ""]
        elif k == "ObservationEvent":
            obs = e.get("observation") or {}
            cuerpo = texto(obs.get("content")).strip()
            lineas += [f"#### salida · {e.get('tool_name', '')} · {ts}", "",
                       "```", recortar(cuerpo, 4000), "```", ""]
        elif k == "AgentErrorEvent":
            lineas += [f"#### ERROR · {ts}", "", "```", recortar(str(e.get("error", "")), 2000), "```", ""]
        elif k in ("CondensationSummaryEvent", "Condensation"):
            cuerpo = texto(e.get("summary") or e.get("value") or "")
            if cuerpo:
                lineas += [f"#### resumen de contexto · {ts}", "", cuerpo, ""]
    return "\n".join(lineas)


def bajar(c):
    cid = c["id"].replace("-", "")
    destino = os.path.join(SALIDA, cid)
    crudo = os.path.join(destino, "crudo")
    os.makedirs(destino, exist_ok=True)
    if CRUDO:
        os.makedirs(crudo, exist_ok=True)

    total = api(f"{BASE}/api/v1/conversation/{cid}/events/count")
    total = total if isinstance(total, int) else total.get("count", 0)

    md = os.path.join(destino, "charla.md")
    with open(md, "w", encoding="utf-8") as salida:
        salida.write(f"# Charla {cid}\n\n")
        salida.write(f"{c.get('title') or ''}\n\n")
        salida.write(f"eventos: {total}\n\n")
        salto = 1
        n = 0
        while salto <= total:
            d = api(f"{BASE}/api/v1/conversation/{cid}/events/search"
                    f"?limit={PAGINA}&page_id={salto}&sort_order=TIMESTAMP")
            evs = d.get("items") or []
            if not evs:
                break
            n += 1
            if CRUDO:
                with open(os.path.join(crudo, f"{salto:06d}.json"), "w", encoding="utf-8") as f:
                    json.dump(evs, f, ensure_ascii=False)
            salida.write(render(evs))
            salida.flush()
            del evs, d          # se suelta la pagina: nunca hay dos en memoria
            salto += PAGINA
            if n % 20 == 0:
                print(f"    {salto - 1}/{total}", flush=True)

    meta = {k: c.get(k) for k in ("id", "title", "created_at", "updated_at",
                                  "sandbox_id", "sandbox_status", "execution_status")}
    meta["eventos"] = total
    with open(os.path.join(destino, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    return total


def main(argv):
    if not TOKEN:
        sys.exit("falta OPENHANDS_API_KEY")
    todas = lista_charlas()
    pedidas = [a for a in argv if not a.startswith("-")]
    if pedidas:
        quiero = {p.replace("-", "") for p in pedidas}
        todas = [c for c in todas if c["id"].replace("-", "") in quiero]
    elif "--todas" not in argv:
        todas = [c for c in todas
                 if not os.path.exists(os.path.join(SALIDA, c["id"].replace("-", ""), "meta.json"))]
    os.makedirs(SALIDA, exist_ok=True)
    print(f"a bajar: {len(todas)}", flush=True)
    for i, c in enumerate(todas, 1):
        cid = c["id"].replace("-", "")
        print(f"[{i}/{len(todas)}] {cid} {(c.get('title') or '')[:45]}", flush=True)
        try:
            print(f"    {bajar(c)} eventos", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"    FALLO: {e}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
