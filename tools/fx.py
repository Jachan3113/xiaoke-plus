"""Animated particles for a wallpaper: python fx.py <kind> [amount] [#colour]  (prints the SVG block)

The block is plain SVG + CSS animation (no script), wrapped in <!--xkfx--> ... <!--/xkfx--> so the mod can lift it out of
the picture and lay it over the whole window. Inside it is a nested <svg> with its own 1600x1000 viewBox that fills
whatever it sits in (slice), so it works inside the picture file and in the mod's full-window wrapper alike.

Kinds (KINDS below): falling (petals, leaves, maple, snow, rain), rising (bubbles, lanterns), floating (motes,
fireflies, bokeh, fog, butterflies), in place (stars) and streaks (meteors). Shapes are drawn here (not taken from the
built-in looks). Up to two kinds share one block (a second layer), each with its own ids (xf0/xf1, xd0/xd1, xg0/xg1).

Each particle is placed and timed at random (fixed seed, so a picture keeps its pattern) and gets a depth: far ones are
smaller, slower and fainter, so the field has some parallax. Negative animation delays start every particle
mid-flight. speed and size scale every particle; wind (-1 .. 1) pushes falling and rising ones sideways.
prefers-reduced-motion stops them.
"""
import random
import re
import sys

W, H = 1600, 1000

# shape: SVG for one particle at the origin, {i} is the layer's id suffix, {c} the colour.
# move: fall / rise / drift (sideways) / wander / twinkle / streak.
# dx: sideways travel over one cycle (fall, rise, drift); wind adds to it.
# dur, size: ranges (seconds, scale); op: overall opacity; n: default amount; c: default colour.
KINDS = {
    "petals": dict(shape='<path id="xf{i}" d="M0-9C7-7 9 3 0 9C-9 3-7-7 0-9z"/>',
                   move="fall", dx=-320, spin=380, dur=(22, 40), size=(1.0, 2.2), op=0.85, n=28, c="#f4b6c6"),
    "leaves": dict(shape='<path id="xf{i}" d="M0-14C9-8 9 8 0 14C-9 8-9-8 0-14zM0-12V12" stroke="{c}" stroke-opacity=".5"/>',
                   move="fall", dx=-260, spin=-300, dur=(26, 46), size=(1.0, 2.0), op=0.85, n=18, c="#d9773e"),
    "maple": dict(shape='<path id="xf{i}" d="M0-14L3-6L10-9L7-2L13 0L6 3L8 9L1 6V14H-1V6L-8 9L-6 3L-13 0L-7-2L-10-9L-3-6Z"/>',
                  move="fall", dx=-300, spin=420, dur=(24, 44), size=(0.9, 1.9), op=0.9, n=16, c="#c8452c"),
    "snow": dict(shape='<circle id="xf{i}" r="4"/>',
                 move="fall", dx=20, sway=40, dur=(18, 34), size=(0.5, 1.6), op=0.8, n=60, c="#ffffff"),
    "rain": dict(shape='<path id="xf{i}" d="M0 0L-3 34" stroke="{c}" stroke-width="1.6" stroke-linecap="round" fill="none"/>',
                 move="fall", dx=-120, dur=(1.1, 1.9), size=(0.8, 1.4), op=0.55, n=70, c="#c9d6e6"),
    "bubbles": dict(shape='<g id="xf{i}"><circle r="8" fill="none" stroke="{c}" stroke-width="1.3"/><circle cx="-3" cy="-3" r="2"/></g>',
                    move="rise", dx=0, sway=24, dur=(16, 30), size=(0.6, 1.8), op=0.7, n=24, c="#d6f0ff"),
    "lanterns": dict(shape='<g id="xf{i}"><circle r="16" opacity=".16"/><rect x="-6" y="-9" width="12" height="16" rx="4"/></g>',
                     move="rise", dx=60, sway=14, dur=(34, 60), size=(0.5, 1.5), op=0.9, n=14, c="#ffb35c"),
    "motes": dict(shape='<circle id="xf{i}" r="4"/>',
                  move="wander", path=[(0, 60, 0), (None, None, .8), (None, None, .8), (80, -260, 0)], at=(0, 25, 75, 100),
                  dur=(16, 30), size=(0.4, 1.1), op=0.7, n=26, c="#f6d78a"),
    "fireflies": dict(shape='<g id="xf{i}"><circle r="9" opacity=".18"/><circle r="3.2"/></g>',
                      move="wander", path=[(0, 0, 0), (None, None, 1), (60, -40, .3), (20, -90, 1), (-40, -30, 0)], at=(0, 20, 40, 60, 100),
                      dur=(9, 16), size=(0.8, 1.5), op=0.9, n=22, c="#e8f39a"),
    "bokeh": dict(shape='<circle id="xf{i}" r="40" fill="url(#xg{i})"/>', grad="radial",
                  move="drift", dx=140, dy=-60, dur=(20, 38), size=(0.6, 2.2), op=0.6, n=14, c="#ffe2b8"),
    "fog": dict(shape='<ellipse id="xf{i}" rx="300" ry="60" fill="url(#xg{i})"/>', grad="radial",
                move="drift", dx=420, dy=0, dur=(45, 85), size=(0.8, 1.8), op=0.45, n=8, c="#ffffff", band=(0.4, 1.05)),
    "butterflies": dict(shape='<g id="xf{i}"><g class="xw{i}"><path d="M0 0C-6-12-16-12-14-3C-13 2-6 3 0 0C-5 4-11 10-6 12C-2 13 0 6 0 0ZM0 0C6-12 16-12 14-3C13 2 6 3 0 0C5 4 11 10 6 12C2 13 0 6 0 0Z"/></g></g>',
                        move="wander", path=[(0, 0, 0), (None, None, 1), (140, -60, 1), (60, -160, 1), (220, -120, 0)], at=(0, 10, 40, 75, 100),
                        dur=(14, 24), size=(0.8, 1.5), op=0.9, n=8, c="#f2a7d8", inline=True),
    "stars": dict(shape='<path id="xf{i}" d="M0-10Q1-1 10 0Q1 1 0 10Q-1 1-10 0Q-1-1 0-10Z"/>',
                  move="twinkle", dur=(2.5, 6), size=(0.4, 1.3), op=1, n=36, c="#fff6c8", band=(0, 0.7)),
    "meteors": dict(shape='<path id="xf{i}" d="M0 0L-170-64" stroke="url(#xg{i})" stroke-width="3" stroke-linecap="round"/>', grad="line",
                    move="streak", dur=(7, 16), size=(0.7, 1.3), op=1, n=6, c="#fffbe8", band=(0, 0.5)),
}
NAMES = {"petals": "花瓣", "leaves": "落葉", "maple": "楓葉", "snow": "雪", "rain": "雨絲", "bubbles": "泡泡",
         "lanterns": "天燈", "motes": "光點", "fireflies": "螢火蟲", "bokeh": "柔光", "fog": "霧氣",
         "butterflies": "蝴蝶", "stars": "星光閃爍", "meteors": "流星"}


