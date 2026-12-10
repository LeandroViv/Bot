#!/usr/bin/env python3
"""GUARDIAN EXTERNO de Vera: revive el stack SIN crear sandboxes.

Corre en GitHub Actions (infra de GitHub), NO adentro del sandbox y NO como
Automation de OpenHands. Eso importa:

  * Un proceso de adentro muere con el sandbox, asi que no puede revivirlo.
  * El servicio de Automations **crea un sandbox por corrida** (y hay tope de
    20/dia; las automatizaciones viejas de este repo quedaron SKIPPED por eso).
    Un guardian que corre cada 5 min gastaria 288 sandboxes por dia.

Este script solo HABLA con sandboxes que ya existen. Nunca llama a los
endpoints de creacion (`/api/v1/sandboxes` POST, `/api/v1/app-conversations`).
Si sobra algun sandbox (pausado o huerfano), lo DESTRUYE.

Que hace en cada vuelta:
  1. toma OPENHANDS_API_KEY del entorno (secret de GitHub Actions).
  2. busca el sandbox de Vera. Prioridad: SANDBOX_ID fijo, despues el de la
     conversacion, despues el de la rama de respaldo, y al final busca por
     imagen `agent-server` + nombre del proyecto.
  3. si esta PAUSED -> `resume` y espera. Nunca lo crea.
  4. corre `guardia_rapida.sh` por bash en el agent-server (HTTP directo, sin
     LLM): eso levanta lo que falte y rearma el latido.
  5. deja la `session_api_key` FRESCA en `agenda/agente.key` (cambia en cada
     reciclado; si queda vieja, el agente contesta 401 y la charla se muda).
  6. DESTRUYE los sandboxes sobrantes (pausados, MISSING, o de otra rama).
  7. verifica /salud desde AFUERA y deja constancia.
"""
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

PROYECTO = "/workspace/project/46f8fa06c9da45968718351458471c11"
# 150 -> 300 (10/12). MEDIDO: el run 48447715181 se encontro el sandbox en
# STARTING, hizo `resume -> 200`, espero y a los 150 s seguia sin levantar;
# `guardia_rapida.sh` corrio igual y devolvio voz 502. El arranque completo
# (pip installs + ollama + servidores) puede pasar de 5 min. Con 300 s hay
# margen para el caso normal; si igual no llega, la proxima corrida de la
# cadena (10 min) lo agarra.
MAX_ESPERA = 300  # segundos esperando que el sandbox pase a RUNNING
LOG = []


def log(msg):
    line = f"  {msg}"
    LOG.append(line)
    print(line, flush=True)


def http_json(url, method="GET", payload=None, headers=None, timeout=30):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            return resp.status, (json.loads(body) if body else {})
    except urllib.error.HTTPError as exc:
        return exc.code, {}
    except (urllib.error.URLError, OSError, ValueError) as exc:
        log(f"red: {exc!r}")
        return None, {}


def url_de(sb, nombre):
    for u in (sb or {}).get("exposed_urls") or []:
        if u.get("name") == nombre:
            return (u.get("url") or "").rstrip("/")
    return ""


def listar_sandboxes(base, auth):
    _, data = http_json(f"{base}/api/v1/sandboxes/search?limit=100", headers=auth)
    return (data or {}).get("items") or []


def elegir_sandbox(base, auth, items):
    """Devuelve el sandbox de Vera. NUNCA crea uno."""
    fijo = os.environ.get("SANDBOX_ID", "").strip()
    if fijo:
        hit = next((x for x in items if x.get("id") == fijo), None)
        if hit:
            return hit, f"SANDBOX_ID fijo ({fijo})"
        log(f"SANDBOX_ID {fijo} no aparece en la lista")

    conv = os.environ.get("TARGET_CONVERSATION_ID", "").strip()
    if conv:
        _, data = http_json(f"{base}/api/v1/app-conversations?ids={conv}", headers=auth)
        citems = data if isinstance(data, list) else (data or {}).get("items", [])
        sid = (citems[0].get("sandbox_id") if citems else None)
        hit = next((x for x in items if x.get("id") == sid), None) if sid else None
        if hit:
            return hit, f"conversacion {conv}"

    # Respaldo: el mas nuevo con la imagen del agent-server y el nombre del
    # proyecto entre sus URLs (las URLs llevan el runtime id, no el proyecto,
    # asi que se compara por `started_by` + imagen).
    candidatos = [
        x for x in items
        if "agent-server" in (x.get("sandbox_spec_id") or "")
        and x.get("status") in ("RUNNING", "PAUSED", "STARTING")
    ]
    if candidatos:
        candidatos.sort(key=lambda x: x.get("created_at") or "", reverse=True)
        return candidatos[0], "el agent-server mas nuevo"
    return None, "no hay ningun sandbox de Vera"


