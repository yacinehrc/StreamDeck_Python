#!/bin/bash
# Installe (ou met à jour) le dashboard Y-LAB Monitor sur Debian.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Lance : sudo bash install-serveur.sh"; exit 1; }
cd "$(dirname "$0")"
apt-get install -y --no-install-recommends python3 iproute2 ieee-data curl
id ylab >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin ylab
mkdir -p /opt/ylab-monitor/web /var/lib/ylab-monitor
cp server.py agent.py agent.ps1 install-agent.sh install-agent.ps1 /opt/ylab-monitor/
cp web/* /opt/ylab-monitor/web/
[ -f /var/lib/ylab-monitor/config.json ] || YLAB_DATA=/var/lib/ylab-monitor python3 /opt/ylab-monitor/server.py setup
chown -R ylab:ylab /var/lib/ylab-monitor
chmod 700 /var/lib/ylab-monitor
cat > /usr/local/bin/ylab-setup <<'S'
#!/bin/sh
# Change le mot de passe du dashboard ou du switch.
YLAB_DATA=/var/lib/ylab-monitor python3 /opt/ylab-monitor/server.py setup
chown -R ylab:ylab /var/lib/ylab-monitor
systemctl restart ylab-monitor
S
chmod 755 /usr/local/bin/ylab-setup
cat > /etc/systemd/system/ylab-monitor.service <<'UNIT'
[Unit]
Description=Y-LAB Monitor (dashboard)
After=network-online.target
Wants=network-online.target
[Service]
User=ylab
Environment=YLAB_DATA=/var/lib/ylab-monitor
ExecStart=/usr/bin/python3 /opt/ylab-monitor/server.py
Restart=always
RestartSec=5
StateDirectory=ylab-monitor
ProtectSystem=strict
ProtectHome=yes
NoNewPrivileges=yes
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable ylab-monitor >/dev/null 2>&1
systemctl restart ylab-monitor
sleep 2
systemctl is-active --quiet ylab-monitor || { journalctl -u ylab-monitor -n 20 --no-pager; exit 1; }
TOKEN=$(python3 -c "import json;print(json.load(open('/var/lib/ylab-monitor/config.json'))['token'])")
echo "Installation de l'agent sur cette machine…"
bash /opt/ylab-monitor/install-agent.sh http://127.0.0.1:8099 "$TOKEN"
journalctl -u ylab-monitor -n 20 --no-pager -o cat | grep http | tail -1
