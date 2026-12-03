
"""El bot DECIDE si te llama (sin horario fijo).

Cada tanto el bot se pregunta: "¿vale la pena llamar ahora?". El modelo mira el
contexto (hora, agenda, si llamo hace poco) y decide SI/NO y que decir.
Si dice que si, te llama con el ring.

Uso:
  python3 decidir.py            # decide una vez (y llama si corresponde)
  python3 decidir.py --loop 15  # decide cada 15 min (vive en 2do plano)
"""
import argparse, json, os, sys, time, urllib.request

sys.path.insert(0, "/workspace/tgbot")
import llamar as L

KEY = os.environ.get("NVIDIA_API_KEY", "").strip()
if not KEY and os.path.isfile("/workspace/.env.voz"):
    for ln in open("/workspace/.env.voz"):
        if ln.startswith("NVIDIA_API_KEY="):
            KEY = ln.split("=", 1)[1].strip().strip('"')
NV_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
NV_MODELO = "google/gemma-4-31b-it"
ULTIMO = "/workspace/tgbot/ultima_llamada.txt"


def _contexto():
    import datetime as dt
    ahora = dt.datetime.now()
    dias = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
    partes = [f"Ahora es {dias[ahora.weekday()]} {ahora.day}/{ahora.month} "
              f"a las {ahora.hour}:{ahora.minute:02d}."]
    # hace cuanto que no llama
    try:
        ult = float(open(ULTIMO).read().strip())
        mins = int((time.time() - ult) / 60)
        partes.append(f"La ultima llamada fue hace {mins} minutos.")
    except (OSError, ValueError):
        partes.append("Nunca lo llamo antes.")
    # agenda
    try:
        evs = json.load(open("/workspace/agenda/eventos.json", encoding="utf-8"))
        hoy = ahora.strftime("%Y-%m-%d")
        prox = [e for e in evs if e.get("fecha") == hoy and not e.get("hecho")]
        if prox:
            partes.append("Eventos de hoy: " + "; ".join(
                f"{e.get('hora')} {e.get('titulo')}" for e in prox[:3]) + ".")
    except (OSError, ValueError):
        pass
    return " ".join(partes)


def decidir():
    """Devuelve (llamar: bool, motivo: str)."""
    sistema = (
        "Sos el criterio de un asistente que puede LLAMAR a su usuario por voz. "
        "Decidi si conviene llamarlo AHORA. No lo llames de madrugada (23-8) salvo "
        "algo urgente. No lo llames si llamaste hace menos de 60 minutos. Si hay un "
        "evento de hoy cerca, SI conviene. Si no hay motivo, NO. "
        "Responde SOLO un JSON: {\"llamar\": true/false, \"motivo\": \"...\"}"
    )
    body = {"model": NV_MODELO, "messages": [
        {"role": "system", "content": sistema},
        {"role": "user", "content": _contexto()}],
        "max_tokens": 120, "temperature": 0.4}
    try:
        req = urllib.request.Request(NV_URL, data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"})
        with urllib.request.urlopen(req, timeout=40) as r:
            txt = json.loads(r.read().decode())["choices"][0]["message"]["content"] or ""
        txt = txt.strip().strip("`").replace("json", "", 1).strip()
        d = json.loads(txt)
        return bool(d.get("llamar")), str(d.get("motivo", ""))
    except Exception as exc:  # noqa: BLE001
        print(f"  [decidir] fallo: {exc!r}")
        return False, "no pude decidir"


def marcar():
    try:
        open(ULTIMO, "w").write(str(time.time()))
    except OSError:
        pass


def una_vez():
    llamar_si, motivo = decidir()
    print(f"decidi: llamar={llamar_si} | {motivo}")
    if llamar_si:
        L.llamar()
        marcar()
    return llamar_si


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", type=int, help="decide cada N minutos")
    a = ap.parse_args()
    if a.loop:
        print(f"decidiendo cada {a.loop} min")
        while True:
            una_vez()
            time.sleep(a.loop * 60)
    else:
        una_vez()


if __name__ == "__main__":
    main()
