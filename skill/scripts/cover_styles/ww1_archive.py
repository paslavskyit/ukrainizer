"""Cover style «WWI archive photo» (used for CONSCRIPT — WWI survival horror with typewritten notes):
key art graded like an old war photograph (sepia, fire kept in colour, grain, faint scratches, vignette),
original logo centred low, ONE Ukrainian label typed with the game's own typewriter font on a torn strip of old paper.
Adapt for other gritty/historical/document-heavy games (noir: cooler grade + case-file paper, etc.).

  <venv>/python -I ww1_archive.py --art <key_art_without_logo> --logo <logo.png> --font <typewriter_with_cyrillic.ttf>
         --out <dir> [--label "УКРАЇНСЬКА ЛОКАЛІЗАЦІЯ"] [--logo-w 900 --logo-cy 690 --label-px 46]
-> <out>/cover_1920x1080.jpg/.png, <out>/cover_616x353.jpg. Look at both; the label must stay readable in the thumbnail.
Needs numpy + Pillow. Font must contain ІЇЄҐ (patch with font_add_uk.py if needed).
"""
import math, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

sys.stdout.reconfigure(encoding="utf-8")


def opt(name, default=None):
    if name in sys.argv:
        i = sys.argv.index(name); v = sys.argv[i + 1]; del sys.argv[i:i + 2]; return v
    return default


ART = opt('--art'); LOGO = opt('--logo'); TYPE = opt('--font'); OUTD = opt('--out', '.')
LABEL = opt('--label', 'УКРАЇНСЬКА ЛОКАЛІЗАЦІЯ')
LOGO_W = int(opt('--logo-w', '900')); LOGO_CY = int(opt('--logo-cy', '690')); LABEL_PX = int(opt('--label-px', '46'))
if not (ART and LOGO and TYPE):
    print(__doc__); sys.exit(1)
OUT = os.path.join(OUTD, '')
os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(1916)


def smooth(x):
    x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def grade(img):
    """Archive-photo grade: sepia base, keep some fire colour, contrast, grain, scratches, vignette."""
    a = np.asarray(img, np.float32) / 255
    H, W, _ = a.shape
    lum = a @ np.array([0.299, 0.587, 0.114], np.float32)
    lum = np.clip((lum - 0.04) * 1.12, 0, 1) ** 0.95
    sep = np.stack([lum * 1.02 + 0.03, lum * 0.86 + 0.02, lum * 0.66], -1)      # warm sepia
    # keep saturated fire (orange/red, bright) in colour
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    fire = smooth((r - b - 0.25) / 0.35) * smooth((r - 0.45) / 0.3)
    out = sep * (1 - fire[..., None] * 0.85) + a * (fire[..., None] * 0.85)
    out = out * 0.88 + out * out * 0.25                                         # gentle S-curve
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u, v = xx / W, yy / H
    vig = 1 - 0.62 * smooth(np.sqrt(((u - 0.5) * 1.25) ** 2 + ((v - 0.45) * 1.45) ** 2) - 0.18)
    out *= vig[..., None]
    # darken the lower band for logo + label
    out *= (1 - 0.55 * smooth((v - 0.52) / 0.45))[..., None]
    # film grain (luminance) + fine dust
    s = W / 1920
    grain = rng.normal(0, 0.035, (H, W)).astype(np.float32)
    grain = np.asarray(Image.fromarray(((grain + 0.5) * 255).clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6 * s)), np.float32) / 255 - 0.5
    out += grain[..., None] * 0.9
    img = Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8))
    # vertical film scratches + dust specks
    sc = Image.new("L", (W, H), 0); sd = ImageDraw.Draw(sc)
    for _ in range(int(4 * s) + 2):                      # a few faint film scratches
        x = rng.random() * W; y0 = rng.random() * H * 0.5; y1 = y0 + (0.15 + rng.random() * 0.45) * H
        sd.line([(x, y0), (x + rng.normal(0, 2 * s), y1)], fill=int(60 + rng.random() * 50), width=max(1, round(s)))
    img.paste((205, 190, 160), (0, 0), sc.filter(ImageFilter.GaussianBlur(0.6 * s)))
    d = ImageDraw.Draw(img)
    for _ in range(int(140 * s * s) + 20):
        x, y = rng.random() * W, rng.random() * H; r = (rng.random() ** 3) * 2.6 * s + 0.4
        c = (25, 20, 16) if rng.random() < 0.6 else (210, 196, 170)
        d.ellipse((x - r, y - r, x + r, y + r), fill=c)
    return img


