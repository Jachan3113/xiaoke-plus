"""Run one wallpaper job file: crop -> layout -> line layer -> colour blocks -> SVG, with stage previews.

usage: python studio.py job.json [--stage all|lines|layout|final]

job.json (all keys optional except image and out):
{
  "image": "code/tea-party.webp",            input picture
  "out": "code/tea-party.svg",               output SVG (the plugin loads this)
  "crop": [x0, y0, x1, y1],                  fractions of the picture, or null
  "window": {"w": 1600, "h": 1000},          reference window the layout is judged on
  "sidebar": {"left": 300, "right": 300},    px of that window covered by the sidebars
  "textarea": {"x0": 0.30, "x1": 0.70},      share of the window width used by chat text (preview only)
  "theme": {"on": true, "mode": "auto", "accent": null},   also colour the app interface from the picture (follow mode only)
  "follow": {"face": {"x": 0.4, "y": 0.25}, "side": "left"},   mod mode: face position in the cropped picture + which gap it goes in; no canvas is added
  "x": 300,                                 picture left edge in window px (overrides place)
  "place": "left-mid",                       left | center | right | left-mid | right-mid
  "bg": "beige" | {"left": "cold-blue", "right": "white"},   padding colours, a name or #rrggbb (default: white by day, black at night)
  "slots": {"night": {"left": "black", "right": "night-blue"}},   per part of the day (morning day dusk evening late), overrides bg
  "pad_style": "solid",
  "fade": {"l": 0.10, "r": 0.0, "t": 0.0, "b": 0.0},   per-side fade, share of the picture
  "blur": {"l": 0.25, "r": 0.25, "t": 0, "b": 0}, "blur_strength": 0.5,   edge blur range per side + strength 0..1 (colours smeared into soft blobs)
  "lines": {"on": true, "thr": 175, "color": "#2a2024", "fine": false},   fine: thinner lines from the picture enlarged up to 2x (thr about 215)
  "mouth": "x,y,r",                         optional, lines on: trace the mouth on its own inside this circle (fractions, like focus)
  "colors": 16, "smooth": 3, "width": 1000, "max_chars": 125000,
  "upscale": 2,                              enlarge a small crop up to this many times before tracing
  "round": 2,                                0 off, 2 light, 4 strong: rounder colour-block edges
  "focus": "x,y,r",                          optional face detail, as for trace.py; with it:
  "focus_chars": 8000, "focus_width": 820, "focus_blocks": 22000, "focus_style": "mle", "focus_line_thr": 205,
  "fx": {"kind": "snow", "amount": 60, "color": "#ffffff", "speed": 1, "size": 1, "wind": 0,
         "kind2": "stars", "amount2": 36, "color2": null}   animated particles (tools/fx.py lists kinds), taken off max_chars
}
lines also takes "share" (0.25 = up to a quarter of max_chars) and "mode" (model | both | dark).
The easy way to make a job: tools/xk.py convert (see docs/AGENT.md).
Names: white black cold-blue beige warm-gray night-blue dusk-purple rose forest. With --slots all/job one SVG per slot: <out stem>.<slot>.svg.
Writes <out>, <out stem>.layout.png (window preview with sidebars, text area and 10% grid) and
<out stem>.lines.png (the line layer alone) next to it. Relative paths are relative to the job file.
"""
import argparse
import json
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import proc  # noqa: E402


# named colours for the padding beside the picture; any #rrggbb also works
PALETTE = {
    "white": "#ffffff", "black": "#000000",
    "cold-blue": "#9db4cc", "beige": "#e8dcc4", "warm-gray": "#b9b0a8", "night-blue": "#141b2d",
    "dusk-purple": "#4a3f5c", "rose": "#d9aeb4", "forest": "#2f4a3e",
}
# default colour of the padding per part of the day (names as in the plugin's schedule)
SLOT_DEFAULT = {"morning": "white", "day": "white", "dusk": "black", "evening": "black", "late": "black"}


def colour(v):
    if v is None:
        return None
    v = str(v).strip()
    if v.startswith("#"):
        return v
    if v not in PALETTE:
        sys.exit(f"unknown colour '{v}'. Use #rrggbb or one of: {', '.join(PALETTE)}")
    return PALETTE[v]