def _kf(name, frames):
    return f"@keyframes {name}{{" + "".join(f"{p if isinstance(p, str) else f'{p}%'}{{{b}}}" for p, b in frames) + "}"


def _keyframes(k, i, wind):
    """CSS keyframes for one layer; wind (-1 .. 1) adds sideways travel."""
    m, name = k["move"], f"xd{i}"
    if m == "fall":
        dx, spin, sway = k["dx"] + wind * 500, k.get("spin", 0), k.get("sway", 0)
        rot = lambda f: f" rotate({spin * f:.0f}deg)" if spin else ""
        mid = [(50, f"transform:translate({dx / 2 + sway:.0f}px,540px){rot(.5)}")] if sway else []
        return _kf(name, [(0, f"transform:translate(0,-80px){rot(0)};opacity:0"), (10, "opacity:1")] + mid +
                   [(85, "opacity:1"), (100, f"transform:translate({dx:.0f}px,1160px){rot(1)};opacity:0")])
    if m == "rise":
        dx, s = k["dx"] + wind * 300, k.get("sway", 0)
        return _kf(name, [(0, "transform:translate(0,60px);opacity:0"), (10, "opacity:1"),
                          (30, f"transform:translate({dx * .3 + s:.0f}px,-300px)"), (55, f"transform:translate({dx * .55 - s:.0f}px,-600px)"),
                          (80, f"transform:translate({dx * .8 + s:.0f}px,-880px)"), (90, "opacity:1"),
                          (100, f"transform:translate({dx:.0f}px,-1160px);opacity:0")])
    if m == "drift":
        sign = -1 if wind < 0 else 1
        dx = sign * k["dx"] * (1 + abs(wind))
        return _kf(name, [(0, "transform:translate(0,0);opacity:0"), (25, "opacity:1"), (75, "opacity:1"),
                          (100, f"transform:translate({dx:.0f}px,{k['dy']}px);opacity:0")])
    if m == "wander":
        frames = []
        for p, (x, y, o) in zip(k["at"], k["path"]):
            body = [] if x is None else [f"transform:translate({x}px,{y}px)"]
            frames.append((p, ";".join(body + [f"opacity:{o:g}"])))
        return _kf(name, frames)
    if m == "twinkle":
        return _kf(name, [("0%,100%", "transform:scale(.3);opacity:.1"), (50, "transform:scale(1);opacity:1")])
    # streak: a short flash, then nothing for the rest of the cycle, so meteors come now and then
    return _kf(name, [(0, "transform:translate(0,0);opacity:0"), (1, "opacity:1"), (6, "opacity:1"),
                      (10, "transform:translate(620px,234px);opacity:0"), (100, "transform:translate(620px,234px);opacity:0")])


def _start(k, rnd, wind):
    m = k["move"]
    if "band" in k:
        y0, y1 = k["band"]
        y = rnd.uniform(H * y0, H * y1)
    elif m == "fall":
        y = rnd.uniform(-60, H * 0.4)
    elif m == "rise":
        y = rnd.uniform(H * 0.6, H + 80)
    else:
        y = rnd.uniform(H * 0.15, H)
    dx = (k["dx"] + wind * 500) if m == "fall" else (k["dx"] + wind * 300) if m == "rise" else \
        (-1 if wind < 0 else 1) * k.get("dx", 0) * (1 + abs(wind)) if m == "drift" else 620 if m == "streak" else 0
    x = rnd.uniform(-100 - max(dx, 0), W + 100 - min(dx, 0))
    return x, y


