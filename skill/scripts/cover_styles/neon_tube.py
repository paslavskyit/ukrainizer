"""Обкладинка «Ніхто не хоче вмирати»: логотип із неонових трубок, намальований штрихами.

Стиль «неонова вивіска» (Nobody Wants to Die): літери — осьові лінії трубок із розривами,
електродами й кільцями-кріпленнями, як в оригінальному логотипі.
Запуск: python -I neon_cover.py <арт 16:9> <тека виводу>
Вихід: cover_1920x1080.jpg/.png, cover_616x353.jpg, logo_ua.png (прозорий).
"""
import sys, math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.stdout.reconfigure(encoding='utf-8')

SS = 3                     # надвибірка
RED, CORE = (255, 14, 74), (255, 186, 160)
GLOW = np.array([255, 10, 48], float) / 255


def arc(cx, cy, rx, ry, a0, a1, n=80):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


KERN = {'НІ': .06, 'ІХ': .04, 'ХТ': -.03, 'ТО': -.07}
R, L = (.9, -.36), (-.9, -.36)      # куди дивиться електрод
# літера: (ширина, трубки, електроди (x, y, напрям), кільця (x, y, кут кільця))
G = {
 'Н': (.80, [[(0, 0), (0, 1)], [(.8, 0), (.8, 1)], [(.07, .5), (.73, .5)]],
       [(0, 1, R), (.8, 1, R)], [(0, .05, 5), (.8, .05, 5), (.22, .5, 90)]),
 'І': (0, [[(0, 0), (0, 1)]], [(0, 1, R)], [(0, .05, 5)]),
 'Х': (.76, [[(0, 0), (.76, 1)], [(.76, 0), (.42, .45)], [(.34, .55), (0, 1)]],
       [(.76, 1, R), (.76, 0, (.8, .5))], [(.1, .13, -35), (.17, .77, 40)]),
 'Т': (.80, [[(0, 0), (.8, 0)], [(.4, .07), (.4, 1)]], [(.4, 1, R), (0, 0, (-.5, .6))], [(.7, 0, 90), (.4, .8, 5)]),
 'О': (1.02, [arc(.51, .5, .51, .51, -100, 244)], [(.51 + .51 * math.cos(math.radians(244)), .5 + .51 * math.sin(math.radians(244)), (.35, -.5))],
       [(.51 + .51 * math.cos(math.radians(45)), .5 + .51 * math.sin(math.radians(45)), 45)]),
 'Е': (.60, [[(0, 0), (0, 1)], [(.07, 0), (.6, 0)], [(.07, .5), (.55, .5)], [(.07, 1), (.6, 1)]],
       [(0, 1, L)], [(0, .1, 5), (.5, 0, 90)]),
 'Ч': (.68, [[(0, 0), (0, .3)] + arc(.27, .3, .27, .27, 180, 90, 30) + [(.61, .57)], [(.68, 0), (.68, 1)]],
       [(.68, 1, R), (0, 0, (-.6, .5))], [(.68, .05, 5), (.45, .57, 90)]),
 'В': (.64, [[(0, 0), (0, 1)], [(.07, 0)] + arc(.36, .235, .23, .235, -90, 78, 40), [(.07, .5), (.34, .5)], arc(.36, .76, .27, .24, -78, 90, 40) + [(.07, 1)]],
       [(0, 1, L)], [(0, .06, 5), (.56, .9, 45)]),
 'М': (.94, [[(0, 0), (0, 1)], [(.94, 0), (.94, 1)], [(.06, .05), (.47, .78), (.88, .05)]],
       [(0, 1, R), (.94, 1, R)], [(0, .06, 5), (.94, .06, 5)]),
 'И': (.78, [[(0, 0), (0, 1)], [(.78, 0), (.78, 1)], [(.05, .95), (.73, .05)]],
       [(.78, 1, R)], [(0, .06, 5), (.78, .06, 5)]),
 'Р': (.60, [[(0, 0), (0, 1)], [(.07, 0)] + arc(.32, .28, .28, .28, -90, 90, 40) + [(.07, .56)]],
       [(0, 1, R)], [(0, .06, 5), (.53, .47, 45)]),
 'А': (.80, [[(.39, 0), (0, 1)], [(.42, .04), (.8, 1)], [(.2, .66), (.62, .66)]],
       [(0, 1, R), (.39, 0, (.8, .3))], [(.77, .93, -20)]),
}


def width(t, gap, space):
    return sum(space if c == ' ' else G[c][0] for c in t) + gap * sum(
        1 for a, b in zip(t, t[1:]) if a != ' ' and b != ' ')


