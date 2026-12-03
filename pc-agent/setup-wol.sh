#!/bin/bash
# Ativa Wake-on-LAN (magic packet) de forma persistente via NetworkManager.
set -e
IF=${1:-enp4s0}
sudo ethtool -s "$IF" wol g
CON=$(nmcli -g GENERAL.CONNECTION device show "$IF")
sudo nmcli connection modify "$CON" 802-3-ethernet.wake-on-lan magic
echo "WoL: $(sudo ethtool "$IF" | grep 'Wake-on' )"
