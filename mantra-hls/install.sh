#!/bin/bash
# mantra-hls/install.sh (13.12.2026): hls.mantraproduction.org, the Cloudflare-cached HLS door of the relay (see TAKEOVER "mantra-hls").
# Run ON the VM from a checkout: sudo mantra-hls/install.sh. Needs cloudflared (santoshi-relay/hls-tunnel/setup.sh install) and the tunnel
# credentials /etc/cloudflared/santoshi-hls.json (tunnel 20858b82-..., renamed mantra-hls). DNS CNAME and Cache Rules are made by API from
# the Mac (cache-rules.json; zone mantraproduction.org). Touches nothing in MediaMTX. Safe to run again. No secret is printed.
set -euo pipefail
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || { echo "run with sudo" >&2; exit 1; }
install -d -m 755 /opt/mantra-hls; install -m 644 hls_edge_proxy.py /opt/mantra-hls/
install -m 640 -o root -g cloudflared mantra-hls.yml /etc/cloudflared/mantra-hls.yml
cloudflared tunnel --config /etc/cloudflared/mantra-hls.yml ingress validate
install -m 644 mantra-hls-proxy.service mantra-hls-tunnel.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now mantra-hls-proxy mantra-hls-tunnel
systemctl restart mantra-hls-proxy mantra-hls-tunnel
sleep 3; systemctl is-active mantra-hls-proxy mantra-hls-tunnel
