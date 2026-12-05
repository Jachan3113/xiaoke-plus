"""PNG/JPG/WebP -> flat-colour SVG that fits the desktop backdrop limit (131072 chars).

usage: python trace.py input.png output.svg [--max-chars 128000] [--colors 24] [--width 700]
                       [--focus x,y,r]

Quantises the picture to a few colours, traces each colour's regions, stacks them
largest first. Retries with coarser settings until the file fits.

--focus x,y,r  gives a region more detail: x,y is its centre and r its radius, all as
fractions of the picture width (a face is about 0.35,0.18,0.17). That region is traced
again at higher resolution with finer shapes and laid over the base with a soft edge,
paid for out of the same character budget.
"""
import argparse
import sys

import cv2
import numpy as np


def encode_path(contours):
    parts = []
    for c in contours:
        pts = c.reshape(-1, 2)
        if len(pts) < 3:
            continue
        x0, y0 = int(pts[0][0]), int(pts[0][1])
        seg = [f"M{x0} {y0}l"]
        px, py = x0, y0
        for x, y in pts[1:]:
            x, y = int(x), int(y)
            seg.append(f"{x - px} {y - py} ")
            px, py = x, y
        parts.append("".join(seg).rstrip() + "z")
    return "".join(parts)


KMEANS_SPACE = "bgr"
KMEANS_TRIES = 2
COVER_MIN_AREA = 400
ROUND = {"sigma": 0.0, "keep": None}  # --round: smooth the colour regions of the whole picture; keep = pixels left alone (the face circle)
COVER = {"mask": None, "k": 2.0}  # pixels that the line layer will paint over (see simplify)


def _tidy_runs(cov, gap, minrun):
    """Fill uncovered gaps shorter than `gap` points and drop covered runs shorter than `minrun`, cyclically.
    Without it the flag flickers along a jagged edge and every flicker keeps two extra vertices."""
    n = len(cov)
    if n < 3:
        return cov
    for val, limit in ((False, gap), (True, minrun)):
        cur = cov.copy()
        edges = np.flatnonzero(cur != np.roll(cur, 1))
        if len(edges) < 2:
            continue
        for a, b in zip(edges, np.roll(edges, -1)):
            ln = (b - a) % n or n
            if cur[a] == val and ln < limit:
                idx = (a + np.arange(ln)) % n
                cov[idx] = not val
    return cov


def simplify(c, eps):
    """approxPolyDP, but the stretches of an outline that lie under the line layer are simplified harder
    (eps * COVER['k']): the black line hides the error, so those vertices are wasted characters."""
    m, k = COVER["mask"], COVER["k"]
    if m is None or k <= 1.0:
        return cv2.approxPolyDP(c, eps, True)
    if abs(cv2.contourArea(c)) < COVER_MIN_AREA:  # small blocks are highlights and eyes: keep their shape
        return cv2.approxPolyDP(c, eps, True)
    pts = c.reshape(-1, 2)
    h, w = m.shape
    cov = m[np.clip(pts[:, 1], 0, h - 1), np.clip(pts[:, 0], 0, w - 1)] > 0
    if not cov.any():
        return cv2.approxPolyDP(c, eps, True)
    if cov.all():
        return cv2.approxPolyDP(c, eps * k, True)
    cov = _tidy_runs(cov, 8, 12)
    if not cov.any():
        return cv2.approxPolyDP(c, eps, True)
    if cov.all():
        return cv2.approxPolyDP(c, eps * k, True)
    start = int(np.argmax(cov != np.roll(cov, 1)))  # begin at a change, so no run wraps around the start
    pts, cov = np.roll(pts, -start, axis=0), np.roll(cov, -start)
    cuts = np.flatnonzero(cov[1:] != cov[:-1]) + 1
    out = []
    for run, flag in zip(np.split(pts, cuts), np.split(cov, cuts)):
        if len(run) < 3:
            out.extend(run.tolist())
            continue
        a = cv2.approxPolyDP(run.reshape(-1, 1, 2).astype(np.int32), eps * (k if flag[0] else 1.0), False).reshape(-1, 2)
        out.extend(a.tolist())
    res = np.array(out, np.int32).reshape(-1, 1, 2)
    # joints repeat the neighbour's end point; drop consecutive duplicates
    keep = np.ones(len(res), bool)
    keep[1:] = np.any(res[1:] != res[:-1], axis=2).ravel()
    return res[keep]


_SEG = {}  # (id(img), colours, blur, paper) -> (img, regions): fit() retries change eps / minarea, not the colour split


def segment(img, colors, blur, paper):
    """k-means colour split + each colour's contours (with their areas), cached for the same picture array."""
    key = (id(img), colors, blur, paper, KMEANS_SPACE)
    hit = _SEG.get(key)
    if hit is not None and hit[0] is img:
        return hit[1]
    if len(_SEG) > 8:
        _SEG.clear()
    regions = _segment(img, colors, blur, paper)
    _SEG[key] = (img, regions)
    return regions


def trace(img, colors, eps, minarea, blur, paper=True):
    h, w, regions = segment(img, colors, blur, paper)
    out = []
    for kind, fill, cs in regions:
        if kind == "rect":
            out.append(f'<rect width="{w}" height="{h}" fill="{fill}"/>')
            continue
        keep = [simplify(c, eps) for c, area in cs if area >= minarea]
        if keep:
            out.append(f'<path fill="{fill}" fill-rule="evenodd" d="{encode_path(keep)}"/>')
    return w, h, out