def _layer(kind, amount, colour, i, rnd, speed, size, wind):
    k = KINDS[kind]
    n = max(2, min(120, int(amount or k["n"])))
    c = colour if isinstance(colour, str) and re.fullmatch(r"#[0-9a-fA-F]{3,8}", colour) else k["c"]
    (d0, d1), (s0, s1) = k["dur"], k["size"]
    depth = k["move"] in ("fall", "rise", "drift")
    grad = ""
    if k.get("grad") == "radial":
        grad = f'<radialGradient id="xg{i}"><stop offset="0" stop-color="{c}" stop-opacity=".55"/><stop offset="1" stop-color="{c}" stop-opacity="0"/></radialGradient>'
    elif k.get("grad") == "line":
        grad = (f'<linearGradient id="xg{i}" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="-170" y2="-64">'
                f'<stop offset="0" stop-color="{c}"/><stop offset="1" stop-color="{c}" stop-opacity="0"/></linearGradient>')
    shape = k["shape"].format(i=i, c=c)
    items = []
    for _ in range(n):
        x, y = _start(k, rnd, wind)
        z = rnd.random()  # 0 far .. 1 near
        s = (s0 + (s1 - s0) * z) * size
        dur = ((d1 - (d1 - d0) * z) if depth else rnd.uniform(d0, d1)) / speed
        rot = rnd.uniform(0, 360) if k["move"] == "fall" and "spin" in k else 0
        far = f' opacity="{0.45 + 0.55 * z:.2f}"' if depth and z < 0.6 else ""
        body = shape.replace(f' id="xf{i}"', "") if k.get("inline") else f'<use href="#xf{i}"/>'
        items.append(f'<g transform="translate({x:.0f} {y:.0f})' + (f' rotate({rot:.0f})' if rot else "") + f' scale({s:.2f})"{far}>'
                     f'<g class="xf{i}" style="animation-duration:{dur:.1f}s;animation-delay:-{rnd.uniform(0, dur):.1f}s">{body}</g></g>')
    css = _keyframes(k, i, wind) + f".xf{i}{{animation:xd{i} 20s linear infinite;opacity:{k['op']}}}"
    if k["move"] == "twinkle":
        css = css.replace(" linear ", " ease-in-out ")
    if kind == "butterflies":
        css += _kf(f"xw{i}", [("0%,100%", "transform:scaleX(1)"), (50, "transform:scaleX(.25)")]) + \
               f".xw{i}{{animation:xw{i} .4s ease-in-out infinite}}"
        css = css.replace(f"animation:xd{i} 20s linear", f"animation:xd{i} 20s ease-in-out")
    defs = "" if k.get("inline") else shape
    return css, grad + (f'<g fill="{c}">{defs}</g>' if defs else ""), f'<g fill="{c}">{"".join(items)}</g>'


def make_fx(kind, amount=None, colour=None, seed=7, speed=1.0, size=1.0, wind=0.0, kind2=None, amount2=None, colour2=None):
    layers = [(kind, amount, colour)] + ([(kind2, amount2, colour2)] if kind2 and kind2 != kind else [])
    layers = [l for l in layers if l[0] in KINDS]
    if not layers:
        return ""
    speed = min(3.0, max(0.25, float(speed or 1)))
    size = min(3.0, max(0.3, float(size or 1)))
    wind = min(1.0, max(-1.0, float(wind or 0)))
    rnd = random.Random(seed)
    css, defs, body = "", "", ""
    for i, (kd, am, co) in enumerate(layers):
        c, d, b = _layer(kd, am, co, i, rnd, speed, size, wind)
        css, defs, body = css + c, defs + d, body + b
    classes = ",".join(f".xf{i},.xw{i}" for i in range(len(layers)))
    style = f"<style>{css}@media (prefers-reduced-motion: reduce){{{classes}{{animation:none}}}}</style>"
    return (f'<!--xkfx--><svg x="0" y="0" width="100%" height="100%" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid slice" '
            f'overflow="hidden" pointer-events="none">{style}<defs>{defs}</defs>{body}</svg><!--/xkfx-->')


def from_job(fx):
    """make_fx from a job's "fx" entry (the studio's form)."""
    if not fx or not fx.get("kind") or fx["kind"] == "none":
        return ""
    return make_fx(fx["kind"], fx.get("amount"), fx.get("color") or None, speed=fx.get("speed", 1), size=fx.get("size", 1),
                   wind=fx.get("wind", 0), kind2=fx.get("kind2"), amount2=fx.get("amount2"), colour2=fx.get("color2") or None)


if __name__ == "__main__":
    a = sys.argv[1:]
    print(make_fx(a[0] if a else "petals", int(a[1]) if len(a) > 1 else None, a[2] if len(a) > 2 else None))
