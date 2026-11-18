"""GITHUB PARA LOS GOLDFISH: que puedan LEER y BUSCAR en tus repos.

IDEA (del usuario): "dale acceso a github a los goldfish".

QUE HACE:
  * BUSCAR codigo en tus repos (code search de GitHub).
  * LEER un archivo de un repo (contenido crudo).
  * LISTAR repos / commits / issues / PRs.
  * TRAER un repo ENTERO al sandbox (clone shallow) para que los goldfish y jcode
    lo MIREN de verdad (no de memoria).

TOKEN: se lee de GITHUB_TOKEN (env) o de .env.voz. NUNCA hardcodeado.
SEGURIDAD: solo LEE. Para escribir hay `abrir_pr()` (explicito, no automatico).
"""
import base64
import json
import os
import subprocess
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
_USUARIO_CACHE = {}


def _token():
    t = os.environ.get("GITHUB_TOKEN", "").strip()
    if t:
        return t
    try:
        for ln in open("/workspace/.env.voz"):
            if ln.startswith("GITHUB_TOKEN="):
                return ln.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return ""


def hay_token():
    return bool(_token())


def _get(ruta, params=None):
    """GET a la API de GitHub. Devuelve el JSON (o {} si falla)."""
    t = _token()
    if not t:
        return {}
    url = API + ruta
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {t}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "vera-goldfish",
    })
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        return {"_error": f"HTTP {exc.code}"}
    except Exception as exc:  # noqa: BLE001
        return {"_error": repr(exc)}


def usuario():
    """El login del dueno del token (cacheado)."""
    if "u" in _USUARIO_CACHE:
        return _USUARIO_CACHE["u"]
    d = _get("/user")
    _USUARIO_CACHE["u"] = d.get("login") or ""
    return _USUARIO_CACHE["u"]


def repos(n=10):
    """Los repos del usuario (nombre, privado, actualizado)."""
    d = _get("/user/repos", {"per_page": n, "sort": "updated"})
    if isinstance(d, dict):
        return []
    return [{"full_name": r["full_name"], "private": r.get("private"),
             "updated": (r.get("updated_at") or "")[:10],
             "lang": r.get("language") or ""} for r in d]


def buscar_codigo(consulta, repo=None, n=5):
    """BUSCA CODIGO en tus repos. Devuelve [{repo,archivo,url}].

    OJO: la busqueda de codigo de GitHub da 403/422 con tokens OAuth -> si falla,
    CAE al FALLBACK: clona el repo (shallow) y busca con grep LOCAL. Asi siempre
    funciona, sin depender de ese endpoint restringido.
    """
    q = consulta
    if repo:
        q += f" repo:{repo}"
    else:
        u = usuario()
        if u:
            q += f" user:{u}"
    d = _get("/search/code", {"q": q, "per_page": n})
    items = d.get("items") if isinstance(d, dict) else None
    # OJO: si viene VACIO (o sin 'items'), tambien caigo al fallback local. La
    # busqueda de codigo de GitHub devuelve [] con tokens OAuth aunque haya
    # resultados -> por eso no alcanza con chequear el error.
    if items:
        return [{"repo": (it.get("repository") or {}).get("full_name", ""),
                 "archivo": it.get("path", ""),
                 "url": it.get("html_url", "")} for it in items[:n]]
    # FALLBACK: clono + grep local.
    return _buscar_local(consulta, repo, n)


def _buscar_local(consulta, repo=None, n=5):
    """Busca en el repo clonado (grep). Si no hay repo, prueba con los tuyos."""
    candidatos = [repo] if repo else [r["full_name"] for r in repos(6)]
    out = []
    for r in candidatos[:3]:
        if not r:
            continue
        dest = "/tmp/gh_" + r.replace("/", "_")
        ruta = clonar(r, dest)
        if not ruta:
            continue
        try:
            g = subprocess.run(["grep", "-rIl", "--exclude-dir=.git", "-i",
                                consulta, ruta],
                               capture_output=True, text=True, timeout=40)
            for ln in (g.stdout or "").splitlines()[:n]:
                out.append({"repo": r, "archivo": ln.replace(ruta + "/", ""),
                            "url": f"https://github.com/{r}/blob/HEAD/"
                                   + ln.replace(ruta + "/", "")})
                if len(out) >= n:
                    return out
        except Exception:  # noqa: BLE001
            continue
    return out


