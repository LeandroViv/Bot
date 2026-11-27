"""Devuelve un ID de YouTube que RIPLAY PUEDA REPRODUCIR (catalogo de Music).

EL PROBLEMA: RiPlay es cliente de YouTube Music. Con un video de USUARIO abre la
pantalla pero queda en DURACION 0 y no suena ("lo abre pausado y sin duracion").
Con una cancion del CATALOGO suena entero y arranca solo (forcePlay).

COMO SE DISTINGUE (medido):
- La API de Music (`youtubei/v1/player`, cliente ANDROID_MUSIC) responde
  `playabilityStatus.status == "OK"` y `videoDetails.lengthSeconds > 0` SOLO para
  el catalogo. Con un video de usuario da UNPLAYABLE / sin duracion.
- Los canales "<Artista> - Topic" son auto-generados por YouTube Music y SOLO
  tienen catalogo: es la mejor senal al buscar.

OJO: esto TIENE que correr en el CELU. Desde un datacenter la API responde
LOGIN_REQUIRED para todo (medido), asi que ahi no sirve para decidir.

Uso:  python3 ver_resolver.py "thrill is gone de bb king"
"""
import json
import sys
import urllib.request

PLANO = {"quiet": True, "no_warnings": True, "extract_flat": True,
         "skip_download": True}

_KEY = "AIzaSyAO_FJ2SlqU8Q4STEHLGCilw_Y9_11qcW8"   # clave publica ANDROID
_URL = "https://music.youtube.com/youtubei/v1/player?prettyPrint=false"


def _es_catalogo(vid):
    """True si la API de MUSIC puede reproducirlo (catalogo real)."""
    cuerpo = {
        "context": {"client": {
            "clientName": "ANDROID_MUSIC",
            "clientVersion": "7.01.52",
            "androidSdkVersion": 30,
            "hl": "es", "gl": "AR",
            "osName": "Android", "osVersion": "11"}},
        "videoId": vid,
        "contentCheckOk": True,
        "racyCheckOk": True,
    }
    req = urllib.request.Request(
        _URL + "?key=" + _KEY,
        data=json.dumps(cuerpo).encode(),
        headers={"Content-Type": "application/json",
                 "User-Agent": "com.google.android.apps.youtube.music/7.01.52 "
                               "(Linux; U; Android 11)"})
    try:
        d = json.loads(urllib.request.urlopen(req, timeout=20).read())
    except Exception:  # noqa: BLE001
        return False, 0, "api fallo"
    st = (d.get("playabilityStatus") or {}).get("status")
    dur = int((d.get("videoDetails") or {}).get("lengthSeconds") or 0)
    if st == "OK" and 30 <= dur <= 3 * 3600:
        return True, dur, ""
    return False, dur, "%s dur=%s" % (st, dur)


def _candidatos(q):
    """IDs candidatos: primero los de canal 'Topic' (catalogo), despues el resto."""
    try:
        import yt_dlp
    except ImportError:
        return []
    topic, otros = [], []
    for url in ("https://music.youtube.com/search?q=" + q.replace(" ", "%20"),
                "ytsearch10:%s audio" % q):
        try:
            with yt_dlp.YoutubeDL(PLANO) as y:
                r = y.extract_info(url, download=False)
        except Exception:  # noqa: BLE001
            continue
        for e in (r.get("entries") or []):
            v = (e or {}).get("id")
            if not v or len(str(v)) != 11 or str(v).startswith("UC"):
                continue
            canal = str((e or {}).get("channel") or (e or {}).get("uploader") or "")
            if canal.strip().lower().endswith("- topic"):
                if v not in topic:
                    topic.append(v)
            elif v not in otros:
                otros.append(v)
        if len(topic) >= 3:
            break
    return topic + otros


_verificado = [False]   # True solo si la API confirmo que es catalogo


def buscar(q, explicar=False):
    _verificado[0] = False
    cands = _candidatos(q)[:8]
    if not cands:
        return ""
    sin_decidir = []      # la API no pudo decidir (LOGIN_REQUIRED / fallo de red)
    for vid in cands:
        ok, dur, motivo = _es_catalogo(vid)
        if explicar:
            print("  %s %-12s %s" % ("SI " if ok else "no ", vid,
                                     (str(dur) + "s catalogo") if ok else motivo),
                  file=sys.stderr)
        if ok:
            _verificado[0] = True
            return vid
        if motivo.startswith("LOGIN_REQUIRED") or motivo == "api fallo":
            sin_decidir.append(vid)
    # Si la API NO PUDO DECIDIR (bloqueo por IP, red), devolver el mejor
    # candidato igual: mejor intentar que no poner nada. Si pudo decidir y todos
    # eran videos de usuario, se devuelve "" (no sonaria: duracion 0).
    if len(sin_decidir) == len(cands) and cands:
        return cands[0]
    return ""


if __name__ == "__main__":
    consulta = " ".join(sys.argv[1:]).strip()
    if not consulta:
        sys.exit(1)
    # --verificado: solo imprime el ID si la API CONFIRMO que es catalogo.
    # Sin eso, se devuelve igual (respaldo), pero el script NO debe decir
    # "de catalogo" cuando no se pudo verificar nada.
    _ver = buscar(consulta, explicar=("--ver" in sys.argv))
    if "--verificado" in sys.argv:
        if _ver and _verificado[0]:
            print(_ver)
        sys.exit(0)
    print(_ver)
