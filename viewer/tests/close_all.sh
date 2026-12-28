#!/bin/bash
# The door's apps / open / close, on the real machine, with one harmless window program (xmessage) this test starts and
# closes itself. close_all.sh = start it, see it in apps, let it go; --one = close it by the door's `close {"pid"}`.
# It never calls close_all and never touches another application.
set -uo pipefail
DOOR=http://127.0.0.1:8962; TEXT="close_all test $$"; PID=
post() { curl -s -m 320 -X POST "$DOOR/api/$1" -d "${2:-{\}}"; }
find_pid() { post apps | /usr/bin/python3 -c '
import json, sys
r = json.load(sys.stdin)
if not r.get("ok"): sys.exit("apps answers: " + str(r.get("error")))
print("\n".join(str(a["pid"]) for a in r["result"] if a["name"] == "Xmessage"))'; }
fail() { echo "FAIL: $1"; [ -n "$PID" ] && post close "{\"pid\": $PID}" >/dev/null; exit 1; }

before=$(find_pid) || fail "the door has no apps"
[ -z "$before" ] || fail "an xmessage is already open (pid $before); not this test's, left alone"
post open "{\"name\": \"message\", \"text\": \"$TEXT\", \"seconds\": 60}" | grep -Eq '"ok": ?true' || fail "open message"
for _ in 1 2 3 4 5 6 7 8 9 10; do PID=$(find_pid); [ -n "$PID" ] && break; sleep 0.5; done
[ -n "$PID" ] || fail "apps does not name the test program"
echo "ok: apps names the test program (pid $PID)"
if [ "${1:-}" = --one ]; then
  r=$(post close "{\"pid\": $PID}"); echo "close answers: $r"
  echo "$r" | /usr/bin/python3 -c '
import json, sys
r = json.load(sys.stdin)["result"]; c = r["closed"]
sys.exit(0 if len(c) == 1 and c[0]["pid"] == int(sys.argv[1]) and c[0]["how"] == "asked" and not r["services_stopped"] and not r["errors"] else 1)' "$PID" \
    || fail "not closed politely"
  gone=$(find_pid) || fail "apps after the close"
  [ -z "$gone" ] || fail "apps still names it"
  PID=; echo "ok: closed by its close request, apps no longer names it"
fi
s=$(ssh chromium-vm systemctl is-active chromium-vm-agent tailscaled | tr '\n' ' ')
[ "$s" = "active active " ] || fail "services: $s"
echo "ok: chromium-vm-agent and tailscaled active"
echo PASS