def _segment(img, colors, blur, paper):
    h, w = img.shape[:2]
    if blur > 0:
        img = cv2.bilateralFilter(img, 7, 40, 7)
        img = cv2.medianBlur(img, blur)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 12, 1.0)
    cv2.setRNGSeed(7)  # same picture, same palette: the highlights must not change from run to run
    if KMEANS_SPACE == "lab":
        data = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    else:
        data = img.reshape(-1, 3).astype(np.float32)
    _, labels, centers = cv2.kmeans(data, colors, None, crit, KMEANS_TRIES, cv2.KMEANS_PP_CENTERS)
    labels = labels.reshape(h, w)
    if paper and ROUND["sigma"] > 0:
        # cel look: every colour's mask is blurred and the strongest wins, so boundaries become round, specks vanish and
        # fewer vertices are needed. The face circle keeps its own split (the face layer sits on top of it).
        sg = ROUND["sigma"] * max(h, w) / 1000
        score = np.stack([cv2.GaussianBlur((labels == i).astype(np.float32), (0, 0), sg) for i in range(colors)], -1)
        smooth = score.argmax(-1).astype(labels.dtype)
        keep = ROUND["keep"]
        labels = np.where(keep, labels, smooth) if keep is not None and keep.shape == labels.shape else smooth
        print(f"  round: sigma {sg:.1f}px")
    if KMEANS_SPACE == "lab":  # paint with the mean real colour of each cluster, not the Lab centre
        flat, lab = img.reshape(-1, 3).astype(np.float64), labels.ravel()
        cnt = np.maximum(np.bincount(lab, minlength=colors), 1)
        centers = np.stack([np.bincount(lab, flat[:, c], colors) / cnt for c in range(3)], 1)
    centers = centers.astype(np.uint8)
    areas = [(int((labels == i).sum()), i) for i in range(colors)]
    areas.sort(reverse=True)
    kernel = np.ones((3, 3), np.uint8)
    regions = []
    for n, (area, i) in enumerate(areas):
        b, g, r = [int(v) for v in centers[i]]
        fill = f"#{r:02x}{g:02x}{b:02x}"
        if n == 0 and paper:
            # biggest region is the paper: a plain rectangle underneath everything
            regions.append(("rect", fill, None))
            continue
        mask = cv2.dilate((labels == i).astype(np.uint8) * 255, kernel, iterations=1)  # cover seams between colours
        cs, _ = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
        regions.append(("path", fill, [(c, abs(cv2.contourArea(c))) for c in cs]))
    return h, w, regions


FIT_INFO = {}


def fit(img, budget, colors, eps, minarea, blur, wrapper, paper=True, tries=40, label="色塊"):
    """Trace img, loosening settings in small steps until wrapper(w, h, body) fits budget."""
    for attempt in range(tries):
        w, h, body = trace(img, colors, eps, minarea, blur, paper)
        text = wrapper(w, h, "".join(body))
        print(f"  try {attempt}: colors={colors} eps={eps:.2f} minarea={minarea} -> {len(text)} chars")
        print(f'PROG {{"l":"{label}","i":{attempt},"n":{len(text)},"max":{budget},"c":{colors}}}')  # the studio shows how each squeeze went
        FIT_INFO.update(attempts=attempt, colors=colors, eps=round(eps, 2), minarea=minarea)
        if len(text) <= budget:
            return w, h, text
        eps *= 1.08
        minarea = int(minarea * 1.12) + 1
        if attempt >= 8 and attempt % 4 == 3 and colors > 10:  # keep the palette (highlights) until squeezing really is needed
            colors -= 1
    sys.exit("could not fit under the limit; try a smaller or simpler image")


def lineart_focus(crop, box, budget, line_tone, size=330, coarse=0):
    """Trace a region with the flat-ink line-art tracer (lineart_trace.py) and return the
    masked <g> to lay over the base. box is (x0, y0, x1, y1) in base pixels."""
    import os

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from lineart_trace import trace_rgb  # in this process: no child process or temporary files per step

    x0, y0, x1, y1 = box
    ch, cw = crop.shape[:2]
    if max(cw, ch) < size:  # a small face: enlarge it first, so contours follow smooth curves instead of pixel steps
        up = min(3.0, size / max(cw, ch))
        crop = cv2.resize(crop, (int(cw * up), int(ch * up)), interpolation=cv2.INTER_CUBIC)
        crop = cv2.bilateralFilter(crop, 5, 18, 5)
        ch, cw = crop.shape[:2]
    s = min(1.0, size / max(cw, ch))
    flat = crop.reshape(-1, 3)
    lum = flat.mean(1)
    b, g, r = np.median(flat[lum >= np.percentile(lum, 66)], axis=0).astype(int)
    paper = f"#{r:02x}{g:02x}{b:02x}"
    # finest first; the budget picks the first that fits, and `coarse` then steps that many further down the
    # ladder (skipping the finest ones did nothing when the budget already forced a coarse one)
    ladder = ((0.9, 6, 24), (1.1, 8, 22), (1.4, 12, 20), (1.8, 18, 18), (2.4, 28, 16), (3.2, 40, 14), (4.2, 56, 12), (5.5, 80, 10))
    extra = min(max(coarse, 0), 3)
    rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
    if True:  # (kept the indentation of the old child-process loop)
        for step, (eps, minarea, colors) in enumerate(ladder):
            d = trace_rgb(rgb, round(s, 3), colors, eps, minarea, paper)

            def luma(hexc):
                v = int(hexc[1:], 16)
                return ((v >> 16) & 255) * 0.3 + ((v >> 8) & 255) * 0.59 + (v & 255) * 0.11

            darkest = min((f for f, _ in d["paths"]), key=luma)
            body = "".join(
                f'<path fill="{line_tone if f == darkest else f}" d="{p}"/>' for f, p in d["paths"]
            )
            sx, sy = (x1 - x0) / d["w"], (y1 - y0) / d["h"]
            group = (
                f'<mask id="fm" maskUnits="userSpaceOnUse" x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}">'
                f'<radialGradient id="fg" cx=".5" cy=".5" r=".5"><stop offset=".62" stop-color="#fff"/>'
                f'<stop offset="1" stop-color="#000"/></radialGradient>'
                f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="url(#fg)"/></mask>'
                f'<g mask="url(#fm)"><g transform="translate({x0} {y0}) scale({sx:.4f} {sy:.4f})">'
                f'<rect width="{d["w"]}" height="{d["h"]}" fill="{d["paper"]}"/>{body}</g></g>'
            )
            print(f"  focus lineart: eps={eps} colors={colors} -> {len(group)} chars")
            if len(group) <= budget:
                if extra == 0 or step == len(ladder) - 1:
                    return group
                extra -= 1  # fits; step on to a calmer setting
    sys.exit("could not fit the focus region under its budget")


