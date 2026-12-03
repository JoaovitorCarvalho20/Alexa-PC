#!/usr/bin/env python3
"""Agente no PC: POST /off (Bearer token, ts recente) -> systemctl poweroff.
Escuta só no IP Tailscale do PC."""
import hmac, json, os, subprocess, time
from http.server import BaseHTTPRequestHandler, HTTPServer

TOKEN = os.environ["AGENT_TOKEN"]
BIND = os.environ["BIND"]  # IP Tailscale do PC (tailscale ip -4)
PORT = int(os.environ.get("PORT", "8765"))
MAX_AGE = 30

class H(BaseHTTPRequestHandler):
    def do_POST(self):
        ok = self.path == "/off" and hmac.compare_digest(
            self.headers.get("Authorization", ""), f"Bearer {TOKEN}")
        if not ok:
            self.send_response(401); self.end_headers(); return
        try:
            ts = int(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))["ts"])
        except Exception:
            ts = 0
        if abs(time.time() - ts) > MAX_AGE:
            self.send_response(400); self.end_headers(); return
        self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
        subprocess.Popen(["systemctl", "poweroff"])
    def log_message(self, *a): pass

HTTPServer((BIND, PORT), H).serve_forever()
