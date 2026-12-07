#!/usr/bin/env python3
"""ASTRAL AGE - Episode One: The Traveller Remembers.

Procedural pilot for an 80s New Age space-magic fantasy series. Every pixel
is painted by this program (numpy + PIL), every sound is synthesised by it
(numpy), motion comes from slow camera drifts and dissolves (ffmpeg).
Nothing borrowed: original character, visuals and audio; no real people.

Run:  python3 generate_video.py
Writes: video.mp4 (60 s, 1080x1920, H.264 + AAC) in this directory,
        plus scenes/scene-N.png (the eight painted shots).
"""
import math
import os
import subprocess
import wave

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
HERE = os.path.dirname(os.path.abspath(__file__))
SCENES = os.path.join(HERE, "scenes")
os.makedirs(SCENES, exist_ok=True)

SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

# ---------------------------------------------------------------- helpers

def to_pil(a):
    return Image.fromarray(np.clip(a * 255.0, 0, 255).astype(np.uint8), "RGB")


def from_pil(img):
    return np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0


def paste_rgba(base, layer):
    """Alpha-composite an RGBA PIL layer over a float RGB array."""
    img = to_pil(base).convert("RGBA")
    img.alpha_composite(layer)
    return from_pil(img)


def vnoise(cell, seed, octaves=3):
    """Smooth value noise: coarse random grids upsampled bicubic, [0, 1]."""
    rng = np.random.default_rng(seed)
    acc = np.zeros((H, W), dtype=np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        c = cell * (2 ** o)
        gw, gh = W // c + 2, H // c + 2
        g = rng.random((gh, gw)).astype(np.float32)
        im = Image.fromarray((g * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)
        acc += amp * (np.asarray(im, dtype=np.float32) / 255.0)
        total += amp
        amp *= 0.5
    return acc / total


def colorize(t, stops):
    """Map a [0, 1] field through (position, rgb) gradient stops."""
    ts = np.array([s[0] for s in stops], dtype=np.float32)
    out = np.zeros(t.shape + (3,), dtype=np.float32)
    for ch in range(3):
        vals = np.array([s[1][ch] for s in stops], dtype=np.float32)
        out[..., ch] = np.interp(t, ts, vals)
    return out


def nebula(seed, stops, blobs):
    """Nebula sky: layered noise colourised, plus soft radial glow blobs."""
    t = 0.65 * vnoise(90, seed, 3) + 0.35 * vnoise(260, seed + 1, 2)
    img = colorize(np.clip(t * 1.25 - 0.08, 0, 1), stops)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    for (cx, cy, r, col, strength) in blobs:
        d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / r
        g = np.clip(1 - d, 0, 1) ** 2 * strength
        img += g[..., None] * np.array(col, dtype=np.float32)
    return np.clip(img, 0, 1)


def star_layer(seed, n=900, ymax=H):
    """Star field with a few flared hero stars; returns float RGB."""
    rng = np.random.default_rng(seed)
    layer = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(layer)
    xs = rng.integers(0, W, n)
    ys = rng.integers(0, ymax, n)
    br = rng.random(n) ** 2.5
    for x, y, b in zip(xs, ys, br):
        v = int(90 + 165 * b)
        r = 1 if b < 0.85 else 2
        d.ellipse([x - r, y - r, x + r, y + r], fill=(v, v, v))
        if b > 0.97:
            L = 14
            d.line([x - L, y, x + L, y], fill=(v, v, v), width=1)
            d.line([x, y - L, x, y + L], fill=(v, v, v), width=1)
    glow = layer.filter(ImageFilter.GaussianBlur(2))
    return from_pil(ImageChops.screen(layer, glow))


def star_streaks(seed, cx, cy, n=70, color=(0.85, 0.9, 1.0)):
    """Radial streaks bursting from (cx, cy); RGBA layer."""
    rng = np.random.default_rng(seed)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(n):
        a = rng.uniform(0, 2 * math.pi)
        r0 = rng.uniform(60, 420)
        ln = rng.uniform(40, 260)
        x1 = cx + r0 * math.cos(a)
        y1 = cy + r0 * math.sin(a)
        x2 = cx + (r0 + ln) * math.cos(a)
        y2 = cy + (r0 + ln) * math.sin(a)
        v = int(rng.uniform(90, 230))
        wdt = 2 if rng.random() < 0.8 else 4
        d.line([x1, y1, x2, y2], fill=(int(color[0] * v), int(color[1] * v),
                                        int(color[2] * v), 200), width=wdt)
    return layer


def chrome_poly(base, pts):
    """Fill a polygon with a vertical metallic band gradient + bright edge."""
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    m = np.asarray(mask, dtype=np.float32) / 255.0
    yy = np.mgrid[0:H, 0:W][0].astype(np.float32) / H
    xx = np.mgrid[0:H, 0:W][1].astype(np.float32) / W
    band = 0.35 + 0.65 * np.abs(np.sin(yy * np.pi * 5.0))
    sheen = 0.85 + 0.3 * np.sin((xx * 2.0 + yy) * np.pi)
    val = band * sheen
    col = np.array([0.82, 0.88, 0.95], dtype=np.float32)
    out = base * (1 - m[..., None]) + (val[..., None] * col) * m[..., None]
    edge = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(edge).line(pts + [pts[0]], fill=(235, 242, 255, 220), width=3)
    edge = edge.filter(ImageFilter.GaussianBlur(1))
    return paste_rgba(out, edge)


def sigil_layer(cx, cy, r, color, seed, rings=3, ticks=24):
    """Glowing rune circle: rings, ticks, glyphs, inner star. RGBA layer."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    col = tuple(int(c * 255) for c in color) + (255,)
    for k in range(rings):
        rr = r * (1 - 0.22 * k)
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=col, width=4)
    for i in range(ticks):
        a = 2 * math.pi * i / ticks
        d.line([cx + r * 0.86 * math.cos(a), cy + r * 0.86 * math.sin(a),
                cx + r * math.cos(a), cy + r * math.sin(a)], fill=col, width=3)
    rng = np.random.default_rng(seed)
    for i in range(10):
        a = 2 * math.pi * i / 10 + 0.3
        gx = cx + r * 0.62 * math.cos(a)
        gy = cy + r * 0.62 * math.sin(a)
        s = r * 0.09
        pts = [(gx + rng.uniform(-s, s), gy + rng.uniform(-s, s)) for _ in range(3)]
        d.line(pts, fill=col, width=3)
    pts = []
    for i in range(10):
        rr = r * 0.42 if i % 2 == 0 else r * 0.18
        a = -math.pi / 2 + math.pi * i / 5
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, outline=col, width=3)
    glow = layer.filter(ImageFilter.GaussianBlur(10))
    return Image.alpha_composite(glow, layer)


def traveller(cx, base_y, scale, rim_side=1, arm_to=None):
    """The hooded traveller: dark cloak silhouette, rim light, gold amulet.
    Same proportions every shot so she is recognised in the last one."""
    h = 560.0 * scale
    top = base_y - h
    rel = [
        (0.00, 0.00), (0.10, 0.06), (0.13, 0.13), (0.16, 0.20), (0.30, 0.26),
        (0.34, 0.42), (0.30, 0.60), (0.42, 0.86), (0.55, 1.00), (0.30, 0.97),
        (0.00, 0.98), (-0.30, 0.97), (-0.55, 1.00), (-0.42, 0.86),
        (-0.30, 0.60), (-0.34, 0.42), (-0.30, 0.26), (-0.16, 0.20),
        (-0.13, 0.13), (-0.10, 0.06),
    ]
    pts = [(cx + fx * h, top + fy * h) for fx, fy in rel]
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.polygon(pts, fill=(8, 5, 18, 255))
    if arm_to is not None:
        sx, sy = cx + 0.30 * h, top + 0.30 * h
        d.line([sx, sy, arm_to[0], arm_to[1]], fill=(8, 5, 18, 255),
               width=int(34 * scale))
        d.ellipse([arm_to[0] - 13 * scale, arm_to[1] - 13 * scale,
                   arm_to[0] + 13 * scale, arm_to[1] + 13 * scale],
                  fill=(8, 5, 18, 255))
        # open hand catching the light: small gold glow at the fingertips
        hg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        hgd = ImageDraw.Draw(hg)
        hr = max(10.0, 16.0 * scale)
        hgd.ellipse([arm_to[0] - hr * 3, arm_to[1] - hr * 3,
                     arm_to[0] + hr * 3, arm_to[1] + hr * 3],
                    fill=(255, 200, 90, 100))
        hg = hg.filter(ImageFilter.GaussianBlur(10))
        layer = Image.alpha_composite(hg, layer)
        d = ImageDraw.Draw(layer)
        d.ellipse([arm_to[0] - hr * 0.6, arm_to[1] - hr * 0.6,
                   arm_to[0] + hr * 0.6, arm_to[1] + hr * 0.6],
                  fill=(255, 222, 140, 255))
    # rim light along one side of the cloak
    side = pts[0:9] if rim_side > 0 else pts[10:20][::-1] + [pts[0]]
    d.line(side, fill=(150, 135, 255, 210), width=4)
    # gold amulet at the chest, with glow
    ax, ay = cx, top + 0.34 * h
    ar = max(7.0, 10.0 * scale)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([ax - ar * 4, ay - ar * 4, ax + ar * 4, ay + ar * 4],
               fill=(255, 200, 90, 90))
    glow = glow.filter(ImageFilter.GaussianBlur(12))
    layer = Image.alpha_composite(glow, layer)
    d = ImageDraw.Draw(layer)
    d.ellipse([ax - ar, ay - ar, ax + ar, ay + ar], fill=(255, 214, 130, 255))
    d.ellipse([ax - ar * 0.45, ay - ar * 0.45, ax + ar * 0.45, ay + ar * 0.45],
              fill=(255, 240, 190, 255))
    return layer


def spaced_text(draw, cx, y, text, font, color, gap_ratio=0.18):
    """Draw letterspaced centred text; returns total width."""
    widths = [draw.textlength(ch, font=font) for ch in text]
    gap = font.size * gap_ratio
    total = sum(widths) + gap * (len(text) - 1)
    x = cx - total / 2
    for ch, wch in zip(text, widths):
        draw.text((x, y), ch, font=font, fill=color)
        x += wch + gap
    return total


def title_layer(text, sub, cx, y, size=118, color=(255, 222, 150)):
    """Gold serif title with glow, optional small subtitle. RGBA layer.
    Auto-fits: shrinks the font until the letterspaced title fits."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    font = ImageFont.truetype(SERIF, size)
    probe = ImageDraw.Draw(Image.new("RGBA", (W, H), (0, 0, 0, 0)))
    widths = [probe.textlength(ch, font=font) for ch in text]
    total = sum(widths) + font.size * 0.18 * (len(text) - 1)
    while total > 980 and size > 40:
        size = int(size * 0.92)
        font = ImageFont.truetype(SERIF, size)
        widths = [probe.textlength(ch, font=font) for ch in text]
        total = sum(widths) + font.size * 0.18 * (len(text) - 1)
    spaced_text(d, cx, y, text, font, color + (255,))
    if sub:
        f2 = ImageFont.truetype(SANS, 32)
        spaced_text(d, cx, y + size + 34, sub, f2, (220, 225, 255, 230),
                    gap_ratio=0.30)
    glow = layer.filter(ImageFilter.GaussianBlur(8))
    return Image.alpha_composite(glow, layer)


def ridge(base, top_y, wobble=40, seed=3):
    """Dark foreground ridge with a thin chrome rim along its top edge."""
    rng = np.random.default_rng(seed)
    xs = np.linspace(0, W, 9)
    ys = top_y + rng.uniform(-wobble, wobble, 9)
    pts = [(float(x), float(y)) for x, y in zip(xs, ys)]
    pts += [(W, H), (0, H)]
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    m = np.asarray(mask, dtype=np.float32) / 255.0
    dark = np.array([0.02, 0.015, 0.06], dtype=np.float32)
    out = base * (1 - m[..., None]) + dark * m[..., None]
    edge = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(edge).line(pts[:-2], fill=(200, 210, 255, 170), width=3)
    edge = edge.filter(ImageFilter.GaussianBlur(1))
    return paste_rgba(out, edge)


def finish(img, seed=7):
    """Vignette + fine grain on every scene."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dx = (xx - W / 2) / (W / 2)
    dy = (yy - H / 2) / (H / 2)
    r = np.sqrt(dx ** 2 + dy ** 2)
    vig = 1 - 0.28 * np.clip(r - 0.55, 0, 1) ** 2
    img = img * vig[..., None]
    rng = np.random.default_rng(seed)
    grain = rng.normal(0, 0.02, (H, W, 1)).astype(np.float32)
    return np.clip(img + grain, 0, 1)

# ---------------------------------------------------------------- scenes

MAGENTA = [(0.0, (0.03, 0.02, 0.10)), (0.45, (0.23, 0.07, 0.35)),
           (0.75, (0.72, 0.20, 0.45)), (1.0, (0.15, 0.75, 0.70))]
TEAL = [(0.0, (0.02, 0.03, 0.12)), (0.45, (0.08, 0.16, 0.38)),
        (0.75, (0.10, 0.55, 0.60)), (1.0, (0.85, 0.30, 0.55))]
VIOLET = [(0.0, (0.02, 0.01, 0.09)), (0.5, (0.16, 0.06, 0.34)),
          (0.8, (0.45, 0.16, 0.55)), (1.0, (0.90, 0.35, 0.45))]
INDIGO = [(0.0, (0.01, 0.02, 0.08)), (0.5, (0.07, 0.08, 0.28)),
          (1.0, (0.25, 0.45, 0.70))]


def planet_layer(cx, cy, r, seed=5):
    """Banded ringed planet: ring back, banded sphere, ring front arc."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    # back half of the ring (upper ellipse arc, drawn first)
    d.ellipse([cx - r * 1.9, cy - r * 0.42, cx + r * 1.9, cy + r * 0.42],
              outline=(220, 225, 245, 200), width=10)
    # sphere with horizontal metallic bands
    rng = np.random.default_rng(seed)
    sphere = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sphere)
    bands = [(0.55, 0.60, 0.72), (0.85, 0.55, 0.65), (0.95, 0.75, 0.80),
             (0.60, 0.40, 0.60), (0.85, 0.65, 0.75), (0.50, 0.55, 0.70)]
    y0 = cy - r
    for i, col in enumerate(bands):
        y1 = y0 + 2 * r * i / len(bands)
        y2 = y0 + 2 * r * (i + 1) / len(bands)
        sd.rectangle([cx - r, y1, cx + r, y2],
                     fill=tuple(int(c * 255) for c in col) + (255,))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    sphere.putalpha(ImageChops.multiply(sphere.split()[3], mask))
    # shade: darken lower right with a soft radial falloff
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    fall = np.clip(1.15 - np.sqrt(((xx - (cx - r * 0.4)) / (r * 1.6)) ** 2 +
                                  ((yy - (cy - r * 0.4)) / (r * 1.6)) ** 2), 0, 1)
    arr = np.asarray(sphere, dtype=np.float32)
    arr[..., :3] *= (0.45 + 0.55 * fall)[..., None]
    sphere = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    layer = Image.alpha_composite(layer, sphere)
    d = ImageDraw.Draw(layer)
    # front arc of the ring (lower ellipse arc only)
    d.arc([cx - r * 1.9, cy - r * 0.42, cx + r * 1.9, cy + r * 0.42],
          start=15, end=165, fill=(235, 240, 255, 230), width=10)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(240, 244, 255, 160),
              width=3)
    return layer