def mle_lines(crop, fine=False):
    """Black lines of an illustration as a uint8 map (0 = line, 255 = paper), from the
    MangaLineExtraction network (tools/mle_net.py, models/mle). Cached by image content,
    because the network takes about 15 s on a CPU."""
    import hashlib
    import os

    here = os.path.dirname(os.path.abspath(__file__))
    cache = os.path.join(here, "..", "cache")
    key = hashlib.sha1(crop.tobytes() + str(crop.shape).encode() + (b"fine" if fine else b"")).hexdigest()[:16]
    path = os.path.join(cache, f"mle-{key}.png")
    if os.path.isfile(path):
        return cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_GRAYSCALE)
    sys.path.insert(0, here)
    import mle_net

    net = mle_net.load()
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    out = mle_net.extract_fine(net, gray) if fine else mle_net.extract(net, gray)
    os.makedirs(cache, exist_ok=True)
    cv2.imencode(".png", out)[1].tofile(path)
    return out


def dark_lines(img, thr, size):
    """Dark strokes taken straight from the picture, as a line map of the given (w, h): darker than their
    surroundings and dark themselves, so large black areas stay unfilled. thr is the same slider as for the
    model's lines: higher lets fainter strokes count (170 about 6 levels, 230 about 2, 120 about 14)."""
    s = max(img.shape[:2]) / 1600  # the sizes below were chosen on a 1600px picture
    k = max(5, int(round(9 * s)) | 1)
    light = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)[:, :, 0]
    stroke = cv2.morphologyEx(light, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    mask = ((stroke >= np.interp(thr, [120, 172, 230], [14, 6, 2])) & (light < 60)).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask, 8)
    keep = np.zeros(n, bool)  # specks are texture, not strokes
    keep[1:] = np.maximum(st[1:, cv2.CC_STAT_WIDTH], st[1:, cv2.CC_STAT_HEIGHT]) >= max(8, 14 * s)
    return cv2.resize(np.where(keep[lab], 0, 255).astype(np.uint8), size, interpolation=cv2.INTER_LINEAR)


def line_map_for(img, fine, mode, thr):
    """The line map the layers are traced from. mode: model, both (model plus dark strokes) or dark."""
    h, w = img.shape[:2]
    if mode == "dark":  # no network needed; same map size as the model would give
        import os

        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import mle_net

        s = min(2.0, mle_net.FINE_SIDE / max(h, w)) if fine else 1.0
        return dark_lines(img, thr, (int(round(w * s)), int(round(h * s))))
    m = mle_lines(img, fine)
    if mode == "both":
        m = np.minimum(m, dark_lines(img, thr, (m.shape[1], m.shape[0])))
    return m


def line_layer(line_map, size, thr, tone, budget, soften=None):
    return line_layer_poly(line_map, size, thr, tone, budget, soften)


def line_layer_poly(line_map, size, thr, tone, budget, soften=None, label="線稿"):
    """Binarise the line map at the working size and turn it into one filled <path>,
    loosening until it fits budget. Returns (svg, chars)."""
    bw, bh = size
    ln = cv2.resize(line_map, (bw, bh), interpolation=cv2.INTER_AREA)
    if soften is not None:  # no ink inside the blurred edge zone
        ln = np.where(soften > 0.35, 255, ln).astype(np.uint8)
    eps, ma = 0.7, 4
    for i in range(24):
        mask = ((ln < thr) * 255).astype(np.uint8)
        cs, _ = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
        keep = [cv2.approxPolyDP(c, eps, True) for c in cs if abs(cv2.contourArea(c)) >= ma]
        svg = f'<path fill="{tone}" fill-rule="evenodd" d="{encode_path(keep)}"/>'
        print(f'PROG {{"l":"{label}","i":{i},"n":{len(svg)},"max":{budget},"t":{thr}}}')
        if len(svg) <= budget:
            print(f"  lines: thr={thr} eps={eps:.2f} minarea={ma:.0f} -> {len(svg)} chars")
            return svg
        eps *= 1.12
        ma = ma * 1.3 + 1
        if i % 3 == 2:
            thr -= 4  # thinner lines
    sys.exit("could not fit the line layer; use --line-chars with a larger share")


