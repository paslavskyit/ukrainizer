"""Add missing Ukrainian letters to a TrueType (glyf) font that already has Russian Cyrillic.

  <venv>/python -I font_add_uk.py <in.ttf> <out.ttf> [--copy-as other.ttf ...] [--redraw-ghe] [--preview out.png]

Needs fontTools (+ Pillow for --preview) in a venv:  python -m venv venv && venv/Scripts/pip install fonttools pillow

What it does
  І/і  → alias to Latin I/i if missing.
  Ї/ї  → alias to Ï/ï if they are real Latin glyphs, otherwise composed: І/і + two dots taken from
         ї / ï / Ё / ё / ä (detected as the small contours above the letter body).
  Ґ/ґ  → if missing, or with --redraw-ghe (some old cp1251 fonts draw Ґ like Ѓ — check the preview!),
         Г/г + a vertical stub at the right end of the top bar (stem width measured from Г).
  Є/є  → only reported if missing (needs a designer; pick another font).
Contour direction is matched to the base glyph, so overlaps don't punch holes.
Old "cp1251 hack" fonts (Cyrillic shapes stored under Latin-1 glyph names, e.g. Ï glyph == П) are detected
and Latin aliases are not used there. ALWAYS look at the --preview image.
"""
import os, sys
from fontTools.ttLib import TTFont
from fontTools.pens.basePen import BasePen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.areaPen import AreaPen

sys.stdout.reconfigure(encoding='utf-8')


def opt(name, multi=False):
    vals = []
    while name in sys.argv:
        i = sys.argv.index(name); vals.append(sys.argv[i + 1]); del sys.argv[i:i + 2]
    return vals if multi else (vals[0] if vals else None)


class Flatten(BasePen):
    def __init__(self, gs):
        super().__init__(gs); self.polys = []; self.cur = []
    def _moveTo(self, p): self.cur = [p]
    def _lineTo(self, p): self.cur.append(p)
    def _curveToOne(self, a, b, c):
        p0 = self.cur[-1]
        for i in range(1, 9):
            t = i / 8; u = 1 - t
            self.cur.append((u**3*p0[0]+3*u*u*t*a[0]+3*u*t*t*b[0]+t**3*c[0], u**3*p0[1]+3*u*u*t*a[1]+3*u*t*t*b[1]+t**3*c[1]))
    def _qCurveToOne(self, a, b):
        p0 = self.cur[-1]
        for i in range(1, 9):
            t = i / 8; u = 1 - t
            self.cur.append((u*u*p0[0]+2*u*t*a[0]+t*t*b[0], u*u*p0[1]+2*u*t*a[1]+t*t*b[1]))
    def _closePath(self): self.polys.append(self.cur); self.cur = []
    _endPath = _closePath


class Font:
    def __init__(self, path):
        self.f = TTFont(path)
        assert 'glyf' in self.f, 'only TrueType (glyf) fonts are supported'
        self.cm = self.f.getBestCmap(); self.gs = self.f.getGlyphSet()

    def g(self, cp): return self.cm.get(cp)

    def contours(self, name):
        rp = RecordingPen(); self.gs[name].draw(rp)
        cs, cur = [], []
        for op, args in rp.value:
            cur.append((op, args))
            if op in ('closePath', 'endPath'): cs.append(cur); cur = []
        return cs

    def bounds(self, cs):
        bp = BoundsPen(self.gs)
        for c in cs:
            for op, args in c: getattr(bp, op)(*args)
        return bp.bounds

    def area(self, c):
        ap = AreaPen(self.gs)
        for op, args in c: getattr(ap, op)(*args)
        return ap.value

    def xs_at(self, name, y):
        fp = Flatten(self.gs); self.gs[name].draw(fp)
        xs = []
        for poly in fp.polys:
            for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        return sorted(xs)

    def hacked(self):
        """cp1251-style font: a Latin-1 code point and a Cyrillic one share the same glyph."""
        lat = {self.cm.get(c) for c in range(0xC0, 0x100) if c in self.cm}
        cyr = {self.cm.get(c) for c in range(0x410, 0x450) if c in self.cm}
        return bool(lat & cyr)

    def add(self, name, draw, adv_from, cps):
        pen = TTGlyphPen(self.gs); draw(pen)
        g = pen.glyph(); self.f['glyf'][name] = g; g.recalcBounds(self.f['glyf'])
        self.f['hmtx'][name] = (self.f['hmtx'][adv_from][0], g.xMin)
        if name not in self.f.getGlyphOrder():
            self.f.setGlyphOrder(self.f.getGlyphOrder() + [name])
        self.map(cps, name)

    def map(self, cps, name):
        for t in self.f['cmap'].tables:
            if t.isUnicode():
                for cp in cps: t.cmap[cp] = name
        for cp in cps: self.cm[cp] = name


def replay(pen, cs, dx=0, dy=0, reverse=False):
    from fontTools.pens.reverseContourPen import ReverseContourPen
    p = TransformPen(pen, (1, 0, 0, 1, dx, dy)) if (dx or dy) else pen
    if reverse: p = ReverseContourPen(p)
    for c in cs:
        for op, args in c: getattr(p, op)(*args)


