import json, os, time, urllib.request

def say(text, end=True, reprompt=None):
    r = {"outputSpeech": {"type": "PlainText", "text": text}, "shouldEndSession": end}
    if reprompt:
        r["reprompt"] = {"outputSpeech": {"type": "PlainText", "text": reprompt}}
    return {"version": "1.0", "response": r}

def send(cmd):
    req = urllib.request.Request(
        os.environ["BRIDGE_URL"], method="POST",
        data=json.dumps({"cmd": cmd, "ts": int(time.time())}).encode(),
        headers={"Authorization": f"Bearer {os.environ['BRIDGE_TOKEN']}",
                 "Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=8).read()

def lambda_handler(event, context):
    if event["session"]["application"]["applicationId"] != os.environ["ALEXA_SKILL_ID"]:
        raise Exception("skill id inválido")
    req = event["request"]
    if req["type"] == "LaunchRequest":
        return say("Quer ligar ou desligar o computador?", False, "Ligar ou desligar?")
    if req["type"] != "IntentRequest":
        return say("Até logo.")
    intent = req["intent"]
    if intent["name"] in ("AMAZON.StopIntent", "AMAZON.CancelIntent"):
        return say("Até logo.")
    if intent["name"] == "AMAZON.HelpIntent":
        return say("Diga ligar para ligar o computador, ou desligar para desligá-lo.", False)
    try:
        if intent["name"] == "LigarIntent":
            send("on"); return say("Ligando o computador.")
        if intent["name"] == "DesligarIntent":
            if intent.get("confirmationStatus") != "CONFIRMED":
                return say("Ok, cancelado.")
            send("off"); return say("Desligando o computador.")
    except Exception:
        return say("Não consegui falar com o servidor.")
    return say("Não entendi. Diga ligar ou desligar.", False)
