#!/usr/bin/env python3
"""stream-rec-assemble: ONE verified file on Google Drive for every stream of stream.mantraproduction.org whose switch is on.

Marko, 13.12.2026: "In all of my apps for streaming helpers, I need to have a toggle for recording. Recording means should my remote
server virtual machine record on Google Drive the stream. In the past, I had the problems with this. Please check if the file is in one
piece. I want a one-piece file for the whole stream. If it needs to go in multiple pieces, that's fine, but you need to assemble it
after it's done."

MediaMTX (santoshi-relay) writes every ev-<slug> path in fMP4 pieces to /srv/stream-rec/<path>/ (a new piece at every publisher
reconnect and every 10 min). This loop (root; rclone runs as ubuntu, whose remote gdrive: it is):
  1. groups the pieces of a path into STREAMS: pieces with less than GAP minutes (default 3) between the end of one and the start of
     the next belong to the same stream, so a reconnect stays inside one file;
  2. a stream is over when its newest piece has not been written to for GAP minutes (MediaMTX writes every second while on air);
  3. asks the site (GET /api/relay/recording, Bearer RELAY_SYNC_SECRET) whether that event's switch "Record to Google Drive" is on.
     Off: nothing is done (the pieces stay on the VM for MediaMTX's 7 days, nothing goes to Drive). On:
  4. checks every piece (ffprobe), joins them into ONE mp4 (concat, stream copy; re-encoded only when the pieces differ in codec,
     size or sound format), faststart;
  5. VERIFIES the one file: video and audio present, duration = sum of the pieces (within 1 s + 0.05 s a piece), no jump of more than
     1 s between video frames, and a full decode from start to end with zero errors;
  6. uploads it with rclone to gdrive:Mantra Stream Recordings/<date> <title>/<date> <title>.mp4, checks size and MD5 on Drive,
     writes report.json beside it, and only then deletes the pieces;
  7. tells the site (POST /api/relay/recording): the admin shows "Recorded: <link>, <duration>, OK".
State: /var/lib/stream-rec/state.json (every piece ever handled, so nothing is uploaded twice). No key is ever printed.
Why each step: LESSONS.md "13.12.2026 recordings in one piece" (the Santoshi uploader's 1-min pieces, duplicates in later folders).
"""
import datetime as dt, hashlib, json, os, re, shutil, subprocess, sys, time, urllib.parse, urllib.request
from zoneinfo import ZoneInfo

REC = os.environ.get("REC_DIR", "/srv/stream-rec")
OUT = os.environ.get("OUT_DIR", "/srv/stream-rec-out")
STATE = os.environ.get("STATE", "/var/lib/stream-rec/state.json")
SITE = os.environ.get("SITE", "https://stream.mantraproduction.org")
SECRET_FILE = os.environ.get("SECRET_FILE", "/etc/santoshi-relay/sync-secret")
ROOT = os.environ.get("DRIVE_ROOT", "Mantra Stream Recordings")
GAP = float(os.environ.get("GAP_MIN", "3")) * 60
LOOP = int(os.environ.get("LOOP_S", "30"))
RCLONE_USER = os.environ.get("RCLONE_USER", "ubuntu")
HR = ZoneInfo("Europe/Zagreb")
NAME = re.compile(r"^(\d{4})-(\d\d)-(\d\d)_(\d\d)-(\d\d)-(\d\d)-(\d+)\.mp4$")
PATH = re.compile(r"^ev-[a-z0-9-]{1,80}$")


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def load():
    try:
        return json.load(open(STATE))
    except Exception:
        return {"done": {}, "streams": {}}


def save(st):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + ".tmp"; json.dump(st, open(tmp, "w"), indent=1); os.replace(tmp, STATE)


def secret():
    return open(SECRET_FILE).read().strip()


