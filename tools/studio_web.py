"""小克工作室的本機伺服器：python studio_web.py [--no-browser]   (http://127.0.0.1:8765，只聽本機)

平常不直接跑它，而是用 studio_app.pyw（或 /xiaoke studio）開：那會在背景起這個伺服器，再開一個 Edge app 視窗。

API
  GET  /                       介面（studio_web.html）
  GET  /api/library            原圖、成品（含版面記錄、縮圖有無）、Claude 那邊的狀態
  GET  /api/state              Claude 那邊（mod 寫的 code/.studio/state.json）＋是否連著
  GET  /api/job?name=<成品>     存檔時一起存的 job（重新編輯用）
  GET  /img/<原圖>  /done/<成品>  /thumb/<成品>  /out/<轉換結果>
  POST /api/upload             body = 圖檔位元組，header X-Name = encodeURIComponent(檔名)；.svg 直接收進 code/done
  POST /api/lines              {image, crop, thr, fine, mode} -> 線稿 PNG
  POST /api/convert            {image, job} -> {ok, log, stats, files}
  POST /api/save               {file, as, image?} -> 存進 code/done，順便存 job、做縮圖、通知 mod
  POST /api/delete             {name, original: bool} -> 刪成品（和縮圖、job），可一起刪原圖
  POST /api/delete-image       {name, outputs: bool} -> 刪原圖，可一起刪它的成品
  POST /api/bridge             {action: preview|all|refresh, key} -> 寫 code/.studio/inbox.json 給 mod
  POST /api/open               {which: code|done|out}
  POST /api/ping               視窗每 20 秒打一次；--idle-exit 時，最後一個視窗關掉後伺服器自己結束
"""
import json
import os
import re
import shutil
import sys
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CODE = os.path.join(ROOT, "code")
DONE = os.path.join(CODE, "done")
THUMBS = os.path.join(DONE, ".thumbs")
JOBS = os.path.join(DONE, ".jobs")
STUDIO = os.path.join(CODE, ".studio")
OUT = os.path.join(ROOT, "jobs", "out", "web")
EXT = (".png", ".jpg", ".jpeg", ".webp")
PORT = 8765
sys.path.insert(0, HERE)
import proc  # noqa: E402

LOCK = threading.Lock()  # one conversion at a time
LAST_PING = {"t": 0.0, "seen": False}
SLOTS = ("morning", "day", "dusk", "evening", "late")


def safe_name(name, folder, exts):
    """A plain file name inside folder, with one of exts, that exists."""
    base = os.path.basename(name)
    p = os.path.normpath(os.path.join(folder, base))
    if base != name or os.path.dirname(p) != os.path.normpath(folder) or not base.lower().endswith(exts) or not os.path.isfile(p):
        raise ValueError(f"找不到 {name}")
    return p


def safe_image(name):
    return safe_name(name, CODE, EXT)


def record(path):
    try:
        with open(path, encoding="utf-8") as f:
            head = f.read(3000)
    except OSError:
        return {}
    m = re.search(r"<!--xk:(\{.*?\})-->", head)
    try:
        return json.loads(m.group(1)) if m else {}
    except ValueError:
        return {}


def split_tag(name):
    stem = name[:-4] if name.lower().endswith(".svg") else name
    base, _, tag = stem.rpartition(".")
    return (base, tag) if base and tag in SLOTS else (stem, "")


def mod_state():
    p = os.path.join(STUDIO, "state.json")
    try:
        st = json.load(open(p, encoding="utf-8"))
        st["connected"] = time.time() - os.path.getmtime(p) < 45
        return st
    except (OSError, ValueError):
        return {"connected": False}


