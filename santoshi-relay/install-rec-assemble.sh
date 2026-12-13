#!/bin/bash
# santoshi-relay/install-rec-assemble.sh (13.12.2026): installs stream-rec-assemble (stream.mantraproduction.org: when an event's switch
# "Record to Google Drive" is on, the stream's pieces become ONE verified file on Drive). Needs /etc/santoshi-relay/sync-secret
# (install-keys-sync.sh). Does not touch MediaMTX: safe while on air.   ssh ubuntu@chromium-vm 'sudo ~/vm-chromium-git/santoshi-relay/install-rec-assemble.sh'
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run with sudo" >&2; exit 1; }
cd "$(dirname "$0")"
[ -s /etc/santoshi-relay/sync-secret ] || { echo "no /etc/santoshi-relay/sync-secret (run install-keys-sync.sh first)" >&2; exit 1; }
install -d -m 755 /usr/local/lib/santoshi-relay /etc/stream-rec /var/lib/stream-rec /srv/stream-rec-out
install -m 755 stream_rec_assemble.py /usr/local/lib/santoshi-relay/stream_rec_assemble.py
[ -f /etc/stream-rec/assemble.env ] || printf 'GAP_MIN=3\nDRIVE_ROOT=Mantra Stream Recordings\n' > /etc/stream-rec/assemble.env
install -m 644 systemd/stream-rec-assemble.service /etc/systemd/system/stream-rec-assemble.service
systemctl daemon-reload; systemctl enable --now stream-rec-assemble; systemctl restart stream-rec-assemble
sleep 3; journalctl -u stream-rec-assemble -n 5 --no-pager
