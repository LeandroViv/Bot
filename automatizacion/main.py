#!/usr/bin/env python3
"""GUARDIAN EXTERNO de Vera: corre en la infraestructura de OpenHands, NO
adentro del sandbox. Eso es lo que lo hace inmune al reciclado.

El problema que resuelve (medido 30/11): todo lo que mantiene vivo el stack
(`latido.sh`, `vigilante.sh`, `supervisor_voz.sh`) corre DENTRO del sandbox. Si
el sandbox se pausa o se recicla, se mueren TODOS juntos y nadie los levanta:
la URL publica devuelve 502 y los procesos de adentro ya no existen. Ademas
`/ping` desde afuera NO despierta un sandbox pausado (ver `reinstalar/cron_ping.md`).

Este script, en cambio:
  1. saca OPENHANDS_API_KEY del secret store (nunca queda en el codigo),
  2. resuelve la conversacion objetivo -> sandbox,
  3. si el sandbox no esta RUNNING, manda `resume` por la API y espera,
  4. corre `guardia.sh` por bash en el agent-server (HTTP directo, sin LLM),
  5. deja la session_api_key FRESCA en `agenda/agente.key` (cambia en cada
     reciclado; si queda vieja el agente contesta 401 y la charla se queda muda),
  6. verifica /salud desde afuera y lo deja en el log.

No usa el SDK a proposito: no necesita dependencias ni gasta tokens.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

CONV_ID = os.environ.get("TARGET_CONVERSATION_ID", "cca82c822b3f41ee943ed4acb4541813")
# Si la conversacion ya no existe, se cae a este sandbox (el del proyecto).
SANDBOX_FALLBACK = os.environ.get("SANDBOX_ID", "4KCd5GHChOecIxZU7YYB2w")
PROYECTO = os.environ.get("VERA_PROYECTO") or "/workspace/project/210c4e3e4acb4bc0a2e7a3818404dcd2"
MAX_ESPERA = 150  # segundos esperando que el sandbox pase a RUNNING


def log(msg):
    print(f"  {msg}", flush=True)


def get_secret(name):
    """Secret del agent-server (Agent Canvas) o del API de Cloud."""
    if os.environ.get(name):
        return os.environ[name]
    url = os.environ.get("AGENT_SERVER_URL", "").rstrip("/")
    key = os.environ.get("SESSION_API_KEY") or os.environ.get("OH_SESSION_API_KEYS_0", "")
    if url:
        target = f"{url}/api/settings/secrets/{name}"
    else:
        api = os.environ["OPENHANDS_CLOUD_API_URL"].rstrip("/")
        target = f"{api}/api/v1/sandboxes/{os.environ['SANDBOX_ID']}/settings/secrets/{name}"
    req = urllib.request.Request(target, headers={"X-Session-API-Key": key})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read().decode().strip()
    except Exception as exc:  # noqa: BLE001
        log(f"no pude leer el secret {name} del agent-server ({exc!r}); pruebo Cloud")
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
    except Exception as exc:  # el callback nunca debe tumbar el run
        log(f"callback fallo: {exc!r}")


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


def estado_sandbox(base, auth, sid):
    _, data = http_json(f"{base}/api/v1/sandboxes/search?limit=50", headers=auth)
    return next((x for x in (data or {}).get("items", []) if x.get("id") == sid), None)


def main():
    api = get_secret("OPENHANDS_API_KEY")
    base = os.environ.get("OPENHANDS_CLOUD_API_URL", "https://app.all-hands.dev").rstrip("/")
    auth = {"Authorization": f"Bearer {api}"}

    # 1) conversacion -> sandbox (asi el ID no queda hardcodeado)
    sid = None
    code, data = http_json(f"{base}/api/v1/app-conversations?ids={CONV_ID}", headers=auth)
    items = data if isinstance(data, list) else (data or {}).get("items", [])
    if items:
        sid = items[0].get("sandbox_id")
    if not sid:
        log(f"la conversacion {CONV_ID} no dio sandbox (http {code}); uso {SANDBOX_FALLBACK}")
        sid = SANDBOX_FALLBACK

    # 2) despertar si hace falta
    sb = estado_sandbox(base, auth, sid)
    estado = (sb or {}).get("status")
    log(f"sandbox {sid}: {estado}")
    if estado != "RUNNING":
        code, _ = http_json(f"{base}/api/v1/sandboxes/{sid}/resume", "POST", {}, headers=auth)
        log(f"resume -> {code}")
        limite = time.time() + MAX_ESPERA
        while time.time() < limite:
            time.sleep(5)
            sb = estado_sandbox(base, auth, sid)
            estado = (sb or {}).get("status")
            if estado == "RUNNING":
                break
        else:
            log(f"no desperto (quedo {estado})")
            return f"no desperto: {estado}"
        log("desperto")

    agent = url_de(sb, "AGENT_SERVER")
    sk = (sb or {}).get("session_api_key")
    if not agent or not sk:
        log(f"sin agent-server ({bool(agent)}) o sin session key ({bool(sk)})")
        return "sin agent-server"

    # 3) guardia dentro del sandbox: levanta lo que falte y rearma el latido.
    #    Se le pasa la session key FRESCA para que la deje en agente.key (el
    #    sandbox no tiene OPENHANDS_API_KEY, asi que renovar_key.sh no puede).
    cmd = (
        f"cd {PROYECTO} 2>/dev/null || exit 9; "
        f"umask 077; printf '%s' '{sk}' > agenda/agente.key; "
        "bash guardia.sh"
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

    # 4) verificacion honesta desde AFUERA (no desde adentro del sandbox)
    voz = url_de(sb, "WORKER_2")
    agenda = url_de(sb, "WORKER_1")
    resultado = {}
    for nombre, u in (("voz", voz), ("agenda", agenda)):
        if not u:
            resultado[nombre] = "sin url"
            continue
        try:
            with urllib.request.urlopen(u + "/salud", timeout=20) as resp:
                resultado[nombre] = resp.status
        except urllib.error.HTTPError as exc:
            resultado[nombre] = exc.code
        except Exception as exc:  # noqa: BLE001
            resultado[nombre] = repr(exc)[:60]
    log(f"FINAL: voz {resultado.get('voz')} | agenda {resultado.get('agenda')}")
    return f"voz={resultado.get('voz')} agenda={resultado.get('agenda')}"


if __name__ == "__main__":
    try:
        print(f"[guardian {time.strftime('%Y-%m-%d %H:%M:%S')}] arranco", flush=True)
        r = main()
        print(f"[guardian] fin: {r}", flush=True)
        fire_callback("COMPLETED")
    except Exception as exc:  # noqa: BLE001
        print(f"[guardian] ERROR: {exc!r}", file=sys.stderr, flush=True)
        fire_callback("FAILED", repr(exc))
        sys.exit(1)