def scaled(inner, map_shape, size):
    """Paths traced in line-map pixels, brought back to base pixels."""
    return f'<g transform="scale({size[0] / map_shape[1]:.5f} {size[1] / map_shape[0]:.5f})">{inner}</g>'


def fine_layer(line_map, size, thr, tone, budget, k, soften=None, label="線稿"):
    """Like line_layer_poly, but the outlines are taken at the line map's own (larger) resolution.
    k = line-map pixels per picture pixel."""
    ln = line_map
    if soften is not None:
        ln = np.where(cv2.resize(soften, (ln.shape[1], ln.shape[0])) > 0.35, 255, ln).astype(np.uint8)
    eps, ma = 0.6 * k, 5.0 * k * k
    cs, _ = cv2.findContours(((ln < thr) * 255).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    for i in range(48):
        keep = [cv2.approxPolyDP(c, eps, True) for c in cs if abs(cv2.contourArea(c)) >= ma]
        svg = scaled(f'<path fill="{tone}" fill-rule="evenodd" d="{encode_path(keep)}"/>', ln.shape, size)
        print(f'PROG {{"l":"{label}","i":{i},"n":{len(svg)},"max":{budget},"t":{thr}}}')
        if len(svg) <= budget:
            print(f"  fine lines: thr={thr} eps={eps:.2f} minarea={ma:.0f} -> {len(svg)} chars")
            return svg
        eps *= 1.1
        ma *= 1.22
    sys.exit("could not fit the line layer; use --line-chars with a larger share")


def mouth_layer(line_map, size, centre, radius, thr=225, tone="#4a2428"):
    """The mouth, traced on its own inside a hand-placed circle: it is so small that the whole-picture line
    layer throws it away as noise. centre and radius are fractions of the picture (radius of its width)."""
    h, w = line_map.shape
    cx, cy, r = centre[0] * w, centre[1] * h, radius * w
    circle = np.zeros((h, w), np.uint8)
    cv2.circle(circle, (int(round(cx)), int(round(cy))), max(2, int(round(r))), 255, -1)
    mask = (((line_map < thr) & (circle > 0)) * 255).astype(np.uint8)
    cs, _ = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    keep = [cv2.approxPolyDP(c, 0.7, True) for c in cs if abs(cv2.contourArea(c)) >= 3]
    if not keep:
        print("  mouth: no lines found inside the circle")
        return ""
    svg = scaled(f'<path fill="{tone}" fill-rule="evenodd" d="{encode_path(keep)}"/>', line_map.shape, size)
    print(f"  mouth: {len(keep)} strokes, {len(svg)} chars")
    return svg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lines", choices=("off", "mle"), default="off",
                    help="mle: draw the picture's dark outlines as a clean black line layer on top of the colour blocks (needs models/mle/mle_fp16.onnx; about 20 s the first time)")
    ap.add_argument("--line-fine", action="store_true", help="take the lines from the picture enlarged up to 2x: thinner and more of them, about a minute the first time")
    ap.add_argument("--mouth", default="", help="x,y,r as fractions of the picture (r of its width): trace the mouth on its own")
    ap.add_argument("--line-mode", choices=("model", "both", "dark"), default="model",
                    help="where the lines come from: the model, the model plus dark strokes of the picture, or only those")
    ap.add_argument("--line-thr", type=int, default=195, help="120..230: higher keeps more and thicker lines")
    ap.add_argument("--line-chars", type=float, default=0.25, help="share of --max-chars the line layer may use")
    ap.add_argument("--line-cover", type=float, default=3.0,
                    help="colour-block outlines hidden under the line layer are simplified this many times harder (1 = off); saves characters")
    ap.add_argument("--cluster", choices=("bgr", "lab"), default="bgr", help="colour space of the k-means colour split; lab keeps small bright highlights apart better")
    ap.add_argument("--focus-blocks", type=int, default=0, help="characters for a finer colour-block layer inside the face circle (0 = none)")
    ap.add_argument("--focus-block-colors", type=int, default=14, help="colours of the face colour-block layer")
    ap.add_argument("--focus-block-smooth", type=int, default=0, help="0-3: flatten the face crop (edge-preserving) before the colour split: larger calmer patches instead of speckle and sharp shards; 0 = the light filter used so far")
    ap.add_argument("--focus-coarse", type=int, default=0, help="lineart face detail: skip this many of the finest settings (0-3), for a calmer look")
    ap.add_argument("--focus-line-thr", type=int, default=215, help="mle face detail: line threshold inside the face circle (higher = more and thicker lines)")
    ap.add_argument("--line-color", default="#2a2024", help="colour of the line layer")
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--max-chars", type=int, default=128000)
    ap.add_argument("--colors", type=int, default=24)
    ap.add_argument("--width", type=int, default=700)
    ap.add_argument("--round", type=float, default=0.0, help="0-6: round off the colour regions of the whole picture (cel look, fewer characters); the face circle is left alone; 0 = off")
    ap.add_argument("--upscale", type=float, default=1.0, help="a small picture (a tight crop) is enlarged up to this many times toward --width before tracing: smoother outlines, finer lines; 1 = never enlarge")
    ap.add_argument("--focus", default="", help="x,y,r as fractions of the width")
    ap.add_argument("--focus-chars", type=int, default=34000)
    ap.add_argument("--focus-width", type=int, default=520)
    ap.add_argument("--crop", default="", help="x0,y0,x1,y1 as fractions of the picture; traced instead of the whole picture")
    ap.add_argument("--auto-crop", type=float, default=0.0,
                    help="width/height ratio (e.g. 1.6); with --focus, crops the largest such area around the face")
    ap.add_argument("--pad-left", type=float, default=0.0,
                    help="share (0..0.5) of the final width added on the left as a blurred field in the picture's own colours, so a window or sidebar covers padding, not the face")
    ap.add_argument("--smooth", type=int, default=0,
                    help="0 off, 1-3: flatten texture before tracing (edge-preserving), giving larger cleaner colour regions")
    ap.add_argument("--feather", type=float, default=0.0,
                    help="0..0.4: fade the picture's edges into its own border colour (fraction of width/height)")
    ap.add_argument("--feather-sides", default="lrtb", help="which sides fade: any of l r t b")
    ap.add_argument("--canvas", type=float, default=0.0,
                    help="width/height ratio of the final canvas (e.g. 1.8). A narrower picture is centred and the sides are filled with a blurred field in its own colours")
    ap.add_argument("--place", choices=("left", "center", "right", "left-mid", "right-mid"), default="center",
                    help="where the picture sits in the canvas; left-mid / right-mid leave --margin of the canvas width empty on that side (for a sidebar)")
    ap.add_argument("--margin", type=float, default=0.0, help="0..1 of the canvas width kept empty for left-mid / right-mid (300 px of a 1600 px window = 0.1875)")
    ap.add_argument("--fade", default="", help="per-side fade as fractions of the picture, e.g. l=0.15,r=0.05,t=0,b=0.1; replaces --feather and --feather-sides")
    ap.add_argument("--blur", default="", help="edge blur range per side as fractions of the picture, e.g. l=0.25,r=0.25,t=0,b=0.1; the colours there are smeared into soft blobs (no filter needed in the SVG)")
    ap.add_argument("--blur-strength", type=float, default=0.5, help="0..1 how strong the edge blur is")
    ap.add_argument("--bg-left", default="", help="background colour left of the picture (overrides --bg)")
    ap.add_argument("--bg-right", default="", help="background colour right of the picture (overrides --bg)")
    ap.add_argument("--bg", default="", help="solid background colour (#rrggbb) for the padding instead of one taken from the picture")
    ap.add_argument("--pad-style", choices=("gradient", "solid"), default="gradient", help="fill of the padding beside the picture")
    ap.add_argument("--ignore-sidecar", action="store_true", help="do not read <image>.json")
    ap.add_argument("--focus-style", choices=("lineart", "flat", "mle"), default="lineart",
                    help="lineart keeps eyes, lashes and hair strands in far fewer characters")
    ap.add_argument("--line-tone", default="#7a3a24", help="colour for the darkest ink in the focus region")
    # <image>.json next to the image holds per-image options (colors, width, max_chars, focus,
    # focus_chars, focus_style, line_tone); command-line flags still win.
    import json
    import os

    if len(sys.argv) > 1:
        side = os.path.splitext(sys.argv[1])[0] + ".json"
        if os.path.isfile(side) and "--ignore-sidecar" not in sys.argv:
            known = {"colors", "width", "max_chars", "focus", "focus_chars", "focus_width", "focus_style", "line_tone", "crop", "auto_crop", "pad_left", "canvas", "place", "pad_style", "smooth", "feather", "feather_sides", "lines", "line_thr", "line_chars", "line_color", "margin", "fade", "bg", "bg_left", "bg_right", "blur", "blur_strength"}
            try:
                opts = {k.replace("-", "_"): v for k, v in json.load(open(side, encoding="utf-8")).items()}
                ap.set_defaults(**{k: v for k, v in opts.items() if k in known})
                print(f"options from {side}")
            except Exception as err:  # a broken sidecar must not stop the trace
                print(f"ignoring {side}: {err}")
    a = ap.parse_args()
    global KMEANS_SPACE
    KMEANS_SPACE = a.cluster
    ROUND["sigma"] = max(a.round, 0.0)

    raw = np.fromfile(a.src, dtype=np.uint8)
    orig = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    if orig is None:
        sys.exit(f"cannot read {a.src}")
    h0, w0 = orig.shape[:2]
    focus_t = None  # focus as (x, y, r) in fractions of the picture that is actually traced
    if a.focus:
        focus_t = tuple(float(v) for v in a.focus.split(","))
    mouth_t = tuple(float(v) for v in a.mouth.split(",")) if a.mouth else None
    box = None
    if a.crop:
        c = [float(v) for v in a.crop.split(",")]
        box = (int(c[0] * w0), int(c[1] * h0), int(c[2] * w0), int(c[3] * h0))
    elif a.auto_crop > 0 and focus_t is not None:
        ratio = a.auto_crop * (1 - min(max(a.pad_left, 0), 0.5))
        if w0 / h0 > ratio:
            ch, cw = h0, int(round(ratio * h0))
        else:
            cw, ch = w0, int(round(w0 / ratio))
        # the face sits about 40% across and 38% down the crop, inside the picture
        bx = int(min(max(focus_t[0] * w0 - 0.4 * cw, 0), w0 - cw))
        by = int(min(max(focus_t[1] * h0 - 0.38 * ch, 0), h0 - ch))
        box = (bx, by, bx + cw, by + ch)
    if box is not None:
        bx0, by0, bx1, by1 = box
        if bx1 - bx0 < 32 or by1 - by0 < 32:
            sys.exit("the crop is too small")
        if focus_t is not None:
            focus_t = ((focus_t[0] * w0 - bx0) / (bx1 - bx0), (focus_t[1] * h0 - by0) / (by1 - by0),
                       focus_t[2] * w0 / (bx1 - bx0))
        if mouth_t is not None:
            mouth_t = ((mouth_t[0] * w0 - bx0) / (bx1 - bx0), (mouth_t[1] * h0 - by0) / (by1 - by0),
                       mouth_t[2] * w0 / (bx1 - bx0))
        orig = orig[by0:by1, bx0:bx1]
        h0, w0 = orig.shape[:2]
        print(f"crop: {bx1 - bx0}x{by1 - by0} px from ({bx0},{by0})")
    pl = min(max(a.pad_left, 0), 0.5)
    L = R = 0
    if a.canvas > 0:
        tw = int(round(a.canvas * h0))
        if tw > w0:
            P = tw - w0
            m = int(round(min(max(a.margin, 0.0), 1.0) * tw))
            L, R = {"left": (0, P), "right": (P, 0), "left-mid": (min(m, P), P - min(m, P)),
                    "right-mid": (P - min(m, P), min(m, P))}.get(a.place, (P // 2, P - P // 2))
    elif pl > 0:
        L = int(round(w0 * pl / (1 - pl)))
    img_w = w0  # the real picture; the padding is drawn as gradients, not traced
    if L or R:
        print(f"padding: +{L}px left, +{R}px right of a {w0}x{h0} picture")
    fit_s = a.width / max(w0, h0)
    scale = fit_s if fit_s < 1 else min(fit_s, max(1.0, a.upscale))
    if scale != 1:
        print(f"working size: x{scale:.2f} -> {int(w0 * scale)}x{int(h0 * scale)}")
    base = cv2.resize(orig, (int(w0 * scale), int(h0 * scale)), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC) if scale != 1 else orig
    bh, bw = base.shape[:2]
    blur_w = None
    if a.blur:
        rng = {"l": 0.0, "r": 0.0, "t": 0.0, "b": 0.0}
        for part in a.blur.split(","):
            k, _, v = part.partition("=")
            if k.strip() in rng:
                rng[k.strip()] = min(max(float(v), 0.0), 0.6)
        if any(rng.values()):
            xs = (np.arange(bw, dtype=np.float32) + 0.5) / bw
            ys = (np.arange(bh, dtype=np.float32) + 0.5) / bh
            ramp = lambda d, r: np.clip(1 - d / r, 0, 1) if r > 0 else np.zeros_like(d)
            wx = np.maximum(ramp(xs, rng["l"]), ramp(1 - xs, rng["r"]))
            wy = np.maximum(ramp(ys, rng["t"]), ramp(1 - ys, rng["b"]))
            blur_w = np.maximum(wx[None, :], wy[:, None])
            blur_w = blur_w * blur_w * (3 - 2 * blur_w)  # smoothstep
            st = min(max(a.blur_strength, 0.0), 1.0)
            heavy = cv2.GaussianBlur(base, (0, 0), max(1.0, st * 0.08 * bw))
            m3 = blur_w[:, :, None]
            base = (base.astype(np.float32) * (1 - m3) + heavy.astype(np.float32) * m3).astype(np.uint8)
            print(f"blur: ranges {rng} strength {st}")
    if a.smooth > 0:
        sp, sr = (6, 14) if a.smooth == 1 else (8, 22) if a.smooth == 2 else (10, 32)
        base = cv2.pyrMeanShiftFiltering(base, sp, sr, 1)
        orig_smooth = True

    focus_group = ""
    face_blocks = ""
    if focus_t is not None:
        fx, fy, fr = focus_t
        cx, cy, r = fx * bw, fy * bh, fr * bw
        if a.round > 0:
            yy, xx = np.mgrid[0:bh, 0:bw]
            ROUND["keep"] = (xx - cx) ** 2 + (yy - cy) ** 2 < (0.7 * r) ** 2
        x0, y0 = int(max(0, cx - r)), int(max(0, cy - r))
        x1, y1 = int(min(bw, cx + r)), int(min(bh, cy + r))
        k = w0 / bw  # base pixel -> original pixel
        crop = orig[int(y0 * k):int(y1 * k), int(x0 * k):int(x1 * k)]
        fw = a.focus_width
        fh = max(8, int(crop.shape[0] * fw / crop.shape[1]))
        crop = cv2.resize(crop, (fw, fh), interpolation=cv2.INTER_CUBIC if fw > crop.shape[1] else cv2.INTER_AREA)
        sx, sy = (x1 - x0) / fw, (y1 - y0) / fh
        print(f"focus: {x1 - x0}x{y1 - y0} base px at ({x0},{y0}), traced at {fw}x{fh}")

        def wrap_focus(w, h, body):
            return (
                f'<mask id="fm" maskUnits="userSpaceOnUse" x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}">'
                f'<radialGradient id="fg" cx=".5" cy=".5" r=".5"><stop offset=".62" stop-color="#fff"/>'
                f'<stop offset="1" stop-color="#000"/></radialGradient>'
                f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="url(#fg)"/></mask>'
                f'<g mask="url(#fm)"><g transform="translate({x0} {y0}) scale({sx:.4f} {sy:.4f})">{body}</g></g>'
            )

        if a.focus_blocks > 0:
            # a finer colour split of just the face circle, laid under the lines: same hard-edged look, more accurate colours
            def wrap_face_blocks(w, h, body):
                return (
                    f'<mask id="fm2" maskUnits="userSpaceOnUse" x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}">'
                    f'<radialGradient id="fg2" cx=".5" cy=".5" r=".5"><stop offset=".62" stop-color="#fff"/>'
                    f'<stop offset="1" stop-color="#000"/></radialGradient>'
                    f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="url(#fg2)"/></mask>'
                    f'<g mask="url(#fm2)"><g transform="translate({x0} {y0}) scale({sx:.4f} {sy:.4f})">{body}</g></g>'
                )

            fcrop = cv2.bilateralFilter(crop, 5, 20, 5)
            if a.focus_block_smooth > 0:
                sp, sr = (6, 14) if a.focus_block_smooth == 1 else (8, 22) if a.focus_block_smooth == 2 else (10, 32)
                fcrop = cv2.pyrMeanShiftFiltering(fcrop, sp, sr, 1)
            _, _, face_blocks = fit(fcrop, a.focus_blocks, a.focus_block_colors, 1.0, 6, 0, wrap_face_blocks, paper=False, label="臉色塊")
        if a.focus_style == "mle":
            focus_box = (x0, y0, x1, y1)  # drawn below, from the same line map as the main line layer
        elif a.focus_style == "lineart":
            crop_full = orig[int(y0 * k):int(y1 * k), int(x0 * k):int(x1 * k)]
            focus_group = lineart_focus(crop_full, (x0, y0, x1, y1), a.focus_chars, a.line_tone, int(a.focus_width * 0.635), a.focus_coarse)
        else:
            # no pre-blur here: eyes and lashes are thinner than the blur kernel
            _, _, focus_group = fit(crop, a.focus_chars, 32, 0.7, 3, 0, wrap_focus, paper=False, label="臉")

    line_group = ""
    mouth_group = ""
    if a.lines == "mle":
        try:
            lm = line_map_for(orig, a.line_fine, a.line_mode, a.line_thr)
        except Exception as err:  # no model: the picture still converts, without the line layer
            print(f"lines skipped ({err}); run install again to fetch the line model")
            lm = None
        if lm is not None:
            cap = int(a.max_chars * min(max(a.line_chars, 0.1), 0.7))  # the face detail has its own budget on top
            k_fine = lm.shape[1] / w0
            if a.line_fine:
                line_group = fine_layer(lm, (bw, bh), a.line_thr, a.line_color, max(cap, 4000), k_fine, blur_w)
            else:
                line_group = line_layer(lm, (bw, bh), a.line_thr, a.line_color, max(cap, 4000), blur_w)
            if mouth_t is not None:
                if 0 <= mouth_t[0] <= 1 and 0 <= mouth_t[1] <= 1:
                    # a mouth is rarely dark enough to be a dark stroke: the marked mouth always comes from the model
                    mm = mle_lines(orig, a.line_fine) if a.line_mode == "dark" else lm
                    mouth_group = mouth_layer(mm, (bw, bh), mouth_t[:2], mouth_t[2])
                else:
                    print("  mouth: outside the crop, skipped")
            if a.focus_style == "mle" and focus_t is not None and a.focus_chars > 0:  # 0: face colour blocks only
                fx0, fy0, fx1, fy1 = focus_box
                kk = lm.shape[1] / bw
                part = np.full_like(lm, 255)
                ys, xs = slice(int(fy0 * kk), int(fy1 * kk)), slice(int(fx0 * kk), int(fx1 * kk))
                part[ys, xs] = lm[ys, xs]
                if a.line_fine:  # same threshold shift as the whole-picture layer, finer inside the face
                    inner = fine_layer(part, (bw, bh), max(a.focus_line_thr, a.line_thr), a.line_color, max(a.focus_chars, 3000), k_fine / 2, label="臉線稿")
                else:
                    inner = line_layer_poly(part, (bw, bh), a.focus_line_thr, a.line_color, max(a.focus_chars, 3000), None, label="臉線稿")
                focus_group = (f'<mask id="fm" maskUnits="userSpaceOnUse" x="{fx0}" y="{fy0}" width="{fx1 - fx0}" height="{fy1 - fy0}">'
                               f'<radialGradient id="fg" cx=".5" cy=".5" r=".5"><stop offset=".62" stop-color="#fff"/>'
                               f'<stop offset="1" stop-color="#000"/></radialGradient>'
                               f'<rect x="{fx0}" y="{fy0}" width="{fx1 - fx0}" height="{fy1 - fy0}" fill="url(#fg)"/></mask>'
                               f'<g mask="url(#fm)">{inner}</g>')
            if a.line_cover > 1.0 and not a.line_fine:
                lsmall = cv2.resize(lm, (bw, bh), interpolation=cv2.INTER_AREA)
                COVER["mask"] = cv2.dilate(((lsmall < a.line_thr) * 255).astype(np.uint8), np.ones((3, 3), np.uint8))
                COVER["k"] = a.line_cover

    padL, padR = int(round(L * scale)), int(round(R * scale))

    def side_grad(gid, col):
        """vertical gradient from the colours of one edge of the picture, smoothed"""
        strip = base[:, :max(2, bw // 40)] if col == "l" else base[:, -max(2, bw // 40):]
        line = strip.reshape(bh, -1, 3).astype(np.float32).mean(1)
        line = cv2.GaussianBlur(line.reshape(bh, 1, 3), (0, 0), sigmaX=0.1, sigmaY=max(bh / 14, 3)).reshape(bh, 3)
        stops = []
        for i in range(13):
            y = min(bh - 1, int(round(i * (bh - 1) / 12)))
            c = line[y]
            stops.append(f'<stop offset="{i / 12:.3f}" stop-color="#{int(c[2]):02x}{int(c[1]):02x}{int(c[0]):02x}"/>')
        return f'<linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">{"".join(stops)}</linearGradient>'

    def wrap_base(w, h, body):
        if not (padL or padR) and a.feather <= 0 and not a.fade:
            return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{body}{face_blocks}{line_group}{focus_group}{mouth_group}</svg>'
        sd = a.feather_sides if a.feather > 0 else ""
        f = min(a.feather, 0.4) if a.feather > 0 else 0.0
        if padL:
            sd += "l"
        if padR:
            sd += "r"
            if not f:
                f = 0.0
        fj = f if f else 0.12
        ring = np.concatenate([base[:, :max(2, bw // 40)].reshape(-1, 3), base[:, -max(2, bw // 40):].reshape(-1, 3)]).astype(float).mean(0) if a.pad_style == "solid" else np.concatenate([base[0], base[-1], base[:, 0], base[:, -1]]).astype(float).mean(0)
        bc = a.bg if a.bg else "#%02x%02x%02x" % (int(ring[2]), int(ring[1]), int(ring[0]))
        if a.fade:
            fd = {"l": 0.0, "r": 0.0, "t": 0.0, "b": 0.0}
            for part in a.fade.split(","):
                k, _, v = part.partition("=")
                if k.strip() in fd:
                    fd[k.strip()] = min(max(float(v), 0.0), 0.45)
        else:
            fv = f if f else 0.0
            fd = {"l": fj if "l" in sd else 0.0, "r": fj if "r" in sd else 0.0,
                  "t": fv if "t" in sd else 0.0, "b": fv if "b" in sd else 0.0}

        def grad(i, f0, f1):
            return (f'<linearGradient id="{i}" x1="0" y1="0" x2="{1 if i == "fh" else 0}" y2="{0 if i == "fh" else 1}">'
                    f'<stop offset="0" stop-color="{"#000" if f0 > 0 else "#fff"}"/><stop offset="{f0:.3f}" stop-color="#fff"/>'
                    f'<stop offset="{1 - f1:.3f}" stop-color="#fff"/><stop offset="1" stop-color="{"#000" if f1 > 0 else "#fff"}"/></linearGradient>')
        has_v = fd["t"] > 0 or fd["b"] > 0
        defs = grad("fh", fd["l"], fd["r"]) + (grad("fv", fd["t"], fd["b"]) if has_v else "")
        defs += (f'<mask id="mh" maskUnits="userSpaceOnUse" x="0" y="0" width="{w}" height="{h}"><rect width="{w}" height="{h}" fill="url(#fh)"/></mask>')
        if has_v:
            defs += f'<mask id="mv" maskUnits="userSpaceOnUse" x="0" y="0" width="{w}" height="{h}"><rect width="{w}" height="{h}" fill="url(#fv)"/></mask>'
        W = w + padL + padR
        bl, br = a.bg_left or bc, a.bg_right or bc
        mid = padL + w // 2  # under the opaque middle of the picture, so the split never shows
        bg = (f'<rect width="{W}" height="{h}" fill="{bl}"/>' if bl == br else
              f'<rect width="{W}" height="{h}" fill="{bl}"/><rect x="{mid}" width="{W - mid}" height="{h}" fill="{br}"/>')  # full-width first: no seam at the split
        if a.bg or a.bg_left or a.bg_right:
            grad_pad = False
        else:
            grad_pad = a.pad_style == "gradient"
        # the gradient runs on under the picture's faded edge: what shows through the fade is the gradient,
        # not the solid colour below it, so there is no hard line where the padding meets the picture
        if padL and grad_pad:
            defs += side_grad("gl", "l")
            bg += f'<rect width="{padL + int(fd["l"] * w) + 2}" height="{h}" fill="url(#gl)"/>'
        if padR and grad_pad:
            defs += side_grad("gr", "r")
            under = int(fd["r"] * w) + 2
            bg += f'<rect x="{padL + w - under}" width="{padR + under}" height="{h}" fill="url(#gr)"/>'
        inner = f'<g mask="url(#mh)">{body}{face_blocks}{line_group}{focus_group}{mouth_group}</g>'
        if has_v:
            inner = f'<g mask="url(#mv)">{inner}</g>'
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}"><defs>{defs}</defs>{bg}'
                f'<g transform="translate({padL} 0)">{inner}</g></svg>')

    _, _, svg = fit(base, a.max_chars, a.colors, 1.0, 12, 3, wrap_base)
    import os
    os.makedirs(os.path.dirname(os.path.abspath(a.dst)), exist_ok=True)
    with open(a.dst, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"wrote {a.dst} ({len(svg)} chars)")
    lg = locals().get("line_group") or ""
    fg = locals().get("focus_group") or ""
    import json as _j
    print("STATS " + _j.dumps({"total": len(svg), "max": a.max_chars, "lines": len(lg), "focus": len(fg) + len(locals().get("face_blocks") or ""),
                               "blocks": len(svg) - len(lg) - len(fg), "line_cap": int(a.max_chars * min(max(a.line_chars, 0.1), 0.7)),
                               "colors_asked": a.colors, **FIT_INFO}))


if __name__ == "__main__":
    main()
