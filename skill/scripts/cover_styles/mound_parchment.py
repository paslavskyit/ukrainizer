"""Cover style «parchment in the dark forest» (used for The Mound: Omen of Cthulhu — co-op Lovecraftian horror,
17th-c. explorers, UI made of torn parchment notes, palette of rust/dried blood + misty green):
a WIDE official banner (e.g. Steam library_hero 1920x620) is placed as a sharp band and extended to 16:9 with a blurred,
darkened copy of itself (no fake painting), light fog + grain + vignette; the game's logo TRANSLATED into Ukrainian in the original logo's style on top (user rule: no separate
«УКРАЇНІЗАТОР» label; for The Mound see TheMoundOmenOfCthulhu_UA/tools/logo_kurhan2.py). An optional --label puts
text on a torn parchment strip with a blue-yellow hairline (not used any more).
Adapt for other dark-fantasy / exploration / occult games whose UI uses paper, maps or journals.

  <venv>/python -I mound_parchment.py --art <wide_art.jpg> --logo <logo.png> --font <title_font_with_cyrillic.ttf>
         --out <dir> [--label УКРАЇНІЗАТОР] [--logo-w 600 --logo-cy 215 --label-px 60 --label-cy 972 --band-scale 1.25]  (The Mound values)
-> <out>/cover_1920x1080.jpg/.png, <out>/cover_616x353.jpg. Look at both: label readable in the thumbnail, heroes not cut.
Needs numpy + Pillow. Font must contain ІЇЄҐ.
"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.stdout.reconfigure(encoding="utf-8")


def opt(name, default=None):
    if name in sys.argv:
        i = sys.argv.index(name); v = sys.argv[i + 1]; del sys.argv[i:i + 2]; return v
    return default


ART = opt('--art'); LOGO = opt('--logo'); FONT = opt('--font'); OUTD = opt('--out', '.')
LABEL = opt('--label', '')   # optional; by the user's rule the cover has NO separate label — translate the logo instead
LOGO_W = int(opt('--logo-w', '760')); LOGO_CY = int(opt('--logo-cy', '175'))
LABEL_PX = int(opt('--label-px', '64')); LABEL_CY = int(opt('--label-cy', '975'))
BAND = float(opt('--band-scale', '1.25'))
if not (ART and LOGO and FONT):
    print(__doc__); sys.exit(1)
OUT = os.path.join(OUTD, ''); os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(1652)


def smooth(x):
    x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def compose(W, H, s):
    art = Image.open(ART).convert("RGB")
    # background: the art itself, scaled to cover, heavily blurred and darkened toward dried-blood brown
    k = max(W / art.width, H / art.height)
    bg = art.resize((round(art.width * k), round(art.height * k)), Image.LANCZOS)
    l, t = (bg.width - W) // 2, (bg.height - H) // 2
    bg = bg.crop((l, t, l + W, t + H)).filter(ImageFilter.GaussianBlur(28 * s))
    b = np.asarray(bg, np.float32) / 255
    b = b * 0.42 + np.array([0.035, 0.018, 0.014]) * 0.6
    # sharp band: art scaled by BAND relative to width, centred, feathered top/bottom
    bw = round(W * BAND); bh = round(art.height * bw / art.width)
    band = art.resize((bw, bh), Image.LANCZOS)
    bl = (bw - W) // 2; band = band.crop((bl, 0, bl + W, bh))
    by = round(H * 0.56 - bh / 2)
    a = np.asarray(band, np.float32) / 255
    yy = np.arange(bh, dtype=np.float32)
    feather = smooth(yy / (bh * 0.22)) * smooth((bh - 1 - yy) / (bh * 0.16))
    out = b.copy()
    y0, y1 = max(0, by), min(H, by + bh)
    seg = a[y0 - by:y1 - by]; f = feather[y0 - by:y1 - by][:, None, None]
    out[y0:y1] = out[y0:y1] * (1 - f) + seg * f
    # grade: slight warmth in shadows, fog lift in the misty centre, vignette, grain
    H_, W_ = out.shape[:2]
    yy, xx = np.mgrid[0:H_, 0:W_].astype(np.float32); u, v = xx / W_, yy / H_
    lum = out @ np.array([0.299, 0.587, 0.114], np.float32)
    out = out + (1 - lum)[..., None] * np.array([0.012, 0.004, 0.0], np.float32)
    fog = np.exp(-(((u - 0.5) / 0.22) ** 2 + ((v - 0.45) / 0.30) ** 2))
    out = out * (1 - 0.08 * fog[..., None]) + 0.08 * fog[..., None] * np.array([0.80, 0.84, 0.80])
    vig = 1 - 0.55 * smooth(np.sqrt(((u - 0.5) * 1.3) ** 2 + ((v - 0.5) * 1.15) ** 2) - 0.25)
    out *= vig[..., None]
    out *= (1 - 0.35 * smooth((v - 0.80) / 0.20))[..., None]          # darker floor for the label
    out *= (1 - 0.30 * smooth((0.22 - v) / 0.22))[..., None]          # darker sky for the logo
    g = rng.normal(0, 0.022, (H_, W_)).astype(np.float32)
    out += g[..., None]
    return Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8))


def parchment(text, font, s):
    """Torn strip of aged parchment (like the game's notes) with dark-ink serif text."""
    track = font.size * 0.10
    widths = [font.getlength(c) for c in text]
    tw = sum(widths) + track * (len(text) - 1)
    asc, desc = font.getmetrics()
    padx, pady = font.size * 0.95, font.size * 0.42
    w, h = int(tw + 2 * padx), int(asc + desc * 0.35 + 2 * pady)
    base = np.array([206, 186, 148], np.float32)
    low = rng.normal(0, 1, (max(2, h // 10), max(2, w // 10))).astype(np.float32)
    low = np.asarray(Image.fromarray(((low * 30) + 128).clip(0, 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), np.float32) / 128 - 1
    hi = rng.normal(0, 6, (h, w)).astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    edge = np.minimum(np.minimum(xx, w - 1 - xx) / (w * 0.10), np.minimum(yy, h - 1 - yy) / (h * 0.30))
    burn = 1 - 0.42 * (1 - smooth(edge))                                   # scorched, darker edges
    pap = (base[None, None] + low[..., None] * np.array([24, 22, 26]) + hi[..., None]) * burn[..., None]
    pap = pap * np.array([1.0, 0.97, 0.92])                                 # slightly reddish age
    paper = Image.fromarray(pap.clip(0, 255).astype(np.uint8)).convert("RGBA")
    pts, step = [], max(3, int(6 * s))
    for x in range(0, w + step, step): pts.append((min(x, w), rng.uniform(0, 6 * s)))
    for y in range(0, h + step, step): pts.append((w - rng.uniform(0, 9 * s), min(y, h)))
    for x in range(w, -step, -step):   pts.append((max(x, 0), h - rng.uniform(0, 6 * s)))
    for y in range(h, -step, -step):   pts.append((rng.uniform(0, 9 * s), max(y, 0)))
    mask = Image.new("L", (w, h), 0); ImageDraw.Draw(mask).polygon(pts, fill=255)
    paper.putalpha(mask)
    ink = Image.new("L", (w, h), 0); d = ImageDraw.Draw(ink); x = padx
    for ch, cw in zip(text, widths):
        d.text((x, pady + rng.normal(0, 0.5 * s)), ch, font=font, fill=int(rng.uniform(215, 255))); x += cw + track
    ink = ink.filter(ImageFilter.GaussianBlur(0.4 * s + 0.1))
    blot = (rng.random((h, w)) < 0.06) * 70
    inkarr = np.clip(np.asarray(ink, np.float32) - blot, 0, 255).astype(np.uint8)
    paper.paste((48, 22, 16, 255), (0, 0), Image.fromarray(inkarr))          # dried-blood brown ink
    return paper


def make(W, H, name):
    s = W / 1920
    img = compose(W, H, s).convert("RGBA")
    logo = Image.open(LOGO).convert("RGBA")
    lw = round(LOGO_W * s); logo = logo.resize((lw, round(logo.height * lw / logo.width)), Image.LANCZOS)
    lx, ly = (W - lw) // 2, round(LOGO_CY * s - logo.height / 2)
    sh = Image.new("L", (W, H)); sh.paste(logo.split()[3], (lx, ly))
    img.paste((0, 0, 0, 255), (0, 0), sh.filter(ImageFilter.GaussianBlur(16 * s + 1)).point(lambda p: min(255, int(p * 1.6))))
    img.alpha_composite(logo, (lx, ly))
    if LABEL:                                                     # default: no label — the translated logo IS the Ukrainian element
        strip = parchment(LABEL, ImageFont.truetype(FONT, max(12, round(LABEL_PX * s))), s)
        strip = strip.rotate(1.2, resample=Image.BICUBIC, expand=True)
        sx, sy = (W - strip.width) // 2, round(LABEL_CY * s - strip.height / 2)
        sh = Image.new("L", (W, H)); sh.paste(strip.split()[3], (sx + round(6 * s), sy + round(9 * s)))
        img.paste((0, 0, 0, 255), (0, 0), sh.filter(ImageFilter.GaussianBlur(8 * s + 1)).point(lambda p: int(p * 0.8)))
        img.alpha_composite(strip, (sx, sy))
        # thin blue-yellow hairline under the parchment
        d = ImageDraw.Draw(img); hw = round(strip.width * 0.42); hx = (W - hw) // 2
        hy = sy + strip.height + round(10 * s); t = max(1, round(3 * s))
        d.rectangle((hx, hy, hx + hw, hy + t - 1), fill=(0, 87, 183, 255))
        d.rectangle((hx, hy + t, hx + hw, hy + 2 * t - 1), fill=(255, 215, 0, 255))
    img = img.convert("RGB")
    img.save(OUT + name + ".jpg", quality=93)
    if W >= 1920: img.save(OUT + name + ".png")
    print("saved", name, img.size)


make(1920, 1080, "cover_1920x1080")
make(616, 353, "cover_616x353")
