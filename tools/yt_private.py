#!/usr/bin/env python3
# On chromium-vm: upload one video to YouTube Studio as PRIVATE (from yt_upload.py + yt_unlisted.py, 10.12.2026).
#   yt_private.py <channel-id> <video> <title> <description>      Refuses to press the final button unless PRIVATE is the only checked radio.
import sys, json, time, urllib.request, websocket
CH, video, title, desc = sys.argv[1:5]
B = "http://127.0.0.1:9222"
tabs = json.load(urllib.request.urlopen(B + "/json/list"))
t0 = [t for t in tabs if t["type"] == "page" and "studio.youtube.com/channel/" + CH in t["url"]]
if not t0: sys.exit("no Studio tab of this channel is open")
ws = websocket.create_connection(t0[0]["webSocketDebuggerUrl"], timeout=180, suppress_origin=True); n = [0]
def call(m, **p):
    n[0] += 1; ws.send(json.dumps({"id": n[0], "method": m, "params": p}))
    while True:
        r = json.loads(ws.recv())
        if r.get("id") == n[0]:
            if "error" in r: raise RuntimeError(m + ": " + str(r["error"]))
            return r["result"]
def js(e): return call("Runtime.evaluate", expression=e, returnByValue=True, awaitPromise=True, userGesture=True).get("result", {}).get("value")
def wait(e, secs, what):
    t = time.time()
    while time.time() - t < secs:
        if js(e): return True
        time.sleep(1)
    sys.exit("timeout: " + what)
for d in ("Runtime", "DOM", "Page"): call(d + ".enable")
call("Page.navigate", url=f"https://studio.youtube.com/channel/{CH}/videos/upload?d=ud")
wait("!!document.querySelector('input[type=file]')", 60, "file input")
obj = call("Runtime.evaluate", expression="document.querySelector('input[type=file]')")["result"]["objectId"]
call("DOM.setFileInputFiles", files=[video], objectId=obj); print("file handed over", flush=True)
wait("document.querySelectorAll('#textbox').length>=2", 120, "title box"); time.sleep(2)
print("title in page:", js("[...document.querySelectorAll('#textbox')][0].innerText.trim()"), flush=True)
js("document.querySelector('[name=VIDEO_MADE_FOR_KIDS_NOT_MFK]').click()")
for k in range(3):
    time.sleep(2); wait("(()=>{const b=document.querySelector('#next-button'); return b && !b.hasAttribute('disabled')})()", 180, "Next")
    js("document.querySelector('#next-button').click()")
time.sleep(3)
def checked(): return [a for a, b in json.loads(js("JSON.stringify([...document.querySelectorAll('tp-yt-paper-radio-button')].map(r=>[r.getAttribute('name'),r.getAttribute('aria-checked')]))")) if b == "true" and a in ("PRIVATE", "UNLISTED", "PUBLIC")]
for k in range(5):
    if checked() == ["PRIVATE"]: break
    js("document.querySelector('[name=PRIVATE]').scrollIntoView({block:'center'})"); time.sleep(1)
    x, y = json.loads(js("JSON.stringify((q=>[Math.round(q.x+12),Math.round(q.y+q.height/2)])((document.querySelector('[name=PRIVATE] #radioContainer')||document.querySelector('[name=PRIVATE]')).getBoundingClientRect()))"))
    call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y); time.sleep(0.4)
    call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1); time.sleep(0.1)
    call("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1); time.sleep(1.5)
print("visibility checked:", checked(), flush=True)
if checked() != ["PRIVATE"]: sys.exit("REFUSING: Private not confirmed; nothing saved")
wait("/Checks complete|Upload complete|Processing|finished|SD|HD/i.test((document.querySelector('ytcp-uploads-dialog .progress-label')||{innerText:''}).innerText) && !/Uploading/i.test((document.querySelector('ytcp-uploads-dialog .progress-label')||{innerText:''}).innerText)", 900, "upload to finish")
print("progress:", js("(document.querySelector('ytcp-uploads-dialog .progress-label')||{innerText:'?'}).innerText"), flush=True)
link = js("(document.querySelector('ytcp-uploads-dialog a.ytcp-video-info, ytcp-uploads-dialog .video-url-fadeable a')||{href:''}).href"); print("link:", link, flush=True)
js("document.querySelector('#done-button').click()"); time.sleep(5)
print("after save:", (js("(document.querySelector('ytcp-video-share-dialog,ytcp-prechecks-warning-dialog')||{innerText:'(dialog closed)'}).innerText.slice(0,160)") or "").replace("\n", " / "))