def site(method, body=None):
    req = urllib.request.Request(SITE + "/api/relay/recording", method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + secret(), "Content-Type": "application/json", "User-Agent": "stream-rec-assemble/1"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def tell(slug, rec):
    try:
        site("POST", {"slug": slug, "recording": rec})
    except Exception as e:
        log("site not told:", slug, rec.get("state"), str(e)[:120])


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def rclone(*args):
    return run(["runuser", "-u", RCLONE_USER, "--", "rclone", *args])


def start_of(name):
    m = NAME.match(name)
    return dt.datetime(*map(int, m.groups()[:6]), tzinfo=dt.timezone.utc).timestamp() if m else None


def probe(f):
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,width,height,sample_rate,channels,pix_fmt,profile",
             "-of", "json", f])
    if r.returncode:
        return None
    j = json.loads(r.stdout or "{}")
    streams = j.get("streams", [])
    sig = tuple(sorted((s.get("codec_type"), s.get("codec_name"), s.get("width"), s.get("height"), s.get("pix_fmt"), s.get("sample_rate"), s.get("channels"))
                       for s in streams if s.get("codec_type") in ("video", "audio")))
    try:
        dur = float(j.get("format", {}).get("duration") or 0)
    except ValueError:
        dur = 0
    return {"dur": dur, "sig": sig, "video": any(s.get("codec_type") == "video" for s in streams), "audio": any(s.get("codec_type") == "audio" for s in streams)}


def streams_of(path, st):
    """The pieces of one path grouped into streams (lists of piece names), oldest first; pieces already handled are left out."""
    d = os.path.join(REC, path)
    names = sorted(n for n in os.listdir(d) if NAME.match(n) and (path + "/" + n) not in st["done"])
    groups, last_end = [], None
    for n in names:
        s = start_of(n)
        try:
            end = os.path.getmtime(os.path.join(d, n))
        except FileNotFoundError:
            continue
        if not groups or last_end is None or s - last_end > GAP:
            groups.append([])
        groups[-1].append(n)
        last_end = max(end, last_end or 0)
    return groups


def video_jumps(f):
    """The largest jump between two video frames (s), read from the packet times of the whole file."""
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,dts_time", "-of", "csv=p=0", f])
    ts = []
    for line in r.stdout.splitlines():
        parts = [p for p in line.split(",") if p and p != "N/A"]
        if parts:
            try:
                ts.append(float(parts[-1]))
            except ValueError:
                pass
    ts.sort()
    return max((b - a for a, b in zip(ts, ts[1:])), default=0.0), len(ts)