def scene_1():
    """FIRST LIGHT - the grab: traveller, ringed planet, title."""
    img = nebula(11, MAGENTA, [(820, 480, 700, (0.55, 0.16, 0.35), 0.55),
                                (200, 300, 500, (0.10, 0.45, 0.50), 0.35)])
    img = np.clip(img + star_layer(12, 900), 0, 1)
    img = paste_rgba(img, planet_layer(800, 560, 250))
    img = ridge(img, 1500, wobble=36, seed=4)
    img = paste_rgba(img, traveller(430, 1620, 1.20, rim_side=1))
    img = paste_rgba(img, title_layer("ASTRAL AGE",
                                      "EPISODE ONE · THE TRAVELLER REMEMBERS",
                                      540, 170, size=118))
    return finish(img, seed=11)


def scene_2():
    """THE CAUSEWAY - she walks away down a chrome walkway over stars."""
    img = nebula(21, TEAL, [(540, 800, 800, (0.05, 0.40, 0.45), 0.5),
                             (900, 300, 500, (0.45, 0.15, 0.45), 0.35)])
    img = np.clip(img + star_layer(22, 1100), 0, 1)
    # chrome causeway in perspective
    img = chrome_poly(img, [(390, 1920), (690, 1920), (585, 880), (495, 880)])
    # gold sigil circles set into the walkway, shrinking with distance
    for i, (yy, rr) in enumerate([(1780, 64), (1580, 48), (1380, 36),
                                  (1200, 26), (1040, 18)]):
        cx = 540
        img = paste_rgba(img, sigil_layer(cx, yy, rr, (1.0, 0.82, 0.45),
                                          seed=30 + i, rings=2, ticks=12))
    # floating chrome tetrahedra
    img = chrome_poly(img, [(180, 700), (300, 560), (330, 760)])
    img = chrome_poly(img, [(820, 560), (940, 430), (960, 660)])
    img = chrome_poly(img, [(700, 1180), (790, 1080), (800, 1250)])
    img = paste_rgba(img, traveller(540, 1080, 0.55, rim_side=1))
    return finish(img, seed=12)


