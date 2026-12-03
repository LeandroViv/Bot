
# Proxy simple: sirve la PWA desde 12001 y todo lo demas tambien (mismo origen real)
import http.server, socketserver, urllib.request
UP="http://127.0.0.1:12001"
class H(http.server.BaseHTTPRequestHandler):
    protocol_version="HTTP/1.1"
    def do_GET(self):
        try:
            r=urllib.request.Request(UP+self.path, headers={"User-Agent":"Mozilla/5.0"})
            with urllib.request.urlopen(r, timeout=90) as resp:
                d=resp.read(); ct=resp.headers.get("Content-Type","text/html")
            self.send_response(200); self.send_header("Content-Type",ct)
            self.send_header("Content-Length",str(len(d)))
            self.send_header("Cache-Control","no-store"); self.end_headers()
            self.wfile.write(d)
        except Exception as e:
            self.send_response(502); self.send_header("Content-Length","0"); self.end_headers()
    def log_message(self,*a): pass
socketserver.TCPServer.allow_reuse_address=True
class S(socketserver.ThreadingMixIn, socketserver.TCPServer): daemon_threads=True
S(("127.0.0.1",18130),H).serve_forever()
