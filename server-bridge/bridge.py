#!/usr/bin/env python3
"""Ponte no servidor caseiro. POST /cmd {"cmd":"on|off","ts":<epoch>} com Bearer token.
on  -> magic packet Wake-on-LAN (broadcast na LAN)
off -> POST no agente do PC (via Tailscale)
"""
import hmac, json, os, socket, time, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

TOKEN = os.environ["BRIDGE_TOKEN"]
PC_MAC = os.environ["PC_MAC"]
PC_AGENT_URL = os.environ["PC_AGENT_URL"]          # ex.: http://IP_TAILSCALE_DO_PC:8765/off
PC_AGENT_TOKEN = os.environ["PC_AGENT_TOKEN"]
BIND = os.environ.get("BIND", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8787"))
MAX_AGE = 30
WOL_BROADCAST = os.environ.get("WOL_BROADCAST", "255.255.255.255")  # ex.: 192.168.0.255
# Endpoint direto da skill Alexa (sem Lambda): POST /alexa/<ALEXA_SECRET>
ALEXA_SECRET = os.environ.get("ALEXA_SECRET", "")
ALEXA_SKILL_ID = os.environ.get("ALEXA_SKILL_ID", "")

def wol():
    mac = bytes.fromhex(PC_MAC.replace(":", ""))
    pkt = b"\xff" * 6 + mac * 16
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    for _ in range(3):
        s.sendto(pkt, (WOL_BROADCAST, 9))
        time.sleep(0.2)

def off():
    req = urllib.request.Request(
        PC_AGENT_URL, method="POST",
        data=json.dumps({"ts": int(time.time())}).encode(),
        headers={"Authorization": f"Bearer {PC_AGENT_TOKEN}"})
    urllib.request.urlopen(req, timeout=5).read()

def say(text, end=True, reprompt=None):
    r = {"outputSpeech": {"type": "PlainText", "text": text}, "shouldEndSession": end}
    if reprompt:
        r["reprompt"] = {"outputSpeech": {"type": "PlainText", "text": reprompt}}
    return {"version": "1.0", "response": r}

def alexa(event):
    if not ALEXA_SKILL_ID or event["session"]["application"]["applicationId"] != ALEXA_SKILL_ID:
        raise PermissionError("skill id")
    req = event["request"]
    # a Alexa manda o timestamp ISO 8601; rejeita requisições velhas (replay)
    ts = time.mktime(time.strptime(req["timestamp"][:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
    if abs(time.time() - ts) > 150:
        raise PermissionError("expired")
    if req["type"] == "LaunchRequest":
        return say("Quer ligar ou desligar o computador?", False, "Ligar ou desligar?")
    if req["type"] != "IntentRequest":
        return say("Até logo.")
    intent = req["intent"]
    name = intent["name"]
    if name in ("AMAZON.StopIntent", "AMAZON.CancelIntent"):
        return say("Até logo.")
    if name == "AMAZON.HelpIntent":
        return say("Diga ligar para ligar o computador, ou desligar para desligá-lo.", False)
    try:
        if name == "LigarIntent":
            wol(); return say("Ligando o computador.")
        if name == "DesligarIntent":
            if intent.get("confirmationStatus") != "CONFIRMED":
                return say("Ok, cancelado.")
            off(); return say("Desligando o computador.")
    except Exception:
        return say("Não consegui executar o comando.")
    return say("Não entendi. Diga ligar ou desligar.", False)

class H(BaseHTTPRequestHandler):
    def reply_json(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def do_alexa(self):
        if not ALEXA_SECRET or not hmac.compare_digest(self.path, f"/alexa/{ALEXA_SECRET}"):
            return self.reply(404, "no")
        try:
            event = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            return self.reply_json(alexa(event))
        except PermissionError:
            return self.reply(403, "forbidden")
        except Exception:
            return self.reply(400, "bad request")
    def reply(self, code, msg):
        self.send_response(code); self.end_headers(); self.wfile.write(msg.encode())
    def do_POST(self):
        if self.path.startswith("/alexa/"):
            return self.do_alexa()
        if self.path != "/cmd":
            return self.reply(404, "no")
        auth = self.headers.get("Authorization", "")
        if not hmac.compare_digest(auth, f"Bearer {TOKEN}"):
            return self.reply(401, "unauthorized")
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            if abs(time.time() - int(body["ts"])) > MAX_AGE:
                return self.reply(400, "expired")
            if body["cmd"] == "on": wol()
            elif body["cmd"] == "off": off()
            else: return self.reply(400, "bad cmd")
        except Exception as e:
            return self.reply(502, f"erro: {e}")
        self.reply(200, "ok")
    def log_message(self, *a): pass

HTTPServer((BIND, PORT), H).serve_forever()