def slot_bg(job, slot):
    """(left, right) padding colours for a slot. job['bg'] = 'beige' or {'left':..,'right':..} applies to every slot;
    job['slots'][slot] = same shape overrides it for that slot; otherwise white by day and black at night."""
    def pair(v):
        if v is None:
            return None
        if isinstance(v, dict):
            return colour(v.get("left")), colour(v.get("right"))
        return colour(v), colour(v)

    for src in ((job.get("slots") or {}).get(slot), job.get("bg")):
        pr = pair(src)
        if pr and (pr[0] or pr[1]):
            return pr[0] or pr[1], pr[1] or pr[0]
    c = colour(SLOT_DEFAULT[slot])
    return c, c


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(int(round(max(0.0, min(1.0, c)) * 255)) for c in rgb)


def _lum(h):
    v = int(h[1:], 16)
    return (0.2126 * ((v >> 16) & 255) + 0.7152 * ((v >> 8) & 255) + 0.0722 * (v & 255)) / 255


def derive_theme(job, base, bg_left):
    """Colours for the app's own interface, taken from the picture: light or dark mode (from the left background),
    an accent (the picture's strongest mid-tone colour) and surfaces / text tinted with the picture's hue."""
    import colorsys

    t = job.get("theme") or {}
    img = cv2.imdecode(np.fromfile(job["image"] if os.path.isabs(job["image"]) else os.path.join(base, job["image"]), np.uint8), cv2.IMREAD_COLOR)
    if job.get("crop"):
        h, w = img.shape[:2]
        x0, y0, x1, y1 = job["crop"]
        img = img[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
    k = 160 / max(img.shape[:2])
    small = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA).reshape(-1, 3)[:, ::-1] / 255.0
    hls = np.array([colorsys.rgb_to_hls(*p) for p in small])
    sat = hls[:, 2]
    # hue for tinting surfaces: circular mean of the coloured pixels
    w_ = np.where(sat > 0.15, sat, 0)
    ang = hls[:, 0] * 2 * np.pi
    hue = (np.arctan2((np.sin(ang) * w_).sum(), (np.cos(ang) * w_).sum()) / (2 * np.pi)) % 1.0 if w_.sum() > 0 else 0.08
    mode = t.get("mode") if t.get("mode") in ("light", "dark") else ("dark" if _lum(bg_left) < 0.45 else "light")
    # accent: the most common strongly coloured hue (histogram over 24 hue bins weighted by saturation)
    mask = (sat > 0.35) & (hls[:, 1] > 0.2) & (hls[:, 1] < 0.85)
    if mask.any():
        bins = np.bincount((hls[mask, 0] * 24).astype(int) % 24, weights=sat[mask], minlength=24)
        ah = (bins.argmax() + 0.5) / 24
        asat = float(np.clip(np.median(sat[mask]), 0.5, 0.8))
    else:
        ah, asat = hue, 0.6
    accent = t.get("accent") or (_hex(colorsys.hls_to_rgb(ah, 0.42, asat)) if mode == "light" else _hex(colorsys.hls_to_rgb(ah, 0.66, asat)))
    c = lambda l, sa: _hex(colorsys.hls_to_rgb(hue, l, sa))
    if mode == "light":
        anchors = {"surface-1": c(0.94, 0.30), "surface-2": c(0.97, 0.30), "text-primary": c(0.13, 0.25),
                   "text-secondary": c(0.28, 0.20), "text-muted": c(0.38, 0.15)}
    else:
        anchors = {"surface-1": c(0.15, 0.22), "surface-2": c(0.18, 0.22), "surface-3": c(0.20, 0.22),
                   "text-primary": c(0.93, 0.25), "text-secondary": c(0.78, 0.20), "text-muted": c(0.64, 0.15)}
    return {"mode": mode, "accent": accent, "anchors": anchors}


def add_record(path, follow, bg, theme=None, src=None):
    """Put <!--xk:{...}--> right after the opening <svg> tag: where the face is, which gap it goes in, and the
    colours outside the picture. The plugin reads it and moves the picture with the sidebars.
    `src` is the original picture's file name: a result saved under another name still marks it converted."""
    rec = {"face": {"x": round(float(follow["face"]["x"]), 4), "y": round(float(follow["face"]["y"]), 4)},
           "side": "right" if follow.get("side") == "right" else "left", "bg": [bg[0], bg[1]]}
    if src:
        rec["src"] = src
    sp = follow.get("split")
    if sp is not None and 0 <= float(sp) <= 1 and abs(float(sp) - 0.5) > 1e-4:
        rec["split"] = round(float(sp), 3)
    so = follow.get("soft")
    if so is not None and 0 < float(so) <= 1:
        rec["soft"] = round(float(so), 3)
    if theme:
        rec["theme"] = theme
    text = open(path, encoding="utf-8").read()
    i = text.index(">", text.index("<svg")) + 1
    open(path, "w", encoding="utf-8").write(text[:i] + "<!--xk:" + json.dumps(rec, separators=(",", ":")) + "-->" + text[i:])


