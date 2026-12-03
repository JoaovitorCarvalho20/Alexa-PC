#!/bin/bash
set -e
D=$(cd "$(dirname "$0")" && pwd)
[ -f "$D/.env" ] || { echo "crie $D/.env a partir de env.example"; exit 1; }
chmod 600 "$D/.env"
sed "s#@DIR@#$D#g" "$D/alexa-pc-agent.service" | sudo tee /etc/systemd/system/alexa-pc-agent.service >/dev/null
sudo systemctl daemon-reload && sudo systemctl enable --now alexa-pc-agent