class Neon:
    def __init__(self, size):
        self.s = size
        S = (size[0] * SS, size[1] * SS)
        self.tube, self.core = Image.new('L', S, 0), Image.new('L', S, 0)
        self.metal = Image.new('RGBA', S, (0, 0, 0, 0))
        self.dt, self.dc, self.dm = map(ImageDraw.Draw, (self.tube, self.core, self.metal))

    @staticmethod
    def line(d, pts, w, fill):
        pts = [(x * SS, y * SS) for x, y in pts]; w = w * SS
        # щільні кола вздовж лінії: рівна товщина й круглі кінці
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            n = max(1, int(math.hypot(x1 - x0, y1 - y0)))
            for i in range(n + 1):
                x, y = x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n
                d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=fill)

    def stroke(self, pts, w):
        self.line(self.dt, pts, w, 255)
        o = w * .12                              # серцевина трохи зміщена, як в оригіналі
        self.line(self.dc, [(x - o, y - o * .5) for x, y in pts], w * .55, 255)

    def electrode(self, x, y, d, h, w):
        k = math.hypot(*d); dx, dy = d[0] / k, d[1] / k
        self.stroke([(x, y), (x + dx * h * .05, y + dy * h * .05)], w)
        a, b, c = .08 * h, .19 * h, .25 * h
        for i in range(24):
            t = i / 23; q = a + (b - a) * t
            col = (int(190 - 130 * t), int(6 * (1 - t)), int(30 - 22 * t), 255)
            self.line(self.dm, [(x + dx * q, y + dy * q)] * 2, w * 1.35, col)
        self.line(self.dm, [(x + dx * b, y + dy * b), (x + dx * c, y + dy * c)], w * .6, (48, 4, 12, 255))

    def ring(self, x, y, ang, w):
        dx, dy = math.cos(math.radians(ang)) * w * .95, math.sin(math.radians(ang)) * w * .95
        self.line(self.dm, [(x - dx, y - dy), (x + dx, y + dy)], w * .36, (120, 0, 22, 255))

    def text(self, t, x, y, h, w, gap, space, kern=None):
        for i, c in enumerate(t):
            if c == ' ':
                x += space * h; continue
            gw, st, el, ri = G[c]
            for s in st: self.stroke([(x + a * h, y + b * h) for a, b in s], w)
            for a, b, d in el: self.electrode(x + a * h, y + b * h, d, h, w)
            for a, b, g in ri: self.ring(x + a * h, y + b * h, g, w)
            x += gw * h + ((gap + (kern or {}).get(t[i:i + 2], 0)) * h if i + 1 < len(t) and t[i + 1] != ' ' else 0)

    def layers(self, unit):
        dn = lambda im: im.resize(self.s, Image.LANCZOS)
        tube, core, metal = dn(self.tube), dn(self.core), dn(self.metal)
        glow = np.zeros((self.s[1], self.s[0]))
        for r, k in ((.035, .75), (.10, .75), (.30, .75), (.8, .5)):
            glow += k * np.asarray(tube.filter(ImageFilter.GaussianBlur(unit * r)), float) / 255
        glow = 1 - np.exp(-1.25 * glow)
        solid = Image.new('RGBA', self.s, RED + (0,)); solid.putalpha(tube)
        ci = Image.new('RGBA', self.s, CORE + (0,)); ci.putalpha(core.filter(ImageFilter.GaussianBlur(unit * .006)))
        solid = Image.alpha_composite(Image.alpha_composite(solid, ci), metal)
        return glow, solid


def build_logo(size, x, y, H):
    """Логотип: назва, риска, підзаголовок, притиснутий праворуч (як в оригіналі)."""
    n = Neon(size)
    W = 5.55 * H
    t = 'НІХТО'
    gap = (W / H - width(t, 0, 0)) / 4
    n.text(t, x, y, H, H * .064, gap, 0, KERN)
    ly = y + H * 1.17
    n.stroke([(x + .06 * H, ly), (x + W, ly)], H * .06)
    sub, sh, g, sp = 'НЕ ХОЧЕ ВМИРАТИ', H * .345, .42, .80
    sw = width(sub, g, sp) * sh
    n.text(sub, x + W - sw, ly + H * .25, sh, sh * .105, g, sp)
    return n.layers(H), (W, sw)


def cover(art, H, x, y, zoom, off):
    W0, H0 = 1920, 1080
    bg = art.resize((int(W0 * zoom), int(H0 * zoom)), Image.LANCZOS).crop((0, off, W0, off + H0)) if zoom >= 1 else art
    a = np.asarray(bg.convert('RGB'), float) / 255
    (glow, solid), (w, _) = build_logo((W0, H0), x, y, H)
    sh = Image.new('L', (W0, H0), 0)
    ImageDraw.Draw(sh).ellipse((x - .9 * H, y - 1.1 * H, x + w + .5 * H, y + 2.9 * H), fill=205)
    sh = np.asarray(sh.filter(ImageFilter.GaussianBlur(H * .6)), float)[..., None] / 255
    a *= 1 - sh
    a = 1 - (1 - a) * (1 - glow[..., None] * GLOW * .85)
    img = Image.fromarray((a.clip(0, 1) * 255).astype('uint8')).convert('RGBA')
    return Image.alpha_composite(img, solid).convert('RGB')


def main():
    art, out = Image.open(sys.argv[1]).convert('RGB'), sys.argv[2].rstrip('/\\') + '/'
    big = cover(art, 168, 84, 84, 1.07, 18)
    big.save(out + 'cover_1920x1080.png', optimize=True)
    big.save(out + 'cover_1920x1080.jpg', quality=92, subsampling=0)
    small = cover(art, 200, 80, 84, 1.26, 60)
    small.crop((0, 0, 1885, 1080)).resize((616, 353), Image.LANCZOS).filter(
        ImageFilter.UnsharpMask(.8, 60, 0)).save(out + 'cover_616x353.jpg', quality=94, subsampling=0)
    H = 300
    size = (int(5.55 * H + 2.0 * H), int(1.17 * H + .27 * H + .4 * H + 2.0 * H))
    (glow, solid), _ = build_logo(size, H, H, H)
    al = (glow * .85 * 255).clip(0, 255).astype('uint8')
    al = (al.astype(float) - 4).clip(0) * 255 / 251
    al = al.astype('uint8')
    lg = Image.new('RGBA', size, (255, 10, 48, 0)); lg.putalpha(Image.fromarray(al))
    Image.alpha_composite(lg, solid).save(out + 'logo_ua.png', optimize=True)
    print('готово', out)


main()