def paper_strip(text, font, s):
    """Torn strip of aged paper with typewriter text (per-letter jitter, uneven ink)."""
    widths = [font.getlength(c) for c in text]
    track = font.size * 0.12
    tw = sum(widths) + track * (len(text) - 1)
    asc, desc = font.getmetrics()
    padx, pady = font.size * 0.9, font.size * 0.55
    w, h = int(tw + 2 * padx), int(asc + desc * 0.4 + 2 * pady)
    # paper: base colour + blotchy low-freq noise + fibres
    base = np.array([214, 200, 168], np.float32)
    low = rng.normal(0, 1, (max(2, h // 12), max(2, w // 12))).astype(np.float32)
    low = np.asarray(Image.fromarray(((low * 30) + 128).clip(0, 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), np.float32) / 128 - 1
    hi = rng.normal(0, 7, (h, w)).astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    edge = np.minimum(np.minimum(xx, w - 1 - xx) / (w * 0.12), np.minimum(yy, h - 1 - yy) / (h * 0.35))
    burn = 1 - 0.28 * (1 - smooth(edge))                                     # darker, aged edges
    pap = (base[None, None] + low[..., None] * np.array([22, 22, 26]) + hi[..., None]) * burn[..., None]
    paper = Image.fromarray(pap.clip(0, 255).astype(np.uint8)).convert("RGBA")
    # torn outline
    pts = []
    step = max(3, int(5 * s))
    for x in range(0, w + step, step):  pts.append((min(x, w), rng.uniform(0, 4.5 * s)))
    for y in range(0, h + step, step):  pts.append((w - rng.uniform(0, 7 * s), min(y, h)))
    for x in range(w, -step, -step):    pts.append((max(x, 0), h - rng.uniform(0, 4.5 * s)))
    for y in range(h, -step, -step):    pts.append((rng.uniform(0, 7 * s), max(y, 0)))
    mask = Image.new("L", (w, h), 0); ImageDraw.Draw(mask).polygon(pts, fill=255)
    paper.putalpha(mask)
    # typed text: per-letter baseline/opacity jitter, slight ink spread
    ink = Image.new("L", (w, h), 0); d = ImageDraw.Draw(ink)
    x = padx
    for ch, cw in zip(text, widths):
        dy = rng.normal(0, 0.9 * s); a = int(rng.uniform(185, 255))
        d.text((x + rng.normal(0, 0.35 * s), pady + dy), ch, font=font, fill=a)
        x += cw + track
    ink = ink.filter(ImageFilter.GaussianBlur(0.35 * s + 0.15))
    speck = (rng.random((h, w)) < 0.10) * 90                                  # ribbon unevenness
    inkarr = np.clip(np.asarray(ink, np.float32) - speck, 0, 255).astype(np.uint8)
    paper.paste((34, 28, 24, 255), (0, 0), Image.fromarray(inkarr))
    return paper


def make(W, H, logo_w, logo_cy, label_px, name):
    s = W / 1920
    art = Image.open(ART).convert("RGB")
    k = max(W / art.width, H / art.height)
    art = art.resize((round(art.width * k), round(art.height * k)), Image.LANCZOS)
    l, t = (art.width - W) // 2, (art.height - H) // 2
    img = grade(art.crop((l, t, l + W, t + H)))

    logo = Image.open(LOGO).convert("RGBA")
    logo = logo.resize((logo_w, round(logo.height * logo_w / logo.width)), Image.LANCZOS)
    lx, ly = (W - logo_w) // 2, round(logo_cy - logo.height / 2)
    al = Image.new("L", (W, H)); al.paste(logo.split()[3], (lx, ly))
    img.paste((0, 0, 0), (0, 0), al.filter(ImageFilter.GaussianBlur(14 * s + 1)).point(lambda p: min(255, int(p * 1.8))))
    img.paste(logo, (lx, ly), logo)

    strip = paper_strip(LABEL, ImageFont.truetype(TYPE, label_px), s)
    strip = strip.rotate(-1.4, resample=Image.BICUBIC, expand=True)
    sx, sy = (W - strip.width) // 2, ly + logo.height + round(18 * s)
    sh = Image.new("L", (W, H)); sh.paste(strip.split()[3], (sx + round(5 * s), sy + round(8 * s)))
    img.paste((0, 0, 0), (0, 0), sh.filter(ImageFilter.GaussianBlur(7 * s + 1)).point(lambda p: int(p * 0.75)))
    img.paste(strip, (sx, sy), strip)
    img = img.convert("RGB")
    img.save(OUT + name + ".jpg", quality=93)
    if W >= 1920: img.save(OUT + name + ".png")
    print("saved", name, img.size)


make(1920, 1080, logo_w=LOGO_W, logo_cy=LOGO_CY, label_px=LABEL_PX, name="cover_1920x1080")
make(616, 353, logo_w=round(LOGO_W / 3), logo_cy=round(LOGO_CY * 0.3246), label_px=max(14, round(LABEL_PX * 0.37)), name="cover_616x353")
