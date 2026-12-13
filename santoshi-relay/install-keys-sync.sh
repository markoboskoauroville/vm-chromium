#!/bin/bash
# santoshi-relay/install-keys-sync.sh (13.12.2026): installs relay-keys-sync (OBS stream keys of stream.mantraproduction.org →
# MediaMTX internal users, hashes only). The shared secret comes from the Mac (~/Downloads/API/mantra-stream-relay-sync.txt, the same
# value as the Pages secret RELAY_SYNC_SECRET of mantra-stream), piped in on stdin, never as an argument and never printed:
#   ssh ubuntu@chromium-vm 'sudo ~/vm-chromium-git/santoshi-relay/install-keys-sync.sh' < ~/Downloads/API/mantra-stream-relay-sync.txt
# Safe while on air: the sync only changes the obs users, which MediaMTX reloads without dropping anyone.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run with sudo" >&2; exit 1; }
cd "$(dirname "$0")"
if [ ! -t 0 ]; then S=$(head -c 200 | tr -d '\r\n '); [ -n "$S" ] && ( umask 077; printf '%s\n' "$S" > /etc/santoshi-relay/sync-secret ) && echo "sync secret stored"; fi
[ -s /etc/santoshi-relay/sync-secret ] || { echo "no /etc/santoshi-relay/sync-secret: pipe it in (see the header)" >&2; exit 1; }
chmod 600 /etc/santoshi-relay/sync-secret; chown root:root /etc/santoshi-relay/sync-secret
install -d -m 755 /usr/local/lib/santoshi-relay
install -m 755 relay_keys_sync.py /usr/local/lib/santoshi-relay/relay_keys_sync.py
install -m 644 systemd/relay-keys-sync.service /etc/systemd/system/relay-keys-sync.service
systemctl daemon-reload; systemctl enable --now relay-keys-sync; systemctl restart relay-keys-sync
sleep 2; journalctl -u relay-keys-sync -n 5 --no-pager
