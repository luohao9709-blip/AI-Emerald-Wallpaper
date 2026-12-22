#!/usr/bin/env python3
"""AI / EMERALD - bespoke desktop wallpaper renderer.

The artwork is generated entirely from geometry and light: custom wide-tracked
AI letterforms, an emerald-glass finish, an orbital halo and fine atmospheric
texture. No stock images or external assets are used.

Usage:
    python render_wallpaper.py --width 3840 --height 2160 --out AI-Emerald-4K.png
"""
from __future__ import annotations

import argparse
import math
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ----------------------------------------------------------------------------
# Palette (sRGB, 0..1)
# ----------------------------------------------------------------------------
INK_TOP = (0.0030, 0.0140, 0.0130)
INK_BOTTOM = (0.0015, 0.0100, 0.0080)

TITLE_STOPS = [
    (0.00, (0.48, 0.985, 0.79)),
    (0.09, (0.33, 0.965, 0.735)),
    (0.24, (0.13, 0.92, 0.64)),
    (0.42, (0.038, 0.84, 0.565)),
    (0.60, (0.014, 0.70, 0.475)),
    (0.78, (0.011, 0.505, 0.37)),
    (0.92, (0.013, 0.36, 0.285)),
    (1.00, (0.020, 0.285, 0.245)),
]


def lerp(a, b, t):
    return a + (b - a) * t


def color_ramp(t, stops):
    """Piecewise-linear RGB ramp. t is array, returns HxWx3."""
    result = np.empty(t.shape + (3,), dtype=np.float32)
    for c in range(3):
        xs = [s[0] for s in stops]
        ys = [s[1][c] for s in stops]
        result[..., c] = np.interp(t, xs, ys).astype(np.float32)
    return result


def screen_layers(base, layers):
    """layers: list of (rgb tuple or HxWx3 add colour array, scalar or HxW weight)."""
    out = base.copy()
    for color, weight in layers:
        color = np.asarray(color, dtype=np.float32)
        w = weight
        if isinstance(w, np.ndarray) and w.ndim == 2:
            add = w[..., None] * color[None, None, :]
        else:
            add = float(w) * color[None, None, :]
        out = 1.0 - (1.0 - out) * (1.0 - np.clip(add, 0.0, 1.0))
    return out


# ----------------------------------------------------------------------------
# Geometry: custom wide geometric A + chamfered I
# ----------------------------------------------------------------------------
def build_title_masks(w, h, scale, supersample=4):
    """Draw the A silhouette and subtract its counters on one supersampled canvas."""
    cap_h = 700.0
    a_w = 1.10 * cap_h
    i_w = 0.23 * cap_h
    gap = 0.19 * cap_h
    total_w = a_w + gap + i_w
    left = (1920.0 - total_w) / 2.0
    top = 112.0
    s = scale

    ax0, ay0 = left, top
    def A(px, py):
        return ((ax0 + px * cap_h) * s * supersample, (ay0 + py * cap_h) * s * supersample)

    def I(ux, uy):
        # ux/uy in units of I width? use actual H units horizontal
        return ((ax0 + a_w + gap + ux * cap_h) * s * supersample,
                (ay0 + uy * cap_h) * s * supersample)

    canvas = Image.new("L", (w * supersample, h * supersample), 0)
    d = ImageDraw.Draw(canvas)
    # A: fill then punch out the counter and the lower opening.
    d.polygon([A(0.000, 1.000), A(0.375, 0.000), A(0.725, 0.000), A(1.100, 1.000)], fill=255)
    d.polygon([A(0.539, 0.128), A(0.561, 0.128), A(0.772, 0.590), A(0.328, 0.590)], fill=0)
    d.polygon([A(0.3090, 0.718), A(0.7910, 0.718), A(0.9000, 1.000), A(0.2000, 1.000)], fill=0)

    # I: extended slab with precision chamfers, a small cut at the shoulder
    # and a mirrored cut at the foot for a crafted, machined silhouette.
    iv = i_w / cap_h  # 0.23
    c = 0.045
    d.polygon([
        I(c, 0.000), I(iv, 0.000), I(iv, 1.000 - c),
        I(iv - c, 1.000), I(0.000, 1.000), I(0.000, c),
    ], fill=255)
    # Subtle signature notch on the lower right edge of I (does not break legibility)
    # (intentionally left solid: clean, monolithic counterpoint to the open A.)

    mask = canvas.resize((w, h), Image.Resampling.LANCZOS)
    arr = np.asarray(mask, dtype=np.float32) / 255.0
    return arr


