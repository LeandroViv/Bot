#!/usr/bin/env python3
"""Automation (sin LLM) que mantiene vivo el bot de Telegram.

Corre en el Automation Service de OpenHands, en SU infraestructura: por eso
sobrevive el reciclado del sandbox, cosa que ningun proceso de adentro puede.

Cada corrida:
  1. Saca OPENHANDS_API_KEY del secret store (nunca queda en el codigo).
  2. Mira la conversacion objetivo y el estado de su sandbox.
  3. Si no esta RUNNING, lo despierta y espera.
  4. Le pide al agent-server que corra un chequeo por bash: si el bot no vive,
     corre start.sh.

El bash remoto es una llamada HTTP directa, no un mensaje al agente: no gasta
tokens de LLM. No usa el SDK a proposito, para no arrastrar dependencias.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

PROJECT_DIR = "/workspace/project"
MAX_WAIT = 90          # segundos maximos esperando que el sandbox despierte
LOG = []


def log(msg):
    line = f"  {msg}"
    LOG.append(line)
    print(line, flush=True)


def get_secret(name):
    """Busca un secret: agent-server local si esta, si no el API de Cloud."""
    url = os.environ.get("AGENT_SERVER_URL", "").rstrip("/")
    key = os.environ.get("SESSION_API_KEY") or os.environ.get("OH_SESSION_API_KEYS_0", "")
    if url:
        target = f"{url}/api/settings/secrets/{name}"
    else:
        api = os.environ["OPENHANDS_CLOUD_API_URL"].rstrip("/")
        target = f"{api}/api/v1/sandboxes/{os.environ['SANDBOX_ID']}/settings/secrets/{name}"
    with urllib.request.urlopen(
        urllib.request.Request(target, headers={"X-Session-API-Key": key}), timeout=30
    ) as resp:
        return resp.read().decode().strip()


def fire_callback(status="COMPLETED", error=None):
    url = os.environ.get("AUTOMATION_CALLBACK_URL", "")
    if not url:
        return
    body = {"status": status, "run_id": os.environ.get("AUTOMATION_RUN_ID", "")}
    if error:
        body["error"] = error
    try:
        urllib.request.urlopen(
            urllib.request.Request(
                url,
                data=json.dumps(body).encode(),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {os.environ.get('AUTOMATION_CALLBACK_API_KEY', '')}",
                },
            ),
            timeout=30,
        )
    except Exception as exc:  # noqa: BLE001 - el callback nunca debe tumbar el run
        log(f"callback fallo: {exc!r}")


def http_json(url, method="GET", payload=None, headers=None, timeout=30):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    for key, val in (headers or {}).items():
        req.add_header(key, val)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            return resp.status, (json.loads(body) if body else {})
    except urllib.error.HTTPError as exc:
        return exc.code, {}
    except (urllib.error.URLError, OSError, ValueError) as exc:
        log(f"red: {exc!r}")
        return None, {}


def main():
    api = get_secret("OPENHANDS_API_KEY")
    base = os.environ.get("OPENHANDS_CLOUD_API_URL", "https://app.all-hands.dev").rstrip("/")
    cid = os.environ.get("TARGET_CONVERSATION_ID", "ddb3e1f0bb70421b97224713136b4ca6")
    auth = {"Authorization": f"Bearer {api}"}

    _, data = http_json(f"{base}/api/v1/app-conversations?ids={cid}", headers=auth)
    items = data if isinstance(data, list) else (data or {}).get("items", [])
    if not items:
        log(f"no encontre la conversacion {cid}")
        return "no encontre la conversacion"
    conv = items[0]
    sid = conv.get("sandbox_id")
    sk = conv.get("session_api_key")
    if not sid:
        log("la conversacion no tiene sandbox")
        return "sin sandbox"

    _, data = http_json(f"{base}/api/v1/sandboxes/search", headers=auth)
    sb = next((x for x in (data or {}).get("items", []) if x.get("id") == sid), None)
    status = (sb or {}).get("status")
    log(f"sandbox {sid} esta {status}")

    if status != "RUNNING":
        code, _ = http_json(f"{base}/api/v1/sandboxes/{sid}/resume", "POST", {}, headers=auth)
        log(f"resume -> {code}, espero...")
        deadline = time.time() + MAX_WAIT
        while time.time() < deadline:
            time.sleep(4)
            _, data = http_json(f"{base}/api/v1/sandboxes/search", headers=auth)
            sb = next((x for x in (data or {}).get("items", []) if x.get("id") == sid), None)
            status = (sb or {}).get("status")
            if status == "RUNNING":
                break
        else:
            log(f"no desperto (quedo en {status})")
            return f"no desperto: {status}"
        log("desperto")

    urls = {u.get("name"): u.get("url") for u in (sb or {}).get("exposed_urls") or []}
    agent = urls.get("AGENT_SERVER")
    if not agent or not sk:
        log(f"sin agent-server ({bool(agent)}) o sin session key ({bool(sk)})")
        return "sin agent-server"

    # El patron con corchete evita que pgrep matchee su propia linea de comando.
    cmd = (
        f"cd {PROJECT_DIR} 2>/dev/null || exit 9; "
        "if pgrep -f '[t]elegram_oh_bot.py' >/dev/null 2>&1; then echo AUTOMATION_ALIVE; "
        "else (setsid nohup ./start.sh >> bot.log 2>&1 </dev/null &); "
        "echo AUTOMATION_STARTED; fi"
    )
    code, data = http_json(
        agent.rstrip("/") + "/api/bash/execute_bash_command",
        "POST",
        {"command": cmd},
        {"X-Session-API-Key": sk},
        timeout=90,
    )
    out = (data.get("stdout") if isinstance(data, dict) else "") or ""
    if "AUTOMATION_STARTED" in out:
        log("el bot no estaba: lo arranque")
        return "bot arrancado"
    if "AUTOMATION_ALIVE" in out:
        log("el bot esta vivo")
        return "bot vivo"
    log(f"respuesta inesperada (http {code}): {out[:160]}")
    return f"inesperado: {out[:120]}"


if __name__ == "__main__":
    try:
        print(f"[automation {time.strftime('%Y-%m-%d %H:%M:%S')}] arranco", flush=True)
        resultado = main()
        print(f"[automation] fin: {resultado}", flush=True)
        fire_callback("COMPLETED")
    except Exception as exc:  # noqa: BLE001
        print(f"[automation] ERROR: {exc!r}", file=sys.stderr, flush=True)
        fire_callback("FAILED", repr(exc))
        sys.exit(1)
