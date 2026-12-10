"""xiaoke-plus for AI agents: one command per job, plain output, no web page needed.

    python tools/xk.py status                      what is installed, what pictures there are, limits
    python tools/xk.py effects                     animated effects you can add (names for --fx)
    python tools/xk.py convert <picture> [options] picture -> background SVG in code/done (and apply it)
    python tools/xk.py add <file.svg> [--apply]    take a ready-made SVG (checked first)
    python tools/xk.py check <file.svg>            only check whether an SVG can be a background
    python tools/xk.py apply <name.svg>            show a finished picture as the background now
    python tools/xk.py list                        finished pictures

convert options:
    --fx KIND [--fx2 KIND]   animated particles (see `effects`), a second layer is optional
    --amount N               how many particles (default per effect)
    --side right|left        which side of the window the picture sits on (default right)
    --slot morning|day|dusk|evening|late   time-of-day tag in the file name (rotation prefers it then)
    --name NAME              file name without .svg (default: the picture's name)
    --no-lines               skip the line-art layer (faster; also used when the model is missing)
    --apply                  show it as the background in every Claude Code session right away

Every run ends with one line that starts with OK or ERROR. An ERROR line says what to do next.
Exit code 0 = OK, 1 = ERROR. Pictures go in <project>/code, results in <project>/code/done.
"""
import argparse
import json
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except (AttributeError, OSError):
    pass

SLOTS = ("morning", "day", "dusk", "evening", "late")


def ok(msg):
    print("OK " + msg)
    return 0


def fail(msg, next_step=""):
    print("ERROR " + msg + (f"  NEXT: {next_step}" if next_step else ""))
    return 1


def web():
    """studio_web holds the shared helpers (paths, SVG check, inbox for the mod). Imported late: it needs OpenCV."""
    try:
        import studio_web
    except ImportError as e:
        sys.exit(fail(f"Python package missing ({e})", "run install.cmd, or: python -m pip install numpy opencv-python-headless pillow resvg-py"))
    return studio_web


def model_path():
    return os.path.join(os.path.dirname(HERE), "models", "mle", "mle_fp16.onnx")


def cmd_status(a):
    W = web()
    lib = W.library()
    st = lib["state"]
    print(f"project folder: {W.ROOT}")
    print(f"python: {sys.executable}")
    print(f"line-art model: {'yes' if os.path.isfile(model_path()) else 'no (convert still works, without the line layer; install: tools/install-lines.ps1)'}")
    print(f"mod seen in the last 45 s: {'yes' if st.get('connected') else 'no (Claude closed, or the mod is not installed / Claude not restarted)'}")
    if st.get("shown"):
        print(f"background now: {st.get('shown')}")
    print(f"pictures in code/ ({len(lib['images'])}): " + ", ".join(i["name"] + ("" if i["converted"] else " [not converted]") for i in lib["images"]))
    print(f"finished in code/done ({len(lib['done'])}): " + ", ".join(f"{d['name']} ({d['chars']})" for d in lib["done"]))
    print(f"limits: pure vector SVG only, at most {W.MAX_SVG} characters; no <image>, no embedded raster, no <script>, no foreignObject")
    return ok("status")


def cmd_effects(a):
    import fx

    for k, d in fx.KINDS.items():
        print(f"{k:12} {fx.NAMES[k]:6} default amount {d['n']:3}  about {len(fx.make_fx(k)):6} characters  move: {d['move']}")
    print("combine two with --fx KIND --fx2 KIND, e.g. --fx snow --fx2 stars")
    return ok(f"{len(fx.KINDS)} effects")


def cmd_list(a):
    W = web()
    for d in W.library()["done"]:
        print(f"{d['name']}  {d['chars']} characters" + (f"  time slot {d['tag']}" if d["tag"] else ""))
    return ok("list")


def check_text(W, text):
    """None when the SVG is fine as a background, else the reason."""
    if not re.search(r"<svg\b", text, re.I):
        return "this is not an SVG"
    if len(text) > W.MAX_SVG:
        return f"{len(text)} characters, the limit is {W.MAX_SVG}"
    if re.search(r"<image\b|data:image/", text, re.I):
        return "it embeds a raster image; only pure vector is allowed (convert the original picture instead)"
    if re.search(r"<script\b|<foreignObject\b|\son\w+\s*=", text, re.I):
        return "it has script, event attributes or foreignObject"
    return None


