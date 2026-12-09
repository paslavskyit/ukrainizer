"""Cover style «saga / embers» (used for NORSE: Oath of Blood 1.1 — epic, fire, medieval): big night-blue→crimson→ember diagonal gradient,
official key art on the right dissolving into it (natural colours on the hero, gradient-mapped edges),
light beam, embers, vignette, grain; game logo on the left with dark halo + warm rim; ONE gold label
«УКРАЇНІЗАТОР» (letter-spaced serif) with a blue-yellow hairline under it.

  <venv>/python -I saga_embers.py --hero <key_art> --src-cx 0.50 --logo <logo.png> --font <serif.ttf> --out <dir>
         [--label УКРАЇНІЗАТОР] [--hero-h 1000 --hero-cx 1330 --logo-w 820]   (big; small is scaled from these)
-> <out>/cover_1920x1080.jpg/.png, <out>/cover_616x353.jpg
key art: game wallpapers / press kit (4K, without logo) or Steam librarycache library_hero.jpg;
logo: transparent PNG (cover.py logo-diff / logo-crop, or librarycache logo.png).
--src-cx = horizontal centre of the hero figure in the source (0..1). Font used so far: EB Garamond SemiBold (OFL).
Needs numpy + Pillow. Look at both outputs; tune --hero-h/--hero-cx/--logo-w if the hero is cut or overlaps the logo.
"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.stdout.reconfigure(encoding="utf-8")


def opt(name, default=None):
    if name in sys.argv:
        i = sys.argv.index(name); v = sys.argv[i + 1]; del sys.argv[i:i + 2]; return v
    return default


HERO = opt('--hero'); SRC_CX = float(opt('--src-cx', '0.5')); LOGO = opt('--logo'); SERIF = opt('--font')
OUT = opt('--out', '.'); LABEL = opt('--label', 'УКРАЇНІЗАТОР')
HERO_H = int(opt('--hero-h', '1000')); HERO_CX = int(opt('--hero-cx', '1330')); LOGO_W = int(opt('--logo-w', '820'))
if not (HERO and LOGO and SERIF):
    print(__doc__); sys.exit(1)
rng = np.random.default_rng(7)


def lerp_stops(t, stops):
    """t: float array 0..1, stops: [(pos, (r,g,b)), ...] -> HxWx3 float."""
    out = np.zeros(t.shape + (3,), np.float32)
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        m = (t >= p0) & (t <= p1)
        k = ((t[m] - p0) / (p1 - p0))[:, None]
        out[m] = np.array(c0) * (1 - k) + np.array(c1) * k
    return out


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def blur(a, r):
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(r)), np.float32)


def make(W, H, hero_h, hero_cx, text_cx, text_cy, logo_w, label_px, name):
    s = W / 1920
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u, v = xx / W, yy / H

    # 1) big diagonal gradient: night blue (top-left) -> crimson -> ember (bottom-right)
    t = smooth(0.62 * u + 0.55 * v - 0.1)
    bg = lerp_stops(t, [(0, (6, 9, 20)), (0.35, (18, 12, 26)), (0.62, (78, 12, 16)),
                        (0.85, (150, 34, 14)), (1, (205, 92, 28))])
    # warm glow behind the heroes
    gx, gy = hero_cx / W, 0.42
    g = np.exp(-(((u - gx) * 1.6) ** 2 + ((v - gy) * 2.2) ** 2) * 3.0)
    bg += g[..., None] * np.array([120, 52, 18], np.float32)

    # 2) hero art, gradient-mapped toward the palette, dissolving into the background
    hero = Image.open(HERO).convert("RGB")
    k = hero_h / hero.height
    hero = hero.resize((round(hero.width * k), hero_h), Image.LANCZOS)
    hx = round(SRC_CX * hero.width - hero_cx)
    hero = hero.crop((hx, 0, hx + W, hero_h))
    h = np.asarray(hero, np.float32)
    lum = (h @ np.array([0.299, 0.587, 0.114], np.float32)) / 255
    gmap = lerp_stops(np.clip(lum, 0, 1), [(0, (4, 4, 10)), (0.3, (60, 10, 16)), (0.55, (165, 58, 26)),
                                           (0.8, (238, 176, 104)), (1, (255, 244, 222))])
    # keep natural colour on the heroes, gradient-map the edges
    hu = np.mgrid[0:hero_h, 0:W][1].astype(np.float32) / W
    keep = np.exp(-((hu - hero_cx / W) * 2.6) ** 2)[..., None] * 0.75
    h = h * keep + gmap * (1 - keep)
    layer = np.zeros_like(bg)
    layer[:hero_h] = h
    # alpha: fade bottom, fade far left (where the logo sits), soft right edge
    a = smooth((hero_h * 0.97 - yy) / (hero_h * 0.42))
    a *= smooth((xx - (text_cx - 120 * s)) / (720 * s)) * 0.82 + 0.18
    a *= smooth((W - xx) / (260 * s)) * 0.35 + 0.65
    a = a[..., None]
    img = bg * (1 - a) + layer * a

    # 3) light beam from top-right
    d = (u - 0.95) * 0.55 + (v + 0.1) * 0.84                     # distance across a slanted band
    beam = np.exp(-(d / 0.16) ** 2) * smooth(1 - v * 1.1) * 0.22
    img = img + beam[..., None] * np.array([255, 205, 150], np.float32)

    # 4) embers: soft bokeh + sharp sparks, denser to the bottom-right
    glow = np.zeros((H, W), np.float32)
    core = np.zeros((H, W), np.float32)
    gi, ci = Image.new("L", (W, H)), Image.new("L", (W, H))
    gd, cd = ImageDraw.Draw(gi), ImageDraw.Draw(ci)
    n = int(400 * s * s * (H / 1080) * 1920 / W) + 60
    for _ in range(n):
        x, y = rng.random() * W, rng.random() * H
        if rng.random() > (0.06 + 0.94 * (0.55 * x / W + 0.45 * y / H) ** 1.8):
            continue
        r = (rng.random() ** 3) * 5 * s + 0.8 * s
        b = int(110 + rng.random() * 145)
        cd.ellipse((x - r, y - r, x + r, y + r), fill=b)
        gd.ellipse((x - r * 3, y - r * 3, x + r * 3, y + r * 3), fill=int(b * 0.5))
    for _ in range(int(26 * s) + 4):                                  # big out-of-focus embers
        x, y = rng.random() * W, (0.45 + 0.55 * rng.random()) * H
        r = (14 + rng.random() * 34) * s
        gd.ellipse((x - r, y - r, x + r, y + r), fill=int(30 + rng.random() * 45))
    glow = np.asarray(gi.filter(ImageFilter.GaussianBlur(6 * s + 1)), np.float32) / 255
    core = np.asarray(ci.filter(ImageFilter.GaussianBlur(0.6 * s + 0.3)), np.float32) / 255
    img = img + glow[..., None] * np.array([255, 120, 40], np.float32) * 0.9
    img = img + core[..., None] * np.array([255, 205, 120], np.float32)

    # 5) dark pool behind the text, vignette, grain
    tp = np.exp(-(((xx - text_cx) / (560 * s)) ** 2 + ((yy - text_cy) / (330 * s)) ** 2))
    img *= (1 - 0.55 * tp)[..., None]
    vig = 1 - 0.55 * smooth(np.sqrt(((u - 0.55) * 1.15) ** 2 + ((v - 0.45) * 1.35) ** 2) - 0.25)
    img *= vig[..., None]
    img += rng.normal(0, 4.0, (H, W, 1)).astype(np.float32)
    out = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))

    # 6) logo with dark halo + faint warm rim light
    logo = Image.open(LOGO).convert("RGBA")
    logo = logo.resize((logo_w, round(logo.height * logo_w / logo.width)), Image.LANCZOS)
    bb = logo.getbbox()
    logo = logo.crop(bb)
    lx = round(text_cx - logo.width / 2)
    ly = round(text_cy - logo.height * 0.62)
    al = Image.new("L", (W, H))
    al.paste(logo.split()[3], (lx, ly))
    halo = al.filter(ImageFilter.GaussianBlur(22 * s)).point(lambda p: min(255, p * 2))
    out.paste((0, 0, 0), (0, 0), halo)
    rim = al.filter(ImageFilter.GaussianBlur(5 * s)).point(lambda p: p // 3)
    out.paste((255, 140, 60), (0, 0), rim)
    out.paste(logo, (lx, ly), logo)

    # 7) single label with gold gradient + flag-coloured hairline
    font = ImageFont.truetype(SERIF, label_px)
    text = LABEL
    track = round(label_px * 0.32)
    widths = [font.getlength(c) for c in text]
    tw = sum(widths) + track * (len(text) - 1)
    ty = ly + logo.height + round(36 * s)
    mask = Image.new("L", (W, H))
    md = ImageDraw.Draw(mask)
    x = text_cx - tw / 2
    for c, w in zip(text, widths):
        md.text((x, ty), c, font=font, fill=255)
        x += w + track
    sh = mask.filter(ImageFilter.GaussianBlur(8 * s)).point(lambda p: min(255, p * 2))
    out.paste((0, 0, 0), (0, 0), sh)
    tb = mask.getbbox()
    gold = np.zeros((H, W, 3), np.float32)
    gv = np.clip((np.arange(H, dtype=np.float32) - tb[1]) / max(1, tb[3] - tb[1]), 0, 1)
    gold[:] = lerp_stops(gv, [(0, (255, 236, 190)), (0.5, (236, 178, 92)), (1, (176, 98, 40))])[:, None, :]
    out.paste(Image.fromarray(gold.astype(np.uint8)), (0, 0), mask)

    ly2 = tb[3] + round(26 * s)
    lw2 = round(tw * 0.62)
    lh = max(2, round(4 * s))
    line = np.zeros((lh, lw2, 4), np.uint8)
    half = lw2 // 2
    line[:, :half, :3] = (0, 87, 183)
    line[:, half:, :3] = (255, 215, 0)
    xs = np.arange(lw2) / (lw2 - 1)
    line[:, :, 3] = (255 * smooth(np.minimum(xs, 1 - xs) / 0.22)).astype(np.uint8)
    ln = Image.fromarray(line, "RGBA")
    out.paste(ln, (round(text_cx - lw2 / 2), ly2), ln)

    os.makedirs(OUT, exist_ok=True)
    out.save(os.path.join(OUT, name + ".jpg"), quality=93)
    if W >= 1920:
        out.save(os.path.join(OUT, name + ".png"))
    print("saved", name, out.size)


make(1920, 1080, hero_h=HERO_H, hero_cx=HERO_CX, text_cx=500, text_cy=560, logo_w=LOGO_W, label_px=70, name="cover_1920x1080")
make(616, 353, hero_h=round(HERO_H * 0.33), hero_cx=round(HERO_CX * 0.331), text_cx=172, text_cy=168, logo_w=round(LOGO_W * 0.3415), label_px=25, name="cover_616x353")
