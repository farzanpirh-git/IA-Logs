"""Isolated Compose fixture for the Settings connection test."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json


class Probe(BaseHTTPRequestHandler):
    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if (self.path != "/v1/chat/completions" or payload.get("model") != "probe-fixture"
                or payload.get("messages") != [{"role": "user", "content": "Reply with OK."}]):
            self.send_error(400)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"choices":[{"message":{"content":"OK"}}]}')


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Probe).serve_forever()
