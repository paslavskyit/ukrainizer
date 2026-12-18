"""Cover style «gilded workshop» (used for Reshine — cozy restoration sim, antique objects, warm lamp light, ornate
gold Victorian logo): a WIDE official banner (Steam library_hero 1920x620) as a sharp band, extended to 16:9 with a
blurred, darkened copy of itself; warm vignette + light grain; the ORIGINAL logo (title is hard to translate — user
decision 2026-12-14, see memory «cover-untranslatable-title») and under it a caption in the same gilded style:
gold gradient + bevel highlight + dark brown outline + warm glow.
Adapt for other cozy / crafting / antique / steampunk games with gold-on-dark logos.

  <venv>/python -I reshine_gilded.py --art <wide_art.jpg> --logo <logo.png> --font <font_with_cyrillic.ttf>
         --out <dir> [--caption "УКРАЇНСЬКА ЛОКАЛІЗАЦІЯ"] [--logo-w 820 --logo-cx 560 --logo-cy 430
         --caption-px 56 --band-scale 1.3 --band-x 0.5]   (Reshine: --logo-w 760 --logo-cx 470 --logo-cy 440)
-> <out>/cover_1920x1080.jpg/.png, <out>/cover_616x353.jpg, <out>/caption_ua.png (the caption alone, RGBA).
Look at both covers: caption readable in the thumbnail, the main object not cut. Needs numpy + Pillow.
"""
import os, sys
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

sys.stdout.reconfigure(encoding='utf-8')


def opt(name, default=None):
    if name in sys.argv:
        i = sys.argv.index(name); v = sys.argv[i + 1]; del sys.argv[i:i + 2]; return v
    return default


ART = opt('--art'); LOGO = opt('--logo'); FONT = opt('--font'); OUTD = opt('--out', '.')
CAPTION = opt('--caption', 'УКРАЇНСЬКА ЛОКАЛІЗАЦІЯ')
LOGO_W = int(opt('--logo-w', '820')); LOGO_CX = int(opt('--logo-cx', '560')); LOGO_CY = int(opt('--logo-cy', '430'))
CAP_PX = int(opt('--caption-px', '58')); BAND_SCALE = float(opt('--band-scale', '1.3'))
BAND_X = float(opt('--band-x', '0.62'))   # which part of the wide art stays in frame (0 = left, 1 = right)
W, H = 1920, 1080