def md5(f):
    h = hashlib.md5()
    with open(f, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def safe(t):
    return re.sub(r"[\\/:*?\"<>|\n\r\t]+", " ", t or "").strip()[:90] or "stream"


def chat_beside(slug, ev, t0, t1, folder, work):
    """13.12.2026 (Marko: "Together with the stream ... in a text file, put the chat. Same is in Zoom"): the live chat of this stream,
    as the site writes it (GET /api/relay/chat, Zoom-style lines), uploaded beside the recording. Never fails the recording."""
    try:
        q = "slug=%s&from=%d&to=%d" % (urllib.parse.quote(slug), int(t0 * 1000), int(t1 * 1000))
        req = urllib.request.Request(SITE + "/api/relay/chat?" + q, headers={"Authorization": "Bearer " + secret(), "User-Agent": "stream-rec-assemble"})
        r = urllib.request.urlopen(req, timeout=60)
        if r.status == 204:
            log("chat", slug, "no messages"); return
        name = urllib.parse.unquote(r.headers.get("X-Chat-File") or "chat.txt").replace("/", "-")
        f = os.path.join(work, "chat.txt"); open(f, "wb").write(r.read()); os.chmod(f, 0o644)
        u = rclone("copyto", f, f"gdrive:{folder}/{name}")
        log("chat", slug, r.headers.get("X-Chat-Messages"), "messages ->", folder + "/" + name, "ok" if not u.returncode else "upload failed")
    except Exception as e:
        log("chat", slug, "skipped:", str(e)[:160])


def assemble(path, ev, pieces):
    slug, d = ev["slug"], os.path.join(REC, path)
    first = start_of(pieces[0])
    local = dt.datetime.fromtimestamp(first, HR)
    sid = path + "/" + pieces[0]
    base = local.strftime("%Y-%m-%d %H-%M") + " " + safe(ev.get("title") or slug)
    folder = f"{ROOT}/{base}"
    rec = {"id": sid, "state": "assembling", "file": base + ".mp4", "pieces": len(pieces), "started": local.isoformat()}
    tell(slug, rec)
    work = os.path.join(OUT, re.sub(r"[^A-Za-z0-9_.-]", "_", sid))
    shutil.rmtree(work, ignore_errors=True); os.makedirs(work)
    info, bad = [], []
    for n in pieces:
        p = probe(os.path.join(d, n))
        if not p or p["dur"] <= 0:
            bad.append(n)
        else:
            info.append((n, p))
    if not info:
        return {**rec, "state": "failed", "ok": False, "note": "no readable piece (%d unreadable)" % len(bad)}
    total = sum(p["dur"] for _, p in info)
    sigs = {p["sig"] for _, p in info}
    lst = os.path.join(work, "list.txt")
    with open(lst, "w") as fh:
        for n, _ in info:
            fh.write("file '%s'\n" % os.path.join(d, n).replace("'", "'\\''"))
    out = os.path.join(work, "stream.mp4")
    mode = "copy"
    if len(sigs) == 1:
        r = run(["nice", "-n", "10", "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-map", "0", "-c", "copy", "-movflags", "+faststart", out])
    else:   # the publisher came back with another picture size or sound format: one file only by encoding it again
        mode = "re-encoded (pieces differed: %d formats)" % len(sigs)
        v = max((s for _, p in info for s in p["sig"] if s[0] == "video"), key=lambda s: (s[2] or 0) * (s[3] or 0), default=None)
        w, h = (v[2], v[3]) if v else (1280, 720)
        r = run(["nice", "-n", "10", "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst,
                 "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1", "-c:v", "libx264", "-preset", "veryfast",
                 "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", out])
    if r.returncode or not os.path.exists(out):
        return {**rec, "state": "failed", "ok": False, "note": "join failed: " + (r.stderr or "")[-200:]}
    # verification of the ONE file
    p = probe(out) or {"dur": 0, "video": False, "audio": False}
    tol = 1.0 + 0.05 * len(info)
    jump, frames = video_jumps(out)
    dec = run(["nice", "-n", "10", "ffmpeg", "-v", "error", "-i", out, "-f", "null", "-"])
    errs = [l for l in (dec.stderr or "").splitlines() if l.strip()]
    checks = {
        "videoAndAudio": p["video"] and p["audio"],
        "durationMatchesPieces": abs(p["dur"] - total) <= tol,
        "noGapOver1s": jump <= 1.0,
        "decodesStartToEnd": dec.returncode == 0 and not errs,
    }
    ok = all(checks.values())
    size = os.path.getsize(out)
    report = {"event": slug, "title": ev.get("title"), "path": path, "file": base + ".mp4", "started": local.isoformat(),
              "ended": dt.datetime.fromtimestamp(os.path.getmtime(os.path.join(d, pieces[-1])), HR).isoformat(),
              "duration": round(p["dur"], 3), "piecesDuration": round(total, 3), "pieces": len(info), "unreadablePieces": bad,
              "join": mode, "videoFrames": frames, "largestFrameJump": round(jump, 3), "decodeErrors": errs[:20], "checks": checks, "ok": ok,
              "size": size, "md5": md5(out), "made": dt.datetime.now(HR).isoformat()}
    tell(slug, {**rec, "state": "uploading", "duration": round(p["dur"], 1)})
    remote = f"gdrive:{folder}/{base}.mp4"
    os.chmod(work, 0o755); os.chmod(out, 0o644)
    u = rclone("copyto", out, remote, "--drive-chunk-size", "64M", "--retries", "5")
    if u.returncode:
        return {**rec, "state": "failed", "ok": False, "note": "upload failed: " + (u.stderr or "")[-200:]}
    ls = rclone("lsjson", "--hash", "--files-only", f"gdrive:{folder}")
    item = next((x for x in json.loads(ls.stdout or "[]") if x.get("Name") == base + ".mp4"), None)
    up_ok = bool(item) and item.get("Size") == size and (item.get("Hashes", {}).get("md5") or item.get("Hashes", {}).get("MD5")) == report["md5"]
    report["drive"] = {"path": folder + "/" + base + ".mp4", "id": (item or {}).get("ID"), "sizeOk": bool(item) and item.get("Size") == size,
                       "md5Ok": up_ok}
    link = "https://drive.google.com/file/d/%s/view" % item["ID"] if item and item.get("ID") else ""
    rj = os.path.join(work, "report.json"); json.dump(report, open(rj, "w"), indent=1); os.chmod(rj, 0o644)
    rclone("copyto", rj, f"gdrive:{folder}/{base} report.json")
    if not up_ok:
        return {**rec, "state": "failed", "ok": False, "link": link, "note": "Drive copy does not match (size/MD5): pieces kept"}
    chat_beside(slug, ev, first, os.path.getmtime(os.path.join(d, pieces[-1])), folder, work)
    # the Drive copy is verified: only now the pieces go
    for n in pieces:
        try:
            os.remove(os.path.join(d, n))
        except FileNotFoundError:
            pass
    shutil.rmtree(work, ignore_errors=True)
    note = "" if ok else "check failed: " + ", ".join(k for k, v in checks.items() if not v)
    if bad:
        note = (note + "; " if note else "") + "%d unreadable piece(s) left out" % len(bad)
    return {**rec, "state": "done", "ok": ok, "link": link, "duration": round(p["dur"], 1), "note": note, "md5": "ok", "join": mode.split(" ")[0]}


def once(st):
    try:
        evs = {e["path"]: e for e in site("GET").get("events", [])}
    except Exception as e:
        log("site not reachable:", str(e)[:120]); return
    now = time.time()
    for path in sorted(os.listdir(REC)):
        if not PATH.match(path) or not os.path.isdir(os.path.join(REC, path)):
            continue
        ev = evs.get(path)
        groups = streams_of(path, st)
        for g in groups:
            sid = path + "/" + g[0]
            newest = max(os.path.getmtime(os.path.join(REC, path, n)) for n in g)
            live = now - newest < GAP
            if not ev or not ev.get("record"):
                continue            # switch off (or no event): nothing goes to Drive; MediaMTX deletes the pieces after 7 days
            since = ev.get("recordSince")   # only streams still on air when the switch went on, or newer (not old tests on the same path)
            if since:
                try:
                    if newest < dt.datetime.fromisoformat(since.replace("Z", "+00:00")).timestamp():
                        continue
                except ValueError:
                    pass
            if st["streams"].get(sid) == "failed":
                continue            # reported to the admin; the pieces are kept for a look by hand
            if live:
                if st["streams"].get(sid) != "recording":
                    st["streams"][sid] = "recording"; save(st)
                    tell(ev["slug"], {"id": sid, "state": "waiting", "pieces": len(g), "file": ""})
                continue
            log("assemble", sid, len(g), "pieces")
            res = assemble(path, ev, g)
            log("result", sid, res.get("state"), res.get("ok"), res.get("note", ""))
            tell(ev["slug"], res)
            st["streams"][sid] = res.get("state")
            if res.get("state") == "done":
                for n in g:
                    st["done"][path + "/" + n] = sid
            save(st)


def main():
    os.makedirs(OUT, exist_ok=True)
    st = load()
    if "--once" in sys.argv:
        once(st); return
    while True:
        try:
            once(st)
        except Exception as e:
            log("loop error:", str(e)[:200])
        time.sleep(LOOP)


if __name__ == "__main__":
    main()
