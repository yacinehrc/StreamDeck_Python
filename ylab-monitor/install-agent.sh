#!/bin/bash
# Installe l'agent Y-LAB sur Debian / Ubuntu / Proxmox.
# Usage : bash install-agent.sh http://SERVEUR:8099 JETON      (« --remove » pour désinstaller)
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "À lancer avec sudo."; exit 1; }
if [ "${1:-}" = "--remove" ]; then
  systemctl disable --now ylab-agent 2>/dev/null || true
  rm -rf /opt/ylab-agent /etc/ylab-agent.env /etc/systemd/system/ylab-agent.service
  systemctl daemon-reload; echo "Agent retiré."; exit 0
fi
[ $# = 2 ] || { echo "Il faut l'adresse du dashboard et le jeton."; exit 1; }
SERVER="${1%/}"; TOKEN="$2"
[[ "$SERVER" =~ ^https?://[A-Za-z0-9.:-]+$ && "$TOKEN" =~ ^[0-9a-f]+$ ]] || { echo "Adresse ou jeton invalide."; exit 1; }
if command -v apt-get >/dev/null; then
  apt-get install -y --no-install-recommends python3 smartmontools >/dev/null || echo "Paquets non installés : températures des disques USB peut-être absentes."
fi
mkdir -p /opt/ylab-agent
SERVER="$SERVER" python3 - <<'PY'
import os, urllib.request
o = urllib.request.build_opener(urllib.request.ProxyHandler({}))
open("/opt/ylab-agent/agent.py", "wb").write(o.open(os.environ["SERVER"] + "/agent.py", timeout=15).read())
PY
modprobe jc42 2>/dev/null || true      # sonde de la RAM, si les barrettes en ont une
# Températures des disques SATA internes
if modprobe drivetemp 2>/dev/null; then echo drivetemp > /etc/modules-load.d/ylab-drivetemp.conf; fi
umask 077
printf 'YLAB_SERVER=%s\nYLAB_TOKEN=%s\n' "$SERVER" "$TOKEN" > /etc/ylab-agent.env
umask 022
cat > /etc/systemd/system/ylab-agent.service <<'UNIT'
[Unit]
Description=Agent Y-LAB Monitor
After=network-online.target
Wants=network-online.target
[Service]
EnvironmentFile=/etc/ylab-agent.env
Environment=INCUS_CONF=/run/ylab-agent
RuntimeDirectory=ylab-agent
ExecStart=/usr/bin/python3 /opt/ylab-agent/agent.py
Restart=always
RestartSec=10
Nice=10
ProtectSystem=strict
ProtectHome=read-only
NoNewPrivileges=yes
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable ylab-agent >/dev/null 2>&1
systemctl restart ylab-agent
sleep 5
systemctl is-active --quiet ylab-agent && echo "Agent installé. La machine apparaît dans le dashboard." || journalctl -u ylab-agent -n 15 --no-pager