def main():
    copies = opt('--copy-as', multi=True); preview = opt('--preview'); redraw = '--redraw-ghe' in sys.argv
    if redraw: sys.argv.remove('--redraw-ghe')
    src, dst = sys.argv[1], sys.argv[2]
    F = Font(src); hacked = F.hacked(); report = []
    if hacked: report.append('cp1251-hack font detected: Latin aliases disabled')

    def main_sign(name):
        cs = F.contours(name); big = max(cs, key=lambda c: abs(F.area(c)))
        return F.area(big) < 0

    # І/і
    for cyr, lat in ((0x406, 0x49), (0x456, 0x69)):
        if not F.g(cyr) and F.g(lat) and not hacked:
            F.map([cyr], F.g(lat)); report.append(f'{chr(cyr)} → alias {chr(lat)}')

    # Ї/ї
    def dots_from():
        for cp in (0x457, 0xEF, 0x451, 0x401, 0xE4):
            n = F.g(cp)
            if not n or (hacked and cp in (0xEF, 0xE4)): continue
            cs = F.contours(n)
            if len(cs) < 3: continue
            body = max(cs, key=lambda c: abs(F.area(c)))
            top = F.bounds([body])[3]
            # dots = contours above the body's middle that are much smaller than the body
            small = [c for c in cs if c is not body and abs(F.area(c)) < abs(F.area(body)) * 0.2 and F.bounds([c])[1] > top * 0.55]
            if len(small) >= 2:
                small = sorted(small, key=lambda c: -abs(F.area(c)))[:2]
                return small, cp
        return None, None

    for cyr, lat, base_cp, upper in ((0x407, 0xCF, 0x406, True), (0x457, 0xEF, 0x456, False)):
        if F.g(cyr): continue
        if F.g(lat) and not hacked:
            F.map([cyr], F.g(lat)); report.append(f'{chr(cyr)} → alias {chr(lat)}'); continue
        base = F.g(base_cp); dots, from_cp = dots_from()
        if not base or not dots:
            report.append(f'{chr(cyr)} MISSING and cannot be composed'); continue
        bcs = F.contours(base)
        if not upper:                       # drop the tittle of і
            body = max(bcs, key=lambda c: abs(F.area(c))); bcs = [body]
        bb, db = F.bounds(bcs), F.bounds(dots)
        gap = 42 * F.f['head'].unitsPerEm / 1000
        dx = round((bb[0] + bb[2]) / 2 - (db[0] + db[2]) / 2)
        dy = round(bb[3] + gap - db[1])
        rev = (F.area(dots[0]) < 0) != main_sign(base)
        F.add(f'uni{cyr:04X}', lambda pen: (replay(pen, bcs), replay(pen, dots, dx, dy, rev)), base, [cyr])
        report.append(f'{chr(cyr)} composed from {chr(base_cp)} + dots of {chr(from_cp)}')

    # Ґ/ґ
    for cyr, base_cp, ext in ((0x490, 0x413, 0.24), (0x491, 0x433, 0.27)):
        if F.g(cyr) and not redraw: continue
        base = F.g(base_cp)
        if not base: report.append(f'{chr(cyr)} MISSING (no {chr(base_cp)})'); continue
        cs = F.contours(base); x0, y0, x1, y1 = F.bounds(cs); h = y1 - y0
        xs = F.xs_at(base, y0 + h * 0.45)              # Г/г has a single stem at mid height
        stem = (xs[-1] - xs[0]) if len(xs) >= 2 else h * 0.18   # outer edges (worn fonts have holes inside)
        w = max(min(stem * 0.62, h * 0.2), h * 0.15)
        sx1 = x1 - h * 0.013                          # right end of the top bar = glyph's right edge
        sx0 = sx1 - w
        sy0, sy1 = y1 - h * 0.15, y1 + h * ext
        cw = main_sign(base)               # True = negative area (clockwise) in fontTools terms
        pts = [(sx0, sy0), (sx0, sy1), (sx1, sy1), (sx1, sy0)]
        if not cw: pts = pts[::-1]
        def draw(pen, cs=cs, pts=pts):
            replay(pen, cs); pen.moveTo(pts[0]); [pen.lineTo(p) for p in pts[1:]]; pen.closePath()
        F.add(f'uni{cyr:04X}', draw, base, [cyr])
        report.append(f'{chr(cyr)} drawn from {chr(base_cp)} + stub (stem {stem:.0f}, stub {w:.0f})')

    for cp in (0x404, 0x454):
        if not F.g(cp): report.append(f'{chr(cp)} MISSING — needs another font')

    F.f['maxp'].recalc(F.f)
    for p in [dst] + copies:
        os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True); F.f.save(p)
    print('\n'.join(report) or 'nothing to do'); print('saved', dst, *copies)

    if preview:
        from PIL import Image, ImageDraw, ImageFont
        img = Image.new('RGB', (1500, 470), (28, 26, 24)); d = ImageDraw.Draw(img)
        d.text((10, 10), 'ҐГ ґг ЇІ їі Єє', font=ImageFont.truetype(dst, 170), fill=(235, 228, 210))
        for i, sz in enumerate((40, 24, 16)):
            d.text((10, 280 + i * 60), 'Ґрунт, ґудзик, Їжак, їжа, Європа. ҐРУНТ ЇЖАК. Мій брат зник під Верденом.', font=ImageFont.truetype(dst, sz), fill=(235, 228, 210))
        img.save(preview); print('preview', preview)


if __name__ == '__main__':
    main()