def build_args(job, base, slot=None):
    def p(path):
        return path if os.path.isabs(path) else os.path.normpath(os.path.join(base, path))

    win = job.get("window", {"w": 1600, "h": 1000})
    side = job.get("sidebar", {"left": 0, "right": 0})
    place = job.get("place", "center")
    follow = job.get("follow")  # {"face": {"x", "y"}, "side": "left|right"}: the mod moves the face into the gap beside the sidebar
    args = [p(job["image"]), p(job["out"]), "--ignore-sidecar"]
    if not follow:
        args += ["--canvas", f"{win['w'] / win['h']:.4f}", "--place", place]
    args += ["--colors", str(job.get("colors", 16)), "--smooth", str(job.get("smooth", 3)),
            "--width", str(job.get("width", 1000)), "--max-chars", str(job.get("max_chars", 125000)),
            "--pad-style", job.get("pad_style", "solid")]
    if job.get("round"):
        args += ["--round", str(job["round"])]
    if job.get("upscale"):
        args += ["--upscale", str(job["upscale"])]
    if follow:
        pass
    elif job.get("x") is not None:  # picture's left edge, in window px (the editor's slider and arrow keys)
        place = "left-mid"
        args[args.index("--place") + 1] = place
        args += ["--margin", f"{max(job['x'], 0) / win['w']:.5f}"]
    elif place in ("left-mid", "right-mid"):
        px = side.get("left" if place == "left-mid" else "right", 0)
        args += ["--margin", f"{px / win['w']:.5f}"]
    if job.get("crop"):
        args += ["--crop", ",".join(str(v) for v in job["crop"])]
    fade = job.get("fade")
    if fade:
        args += ["--fade", ",".join(f"{k}={v}" for k, v in fade.items())]
    blur = job.get("blur")
    if blur and any(float(v) > 0 for v in blur.values()):
        args += ["--blur", ",".join(f"{k}={v}" for k, v in blur.items()), "--blur-strength", str(job.get("blur_strength", 0.5))]
    bl, br = slot_bg(job, slot or "day")
    args += ["--bg-left", bl, "--bg-right", br]
    ln = job.get("lines", {})
    if ln.get("on"):
        args += ["--lines", "mle", "--line-thr", str(ln.get("thr", 195)), "--line-color", ln.get("color", "#2a2024"),
                 "--line-chars", str(ln.get("share", 0.25)),
                 "--line-cover", str(ln.get("cover", 3.0))]
        if ln.get("fine"):
            args += ["--line-fine"]
        if ln.get("mode") in ("both", "dark"):
            args += ["--line-mode", ln["mode"]]
        if job.get("mouth"):
            args += ["--mouth", job["mouth"]]
    args += ["--cluster", job.get("cluster", "bgr")]
    if job.get("focus"):
        args += ["--focus", job["focus"], "--line-tone", (job.get("lines") or {}).get("color", "#2a2024")]
        if job.get("focus_blocks"):
            args += ["--focus-blocks", str(int(job["focus_blocks"]))]
        if job.get("focus_style"):
            args += ["--focus-style", job["focus_style"]]
        if job.get("focus_block_colors"):
            args += ["--focus-block-colors", str(int(job["focus_block_colors"]))]
        if job.get("focus_block_smooth"):
            args += ["--focus-block-smooth", str(int(job["focus_block_smooth"]))]
        if job.get("focus_coarse"):
            args += ["--focus-coarse", str(int(job["focus_coarse"]))]
        if job.get("focus_line_thr"):
            args += ["--focus-line-thr", str(int(job["focus_line_thr"]))]
        if job.get("focus_width"):
            args += ["--focus-width", str(int(job["focus_width"]))]
        if job.get("focus_chars") is not None:  # 0 = no extra face lines (mle style)
            args += ["--focus-chars", str(int(job["focus_chars"]))]
    return args


def render(svg_path, width):
    import resvg_py

    return bytes(resvg_py.svg_to_bytes(svg_path=svg_path, width=width, background="#ffffff"))


