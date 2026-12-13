#!/usr/bin/env python3
"""relay-keys-sync (13.12.2026): the per-event OBS stream keys of stream.mantraproduction.org on the santoshi-relay.

Marko, 13.12.2026: "a streaming key so I can stream from OBS ... a random button to randomly generate a new key."
Every 15 s it reads https://stream.mantraproduction.org/api/relay/keys (Bearer = /etc/santoshi-relay/sync-secret, root 600) and
writes the answer, as MediaMTX internal users, between the two marker lines of /etc/mediamtx/mediamtx.yml:
    - user: obs / pass: "sha256:<hash>" / publish on exactly that event path (ev-<name> only; never santoshi, pixel or cam-*)
MediaMTX reloads ONLY its user list for such a change (authInternalUsers → ReloadInternalUsers, MediaMTX v1.21.3 core.go):
nothing on air is dropped (tested 13.12.2026 with a live SRT publisher). Only the hashes come here, never a key.
The site unreachable, or a bad answer → the file stays as it is (the last good keys keep working). The block is also restored if
apply-config.sh rewrote the file from the template. Writes atomically (temp file + rename, root:mediamtx 640), YAML checked first.
    relay_keys_sync.py            loop (systemd relay-keys-sync.service)
    relay_keys_sync.py --once     one pass, prints what it did (paths only)"""
import json, os, re, sys, time, urllib.request, tempfile, yaml
CONF = os.environ.get("RKS_CONF", "/etc/mediamtx/mediamtx.yml")
URL = os.environ.get("RKS_URL", "https://stream.mantraproduction.org/api/relay/keys")
SECRET = os.environ.get("RKS_SECRET_FILE", "/etc/santoshi-relay/sync-secret")
EVERY = int(os.environ.get("RKS_EVERY", "15"))
BEGIN = "  # BEGIN obs-keys (relay-keys-sync writes this block from stream.mantraproduction.org; do not edit by hand)"
END = "  # END obs-keys"
PATH = re.compile(r"^ev-[a-z0-9-]{1,80}$"); HASH = re.compile(r"^sha256:[A-Za-z0-9+/]{43}=$")
def log(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)
def fetch():
    sec = open(SECRET).read().strip()
    r = urllib.request.Request(URL, headers={"Authorization": "Bearer " + sec, "User-Agent": "relay-keys-sync/1"})
    with urllib.request.urlopen(r, timeout=10) as x: d = json.load(x)
    keys = d.get("keys")
    if not isinstance(keys, list) or len(keys) > 500: raise ValueError("bad answer")
    out = sorted({(k["path"], k["hash"]) for k in keys if isinstance(k, dict) and PATH.match(str(k.get("path", ""))) and HASH.match(str(k.get("hash", "")))})
    return out
def block(keys):
    lines = [BEGIN]
    for p, h in keys:
        lines += ["  - user: obs", '    pass: "%s"' % h, "    ips: []", "    permissions:", "      - action: publish", "        path: %s" % p]
    return lines + [END]
def apply(keys):
    text = open(CONF).read(); lines = text.split("\n")
    if BEGIN not in lines or END not in lines: log("no obs-keys markers in", CONF, "- nothing written"); return False
    a, b = lines.index(BEGIN), lines.index(END)
    if b < a: log("markers out of order - nothing written"); return False
    new = lines[:a] + block(keys) + lines[b + 1:]
    if new == lines: return False
    t = "\n".join(new); y = yaml.safe_load(t); y0 = yaml.safe_load(text)
    others = lambda c: [u for u in c["authInternalUsers"] if u.get("user") != "obs"]
    if others(y) != others(y0) or y.get("authMethod", "internal") != "internal": raise ValueError("would change more than the obs users")
    st = os.stat(CONF); d = os.path.dirname(CONF)
    fd, tmp = tempfile.mkstemp(prefix=".mediamtx.yml.", dir=d)
    try:
        os.write(fd, t.encode()); os.fchmod(fd, 0o640); os.fchown(fd, st.st_uid, st.st_gid); os.fsync(fd); os.close(fd)
        os.replace(tmp, CONF)
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass
        raise
    log("obs keys written:", len(keys), "paths:", ", ".join(p for p, _ in keys) or "(none)")
    return True
def once():
    try: keys = fetch()
    except Exception as e: log("site not read (%s): keys unchanged" % type(e).__name__); return
    try: apply(keys)
    except Exception as e: log("not written:", e)
if __name__ == "__main__":
    if "--once" in sys.argv: once(); sys.exit()
    log("relay-keys-sync every", EVERY, "s:", URL)
    while True:
        once(); time.sleep(EVERY)