def scene_3():
    """THE AMULET - close on her: hood, shadowed face, burning amulet."""
    img = nebula(31, VIOLET, [(540, 900, 900, (0.45, 0.15, 0.45), 0.55),
                               (200, 1600, 500, (0.10, 0.35, 0.45), 0.3)])
    img = np.clip(img + star_layer(32, 500), 0, 1)
    # soft nebula bokeh
    bok = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bok)
    rng = np.random.default_rng(33)
    for _ in range(34):
        x = rng.integers(0, W)
        y = rng.integers(0, H)
        r = int(rng.uniform(30, 130))
        col = [(255, 120, 170), (140, 220, 255), (255, 200, 120)][rng.integers(0, 3)]
        bd.ellipse([x - r, y - r, x + r, y + r],
                   outline=col + (90,), width=6)
    bok = bok.filter(ImageFilter.GaussianBlur(18))
    img = paste_rgba(img, bok)
    img = paste_rgba(img, traveller(560, 1800, 1.60, rim_side=-1))
    return finish(img, seed=13)


def scene_4():
    """THE CIRCLE - chrome monoliths, a sleeping teal portal ring."""
    img = nebula(41, INDIGO, [(540, 500, 700, (0.08, 0.20, 0.45), 0.5)])
    img = np.clip(img + star_layer(42, 1300), 0, 1)
    # sleeping portal ring between the pillars
    ring = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse([540 - 170, 760 - 250, 540 + 170, 760 + 250],
                                 outline=(90, 230, 210, 150), width=8)
    ring = ring.filter(ImageFilter.GaussianBlur(3))
    img = paste_rgba(img, ring)
    # monolith pillars in an arc
    for (x, top, wd, ht) in [(120, 980, 120, 620), (330, 880, 140, 720),
                             (760, 900, 130, 700), (930, 1000, 110, 600)]:
        pts = [(x, top + ht), (x, top + 40), (x + wd / 2, top),
               (x + wd, top + 40), (x + wd, top + ht)]
        img = chrome_poly(img, pts)
    img = ridge(img, 1560, wobble=30, seed=8)
    img = paste_rgba(img, traveller(300, 1520, 0.70, rim_side=1))
    return finish(img, seed=14)


