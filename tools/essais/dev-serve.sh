#!/bin/sh
# Lance kbmc en mode poste de développement : pas d'alias IP, une BMC = des ports décalés sur une seule adresse
# (HTTPS base+n, SSH base+100+n, IPMI base+200+n). Usage : tools/essais/dev-serve.sh <ip> [port admin] [base]
set -e
IP="${1:?adresse IP locale attendue}"
ADMIN="${2:-8445}"
BASE="${3:-9000}"
ICI="$(cd "$(dirname "$0")/../.." && pwd)"
DATA="${KBMC_DATA:-$HOME/.local/kbmc/dev}"
PY="${KBMC_PYTHON:-$HOME/.local/kbmc/venv/bin/python}"
mkdir -p "$DATA"
# noVNC : paquet Debian installé, sinon extrait sans root dans ~/.local/kbmc/debs/root (poste sans droits root)
[ -d /usr/share/novnc ] || : "${KBMC_NOVNC:=$HOME/.local/kbmc/debs/root/usr/share/novnc}"
[ -f "$DATA/pid" ] && kill "$(cat "$DATA/pid")" 2>/dev/null || true
cd "$ICI"
KBMC_DATA="$DATA" KBMC_ADMIN_BIND="$IP:$ADMIN" KBMC_DEV_PORTS="$BASE" KBMC_DEV_IP="$IP" \
  KBMC_NOVNC="${KBMC_NOVNC:-/usr/share/novnc}" nohup "$PY" -m kbmc serve > "$DATA/serve.log" 2>&1 &
echo $! > "$DATA/pid"
echo "administration https://$IP:$ADMIN/ (journal $DATA/serve.log)"