def tracked_text_mask(w, h, scale, text="ARTIFICIAL INTELLIGENCE", font_size=24.0,
                      tracking=15.0, center_x=960.0, baseline_y=926.0,
                      variation="Light", supersample=2):
    """Render widely tracked microtypography; returns (alpha, width in design px)."""
    font_path = r"C:\Windows\Fonts\bahnschrift.ttf"
    ss = supersample
    font = ImageFont.truetype(font_path, int(round(font_size * scale * ss)))
    font.set_variation_by_name(variation)
    advances = [font.getlength(c) for c in text]
    track = tracking * scale * ss
    total = sum(advances) + track * (len(text) - 1)
    canvas = Image.new("L", (w * ss, h * ss), 0)
    draw = ImageDraw.Draw(canvas)
    x = center_x * scale * ss - total / 2.0
    for ch, adv in zip(text, advances):
        draw.text((x, baseline_y * scale * ss), ch, font=font, fill=255, anchor="ls")
        x += adv + track
    canvas = canvas.resize((w, h), Image.Resampling.LANCZOS)
    return np.asarray(canvas, dtype=np.float32) / 255.0, total / (scale * ss)


def add_dust(dst, scale, seed=5821):
    """Sparse lens dust and a few defocused motes drifting in the halo."""
    rng = np.random.default_rng(seed)
    h, w = dst.shape[:2]

    def stamp(cx, cy, sx, sy, color, strength, power=2.0):
        px, py = cx * scale, cy * scale
        ax, ay = sx * scale, sy * scale
        rx, ry = int(math.ceil(ax * 4.2)), int(math.ceil(ay * 4.2))
        x0, x1 = max(0, int(px) - rx), min(w, int(px) + rx + 1)
        y0, y1 = max(0, int(py) - ry), min(h, int(py) + ry + 1)
        if x0 >= x1 or y0 >= y1:
            return
        gx = np.exp(-np.abs((np.arange(x0, x1, dtype=np.float32) - px) / ax) ** power).astype(np.float32)
        gy = np.exp(-np.abs((np.arange(y0, y1, dtype=np.float32) - py) / ay) ** power).astype(np.float32)
        add = (gy[:, None] * gx[None, :])[..., None] * (strength * np.asarray(color, dtype=np.float32))
        patch = dst[y0:y1, x0:x1, :]
        # emissive screen blend
        patch[:] = 1.0 - (1.0 - patch) * (1.0 - np.clip(add, 0.0, 1.0))

    colors = [(0.48, 1.0, 0.79), (0.22, 0.97, 0.70), (0.06, 0.92, 0.59)]
    # 1) Tiny, crisp motes, concentrated around the monogram's aura.
    for i in range(76):
        cx = float(np.clip(rng.normal(960, 450), 170, 1750))
        cy = float(np.clip(rng.normal(474, 265), 86, 875))
        # avoid the bright heart of the halo, so motes read as drifting sparks
        u = rng.random()
        if u < 0.68:
            sigma = rng.uniform(0.52, 1.10)
            strength = rng.uniform(0.20, 0.72)
        elif u < 0.92:
            sigma = rng.uniform(1.25, 1.95)
            strength = rng.uniform(0.12, 0.34)
        else:
            sigma = rng.uniform(2.1, 2.9)
            strength = rng.uniform(0.07, 0.17)
        color = colors[int(rng.integers(0, len(colors)))] if rng.random() < 0.38 else colors[0]
        stamp(cx, cy, sigma, sigma, color, strength, power=2.0)

    # 2) Handful of large, very soft bokeh motes for depth.
    bokeh = [
        (286, 736, 8.5, 0.060, 0), (1548, 694, 10.0, 0.050, 2),
        (1636, 348, 6.5, 0.055, 1), (232, 302, 5.5, 0.050, 1),
        (708, 264, 3.8, 0.055, 0), (1176, 754, 5.0, 0.048, 0),
        (1482, 250, 3.1, 0.070, 0), (403, 866, 4.6, 0.045, 1),
    ]
    for cx, cy, r, strength, ci in bokeh:
        px, py = cx * scale, cy * scale
        rr = r * scale
        pad = int(math.ceil(rr * 1.9)) + 1
        x0, x1 = max(0, int(px) - pad), min(w, int(px) + pad + 1)
        y0, y1 = max(0, int(py) - pad), min(h, int(py) + pad + 1)
        if x0 >= x1 or y0 >= y1:
            continue
        gx = (np.arange(x0, x1, dtype=np.float32) - px)[None, :]
        gy = (np.arange(y0, y1, dtype=np.float32) - py)[:, None]
        dd = np.sqrt(gx * gx + gy * gy)
        soft = max(0.8, rr * 0.28)
        disc = (1.0 / (1.0 + np.exp(np.clip((dd - rr) / soft, -40, 40)))).astype(np.float32)
        # out-of-focus highlights are slightly brighter toward their rim
        rim = 1.0 + 0.45 * np.exp(-((dd - (rr - soft * 1.6)) / (soft * 1.6)) ** 2)
        add = (disc * rim)[..., None] * (strength * np.asarray(colors[ci], dtype=np.float32))
        patch = dst[y0:y1, x0:x1, :]
        patch[:] = 1.0 - (1.0 - patch) * (1.0 - np.clip(add, 0.0, 1.0))


