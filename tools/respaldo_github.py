#!/usr/bin/env python3
"""Pide el respaldo al sandbox vivo desde GitHub Actions.

Este script corre en el runner de GitHub, NO en el sandbox. Sirve para que el
respaldo no dependa de que el respaldo de adentro siga vivo: si el sandbox se
recicla o el proceso muere, GitHub igual puede dispararlo.

Que hace:
  1. Busca el sandbox RUNNING en la API de OpenHands.
  2. Saca su agent-server y la session key.
  3. Le pide que corra guardar_github.sh ADENTRO (ahi vive el codigo).
  4. Si no hay sandbox vivo, avisa y NO toca el repo.

Nunca crea sandboxes (no gasta cuota) y nunca borra nada.
"""
import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("OPENHANDS_CLOUD_API_URL", "https://app.all-hands.dev").rstrip("/")
KEY = os.environ.get("OPENHANDS_API_KEY", "").strip()
GHT = os.environ.get("GH_TOKEN", "").strip()


def api(url, payload=None, timeout=60, headers=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    req.add_header("Authorization", f"Bearer {KEY}")
    req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def sandbox_vivo():
    items = api(f"{BASE}/api/v1/sandboxes/search?limit=100").get("items") or []
    vivos = [s for s in items if s.get("status") == "RUNNING"]
    if not vivos:
        return None
    s = vivos[0]
    urls = {u.get("name"): u.get("url") for u in (s.get("exposed_urls") or [])}
    return {
        "id": s["id"],
        "agent": (urls.get("AGENT_SERVER") or "").rstrip("/"),
        "key": s.get("session_api_key") or "",
    }


def comando():
    """El bash que corre adentro del sandbox."""
    return (
        f"export GH_TOKEN={GHT!r}; "
        'P="$(dirname "$(readlink -f /workspace/voz 2>/dev/null)" 2>/dev/null)"; '
        '[ -n "$P" ] || P="$(ls -d /workspace/project/*/ | head -1)"; '
        'echo "proyecto: $P"; '
        'bash "$P/guardar_github.sh" 2>&1 | tail -30'
    )


def main():
    if not KEY:
        print("falta OPENHANDS_API_KEY", file=sys.stderr)
        return 1
    if not GHT:
        print("falta GH_TOKEN (token de escritura)", file=sys.stderr)
        return 1

    sb = sandbox_vivo()
    if not sb:
        print("No hay sandbox RUNNING: no se respalda (el repo queda intacto).")
        return 0
    if not sb["agent"] or not sb["key"]:
        print(f"El sandbox {sb['id']} no tiene agent-server o session key.", file=sys.stderr)
        return 1

    print(f"sandbox: {sb['id']}")
    print(f"agent-server: {sb['agent']}")
    pedido = {"command": comando(), "timeout": 280}
    try:
        resp = api(f"{sb['agent']}/api/bash/execute_bash_command",
                   payload=pedido, timeout=300, headers={"X-Session-API-Key": sb["key"]})
    except urllib.error.HTTPError as e:
        print(f"el agent-server respondio {e.code}: {e.read()[:500]!r}", file=sys.stderr)
        return 1

    salida = (resp.get("stdout") or "").strip()
    error = (resp.get("stderr") or "").strip()
    print(salida or "(sin salida)")
    if error:
        print("STDERR:", error[:800], file=sys.stderr)
    return 0 if "LISTO" in salida else 1


if __name__ == "__main__":
    sys.exit(main())
