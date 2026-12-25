
blk = r'''        if ruta == "/texto_stream":
            # STREAMING: emite la respuesta POR TROZOS (NDJSON) mientras el
            # modelo la produce. El navegador la va diciendo/escribiendo a
            # medida que se piensa, en vez de esperar toda la respuesta.
            import sys as _ss
            _ss.path.insert(0, "/workspace/tgbot")
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            def _chunk(obj):
                data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
                self.wfile.write(("%X" % len(data)).encode() + b"\r\n" + data + b"\r\n")
                self.wfile.flush()
            partes = []
            try:
                for tz in pensar_stream(texto, datos.get("historial")):
                    partes.append(tz)
                    _chunk({"delta": tz})
                _chunk({"fin": True, "respuesta": "".join(partes)})
            except Exception as exc:  # noqa: BLE001
                _chunk({"error": str(exc)})
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
            return
'''
open("/tmp/ruta_blk.txt", "w", encoding="utf-8").write(blk)
print("bloque listo:", len(blk))