# ----------------------------------------------------------------------------
# Main artwork
# ----------------------------------------------------------------------------
def render(w=1920, h=1080, seed=2212, verbose=True):
    t0 = time.time()
    scale = w / 1920.0
    shape = (h, w)
    # Resolution-independent design coordinates: every optical field is
    # evaluated in the 1920x1080 space, so the 4K render is a true superset.
    x = ((np.arange(w, dtype=np.float32) + 0.5) / scale)[None, :]
    y = ((np.arange(h, dtype=np.float32) + 0.5) / scale)[:, None]

    # ---------------- background: deep emerald atmosphere ----------------
    v = (np.linspace(0, 1, h, dtype=np.float32)[:, None])
    bg = np.empty((h, w, 3), dtype=np.float32)
    bg[..., 0] = lerp(INK_TOP[0], INK_BOTTOM[0], v)
    bg[..., 1] = lerp(INK_TOP[1], INK_BOTTOM[1], v)
    bg[..., 2] = lerp(INK_TOP[2], INK_BOTTOM[2], v)

    # Wide atmospheric mist gives volume without any pattern noise.
    mist = np.exp(-(((x - 960) / 770) ** 2 + ((y - 500) / 390) ** 2)).astype(np.float32)
    bg = screen_layers(bg, [((0.008, 0.090, 0.070), mist * 0.95)])

    # Emerald aurora bloom directly behind the monogram.
    bloom = np.exp(-(((x - 960) / 500) ** 2 + ((y - 500) / 300) ** 2)).astype(np.float32)
    bg = screen_layers(bg, [((0.010, 0.205, 0.148), bloom * 0.78)])

    # Low horizon glow: a hint of sunrise behind the letterforms.
    horizon = np.exp(-(((y - 690) / 125) ** 2)).astype(np.float32)
    centre_fade = np.exp(-((x - 960) / 630) ** 2).astype(np.float32)
    bg = screen_layers(bg, [((0.005, 0.155, 0.108), horizon * centre_fade * 0.60)])

    # Subtle teal counter-light at upper left / deep negative space.
    cool = np.exp(-(((x - 260) / 460) ** 2 + ((y - 80) / 340) ** 2)).astype(np.float32)
    bg = screen_layers(bg, [((0.008, 0.038, 0.045), cool * 0.80)])

    # ---------------- orbital light trails ----------------
    # Two extremely fine orbits sweep behind the monogram. They are drawn
    # analytically so they stay crisp at any output resolution.
    ring_layers = []
    cx, cy = 960.0, 468.0

    def orbit(rx, ry, ang_deg, width_px, phase, knee, color, strength):
        a = math.radians(ang_deg)
        u = (x - cx) * math.cos(a) + (y - cy) * math.sin(a)
        vv = -(x - cx) * math.sin(a) + (y - cy) * math.cos(a)
        e = np.sqrt((u / rx) ** 2 + (vv / ry) ** 2).astype(np.float32) + 1e-7
        theta = np.arctan2(vv / ry, u / rx)
        gradmag = np.sqrt((u / (rx * rx)) ** 2 + (vv / (ry * ry)) ** 2).astype(np.float32) / e
        dist = (e - 1.0) / np.maximum(gradmag, 1e-6)
        # a crisp core + very soft side halo
        core = np.exp(-(dist / (width_px * 0.5)) ** 2).astype(np.float32)
        halo = np.exp(-(dist / (width_px * 3.8)) ** 2).astype(np.float32)
        # brightness varies along the orbit; one long luminous arc, one faint continuation
        arc = 0.5 + 0.5 * np.cos(theta - phase)
        arc = np.power(np.clip(arc, 0, 1), knee).astype(np.float32)
        fade = 0.10 + 0.90 * arc
        add = core * fade * strength + halo * fade * strength * 0.24
        return add

    # widths are expressed in 1920x1080 design pixels (the field x/y is also
    # resolution-independent), so the same proportions hold at 4K.
    ring_layers.append(orbit(642, 252, -19, 2.2, -2.30, 1.45, None, 0.88))
    ring_layers.append(orbit(704, 293, -19, 1.25, -0.70, 1.9, None, 0.30))
    for add in ring_layers:
        bg = screen_layers(bg, [((0.055, 0.94, 0.58), add)])
    add_dust(bg, scale)

    # ---------------- title mask ----------------
    m = build_title_masks(w, h, scale, supersample=max(2, int(round(4.0 / scale))))
    if verbose:
        print(f"mask rendered {m.shape} in {time.time()-t0:.1f}s", flush=True)

    # ---------------- glow halo ----------------
    mi = Image.fromarray(np.clip(m * 255.0 + 0.5, 0, 255).astype(np.uint8), mode="L")

    def blur_mask(radius):
        return np.asarray(mi.filter(ImageFilter.GaussianBlur(radius=radius)), dtype=np.float32) / 255.0

    g_tight = blur_mask(10.0 * scale)
    g_mid = blur_mask(34.0 * scale)
    g_wide = blur_mask(96.0 * scale)
    bg = screen_layers(bg, [
        ((0.025, 0.97, 0.56), g_tight * 0.42),
        ((0.010, 0.80, 0.45), g_mid * 0.33),
        ((0.008, 0.54, 0.32), g_wide * 0.40),
    ])

    # ---------------- extruded side ----------------
    depth = int(round(13.0 * scale))
    extr = np.zeros_like(m)
    for i in range(1, depth + 1):
        shifted = np.roll(np.roll(m, i, axis=0), i, axis=1)
        np.maximum(extr, shifted, out=extr)
    side_mask = np.clip(extr - m, 0.0, 1.0)
    # Side darkens with distance from the face: sample a smooth streak along y.
    t_y = np.clip((y - 112.0) / 700.0, 0.0, 1.0) * np.ones_like(m)
    side_col = color_ramp(t_y, [
        (0.00, (0.020, 0.36, 0.27)),
        (0.30, (0.012, 0.29, 0.215)),
        (0.65, (0.007, 0.17, 0.130)),
        (1.00, (0.006, 0.085, 0.070)),
    ])
    # brighten the top-facing sliver of the extrusion slightly
    bg = bg * (1.0 - side_mask[..., None]) + side_col * side_mask[..., None]

    # ---------------- face: luminous emerald glass ----------------
    t_face = np.clip((y - 112.0) / 700.0, 0.0, 1.0) * np.ones_like(m)
    face = color_ramp(t_face, TITLE_STOPS)

    # Directional sheen: cool pale light from upper-left, gentle falloff rightward.
    horiz = np.clip((x - 410.0) / 1100.0, 0.0, 1.0)
    sheen = (1.040 - 0.10 * horiz).astype(np.float32)
    face *= sheen[..., None]

    # Glass reflection: a broad soft diagonal highlight sweeping over the letters.
    diag = (x - 430.0) * 0.52 + (y - 110.0) * 0.65
    refl = np.exp(-((diag - 255.0) / 86.0) ** 2).astype(np.float32)
    face = face + refl[..., None] * np.array([0.060, 0.115, 0.065], dtype=np.float32) * (0.50 + 0.50 * (1.0 - t_face[..., None]))
    # Darker counter-reflection lower on the letters for a liquid-glass curve.
    low = np.exp(-((diag - 520.0) / 105.0) ** 2).astype(np.float32)
    face *= (1.0 - 0.11 * low)[..., None]

    # Fine inner top-left rim light (bevel) and a soft bottom-right occluding rim.
    k = max(2, int(round(3.0 * scale)))
    hi1 = np.clip(m - np.roll(m, k, axis=0), 0.0, 1.0)
    hi2 = np.clip(m - np.roll(m, k, axis=1), 0.0, 1.0)
    hi = np.clip(hi1 + hi2 * 0.72, 0.0, 1.0)
    hi_im = Image.fromarray(np.clip(hi * 255, 0, 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(0.65 * scale))
    hi = np.asarray(hi_im, dtype=np.float32) / 255.0
    lo1 = np.clip(m - np.roll(m, -k, axis=0), 0.0, 1.0)
    lo2 = np.clip(m - np.roll(m, -k, axis=1), 0.0, 1.0)
    lo = np.clip(lo1 + lo2 * 0.72, 0.0, 1.0)
    lo_im = Image.fromarray(np.clip(lo * 255, 0, 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(0.65 * scale))
    lo = np.asarray(lo_im, dtype=np.float32) / 255.0
    # apply lower-right inner shade
    face *= (1.0 - 0.25 * lo)[..., None]
    # apply top-left inner light with a pale mint (rather than blue-white) tint
    face = face + hi[..., None] * np.array([0.30, 0.255, 0.145], dtype=np.float32)

    # Very gentle horizontal micro-brushing, only a whisper inside the glass.
    # (low amplitude deterministic noise keeps the gradient rich at 4K)
    rng = np.random.default_rng(seed)
    row_noise = rng.normal(0.0, 1.0, size=h + 8).astype(np.float32)
    kernel = np.ones(5, dtype=np.float32) / 5.0
    row_noise = np.convolve(row_noise, kernel, mode="same")[4:4 + h].reshape(h, 1)
    face *= (1.0 + 0.012 * row_noise)[..., None]

    face = np.clip(face, 0.0, 1.0)
    bg = bg * (1.0 - m[..., None]) + face * m[..., None]

    # ---------------- signature microtypography ----------------
    text_alpha, text_w = tracked_text_mask(w, h, scale)
    # a restrained, barely-there luminous bleed around the small type
    ti = Image.fromarray(np.clip(text_alpha * 255.0, 0, 255).astype(np.uint8), mode="L")
    t_glow = np.asarray(ti.filter(ImageFilter.GaussianBlur(3.5 * scale)), dtype=np.float32) / 255.0
    bg = screen_layers(bg, [((0.28, 0.86, 0.65), t_glow * 0.15)])
    a = text_alpha[..., None] * 0.80
    text_col = np.array([0.63, 0.965, 0.835], dtype=np.float32)
    bg = bg * (1.0 - a) + text_col * a

    # Two hairline wings frame the microtype; each dissolves into the field.
    line_y = 918.4
    gap = 30.0
    length = 146.0
    u = np.abs(x - 960.0) - (text_w / 2.0 + gap)
    inwing = ((u >= 0.0) & (u <= length)).astype(np.float32)
    s = np.clip(u / length, 0.0, 1.0)
    fade = (0.5 + 0.5 * np.cos(np.pi * s)) ** 1.25
    vline = np.exp(-(((y - line_y) / 0.72) ** 2)).astype(np.float32)
    wing_alpha = (inwing * fade * vline) * 0.48
    wing_col = np.array([0.44, 0.92, 0.72], dtype=np.float32)
    bg = bg * (1.0 - wing_alpha[..., None]) + wing_col * wing_alpha[..., None]

    if verbose:
        print(f"art layers composited in {time.time()-t0:.1f}s", flush=True)
    return bg


def save_image(arr, out):
    """Quantise float RGB with triangular dither for silky dark gradients."""
    rng = np.random.default_rng(9451)
    a = np.clip(arr, 0.0, 1.0) * 255.0
    h, w = a.shape[:2]
    # triangular probability density dither
    d = (rng.random((h, w, 1), dtype=np.float32) - rng.random((h, w, 1), dtype=np.float32)) * 0.5
    a = np.clip(a + d, 0.0, 255.0)
    im = Image.fromarray(np.floor(a + 0.5).astype(np.uint8), mode="RGB")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if str(out).lower().endswith((".jpg", ".jpeg")):
        im.save(out, quality=96, subsampling=0)
    else:
        im.save(out, optimize=True)
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--out", required=True)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    arr = render(args.width, args.height, verbose=not args.quiet)
    im = save_image(arr, args.out)
    print("saved", args.out, im.size)


if __name__ == "__main__":
    main()