def read_svg(path):
    try:
        with open(path, "rb") as f:
            return f.read().decode("utf-8-sig")
    except OSError:
        sys.exit(fail(f"cannot read {path}", "give the full path of an existing .svg file"))
    except UnicodeDecodeError:
        sys.exit(fail("the SVG is not UTF-8 text", "save it as UTF-8"))


def cmd_check(a):
    W = web()
    text = read_svg(a.file)
    why = check_text(W, text)
    if why:
        return fail(why, "fix the SVG, or convert the original picture with `convert`")
    animated = bool(re.search(r"@keyframes|<animate|<set\b", text, re.I))
    return ok(f"usable as a background, {len(text)} characters" + (", animated" if animated else ""))


def thumb_and_tell(W, name, apply):
    """Thumbnail now (not in a background thread: this process ends right after), then tell the mod."""
    W.proc.run([sys.executable, os.path.join(HERE, "thumbs.py"), name], capture_output=True)
    W.write_inbox("all" if apply else "refresh", "my:" + name)


def cmd_add(a):
    W = web()
    text = read_svg(a.file)
    why = check_text(W, text)
    if why:
        return fail(why, "fix the SVG, or convert the original picture with `convert`")
    stem = re.sub(r'[\\/:*?"<>|]+', "_", os.path.splitext(os.path.basename(a.file))[0]).strip(". ") or "image"
    if os.path.normcase(os.path.dirname(os.path.abspath(a.file))) == os.path.normcase(W.DONE):
        name = os.path.basename(a.file)  # already in code/done
    else:
        os.makedirs(W.DONE, exist_ok=True)
        name, i = stem + ".svg", 2
        while os.path.exists(os.path.join(W.DONE, name)):
            name, i = f"{stem} ({i}).svg", i + 1
        with open(os.path.join(W.DONE, name), "w", encoding="utf-8") as f:
            f.write(text)
    thumb_and_tell(W, name, a.apply)
    return ok(f"added code/done/{name}, {len(text)} characters" + (", shown as the background" if a.apply else ", use `apply` to show it"))


def cmd_apply(a):
    W = web()
    name = os.path.basename(a.name)
    if not name.lower().endswith(".svg"):
        name += ".svg"
    if not os.path.isfile(os.path.join(W.DONE, name)):
        return fail(f"code/done/{name} does not exist", "run `list` to see the names")
    W.write_inbox("all", "my:" + name)
    return ok(f"asked the mod to show {name}" + ("" if W.mod_state().get("connected") else
                                                 " (the mod has not been seen lately: it shows it when Claude runs, or type /xiaoke " + name[:-4] + ")"))