def leer(repo, ruta, ref=None):
    """LEE un archivo de un repo (texto). Devuelve (texto, error)."""
    params = {"ref": ref} if ref else None
    d = _get(f"/repos/{repo}/contents/{urllib.parse.quote(ruta)}", params)
    if not isinstance(d, dict) or "_error" in d or "content" not in d:
        return "", (d or {}).get("_error", "no pude leer")
    try:
        txt = base64.b64decode(d["content"]).decode("utf-8", "replace")
        return txt, ""
    except Exception as exc:  # noqa: BLE001
        return "", repr(exc)


def listar(repo, ruta=""):
    """LISTA un directorio de un repo."""
    d = _get(f"/repos/{repo}/contents/{urllib.parse.quote(ruta)}")
    if not isinstance(d, list):
        return []
    return [{"nombre": x["name"], "tipo": x["type"], "tam": x.get("size", 0)}
            for x in d]


def commits(repo, n=5):
    d = _get(f"/repos/{repo}/commits", {"per_page": n})
    if not isinstance(d, list):
        return []
    return [{"sha": c["sha"][:7], "fecha": (c["commit"]["author"]["date"] or "")[:16],
             "msg": (c["commit"]["message"] or "").splitlines()[0][:80]}
            for c in d]


def issues(repo, n=5):
    d = _get(f"/repos/{repo}/issues", {"per_page": n, "state": "open"})
    if not isinstance(d, list):
        return []
    return [{"n": i["number"], "titulo": i.get("title", "")[:80],
             "es_pr": "pull_request" in i} for i in d]


def clonar(repo, destino="/tmp/gh_repo", ref=None):
    """CLONA el repo (shallow) al sandbox para que los goldfish/jcode lo MIREN.

    Devuelve la ruta local (o "" si fallo). Reusa el token para repos privados.
    """
    t = _token()
    if not t:
        return ""
    url = f"https://{t}@github.com/{repo}.git"
    try:
        if os.path.isdir(os.path.join(destino, ".git")):
            subprocess.run(["git", "-C", destino, "fetch", "--depth", "1", "origin"],
                           capture_output=True, timeout=120)
        else:
            os.makedirs(os.path.dirname(destino) or "/tmp", exist_ok=True)
            subprocess.run(["git", "clone", "--depth", "1", url, destino],
                           capture_output=True, timeout=180)
        if ref:
            subprocess.run(["git", "-C", destino, "fetch", "--depth", "1", "origin", ref],
                           capture_output=True, timeout=120)
            subprocess.run(["git", "-C", destino, "checkout", ref],
                           capture_output=True, timeout=60)
        return destino
    except Exception:  # noqa: BLE001
        return ""


def pistas(texto):
    """Para el prompt: si el pedido es sobre SUS repos, le doy el estado real."""
    t = (texto or "").lower()
    if not any(k in t for k in ("github", "repositorio", "repo", "commit",
                                "pull request", "issue", "mi codigo",
                                "mi código", "el bot", "mi bot")):
        return ""
    if not hay_token():
        return ""
    try:
        rs = repos(6)
        if not rs:
            return ""
        lineas = [f"- {r['full_name']} ({r['lang']}, act {r['updated']})"
                  for r in rs]
        return ("\n\nTUS REPOSITORIOS EN GITHUB (podes leerlos/buscarlos con las "
                "herramientas):\n" + "\n".join(lineas))
    except Exception:  # noqa: BLE001
        return ""


if __name__ == "__main__":
    import sys
    print("usuario:", usuario() or "(sin token)")
    if len(sys.argv) > 1:
        if sys.argv[1] == "repos":
            for r in repos():
                print(" ", r)
        elif sys.argv[1] == "buscar" and len(sys.argv) > 2:
            for c in buscar_codigo(sys.argv[2]):
                print(" ", c)
        elif sys.argv[1] == "leer" and len(sys.argv) > 3:
            txt, err = leer(sys.argv[2], sys.argv[3])
            print(txt[:800] if txt else f"error: {err}")
