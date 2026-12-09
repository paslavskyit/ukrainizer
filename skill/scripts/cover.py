"""Mod-page covers from the game's OWN key art + original logo + one caption (user preference:
real game cover, minimal text — just «Українська локалізація»).

Where to find official art:
  * game folder (wallpapers / press kit), often both with and without logo;
  * Steam cache: C:/Program Files (x86)/Steam/appcache/librarycache/<appid>/**/library_hero.jpg (1920x620),
    logo.png (RGBA, may include a subtitle like "Director's Cut" — crop it), library_header.jpg, library_capsule.jpg.

  <venv>/python -I cover.py logo-diff <art_clean.png> <art_with_logo.png> <logo_out.png> [--region x0,y0,x1,y1]
        cut the logo out by diffing two identical artworks (one with logo). Use --region to skip studio marks.
  <venv>/python -I cover.py logo-crop <logo.png> <logo_out.png> --box x0,y0,x1,y1
  <venv>/python -I cover.py compose <art> <logo.png> <out_dir> [--caption "УКРАЇНСЬКА ЛОКАЛІЗАЦІЯ"]
        [--font C:/Windows/Fonts/bahnschrift.ttf --variation "SemiBold Condensed"] [--logo-width 0.51] [--logo-cy 0.65]
        -> out_dir/cover_1920x1080.jpg/.png and cover_616x353.jpg (Nexus main + thumbnail, Steam guide icon)
Always open the result and check it by eye. Needs Pillow + numpy in the venv.
"""
import os, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.stdout.reconfigure(encoding='utf-8')
BONE = (238, 232, 220)


def opt(name, default=None):
    if name in sys.argv:
        i = sys.argv.index(name); v = sys.argv[i + 1]; del sys.argv[i:i + 2]; return v
    return default


def logo_diff(clean, with_logo, out, region=None):
    import numpy as np
    a = np.asarray(Image.open(clean).convert('RGB')).astype(np.int16)
    b = np.asarray(Image.open(with_logo).convert('RGB'))
    d = np.abs(a - b.astype(np.int16)).max(axis=2)
    if region:
        x0, y0, x1, y1 = region
        mask = np.zeros_like(d, dtype=bool); mask[y0:y1, x0:x1] = True; d = np.where(mask, d, 0)
    alpha = np.clip((d - 8) / 30.0, 0, 1)
    im = Image.fromarray(np.dstack([b, (alpha * 255).astype(np.uint8)]), 'RGBA')
    im = im.crop(im.getbbox()); im.save(out); print('logo', out, im.size)


def spaced(draw, cx, y, text, font, fill, tracking):
    widths = [draw.textlength(ch, font=font) for ch in text]
    x = cx - (sum(widths) + tracking * (len(text) - 1)) / 2
    for ch, w in zip(text, widths):
        draw.text((x, y), ch, font=font, fill=fill); x += w + tracking


def compose(art, logo_path, W, H, caption, font_path, variation, logo_w_rel, logo_cy_rel):
    img = Image.open(art).convert('RGB')
    s = max(W / img.width, H / img.height)
    img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    l, t = (img.width - W) // 2, (img.height - H) // 2
    img = img.crop((l, t, l + W, t + H))
    logo_cy = H * logo_cy_rel
    shade = Image.new('L', (W, H), 0)
    ImageDraw.Draw(shade).ellipse((W * 0.16, logo_cy - H * 0.22, W * 0.84, logo_cy + H * 0.30), fill=150)
    img = Image.composite(Image.new('RGB', (W, H), (8, 6, 5)), img, shade.filter(ImageFilter.GaussianBlur(W // 18)))
    logo = Image.open(logo_path).convert('RGBA')
    lw = round(W * logo_w_rel); logo = logo.resize((lw, round(logo.height * lw / logo.width)), Image.LANCZOS)
    lx, ly = (W - lw) // 2, round(logo_cy - logo.height / 2)
    glow = Image.new('L', (W, H), 0); glow.paste(logo.split()[3], (lx, ly))
    img.paste((0, 0, 0), (0, 0), glow.filter(ImageFilter.GaussianBlur(max(3, W // 160))).point(lambda v: min(255, int(v * 1.6))))
    img.paste(logo, (lx, ly), logo)
    if caption:
        size = round(W * 0.030); font = ImageFont.truetype(font_path, size)
        if variation:
            try: font.set_variation_by_name(variation)
            except Exception: pass
        tracking = W * 0.0036; y = ly + logo.height + H * 0.024
        sh = Image.new('L', (W, H), 0)
        spaced(ImageDraw.Draw(sh), W / 2 + 2, y + 3, caption, font, 255, tracking)
        img.paste((0, 0, 0), (0, 0), sh.filter(ImageFilter.GaussianBlur(max(2, W // 400))))
        spaced(ImageDraw.Draw(img), W / 2, y, caption, font, BONE, tracking)
    return img


def main():
    cmd = sys.argv[1]
    if cmd == 'logo-diff':
        reg = opt('--region'); reg = tuple(map(int, reg.split(','))) if reg else None
        logo_diff(sys.argv[2], sys.argv[3], sys.argv[4], reg)
    elif cmd == 'logo-crop':
        box = tuple(map(int, opt('--box').split(',')))
        im = Image.open(sys.argv[2]).convert('RGBA').crop(box); im = im.crop(im.getbbox()); im.save(sys.argv[3]); print(im.size)
    elif cmd == 'compose':
        cap = opt('--caption', 'УКРАЇНСЬКА ЛОКАЛІЗАЦІЯ'); font = opt('--font', 'C:/Windows/Fonts/bahnschrift.ttf')
        var = opt('--variation', 'SemiBold Condensed'); lwr = float(opt('--logo-width', '0.51')); lcy = float(opt('--logo-cy', '0.65'))
        art, logo, out = sys.argv[2], sys.argv[3], sys.argv[4]; os.makedirs(out, exist_ok=True)
        big = compose(art, logo, 1920, 1080, cap, font, var, lwr, lcy)
        big.save(os.path.join(out, 'cover_1920x1080.jpg'), quality=92); big.save(os.path.join(out, 'cover_1920x1080.png'))
        compose(art, logo, 616, 353, cap, font, var, lwr * 1.05, lcy).save(os.path.join(out, 'cover_616x353.jpg'), quality=94)
        print('covers in', out)
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