def layout_preview(job, svg_path, out_png):
    """The finished wallpaper as it fills the reference window, with the sidebars, text area and a 10% grid marked."""
    win = job.get("window", {"w": 1600, "h": 1000})
    side = job.get("sidebar", {"left": 0, "right": 0})
    W, H = int(win["w"]), int(win["h"])
    png = cv2.imdecode(np.frombuffer(render(svg_path, W), np.uint8), cv2.IMREAD_COLOR)
    png = cv2.resize(png, (W, H), interpolation=cv2.INTER_AREA)
    over = png.copy()
    cv2.rectangle(over, (0, 0), (int(side.get("left", 0)), H), (60, 60, 200), -1)
    cv2.rectangle(over, (W - int(side.get("right", 0)), 0), (W, H), (60, 60, 200), -1)
    ta = job.get("textarea")
    if ta:
        cv2.rectangle(over, (int(ta["x0"] * W), 0), (int(ta["x1"] * W), H), (200, 140, 40), -1)
    png = cv2.addWeighted(over, 0.28, png, 0.72, 0)
    for i in range(1, 10):
        cv2.line(png, (W * i // 10, 0), (W * i // 10, H), (255, 255, 255), 1)
        cv2.line(png, (0, H * i // 10), (W, H * i // 10), (255, 255, 255), 1)
    cv2.imencode(".png", png)[1].tofile(out_png)


def lines_preview(job, base, out_png):
    sys.path.insert(0, HERE)
    import trace as T

    img = cv2.imdecode(np.fromfile(os.path.join(base, job["image"]) if not os.path.isabs(job["image"]) else job["image"], np.uint8), cv2.IMREAD_COLOR)
    if job.get("crop"):
        h, w = img.shape[:2]
        x0, y0, x1, y1 = job["crop"]
        img = img[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
    ln = job.get("lines", {})
    thr = ln.get("thr", 175)
    m = T.line_map_for(img, bool(ln.get("fine")), ln.get("mode", "model"), thr)
    cv2.imencode(".png", np.where(m < thr, 0, 255).astype(np.uint8))[1].tofile(out_png)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("--stage", choices=("all", "lines", "layout", "final"), default="all")
    ap.add_argument("--slots", choices=("none", "job", "all"), default="none",
                    help="none: one SVG (white-by-day colours); job: one per slot named in job['slots']; all: morning, day, dusk, evening, late")
    a = ap.parse_args()
    job = json.load(open(a.job, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(a.job))
    # animated particles: made first, so the picture is traced into what is left of the character budget
    fx_svg = ""
    fx = job.get("fx") or {}
    if fx.get("kind") and fx["kind"] != "none":
        from fx import from_job

        fx_svg = from_job(fx)
        if fx_svg:
            job = dict(job, max_chars=int(job.get("max_chars", 125000)) - len(fx_svg) - 20)
            print(f"fx: {fx['kind']}{'+' + fx['kind2'] if fx.get('kind2') else ''} {len(fx_svg)} chars")
    args = build_args(job, base)
    out = args[1]
    stem = os.path.splitext(out)[0]
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if a.stage in ("all", "lines") and job.get("lines", {}).get("on"):
        lines_preview(job, base, stem + ".lines.png")
        print("wrote", stem + ".lines.png")
    names = [s for s in SLOT_DEFAULT if s in (job.get("slots") or {})] if a.slots == "job" else         list(SLOT_DEFAULT) if a.slots == "all" else [None]
    for slot in names:
        sargs = build_args(job, base, slot)
        sout = out if slot is None else f"{stem}.{slot}.svg"
        sargs[1] = sout
        if a.stage in ("all", "final"):
            r = proc.run([sys.executable, os.path.join(HERE, "trace.py")] + sargs)
            if r.returncode:
                sys.exit(r.returncode)
            if fx_svg:
                text = open(sout, encoding="utf-8").read()
                i = text.rindex("</svg>")
                open(sout, "w", encoding="utf-8").write(text[:i] + fx_svg + text[i:])
            if job.get("follow"):
                bgp = slot_bg(job, slot or "day")
                th = derive_theme(job, base, bgp[0]) if (job.get("theme") or {}).get("on") else None
                if th:
                    print(f"theme: {th['mode']} accent {th['accent']}")
                add_record(sout, job["follow"], bgp, th, src=os.path.basename(job["image"]))
        if a.stage in ("all", "layout", "final") and os.path.isfile(sout):
            lp = os.path.splitext(sout)[0] + ".layout.png"
            layout_preview(job, sout, lp)
            print("wrote", lp)


if __name__ == "__main__":
    main()