def scene_5():
    """IGNITION - the portal wakes: blazing gold sigil rings."""
    img = nebula(51, MAGENTA, [(540, 900, 1000, (0.75, 0.25, 0.40), 0.7),
                                (540, 300, 500, (0.20, 0.60, 0.65), 0.3)])
    img = np.clip(img + star_layer(52, 800), 0, 1)
    # light rays from the portal
    rays = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rays)
    for a_deg in range(0, 360, 18):
        a = math.radians(a_deg)
        x2 = 540 + 950 * math.cos(a)
        y2 = 900 + 950 * math.sin(a)
        rd.polygon([(540, 900), (x2 - 14, y2 - 14), (x2 + 14, y2 + 14)],
                   fill=(255, 210, 130, 26))
    img = paste_rgba(img, rays)
    img = paste_rgba(img, sigil_layer(540, 900, 430, (1.0, 0.82, 0.45),
                                      seed=55, rings=4, ticks=36))
    img = ridge(img, 1580, wobble=30, seed=9)
    img = paste_rgba(img, traveller(540, 1560, 0.75, rim_side=1))
    return finish(img, seed=15)


def scene_6():
    """THE REACH - she reaches toward the light; stars streak past."""
    img = nebula(61, MAGENTA, [(820, 700, 800, (0.85, 0.55, 0.25), 0.65),
                                (200, 1500, 600, (0.15, 0.30, 0.55), 0.35)])
    img = np.clip(img + star_layer(62, 700), 0, 1)
    # diagonal star streaks
    streaks = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(streaks)
    rng = np.random.default_rng(63)
    for _ in range(60):
        x = rng.integers(-200, W)
        y = rng.integers(0, H)
        ln = int(rng.uniform(60, 220))
        v = int(rng.uniform(120, 240))
        sd.line([x, y, x + ln, y - ln * 0.45], fill=(v, v, 255, 190), width=2)
    img = paste_rgba(img, streaks)
    img = paste_rgba(img, sigil_layer(820, 700, 150, (1.0, 0.85, 0.5),
                                      seed=66, rings=2, ticks=16))
    img = paste_rgba(img, traveller(430, 1520, 1.0, rim_side=1,
                                    arm_to=(780, 740)))
    return finish(img, seed=16)


