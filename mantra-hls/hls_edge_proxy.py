#!/usr/bin/env python3
"""mantra-hls-proxy (13.12.2026): the origin behind https://hls.mantraproduction.org (Cloudflare Tunnel), so Cloudflare carries the
viewers of stream.mantraproduction.org and the VM sends each piece of video out about once, whatever the number of viewers.
Marko, 13.12.2026: "Cloudflare is taking the weight of this streaming, so we can have even a few thousand people ... Delay 10 seconds,
20 seconds, no problem."

Why a shim and not MediaMTX directly: MediaMTX (v1.21.3, hlsVariant lowLatency) answers every viewer through its own session (cookie
hlsSession, 302 cookieCheck dance, 401 on the media playlist without it) and sends "private, no-cache": nothing could be cached at the
edge. Changing MediaMTX's HLS settings would touch the live paths, so this shim sits in front of it instead:
  * ONE MediaMTX session per stream, held here; viewers get no cookie and no redirect.
  * playlists rewritten to PLAIN HLS (the LL-HLS part/preload/skip/server-control lines removed, so players never send blocking
    reloads), fetched from MediaMTX at most once per PL_TTL and shared; Cache-Control public, max-age=1, s-maxage=1.
  * segments and init (<muxer-random-prefix>_<track>_segN.mp4, a name never reused) answered public, max-age=86400, immutable;
    a small in-memory LRU plus one-fetch-per-name means MediaMTX sees each piece about once.
  * only GET/HEAD /<ev-path or santoshi>/<name>.(m3u8|mp4); everything else 404. Listens on 127.0.0.1 only. No viewer data kept.
  * counts every STAT_EVERY s in the journal and on GET http://127.0.0.1:18889/_stats (not reachable through the tunnel: its
    ingress only passes the stream paths): requests from Cloudflare vs fetches from MediaMTX = the cache proof.
"""
import collections, http.client, http.server, json, re, ssl, threading, time, urllib.parse
LISTEN = ("127.0.0.1", 18889)
UP_HOST, UP_PORT, UP_SNI = "127.0.0.1", 8888, "relay.ples-duse.org"
PATH = re.compile(r"^/(ev-[a-z0-9-]{1,80}|santoshi)/([A-Za-z0-9_.-]{1,96})\.(m3u8|mp4)$")
PL_TTL, INDEX_TTL, STAT_EVERY = 0.5, 2.0, 30
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE   # loopback to MediaMTX's own TLS port
lock = threading.Lock()
stat, total = collections.Counter(), collections.Counter()
def count(k, n=1):
    with lock: stat[k] += n; total[k] += n
def reporter():
    while True:
        time.sleep(STAT_EVERY)
        with lock: line = " ".join(f"{k}={v}" for k, v in sorted(stat.items())); stat.clear()
        if line: print(f"{STAT_EVERY}s: {line}", flush=True)

local = threading.local()
def up(path, cookie, timeout=10):
    """GET from MediaMTX over a kept-alive TLS connection (one per thread). Returns status, headers, body."""
    for attempt in range(2):
        c = getattr(local, "c", None)
        if c is None: c = local.c = http.client.HTTPSConnection(UP_HOST, UP_PORT, context=CTX, timeout=timeout)
        try:
            c.timeout = timeout
            c.request("GET", path, headers={"host": f"{UP_SNI}:{UP_PORT}", "cookie": cookie})
            r = c.getresponse(); body = r.read()
            if r.getheader("connection", "").lower() == "close": c.close(); local.c = None
            return r.status, r.headers, body
        except (http.client.HTTPException, OSError):
            try: c.close()
            except Exception: pass
            local.c = None
            if attempt: raise

sess = {}   # stream -> "hlsSession=..."
def new_session(stream):
    count("upstream_index")
    st, h, body = up(f"/{stream}/index.m3u8?cookieCheck=1", "cookieCheck=1")
    m = re.search(r"hlsSession=[^;,\s]+", h.get("set-cookie", "") or "") if st == 200 else None
    with lock:
        if m: sess[stream] = m.group(0)
        else: sess.pop(stream, None)
    return st, body

