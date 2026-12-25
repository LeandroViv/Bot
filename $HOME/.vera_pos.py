
import json, socket, sys
try:
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(3)
    s.connect(sys.argv[1])
    out = {}
    for i, prop in enumerate(("time-pos", "duration", "pause")):
        s.sendall(json.dumps({"command": ["get_property", prop],
                              "request_id": i}).encode() + b"\\n")
        buf = b""
        while b"\\n" not in buf:
            buf += s.recv(400)
        try:
            d = json.loads(buf.split(b"\\n")[0].decode())
            out[prop] = d.get("data")
        except Exception:
            pass
    print("%d/%d/%d" % (int(out.get("time-pos") or 0),
                        int(out.get("duration") or 0),
                        1 if out.get("pause") else 0))
except Exception:
    sys.exit(1)