def background(art):
    bg = art.resize((round(art.width * H / art.height), H), Image.LANCZOS)
    x = round((bg.width - W) * BAND_X); bg = bg.crop((x, 0, x + W, H)).filter(ImageFilter.GaussianBlur(28))
    bg = Image.blend(bg, Image.new('RGB', (W, H), (12, 7, 3)), 0.45)
    bw, bh = round(W * BAND_SCALE), round(art.height * W * BAND_SCALE / art.width)
    band = art.resize((bw, bh), Image.LANCZOS)
    x = round((bw - W) * BAND_X); band = band.crop((x, 0, x + W, bh))
    y0 = (H - bh) // 2
    feather = np.ones(bh, np.float32); f = bh // 7
    feather[:f] = np.linspace(0, 1, f); feather[-f:] = np.linspace(1, 0, f)
    mask = Image.fromarray((np.tile(feather[:, None], (1, W)) * 255).astype(np.uint8))
    bg.paste(band, (0, y0), mask)
    a = np.asarray(bg).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt(((xx - W * 0.55) / (W * 0.75)) ** 2 + ((yy - H * 0.5) / (H * 0.8)) ** 2)
    a *= np.clip(1.15 - d * 0.75, 0.25, 1)[..., None]
    a += np.random.default_rng(7).normal(0, 4, a.shape[:2])[..., None]   # light film grain
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def gilded(text, font, pad=40):
    """Text in the logo's style: gold gradient, top bevel highlight, dark outline, warm glow -> RGBA."""
    l, t, r, b = font.getbbox(text)
    w, h = r - l + pad * 2, b - t + pad * 2
    m = Image.new('L', (w, h)); ImageDraw.Draw(m).text((pad - l, pad - t), text, font=font, fill=255)
    stroke = Image.new('L', (w, h))
    ImageDraw.Draw(stroke).text((pad - l, pad - t), text, font=font, fill=255, stroke_width=max(2, font.size // 16))
    # vertical gold gradient (light top, deep middle, bright lower rim — like the Reshine logo)
    stops = [(0, (255, 246, 196)), (0.35, (236, 196, 106)), (0.6, (170, 110, 40)), (0.8, (226, 170, 78)), (1, (255, 224, 150))]
    ys = np.linspace(0, 1, h); grad = np.zeros((h, 3), np.float32)
    ys2 = np.clip((ys - pad / h) / (1 - 2 * pad / h), 0, 1)   # gradient across the glyph height only
    for c in range(3):
        grad[:, c] = np.interp(ys2, [s for s, _ in stops], [col[c] for _, col in stops])
    gold = np.tile(grad[:, None, :], (1, w, 1))
    # bevel: light from the upper left on the blurred glyph height map
    hm = np.asarray(m.filter(ImageFilter.GaussianBlur(max(1, font.size / 30))), np.float32) / 255
    gy, gx = np.gradient(hm)
    shade = np.clip(1 + (-gx - gy) * 6, 0.55, 1.6)[..., None]
    gold = np.clip(gold * shade, 0, 255)
    out = np.zeros((h, w, 4), np.float32)
    # dark brown outline under the gold
    s = np.asarray(stroke, np.float32) / 255
    out[..., :3] = np.array([48, 26, 8]); out[..., 3] = s
    mm = np.asarray(m, np.float32)[..., None] / 255
    out[..., :3] = gold * mm + out[..., :3] * (1 - mm)
    out[..., 3] = np.maximum(out[..., 3], mm[..., 0])
    im = Image.fromarray(np.dstack([out[..., :3], out[..., 3] * 255]).clip(0, 255).astype(np.uint8), 'RGBA')
    # warm glow + soft drop shadow behind
    glow_a = stroke.filter(ImageFilter.GaussianBlur(font.size / 4)).point(lambda v: int(v * 0.55))
    glow = Image.new('RGBA', (w, h), (255, 150, 60, 0)); glow.putalpha(glow_a)
    shadow_a = stroke.filter(ImageFilter.GaussianBlur(font.size / 10)).point(lambda v: int(v * 0.8))
    shadow = Image.new('RGBA', (w, h), (10, 4, 0, 0)); shadow.putalpha(ImageChops.offset(shadow_a, 0, max(2, font.size // 14)))
    base = Image.new('RGBA', (w, h)); base = Image.alpha_composite(base, glow); base = Image.alpha_composite(base, shadow)
    return Image.alpha_composite(base, im)


def main():
    art = Image.open(ART).convert('RGB')
    cover = background(art).convert('RGBA')
    logo = Image.open(LOGO).convert('RGBA'); logo = logo.crop(logo.getbbox())
    lw = LOGO_W; lh = round(logo.height * lw / logo.width); logo = logo.resize((lw, lh), Image.LANCZOS)
    cover.alpha_composite(logo, (LOGO_CX - lw // 2, LOGO_CY - lh // 2))
    cap = gilded(CAPTION, ImageFont.truetype(FONT, CAP_PX))
    cap.save(os.path.join(OUTD, 'caption_ua.png'))
    cover.alpha_composite(cap, (LOGO_CX - cap.width // 2, LOGO_CY + lh // 2 - 40))
    cover = cover.convert('RGB')
    os.makedirs(OUTD, exist_ok=True)
    cover.save(os.path.join(OUTD, 'cover_1920x1080.png')); cover.save(os.path.join(OUTD, 'cover_1920x1080.jpg'), quality=93)
    thumb = Image.new('RGB', (616, 353)); thumb.paste(cover.resize((628, 353), Image.LANCZOS).crop((6, 0, 622, 353)))
    thumb.save(os.path.join(OUTD, 'cover_616x353.jpg'), quality=92)
    print('cover ->', OUTD)


if __name__ == '__main__':
    main()