def edge_colour(img, side):
    """Median colour of a thin strip at one edge: the padding beside the picture then continues it."""
    import numpy as np

    h, w = img.shape[:2]
    k = max(2, w // 40)
    strip = img[:, :k] if side == "left" else img[:, w - k:]
    b, g, r = (int(v) for v in np.median(strip.reshape(-1, 3), axis=0))
    return f"#{r:02x}{g:02x}{b:02x}"


def default_job(W, image_path, side, lines, fxs):
    """The studio's default form, as a job (see studio.py for every key)."""
    import cv2
    import numpy as np

    img = cv2.imdecode(np.fromfile(image_path, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        sys.exit(fail(f"cannot read the picture {image_path}", "use a png, jpg or webp file"))
    ww, wh, sbl, sbr = 1600, 1000, 216, 0
    job = {
        "crop": None, "window": {"w": ww, "h": wh}, "sidebar": {"left": sbl, "right": sbr},
        "textarea": {"x0": (sbl + 20) / ww, "x1": (ww - sbr - 20) / ww}, "x": 300,
        "fade": {"l": 0, "r": 0, "t": 0, "b": 0}, "blur": {"l": 0, "r": 0, "t": 0, "b": 0}, "blur_strength": 0.5,
        "bg": {"left": edge_colour(img, "left"), "right": edge_colour(img, "right")},
        "lines": {"on": lines, "share": 0.25, "thr": 172, "color": "#1e1e1e", "fine": True, "mode": "model"},
        "colors": 16, "smooth": 3, "width": 1100, "max_chars": 125000, "upscale": 2,
        "theme": {"on": True, "mode": "auto", "accent": None},
        "follow": {"face": {"x": 0.5, "y": 0.3}, "side": side, "split": 0.82 if side == "right" else 0.18, "soft": 0.41},
    }
    if fxs:
        job["fx"] = fxs
    return job


def cmd_convert(a):
    W = web()
    import fx

    src = a.picture
    if os.path.isfile(src) and os.path.normcase(os.path.dirname(os.path.abspath(src))) != os.path.normcase(W.CODE):
        with open(src, "rb") as f:
            try:
                res = W.upload(os.path.basename(src), f.read())
            except ValueError as e:
                return fail(str(e), "use a png, jpg or webp file")
        name = res["name"]
        print(f"copied the picture into code/{name}")
    else:
        name = os.path.basename(src)
    try:
        path = W.safe_image(name)
    except ValueError:
        return fail(f"picture {name} not found", "give a full path to a png/jpg/webp, or a name from `status`")
    for k in (a.fx, a.fx2):
        if k and k not in fx.KINDS:
            return fail(f"unknown effect {k}", "run `effects` for the names")
    lines = not a.no_lines and os.path.isfile(model_path())
    if not a.no_lines and not lines:
        print("note: no line-art model, converting without the line layer")
    fxs = None
    if a.fx:
        fxs = {"kind": a.fx, "amount": a.amount, "color": None}
        if a.fx2 and a.fx2 != a.fx:
            fxs.update(kind2=a.fx2)
    job = default_job(W, path, a.side, lines, fxs)
    if fxs:
        print(f"effect: {len(fx.from_job(fxs))} characters of the {job['max_chars']} limit")
    print("converting (up to a few minutes for a detailed picture)...")
    r = W.convert({"image": name, "job": job})
    if not r.get("ok"):
        return fail("conversion failed: " + r.get("log", "")[-400:].replace("\n", " | "), "try --no-lines, or open the studio (/xiaoke studio)")
    stem = os.path.splitext(name)[0]
    out = re.sub(r'[\\/:*?"<>|]+', "_", a.name or stem).strip(". ") or stem
    final = out + (f".{a.slot}" if a.slot else "") + ".svg"
    os.makedirs(W.JOBS, exist_ok=True)
    shutil.copyfile(os.path.join(W.OUT, stem + ".svg"), os.path.join(W.DONE, final))
    shutil.copyfile(os.path.join(W.OUT, stem + ".job.json"), os.path.join(W.JOBS, final[:-4] + ".job.json"))
    thumb_and_tell(W, final, a.apply)
    chars = os.path.getsize(os.path.join(W.DONE, final))
    print(f"took {r.get('seconds')} s; layout preview: {os.path.join(W.OUT, stem + '.layout.png')}")
    return ok(f"saved code/done/{final}, {chars} characters" +
              (", shown as the background" if a.apply else "; show it with: xk.py apply " + final) +
              ". To fine-tune (crop, face, colours) open the studio: /xiaoke studio")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("effects")
    sub.add_parser("list")
    p = sub.add_parser("check")
    p.add_argument("file")
    p = sub.add_parser("add")
    p.add_argument("file")
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("apply")
    p.add_argument("name")
    p = sub.add_parser("convert")
    p.add_argument("picture")
    p.add_argument("--fx")
    p.add_argument("--fx2")
    p.add_argument("--amount", type=int)
    p.add_argument("--side", choices=("right", "left"), default="right")
    p.add_argument("--slot", choices=SLOTS)
    p.add_argument("--name")
    p.add_argument("--no-lines", action="store_true")
    p.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    code = globals()["cmd_" + a.cmd](a)
    sys.exit(code)


if __name__ == "__main__":
    main()