def library():
    images = sorted(f for f in os.listdir(CODE) if f.lower().endswith(EXT)) if os.path.isdir(CODE) else []
    done = []
    sources = set()
    if os.path.isdir(DONE):
        for f in sorted(os.listdir(DONE)):
            p = os.path.join(DONE, f)
            if not f.lower().endswith(".svg") or not os.path.isfile(p):
                continue
            rec = record(p)
            base, tag = split_tag(f)
            src = rec.get("src") or ""
            sources.add(os.path.splitext(src)[0].lower() if src else base.lower())
            done.append({
                "name": f, "base": base, "tag": tag, "src": src, "chars": os.path.getsize(p),
                "mtime": os.path.getmtime(p), "follow": bool(rec), "side": rec.get("side"),
                "thumb": os.path.isfile(os.path.join(THUMBS, f)),
                "job": os.path.isfile(os.path.join(JOBS, os.path.splitext(f)[0] + ".job.json")),
            })
    imgs = [{"name": n, "size": os.path.getsize(os.path.join(CODE, n)), "converted": os.path.splitext(n)[0].lower() in sources,
             "outputs": outputs_of(n)} for n in images]
    return {"images": imgs, "done": done, "state": mod_state()}


def read_crop(path, crop):
    img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
    if crop:
        h, w = img.shape[:2]
        x0, y0, x1, y1 = crop
        img = img[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
    return img


def lines_png(path, crop, thr, fine=False, mode="model"):
    import trace as T

    m = T.line_map_for(read_crop(path, crop), fine, mode, thr)
    # threshold before shrinking: thin lines would average away to grey and disappear
    m = np.where(m < thr, 0, 255).astype(np.uint8)
    s = min(1.0, (1900 if fine else 1100) / max(m.shape))
    if s < 1:
        m = cv2.resize(m, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return cv2.imencode(".png", m)[1].tobytes()


def convert(req):
    name = req["image"]
    stem = os.path.splitext(name)[0]
    job = dict(req["job"])
    job["image"] = safe_image(name)
    os.makedirs(OUT, exist_ok=True)
    job["out"] = os.path.join(OUT, stem + ".svg")
    jp = os.path.join(OUT, stem + ".job.json")
    job.pop("slots", None)  # one picture only; the time-slot tag is chosen when saving
    json.dump(job, open(jp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    for f in os.listdir(OUT):  # old results of this image
        if f.startswith(stem + ".") and f.endswith((".svg", ".png")):
            try:
                os.remove(os.path.join(OUT, f))
            except OSError:
                pass
    t0 = time.time()
    r = proc.run([sys.executable, os.path.join(HERE, "studio.py"), jp, "--slots", "none", "--stage", "final"],
                 capture_output=True, text=True, encoding="utf-8", errors="replace",
                 env={**os.environ, "PYTHONUTF8": "1"})
    log = (r.stdout + r.stderr)[-2000:]
    if r.returncode:
        hint = "（Windows 子程序啟動失敗，已自動重試 2 次；關掉工作室再開一次通常就好）" if r.returncode in proc.DLL_INIT_FAILED else ""
        return {"ok": False, "log": f"結束碼 {r.returncode}{hint}\n{log}".strip()}
    stats = None
    progress = parse_progress(r.stdout)
    for ln in r.stdout.splitlines():
        if ln.startswith("STATS "):
            try:
                stats = json.loads(ln[6:])
            except ValueError:
                pass
    out = os.path.join(OUT, stem + ".svg")
    if not os.path.isfile(out):
        return {"ok": False, "log": log or "沒有產生 SVG"}
    return {"ok": True, "log": log, "stats": stats, "progress": progress, "seconds": round(time.time() - t0, 1),
            "files": [{"name": stem + ".svg", "chars": os.path.getsize(out)}]}


def parse_progress(out):
    """Every squeeze step trace.py printed (PROG lines): [{l: layer, i: step, n: chars, max: budget, ...}]."""
    res = []
    for ln in out.splitlines():
        if ln.startswith("PROG "):
            try:
                res.append(json.loads(ln[5:]))
            except ValueError:
                pass
    return res


def write_inbox(action, key=""):
    os.makedirs(STUDIO, exist_ok=True)
    msg = {"id": uuid.uuid4().hex[:12], "action": action, "key": key, "at": time.time()}
    tmp = os.path.join(STUDIO, "inbox.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(msg, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(STUDIO, "inbox.json"))
    return msg["id"]


def make_thumb_async(name):
    def run():
        proc.run([sys.executable, os.path.join(HERE, "thumbs.py"), name], capture_output=True)
        write_inbox("refresh")

    threading.Thread(target=run, daemon=True).start()


def save(req):
    src = os.path.join(OUT, os.path.basename(req["file"]))
    dst_name = os.path.basename(req["as"])
    if not dst_name.lower().endswith(".svg") or not os.path.isfile(src) or dst_name.startswith("."):
        raise ValueError("檔名不對")
    os.makedirs(DONE, exist_ok=True)
    os.makedirs(JOBS, exist_ok=True)
    dst = os.path.join(DONE, dst_name)
    shutil.copyfile(src, dst)
    jp = os.path.splitext(src)[0] + ".job.json"
    if os.path.isfile(jp):
        shutil.copyfile(jp, os.path.join(JOBS, os.path.splitext(dst_name)[0] + ".job.json"))
    make_thumb_async(dst_name)
    write_inbox("refresh", "my:" + dst_name)
    return {"ok": True, "saved": dst_name}


def delete(req):
    name = req["name"]
    p = safe_name(name, DONE, (".svg",))
    rec = record(p)
    base, _ = split_tag(name)
    removed = [name]
    os.remove(p)
    for extra in (os.path.join(THUMBS, name), os.path.join(JOBS, os.path.splitext(name)[0] + ".job.json")):
        if os.path.isfile(extra):
            os.remove(extra)
    if req.get("original"):
        # the original: the record's src, else a picture with the same base name; only when no other result uses it
        want = os.path.splitext(rec.get("src") or base)[0].lower()
        still = any(split_tag(f)[0].lower() == want or os.path.splitext(record(os.path.join(DONE, f)).get("src", ""))[0].lower() == want
                    for f in os.listdir(DONE) if f.lower().endswith(".svg"))
        if not still:
            for f in os.listdir(CODE):
                if f.lower().endswith(EXT) and os.path.splitext(f)[0].lower() == want:
                    os.remove(os.path.join(CODE, f))
                    removed.append(f)
                    for side in (os.path.join(CODE, os.path.splitext(f)[0] + ".json"),):
                        if os.path.isfile(side):
                            os.remove(side)
    write_inbox("refresh")
    return {"ok": True, "removed": removed}


def outputs_of(image):
    """Results in code/done made from this original: by the record's src, else by the same base name."""
    want = os.path.splitext(image)[0].lower()
    found = []
    for f in sorted(os.listdir(DONE)) if os.path.isdir(DONE) else []:
        if not f.lower().endswith(".svg"):
            continue
        src = record(os.path.join(DONE, f)).get("src") or ""
        if (os.path.splitext(src)[0].lower() if src else split_tag(f)[0].lower()) == want:
            found.append(f)
    return found


def delete_image(req):
    """Delete an original (and its tune sidecar); with outputs=True also every result made from it."""
    name = req["name"]
    p = safe_image(name)
    removed = [name]
    os.remove(p)
    side = os.path.splitext(p)[0] + ".json"
    if os.path.isfile(side):
        os.remove(side)
    if req.get("outputs"):
        for f in outputs_of(name):
            for q in (os.path.join(DONE, f), os.path.join(THUMBS, f), os.path.join(JOBS, os.path.splitext(f)[0] + ".job.json")):
                if os.path.isfile(q):
                    os.remove(q)
            removed.append(f)
    write_inbox("refresh")
    return {"ok": True, "removed": removed}


MAX_SVG = 131072  # the desktop app's limit for a backdrop


def import_svg(stem, data):
    """A ready-made SVG (drawn elsewhere, an official example, another mod's scene) goes straight into code/done."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("SVG 要是 UTF-8 文字檔")
    if not re.search(r"<svg\b", text, re.I):
        raise ValueError("這不是 SVG")
    if len(text) > MAX_SVG:
        raise ValueError(f"有 {len(text)} 字元，Claude 背景上限是 {MAX_SVG}")
    if re.search(r"<image\b|data:image/", text, re.I):
        raise ValueError("裡面嵌了點陣圖，背景只收純向量：把原圖用「加入圖片」轉換")
    if re.search(r"<script\b|<foreignObject\b|\son\w+\s*=", text, re.I):
        raise ValueError("含 script、事件屬性或 foreignObject，背景不收")
    os.makedirs(DONE, exist_ok=True)
    final, i = stem + ".svg", 2
    while os.path.exists(os.path.join(DONE, final)):
        final, i = f"{stem} ({i}).svg", i + 1
    with open(os.path.join(DONE, final), "w", encoding="utf-8") as f:
        f.write(text)
    make_thumb_async(final)
    write_inbox("refresh", "my:" + final)
    return {"ok": True, "name": final, "svg": True, "chars": len(text)}


def upload(name, data):
    base = os.path.basename(name or "").strip()
    stem, ext = os.path.splitext(base)
    ext = ext.lower()
    if ext == ".svg":
        return import_svg(re.sub(r'[\\/:*?"<>|]+', "_", stem).strip(". ") or "image", data)
    if ext not in EXT:
        raise ValueError("只收 png、jpg、webp、svg")
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("讀不出這張圖")
    stem = re.sub(r'[\\/:*?"<>|]+', "_", stem).strip(". ") or "image"
    os.makedirs(CODE, exist_ok=True)
    final, i = stem + ext, 2
    while os.path.exists(os.path.join(CODE, final)):
        final, i = f"{stem} ({i}){ext}", i + 1
    with open(os.path.join(CODE, final), "wb") as f:
        f.write(data)
    return {"ok": True, "name": final, "w": int(img.shape[1]), "h": int(img.shape[0])}


LOCAL_HOSTS = (f"127.0.0.1:{PORT}", f"localhost:{PORT}")


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def foreign(self):
        """True for requests a web page elsewhere could send: another Host (DNS rebinding) or another Origin (CSRF).
        Without this any site open in the browser could POST /api/delete-image to 127.0.0.1:8765."""
        if self.headers.get("Host", "") not in LOCAL_HOSTS:
            return True
        origin = self.headers.get("Origin")
        return origin is not None and origin not in tuple("http://" + h for h in LOCAL_HOSTS)

    def send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if ctype.startswith("image/svg"):  # an SVG opened on its own must not run script on this origin
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; sandbox")
        self.end_headers()
        self.wfile.write(body)

    def file(self, path, ctype):
        with open(path, "rb") as f:
            self.send(200, f.read(), ctype)

    def do_GET(self):
        if self.foreign():
            return self.send(403, {"error": "forbidden"})
        u = urlparse(self.path)
        path = unquote(u.path)
        q = parse_qs(u.query)
        try:
            if path in ("/", "/index.html"):
                return self.file(os.path.join(HERE, "studio_web.html"), "text/html; charset=utf-8")
            if path == "/manifest.webmanifest":
                return self.send(200, {
                    "name": "小克工作室", "short_name": "小克工作室", "start_url": "/", "display": "standalone",
                    "background_color": "#1f1c19", "theme_color": "#1f1c19",
                    "icons": [{"src": "/icon.png", "sizes": "256x256", "type": "image/png"},
                              {"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml"}],
                }, "application/manifest+json")
            if path in ("/icon.svg", "/icon.png", "/favicon.ico"):
                f = {"/icon.svg": "studio_icon.svg", "/icon.png": "studio_icon.png", "/favicon.ico": "studio_icon.ico"}[path]
                ct = {".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon"}[os.path.splitext(f)[1]]
                return self.file(os.path.join(HERE, f), ct)
            if path == "/make-colors.js":  # 介面配色用和 mod 同一支程式算，預覽才會準
                return self.file(os.path.join(ROOT, "plugin", "xiaoke-plus", "hooks", "make-colors.js"), "text/javascript; charset=utf-8")
            if path == "/api/library":
                return self.send(200, library())
            if path == "/api/state":
                return self.send(200, mod_state())
            if path == "/api/fx":  # 動態粒子的預覽（和轉換時放進 SVG 的是同一段）
                from fx import from_job

                g = lambda k: (q.get(k) or [""])[0]
                num = lambda k, d: float(g(k)) if g(k).replace(".", "", 1).lstrip("-").isdigit() else d
                block = from_job({"kind": g("kind"), "amount": int(num("amount", 0)) or None, "color": g("color"),
                                  "speed": num("speed", 1), "size": num("size", 1), "wind": num("wind", 0),
                                  "kind2": g("kind2") or None, "amount2": int(num("amount2", 0)) or None, "color2": g("color2")})
                return self.send(200, f'<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="1000" viewBox="0 0 1600 1000">{block}</svg>', "image/svg+xml")
            if path == "/api/job":
                n = os.path.basename(q.get("name", [""])[0])
                jp = os.path.join(JOBS, os.path.splitext(n)[0] + ".job.json")
                return self.send(200, json.load(open(jp, encoding="utf-8")) if os.path.isfile(jp) else {})
            if path.startswith("/img/"):
                p = safe_image(path[5:])
                ct = {".png": "image/png", ".webp": "image/webp"}.get(os.path.splitext(p)[1].lower(), "image/jpeg")
                return self.file(p, ct)
            if path.startswith("/done/"):
                return self.file(safe_name(path[6:], DONE, (".svg",)), "image/svg+xml")
            if path.startswith("/thumb/"):
                n = path[7:]
                p = os.path.join(THUMBS, os.path.basename(n))
                return self.file(p if os.path.isfile(p) else safe_name(n, DONE, (".svg",)), "image/svg+xml")
            if path.startswith("/out/"):
                f = os.path.basename(path[5:])
                p = os.path.join(OUT, f)
                if os.path.isfile(p):
                    return self.file(p, "image/svg+xml" if f.endswith(".svg") else "image/png")
            self.send(404, {"error": "not found"})
        except Exception as e:
            self.send(400, {"error": str(e)})

    def do_POST(self):
        if self.foreign():
            return self.send(403, {"error": "forbidden"})
        path = urlparse(self.path).path
        try:
            n = int(self.headers.get("Content-Length", 0))
            if path == "/api/upload":
                if n > 60 * 1024 * 1024:
                    raise ValueError("檔案太大（上限 60 MB）")
                return self.send(200, upload(unquote(self.headers.get("X-Name", "")), self.rfile.read(n)))
            req = json.loads(self.rfile.read(n) or b"{}")
            if path == "/api/ping":
                LAST_PING.update(t=time.time(), seen=True)
                return self.send(200, {"ok": True})
            if path == "/api/lines":
                with LOCK:
                    return self.send(200, lines_png(safe_image(req["image"]), req.get("crop"), int(req.get("thr", 195)), bool(req.get("fine")), req.get("mode", "model")), "image/png")
            if path == "/api/convert":
                with LOCK:
                    return self.send(200, convert(req))
            if path == "/api/save":
                return self.send(200, save(req))
            if path == "/api/delete":
                return self.send(200, delete(req))
            if path == "/api/delete-image":
                return self.send(200, delete_image(req))
            if path == "/api/bridge":
                if req.get("action") not in ("preview", "all", "refresh"):
                    raise ValueError("unknown action")
                return self.send(200, {"ok": True, "id": write_inbox(req["action"], str(req.get("key", "")))})
            if path == "/api/open":
                d = {"code": CODE, "done": DONE, "out": OUT}.get(req.get("which"))
                if d is None:
                    raise ValueError("unknown folder")
                os.makedirs(d, exist_ok=True)
                os.startfile(d)  # Windows only; this server only listens on 127.0.0.1
                return self.send(200, {"ok": True})
            self.send(404, {"error": "not found"})
        except Exception as e:
            self.send(400, {"error": str(e)})


def serve(open_browser=False, idle_exit=False):
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    url = f"http://127.0.0.1:{PORT}/"
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    if idle_exit:
        # 視窗都關了（2 分鐘沒有心跳）就結束；一直沒有視窗連上來就 10 分鐘後結束
        started = time.time()

        def watch():
            while True:
                time.sleep(15)
                quiet = time.time() - (LAST_PING["t"] if LAST_PING["seen"] else started)
                if quiet > (120 if LAST_PING["seen"] else 600) and not LOCK.locked():
                    srv.shutdown()
                    return

        threading.Thread(target=watch, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    print(f"小克工作室 http://127.0.0.1:{PORT}/ (Ctrl+C 結束)")
    serve(open_browser="--no-browser" not in sys.argv, idle_exit="--idle-exit" in sys.argv)
