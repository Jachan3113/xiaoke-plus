"""Small vector thumbnails for the mod's picture list and the studio's library.

usage: python thumbs.py [--builtin] [--force] [name.svg ...]

  code/done/<name>.svg       -> code/done/.thumbs/<name>.svg
  --builtin: the 13 built-in scenes (plugin/xiaoke-plus/hooks/scenes/*.ts) -> plugin/xiaoke-plus/thumbs/<id>.svg

Each picture is rendered small with resvg and traced again on a tight budget (no line layer), so a
thumbnail is about 35000 characters instead of 120000. Up-to-date thumbnails are skipped unless --force.
Prints one JSON line at the end: {"made": [...], "failed": {...}}.
"""
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DONE = os.path.join(ROOT, "code", "done")
THUMBS = os.path.join(DONE, ".thumbs")
PLUGIN = os.path.join(ROOT, "plugin", "xiaoke-plus")
SCENES = os.path.join(PLUGIN, "hooks", "scenes")
BUILTIN_THUMBS = os.path.join(PLUGIN, "thumbs")
sys.path.insert(0, HERE)
import proc  # noqa: E402

BUDGET = 36000  # the mod skips thumbnails of 40000 characters or more
WIDTH = 480


def record(text):
    m = re.search(r"<!--xk:(\{.*?\})-->", text[:3000])
    try:
        return json.loads(m.group(1)) if m else {}
    except ValueError:
        return {}


def render_png(svg_text, png_path, background):
    import resvg_py

    data = bytes(resvg_py.svg_to_bytes(svg_string=svg_text, width=WIDTH * 2, background=background))
    with open(png_path, "wb") as f:
        f.write(data)


def trace_small(png_path, out_path):
    cmd = [sys.executable, os.path.join(HERE, "trace.py"), png_path, out_path, "--ignore-sidecar",
           "--width", str(WIDTH), "--colors", "24", "--max-chars", str(BUDGET)]
    # the line layer is what makes a thumbnail recognisable; it needs the optional line model
    for extra in (["--lines", "mle", "--line-thr", "200", "--line-chars", "0.35"], []):
        r = proc.run(cmd + extra, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if not r.returncode:
            break
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip().splitlines()[-1:] or [f"exit {r.returncode}"])


def thumb(svg_text, out_path, background):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        png = os.path.join(td, "t.png")
        render_png(svg_text, png, background)
        trace_small(png, out_path)


def scene_picture(ts_path):
    """The traced picture inside a built-in scene module, as a standalone SVG (the same cut the mod's
    face picker makes: the inner <svg class="pic">)."""
    src = open(ts_path, encoding="utf-8").read()
    m = re.search(r'export const SCENE = ("(?:[^"\\]|\\.)*")', src)
    paper = re.search(r'export const PAPER = "([^"]+)"', src)
    scene = json.loads(m.group(1))
    start = scene.index('<svg class="pic"')
    end = scene.rindex("</g></svg>")
    pic = scene[start:end]
    vb = re.search(r'viewBox="([^"]+)"', pic[:400]).group(1)
    body = pic[pic.index(">") + 1:]
    if body.endswith("</svg>"):
        body = body[:-6]
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}">{body}</svg>', paper.group(1) if paper else "#ffffff"


def stale(src, dst, force):
    return force or not os.path.isfile(dst) or os.path.getmtime(dst) < os.path.getmtime(src)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    force = "--force" in sys.argv
    made, failed = [], {}
    if "--builtin" in sys.argv:
        for f in sorted(os.listdir(SCENES)):
            if not f.endswith(".ts"):
                continue
            src, dst = os.path.join(SCENES, f), os.path.join(BUILTIN_THUMBS, f[:-3] + ".svg")
            if not stale(src, dst, force):
                continue
            try:
                svg, paper = scene_picture(src)
                thumb(svg, dst, paper)
                made.append(f[:-3])
            except Exception as e:  # one bad scene should not stop the rest
                failed[f[:-3]] = str(e)[:200]
    else:
        names = args or (sorted(n for n in os.listdir(DONE) if n.lower().endswith(".svg")) if os.path.isdir(DONE) else [])
        for n in names:
            src, dst = os.path.join(DONE, n), os.path.join(THUMBS, n)
            if not os.path.isfile(src) or not stale(src, dst, force):
                continue
            try:
                text = open(src, encoding="utf-8").read()
                rec = record(text)
                bgs = rec.get("bg") or ["#ffffff"]
                # the picture's own two-colour backdrop (hard split in its middle) is not what Claude shows: the mod removes it
                text = re.sub(r'(</defs>)(?:<rect [^>]*/>){1,2}(?=<g transform="translate\()', r'\1', text, count=1)
                # a faded edge shows the colour of the side the picture sits on
                thumb(text, dst, bgs[-1] if rec.get("side") == "right" else bgs[0])
                made.append(n)
            except Exception as e:
                failed[n] = str(e)[:200]
        # thumbnails of pictures that were deleted
        if not args and os.path.isdir(THUMBS):
            for n in os.listdir(THUMBS):
                if not os.path.isfile(os.path.join(DONE, n)):
                    try:
                        os.remove(os.path.join(THUMBS, n))
                    except OSError:
                        pass
    print(json.dumps({"made": made, "failed": failed}, ensure_ascii=False))


if __name__ == "__main__":
    main()