def scene_7():
    """STARFALL - inside the portal: a tunnel of streaking stars."""
    img = nebula(71, VIOLET, [(540, 900, 900, (0.35, 0.12, 0.50), 0.6)])
    img = np.clip(img + star_layer(72, 600), 0, 1)
    img = paste_rgba(img, star_streaks(73, 540, 900, n=90))
    layer = traveller(540, 1180, 1.05, rim_side=1)
    layer = layer.rotate(-12, resample=Image.BICUBIC, center=(540, 900))
    img = paste_rgba(img, layer)
    return finish(img, seed=17)


def scene_8():
    """TWIN MOONS - she stands on a new world's shore, remembered."""
    img = nebula(81, TEAL, [(820, 420, 600, (0.75, 0.80, 0.85), 0.45),
                             (300, 300, 400, (0.15, 0.60, 0.60), 0.35)])
    img = np.clip(img + star_layer(82, 1000, ymax=1100), 0, 1)
    # two moons
    moons = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    md = ImageDraw.Draw(moons)
    md.ellipse([820 - 150, 420 - 150, 820 + 150, 420 + 150],
               fill=(235, 238, 245, 255))
    md.ellipse([820 - 95, 420 - 110, 820 - 40, 420 - 30],
               fill=(205, 210, 225, 255))
    md.ellipse([820 + 30, 420 + 40, 820 + 90, 420 + 110],
               fill=(210, 215, 228, 255))
    md.ellipse([300 - 70, 300 - 70, 300 + 70, 300 + 70],
               fill=(120, 225, 215, 255))
    moons = moons.filter(ImageFilter.GaussianBlur(1))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([820 - 220, 420 - 220, 820 + 220, 420 + 220],
               fill=(200, 210, 240, 60))
    glow = glow.filter(ImageFilter.GaussianBlur(30))
    img = paste_rgba(img, Image.alpha_composite(glow, moons))
    # calm sea with streaked moon reflections
    sea = np.zeros((H, W, 3), dtype=np.float32)
    yy = np.mgrid[0:H, 0:W][0].astype(np.float32)
    sea_top = 1150
    depth = np.clip((yy - sea_top) / (H - sea_top), 0, 1)
    sea_col = np.array([0.04, 0.10, 0.20], dtype=np.float32)
    sea_col2 = np.array([0.02, 0.05, 0.12], dtype=np.float32)
    sea = sea_col[None, None, :] * (1 - depth[..., None]) + \
        sea_col2[None, None, :] * depth[..., None]
    below = yy >= sea_top
    img = np.where(below[..., None], sea, img)
    refl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    rfd = ImageDraw.Draw(refl)
    rng = np.random.default_rng(83)
    for cxm, colr in [(820, (225, 230, 245)), (300, (110, 220, 210))]:
        for k in range(26):
            y = sea_top + 30 + k * 26
            wdt = int(150 * (1 - k / 40) + rng.uniform(-30, 30))
            rfd.line([cxm - wdt / 2, y, cxm + wdt / 2, y],
                     fill=colr + (110,), width=5)
    refl = refl.filter(ImageFilter.GaussianBlur(4))
    img = paste_rgba(img, refl)
    img = ridge(img, 1560, wobble=26, seed=10)
    # same pose and scale as shot 1: she is remembered
    img = paste_rgba(img, traveller(430, 1620, 1.20, rim_side=-1))
    img = paste_rgba(img, title_layer("ASTRAL AGE", "NEXT TIME · THE TWIN MOONS",
                                      540, 1690, size=64,
                                      color=(235, 238, 255)))
    return finish(img, seed=18)