def main():
    api = os.environ.get("OPENHANDS_API_KEY", "").strip()
    if not api:
        log("falta OPENHANDS_API_KEY")
        return "sin API key"
    base = os.environ.get("OPENHANDS_CLOUD_API_URL", "https://app.all-hands.dev").rstrip("/")
    auth = {"Authorization": f"Bearer {api}"}

    items = listar_sandboxes(base, auth)
    log(f"sandboxes existentes: {len(items)}")
    sb, origen = elegir_sandbox(base, auth, items)
    if not sb:
        log(f"no encontre sandbox ({origen}). NO creo uno: eso es tarea de la conversacion.")
        return "sin sandbox"

    sid = sb.get("id")
    log(f"uso {sid} ({origen}), estado {sb.get('status')}")

    # VARIABLES VIEJAS: si VERA_SANDBOX_ID apunta a un sandbox que ya no existe,
    # el guardian encontraba el bueno por el fallback pero la variable quedaba
    # mal para siempre (asi estuvimos 2 dias apuntando a 4KCd5G, muerto).
    # Se avisa fuerte para que se corrija: el repo no puede escribir sus propias
    # variables sin un token con permiso de "variables" (GH_TOKEN).
    _fijo = os.environ.get("SANDBOX_ID", "").strip()
    if _fijo and _fijo != sid:
        log(f"OJO: VERA_SANDBOX_ID={_fijo} esta MUERTO; el bueno es {sid}.")
        log(f"     Corregilo: gh variable set VERA_SANDBOX_ID --body {sid}")
        _ght = os.environ.get("GH_TOKEN", "").strip()
        _repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
        if _ght and _repo:
            _c, _ = http_json(
                f"https://api.github.com/repos/{_repo}/actions/variables/VERA_SANDBOX_ID",
                "PATCH", {"name": "VERA_SANDBOX_ID", "value": sid},
                {"Authorization": f"Bearer {_ght}",
                 "Accept": "application/vnd.github+json"}, timeout=30)
            log(f"     variable corregida sola -> {_c}")

    if sb.get("status") != "RUNNING":
        code, _ = http_json(f"{base}/api/v1/sandboxes/{sid}/resume", "POST", {}, headers=auth)
        log(f"resume -> {code}")
        limite = time.time() + MAX_ESPERA
        while time.time() < limite:
            time.sleep(5)
            items = listar_sandboxes(base, auth)
            sb = next((x for x in items if x.get("id") == sid), None)
            if (sb or {}).get("status") == "RUNNING":
                break
        else:
            log(f"no desperto (quedo {(sb or {}).get('status')})")
            return "no desperto"

    agent = url_de(sb, "AGENT_SERVER")
    sk = sb.get("session_api_key")
    if not agent or not sk:
        log(f"sin agent-server ({bool(agent)}) o sin session key ({bool(sk)})")
        return "sin agent-server"

    # El script se manda INLINE (base64) y no se lee del sandbox: asi el
    # guardian funciona aunque el checkout de adentro falte o este viejo, y
    # `guardia_rapida.sh` queda como unica fuente de verdad.
    aqui = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(aqui, "guardia_rapida.sh"), "rb") as fh:
        b64 = base64.b64encode(fh.read()).decode()
    cmd = (
        f"cd {PROYECTO} 2>/dev/null || exit 9; "
        f"umask 077; printf '%s' '{sk}' > agenda/agente.key; "
        f"echo {b64} | base64 -d > /tmp/guardia_rapida.sh; "
        "bash /tmp/guardia_rapida.sh"
    )
    code, data = http_json(
        agent + "/api/bash/execute_bash_command",
        "POST",
        {"command": cmd, "timeout": 120},
        {"X-Session-API-Key": sk},
        timeout=150,
    )
    salida = (data.get("stdout") if isinstance(data, dict) else "") or ""
    log(f"guardia (http {code}): {salida.strip()[:300]}")

    # DESTRUIR SOBRANTES: apagado por defecto (04/12).
    # Estaba en "1": cada corrida del guardian (cada 10 min en GitHub Actions)
    # borraba los sandboxes PAUSED/MISSING. Un sandbox pausado NO es basura:
    # adentro esta el /workspace del proyecto. Borrarlo es perder el trabajo, y
    # asi se perdieron los sandboxes con todo el laburo. Para borrar hay que
    # pedirlo a mano: MATAR_SOBRANTES=1.
    matar = os.environ.get("MATAR_SOBRANTES", "0") == "1"
    for x in items:
        if not matar or x.get("id") == sid:
            continue
        if x.get("status") in ("PAUSED", "MISSING"):
            code, _ = http_json(
                f"{base}/api/v1/sandboxes/{x.get('id')}", "DELETE", None, auth, timeout=60
            )
            log(f"sobrante {x.get('id')} ({x.get('status')}) -> DELETE {code}")

    # VERIFICACION: `arrancar.sh` se lanzo desprendido, asi que aca todavia
    # puede estar arrancando (medido: /salud pasa a 200 a los ~50 s). Se
    # reintenta en vez de declarar fallo al toque.
    voz = url_de(sb, "WORKER_2")
    agenda = url_de(sb, "WORKER_1")
    espera = int(os.environ.get("VERIFICAR_SEG", "180"))
    limite = time.time() + espera
    res = {"voz": "sin url", "agenda": "sin url"}
    while True:
        for nombre, u in (("voz", voz), ("agenda", agenda)):
            if not u:
                continue
            try:
                with urllib.request.urlopen(u + "/salud", timeout=20) as resp:
                    res[nombre] = resp.status
            except urllib.error.HTTPError as exc:
                res[nombre] = exc.code
            except Exception as exc:  # noqa: BLE001
                res[nombre] = repr(exc)[:60]
        if res.get("voz") == 200 and res.get("agenda") == 200:
            break
        if time.time() >= limite:
            break
        time.sleep(10)
    log(f"FINAL: voz {res.get('voz')} | agenda {res.get('agenda')}")
    return f"voz={res.get('voz')} agenda={res.get('agenda')}"


if __name__ == "__main__":
    try:
        print(f"[guardian {time.strftime('%Y-%m-%d %H:%M:%S')}] arranco", flush=True)
        r = main()
        print(f"[guardian] fin: {r}", flush=True)
        # Si el stack no quedo arriba, se marca el run en rojo (avisar, no tapar).
        sys.exit(0 if "voz=200" in r else 1)
    except Exception as exc:  # noqa: BLE001
        print(f"[guardian] ERROR: {exc!r}", file=sys.stderr, flush=True)
        sys.exit(1)