def fetch(stream, name):
    """A media playlist or a piece, inside this shim's own session (renewed once if MediaMTX forgot it)."""
    for _ in range(2):
        s = sess.get(stream)
        if not s:
            st, _b = new_session(stream)
            s = sess.get(stream)
            if not s: return (st if st in (404,) else 502), b""
        count("upstream_" + ("playlist" if name.endswith(".m3u8") else "piece"))
        st, _h, body = up(f"/{stream}/{name}", "cookieCheck=1; " + s, timeout=15)
        if st in (401, 403) or 300 <= st < 400:
            with lock: sess.pop(stream, None)
            continue
        return st, body
    return 502, b""

LL = re.compile(rb"^#EXT-X-(PART|PART-INF|PRELOAD-HINT|SERVER-CONTROL|RENDITION-REPORT|SKIP)\b[^\n]*\n?", re.M)
def plain(body):
    b = LL.sub(b"", body)
    lines = b.rstrip(b"\n").split(b"\n")
    # a trailing date or EXTINF without its segment (the segment still being written) must not end the list
    while lines and (lines[-1].startswith(b"#EXT-X-PROGRAM-DATE-TIME") or lines[-1].startswith(b"#EXTINF") or not lines[-1].strip()): lines.pop()
    return b"\n".join(lines) + b"\n"

plc, keylocks = {}, {}
def keylock(key):
    with lock: return keylocks.setdefault(key, threading.Lock())
def playlist(stream, name):
    key = (stream, name)
    hit = plc.get(key)
    if hit and hit[0] > time.monotonic(): count("playlist_shared"); return 200, hit[1]
    with keylock(key):   # one upstream fetch per playlist at a time; the others wait and take its copy
        hit = plc.get(key)
        if hit and hit[0] > time.monotonic(): count("playlist_shared"); return 200, hit[1]
        st, body = new_session(stream) if name == "index.m3u8" else fetch(stream, name)
        if st != 200:
            plc.pop(key, None); return st, b""
        body = plain(body)
        plc[key] = (time.monotonic() + (INDEX_TTL if name == "index.m3u8" else PL_TTL), body)
        return 200, body

pieces, PIECES_MAX = collections.OrderedDict(), 120   # ~2 s pieces of video and audio: about a minute of the newest
def piece(stream, name):
    key = (stream, name)
    with lock:
        b = pieces.get(key)
        if b is not None: pieces.move_to_end(key)
    if b is not None: count("piece_shared"); return 200, b
    with keylock(key):
        with lock: b = pieces.get(key)
        if b is not None: count("piece_shared"); return 200, b
        st, body = fetch(stream, name)
        if st == 200:
            with lock:
                pieces[key] = body
                while len(pieces) > PIECES_MAX: k, _ = pieces.popitem(last=False); keylocks.pop(k, None)
        return st, body

class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def send(self, st, body, ctype, cc):
        self.send_response(st); self.send_header("content-type", ctype); self.send_header("content-length", str(len(body)))
        self.send_header("cache-control", cc); self.send_header("access-control-allow-origin", "*"); self.end_headers()
        if self.command == "GET": self.wfile.write(body)
    def do_HEAD(self): self.do_GET()
    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        if u.path == "/_stats" and not self.headers.get("cf-ray"):
            with lock: j = json.dumps(dict(total)).encode()
            return self.send(200, j, "application/json", "no-store")
        m = PATH.match(u.path)
        if not m: return self.send(404, b"not found", "text/plain", "no-store")
        stream, base, ext = m.groups(); name = f"{base}.{ext}"
        count("req_" + ("playlist" if ext == "m3u8" else "piece"))
        try:
            st, body = playlist(stream, name) if ext == "m3u8" else piece(stream, name)
        except Exception:
            count("error"); return self.send(502, b"relay error", "text/plain", "no-store")
        if st != 200:
            return self.send(404 if st == 404 else 502, b"not live" if st == 404 else b"relay error", "text/plain", "no-store")
        if ext == "m3u8":
            return self.send(200, body, "application/vnd.apple.mpegurl", "public, max-age=1, s-maxage=1")
        return self.send(200, body, "video/mp4", "public, max-age=86400, s-maxage=86400, immutable")

if __name__ == "__main__":
    threading.Thread(target=reporter, daemon=True).start()
    http.server.ThreadingHTTPServer.daemon_threads = True
    http.server.ThreadingHTTPServer(LISTEN, H).serve_forever()
