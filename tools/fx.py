"""Animated particles for a wallpaper: python fx.py <kind> [amount] [#colour]  (prints the SVG block)

The block is plain SVG + CSS animation (no script), wrapped in <!--xkfx--> ... <!--/xkfx--> so the mod can lift it out of
the picture and lay it over the whole window. Inside it is a nested <svg> with its own 1600x1000 viewBox that fills
whatever it sits in (slice), so it works inside the picture file and in the mod's full-window wrapper alike.

Kinds: petals, leaves, snow, rain, motes, fireflies. Shapes are drawn here (not taken from the built-in looks).
Each particle is one <use> of a shape in <defs>, placed and timed at random (fixed seed, so a picture keeps its
pattern); negative animation delays start every particle mid-flight. prefers-reduced-motion stops them.
"""
import random
import sys

W, H = 1600, 1000

SHAPES = {
    # petal: a soft teardrop; leaf: a pointed oval with a centre vein; flake: a dot; drop: a thin streak
    "petal": '<path id="xf" d="M0-9C7-7 9 3 0 9C-9 3-7-7 0-9z"/>',
    "leaf": '<path id="xf" d="M0-14C9-8 9 8 0 14C-9 8-9-8 0-14zM0-12V12" />',
    "dot": '<circle id="xf" r="4"/>',
    "drop": '<path id="xf" d="M0 0L-3 34" stroke-width="1.6" stroke-linecap="round" fill="none"/>',
    "glow": '<g id="xf"><circle r="9" opacity=".18"/><circle r="3.2"/></g>',
}

# per kind: shape, default colour, keyframes, duration range (s), size range, opacity, default amount
KINDS = {
    "petals": ("petal", "#f4b6c6", "@keyframes xd{0%{transform:translate(0,-80px) rotate(0deg);opacity:0}10%{opacity:1}85%{opacity:1}100%{transform:translate(-320px,1160px) rotate(380deg);opacity:0}}",
               (22, 40), (1.0, 2.2), 0.85, 28),
    "leaves": ("leaf", "#d9773e", "@keyframes xd{0%{transform:translate(0,-80px) rotate(0deg);opacity:0}10%{opacity:1}85%{opacity:1}100%{transform:translate(-260px,1160px) rotate(-300deg);opacity:0}}",
               (26, 46), (1.0, 2.0), 0.85, 18),
    "snow": ("dot", "#ffffff", "@keyframes xd{0%{transform:translate(0,-40px);opacity:0}10%{opacity:1}50%{transform:translate(40px,520px)}90%{opacity:1}100%{transform:translate(-20px,1080px);opacity:0}}",
             (18, 34), (0.5, 1.6), 0.8, 60),
    "rain": ("drop", "#c9d6e6", "@keyframes xd{0%{transform:translate(0,-60px);opacity:0}8%{opacity:1}100%{transform:translate(-120px,1100px);opacity:.6}}",
             (1.1, 1.9), (0.8, 1.4), 0.55, 70),
    "motes": ("dot", "#f6d78a", "@keyframes xd{0%{transform:translate(0,60px);opacity:0}25%{opacity:.8}75%{opacity:.8}100%{transform:translate(80px,-260px);opacity:0}}",
              (16, 30), (0.4, 1.1), 0.7, 26),
    "fireflies": ("glow", "#e8f39a", "@keyframes xd{0%{transform:translate(0,0);opacity:0}20%{opacity:1}40%{transform:translate(60px,-40px);opacity:.3}60%{transform:translate(20px,-90px);opacity:1}100%{transform:translate(-40px,-30px);opacity:0}}",
                  (9, 16), (0.8, 1.5), 0.9, 22),
}
NAMES = {"petals": "花瓣", "leaves": "落葉", "snow": "雪", "rain": "雨絲", "motes": "光點", "fireflies": "螢火蟲"}


def make_fx(kind, amount=None, colour=None, seed=7):
    if kind not in KINDS:
        return ""
    shape, default_colour, keyframes, (d0, d1), (s0, s1), op, default_n = KINDS[kind]
    n = max(4, min(120, int(amount or default_n)))
    colour = colour or default_colour
    rnd = random.Random(seed)
    paint = f'stroke="{colour}"' if shape == "drop" else f'fill="{colour}"' + (f' stroke="{colour}" stroke-opacity=".5"' if shape == "leaf" else "")
    items = []
    for _ in range(n):
        # start above or inside the window, so the drifting ones cross it
        x = rnd.uniform(-100, W + 300)
        y = rnd.uniform(-60, H * (0.9 if kind in ("motes", "fireflies") else 0.4))
        if kind in ("motes", "fireflies"):
            y = rnd.uniform(H * 0.2, H)
        s = rnd.uniform(s0, s1)
        dur = rnd.uniform(d0, d1)
        rot = rnd.uniform(0, 360) if shape in ("petal", "leaf") else 0
        items.append(f'<g transform="translate({x:.0f} {y:.0f}) rotate({rot:.0f}) scale({s:.2f})">'
                     f'<g class="xf" style="animation-duration:{dur:.1f}s;animation-delay:-{rnd.uniform(0, dur):.1f}s"><use href="#xf"/></g></g>')
    style = (f"<style>{keyframes}.xf{{animation:xd 20s linear infinite;opacity:{op}}}"
             "@media (prefers-reduced-motion: reduce){.xf{animation:none}}</style>")
    return (f'<!--xkfx--><svg x="0" y="0" width="100%" height="100%" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid slice" '
            f'overflow="hidden" pointer-events="none">{style}<defs><g {paint}>{SHAPES[shape]}</g></defs>'
            f'<g {paint}>{"".join(items)}</g></svg><!--/xkfx-->')


if __name__ == "__main__":
    a = sys.argv[1:]
    print(make_fx(a[0] if a else "petals", int(a[1]) if len(a) > 1 else None, a[2] if len(a) > 2 else None))