SCENE_FUNCS = [scene_1, scene_2, scene_3, scene_4,
               scene_5, scene_6, scene_7, scene_8]

# ---------------------------------------------------------------- audio

SR = 44100
DUR = 60.0


def midi_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def synth_audio(path):
    """Synth-pad score: 4 chords, bell sparkle, scene-change chimes, wind."""
    n = int(SR * DUR)
    t = np.arange(n, dtype=np.float32) / SR
    mix = np.zeros(n, dtype=np.float32)
    chords = [[45, 48, 52, 55, 59],   # Am9
              [41, 45, 48, 52],       # Fmaj7
              [48, 52, 55, 59],       # Cmaj7
              [43, 47, 50, 57]]       # Gadd9
    seg = int(SR * 15)
    for ci, chord in enumerate(chords):
        s = np.zeros(seg, dtype=np.float32)
        tt = np.arange(seg, dtype=np.float32) / SR
        for m in chord:
            f = midi_hz(m)
            s += (np.sin(2 * np.pi * f * tt)
                  + 0.3 * np.sin(2 * np.pi * 2 * f * tt)
                  + 0.12 * np.sin(2 * np.pi * 3 * f * tt))
        s /= len(chord)
        # slow tremolo + attack/release, 2 s crossfades at both ends
        s *= 0.9 + 0.1 * np.sin(2 * np.pi * 0.11 * tt + ci)
        env = np.minimum(1.0, tt / 3.0) * np.minimum(1.0, (15 - tt) / 2.0)
        s *= env
        start = ci * seg
        mix[start:start + seg] += s * 0.5
    # pentatonic bell sparkle with echo
    rng = np.random.default_rng(99)
    penta = [69, 72, 74, 76, 79, 81, 84]
    tt = 0.6
    while tt < DUR - 2:
        f = midi_hz(int(penta[rng.integers(0, len(penta))]))
        i0 = int(tt * SR)
        ln = int(1.6 * SR)
        env = np.exp(-np.arange(ln, dtype=np.float32) / SR / 0.45)
        bell = np.sin(2 * np.pi * f * np.arange(ln) / SR) * env * 0.10
        e0 = min(n, i0 + ln)
        mix[i0:e0] += bell[:e0 - i0]
        for dly, amp in [(0.28, 0.4), (0.56, 0.16)]:
            j0 = i0 + int(dly * SR)
            e1 = min(n, j0 + ln)
            if e1 > j0:
                mix[j0:e1] += bell[:e1 - j0] * amp
        tt += float(rng.uniform(0.5, 1.1))
    # soft chime at every scene change
    for ct in [0, 7.5, 15, 22.5, 30, 37.5, 45, 52.5]:
        i0 = int(ct * SR)
        ln = int(2.5 * SR)
        env = np.exp(-np.arange(ln, dtype=np.float32) / SR / 0.8)
        chime = (np.sin(2 * np.pi * 880 * np.arange(ln) / SR)
                 + 0.5 * np.sin(2 * np.pi * 1320 * np.arange(ln) / SR)) \
            * env * 0.12
        e0 = min(n, i0 + ln)
        mix[i0:e0] += chime[:e0 - i0]
    # low wind: smoothed noise
    rng = np.random.default_rng(5)
    wind = np.cumsum(rng.normal(0, 1, n).astype(np.float32))
    wind = np.convolve(wind, np.ones(4000) / 4000, mode="same")
    wind /= np.max(np.abs(wind)) + 1e-9
    mix += wind * 0.03
    # fades + normalise to -3 dB peak
    mix *= np.minimum(1.0, t / 1.0) * np.minimum(1.0, (DUR - t) / 3.0)
    mix *= 0.707 / (np.max(np.abs(mix)) + 1e-9)
    stereo = np.stack([mix, mix], axis=1)
    pcm = (np.clip(stereo, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    print("wrote", path)


# ---------------------------------------------------------------- assembly

CLIP = 8.208          # seconds per scene clip (197 frames at 24 fps)
FADE = 0.8            # dissolve length
FPS = 24


def run(cmd):
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True)


def build_video():
    scenes = []
    for i, fn in enumerate(SCENE_FUNCS, start=1):
        img = fn()
        p = os.path.join(SCENES, "scene-%d.png" % i)
        to_pil(img).save(p)
        scenes.append(p)
        print("painted", p)
    synth_audio(os.path.join(HERE, "audio.wav"))
    # one clip per scene: slow zoom + slight drift
    clips = []
    for i, p in enumerate(scenes):
        out = os.path.join(HERE, "clip-%d.mp4" % i)
        z = "1+0.08*on/196"
        x = "iw/2-(iw/zoom/2)+12*sin(on/50)"
        y = "ih/2-(ih/zoom/2)+8*cos(on/70)"
        vf = "zoompan=z='%s':x='%s':y='%s':d=197:s=1080x1920:fps=24" % (z, x, y)
        run(["ffmpeg", "-v", "error", "-y", "-i", p, "-vf", vf,
             "-frames:v", "197", "-c:v", "libx264", "-pix_fmt", "yuv420p",
             "-r", "24", out])
        clips.append(out)
    # dissolve chain: total = 8*8.208 - 7*0.8 = 60.07 s, trimmed to 60.0
    inputs = []
    for c in clips:
        inputs += ["-i", c]
    fc = []
    prev = "0:v"
    for k in range(1, 8):
        off = round(k * (CLIP - FADE), 3)
        fc.append("[%s][%d:v]xfade=transition=fade:duration=%.1f:offset=%.3f[x%d]"
                  % (prev, k, FADE, off, k))
        prev = "x%d" % k
    xfade = os.path.join(HERE, "xfade.mp4")
    run(["ffmpeg", "-v", "error", "-y"] + inputs +
        ["-filter_complex", ";".join(fc), "-map", "[x7]", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-r", "24", xfade])
    video = os.path.join(HERE, "video.mp4")
    run(["ffmpeg", "-v", "error", "-y", "-i", xfade, "-i",
         os.path.join(HERE, "audio.wav"),
         "-vf", "noise=alls=3:allf=t",
         "-c:v", "libx264", "-crf", "25", "-preset", "fast",
         "-pix_fmt", "yuv420p", "-r", "24",
         "-c:a", "aac", "-b:a", "160k", "-t", "60",
         "-movflags", "+faststart", video])
    print("wrote", video)


if __name__ == "__main__":
    build_video()
