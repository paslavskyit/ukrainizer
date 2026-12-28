"""«АМНЕЗІЯ / БУНКЕР» з літер оригінального логотипа (cover/src/logo_2k.png) -> cover/src/logo_ua.png, прозоре тло.
Н, К, Е, А, м, е, і — як є; Б з B, У з U, Р з R, н з n, з із s, я з a. Координати — пікселі оригіналу 2000×1087."""
import os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.stdout.reconfigure(encoding='utf-8')
C = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'cover', 'src')
src = np.asarray(Image.open(C + '/logo_2k.png').convert('RGBA')).astype(np.float32); A = src[..., 3] / 255
H, W = A.shape; Y, X = np.mgrid[0:H, 0:W]; T, B = 604, 1087
box = lambda x0, y0, x1, y1: ((X >= x0) & (X < x1) & (Y >= y0) & (Y < y1)).astype(np.float32)


def shift(a, dx, dy): return np.roll(a, (dy, dx), (0, 1))


def rgb(mask, *offs):
    """Колір під маскою: свій, де літера була, інакше — з першого зсуву, де є фактура."""
    out = src[..., :3].copy(); have = A > .98
    for dx, dy in offs:
        s = shift(src, dx, dy); ok = (s[..., 3] > 250) & ~have; out[ok] = s[..., :3][ok]; have |= ok
    if (n := int(((mask > .5) & ~have).sum())): print('  без фактури, пікселів:', n)
    return out


def cut(mask, col, x0, x1, y0=T, y1=B):
    a = np.dstack([col, mask * 255]).clip(0, 255).astype(np.uint8); return Image.fromarray(a[y0:y1, x0:x1])


def corner(x0, x1, ytop, h, bottom):
    """Маска закруглення з низу літери (рядки ytop..ytop+h), віддзеркалена вгору або навпаки, з нижнім/верхнім краєм bottom."""
    m = np.zeros_like(A); m[bottom - h if bottom > ytop else bottom:][:h, x0:x1] = A[ytop:ytop + h, x0:x1][::-1]; return m


# Б: верхня планка B, нижня чаша з закругленням, взятим знизу
m = A * box(685, 766, 888, B); m = np.maximum(m, box(685, T, 868, 692)); m = np.maximum(m, box(685, T, 758, B) * 1.0)
m = np.where(box(758, 766, 890, 890) > 0, 0, m); m = np.maximum(m, corner(758, 890, B - 90, 90, 766))
m = np.maximum(m, A * box(758, 856, 890, 890)); m = np.where(box(758, 849, 816, 1008) > 0, A, m)
be = cut(m, rgb(m, (0, -70), (-90, 0), (90, 0), (0, 60), (60, 0)), 685, 889)
# У: чаша U, піднята на D, правий стовп донизу й гачок ліворуч
D = 205; up = shift(A, 0, -D) * box(917, T, 1115, B - D); up = np.maximum(up, box(1041, T, 1115, 1000)); up = np.maximum(up, A * box(917, T, 1115, 760))
low = np.maximum(A * box(1013, 940, 1115, B), box(932, 1007, 1014, B)); m = np.maximum(up, low)
u = cut(m, rgb(m, (-70, 0), (70, 0), (0, -D), (60, -60)), 917, 1115)
# Р: чаша R, низ закруглено так, як верх; ніжки немає
m = A * box(1804, T, 1984, 800); m = np.maximum(m, corner(1876, 1984, T, 84, 882)); m = np.maximum(m, box(1804, T + 20, 1877, B) * 1.0)
r = cut(m, rgb(m, (0, -60), (0, 60), (-60, 0)), 1804, 1984)
as_is = lambda x0, x1, y0=T, y1=B: cut(A, src[..., :3], x0, x1, y0, y1)


def word(ims, gaps):
    w = sum(i.width for i in ims) + sum(gaps); o = Image.new('RGBA', (w, max(i.height for i in ims))); x = 0
    for i, g in zip(ims, gaps + [0]): o.alpha_composite(i, (x, 0)); x += i.width + g
    return o


bunker = word([be, u, as_is(195, 389), as_is(1383, 1577), as_is(1609, 1768), r], [30, 34, 34, 32, 36])

# Рвані літери: домальовані ділянки мають нерівний край
rng = np.random.default_rng(1916)


def poly(pts, rough=3.0):
    k = 4; p = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        n = max(1, int(np.hypot(x1 - x0, y1 - y0) / 7))
        for t in range(n): j = rng.normal(0, rough / 2, 2) if t else (0, 0); p.append(((x0 + (x1 - x0) * t / n + j[0]) * k, (y0 + (y1 - y0) * t / n + j[1]) * k))
    im = Image.new('L', (W * k, 560 * k)); ImageDraw.Draw(im).polygon(p, fill=255)
    o = np.zeros_like(A); o[:560] = np.asarray(im.resize((W, 560), Image.LANCZOS), np.float32) / 255; return o


top = A.copy(); top[560:] = 0; col = src[..., :3].copy(); white = np.array([251, 250, 247], np.float32)


def add(m):
    global top
    new = (m > 0) & (top < .98); g = np.clip((Y - 415) / 75 + rng.normal(0, .12, Y.shape), 0, .9)[..., None]; col[new] = (white * (1 - g) + np.array([128, 92, 56]) * g)[new]; top = np.maximum(top, m)


def cutout(m): global top; top = top * (1 - m)


# н: глибша виїмка згори, перекладина нижче
cutout(poly([(968, 268), (1000, 262), (1003, 322), (990, 334), (976, 330)], 2)); add(poly([(960, 338), (978, 331), (992, 336), (1012, 322), (1014, 372), (996, 366), (984, 378), (962, 384)], 3))
full = top
# з: верх намальовано, низ і хвіст — від s; окремий шар, бо літера ширша за s
zone = poly([(1178, 352), (1258, 352), (1262, 400), (1278, 440), (1292, 470), (1296, 540), (1050, 540), (1050, 464), (1178, 464)], 0)
top = full * zone
add(poly([(1122, 356), (1112, 322), (1127, 294), (1158, 270), (1186, 264), (1194, 236), (1206, 266), (1240, 280), (1270, 308), (1262, 336), (1236, 356), (1222, 366), (1240, 396), (1206, 396), (1186, 372), (1158, 362), (1174, 342), (1204, 332), (1222, 314), (1212, 300), (1188, 294), (1160, 304), (1146, 322), (1150, 342), (1132, 372)], 3))
z = top
# я: чашу закрито знизу, ліва ніжка йде від неї навскіс
top = full * box(1339, 0, 1480, 560)
cutout(poly([(1330, 388), (1372, 392), (1424, 384), (1421, 432), (1410, 480), (1330, 480)], 2))
add(poly([(1356, 352), (1392, 348), (1424, 336), (1424, 388), (1396, 392), (1368, 398), (1354, 384)], 3)); add(poly([(1382, 378), (1418, 384), (1396, 424), (1372, 462), (1334, 486), (1350, 452), (1366, 420)], 3))
ya = top
top = full * (1 - zone) * (1 - box(1166, 250, 1262, 366)) * box(0, 0, 1339, 560)
DZ, DI = 68, 62  # на скільки з, і, я відсунуто праворуч
layer = lambda m, x0, x1: cut(m, col, x0, x1, 0, 545)
amn = Image.new('RGBA', (1472 + DI - 545, 545)); amn.alpha_composite(layer(top * (X < 1250) * (1 - box(1245, 0, 1260, 110)), 545, 1250), (0, 0))
amn.alpha_composite(layer(z, 1050, 1300), (1050 + DZ - 545, 0)); amn.alpha_composite(layer(top * np.maximum(X >= 1250, box(1245, 0, 1260, 110)), 1245, 1339), (1245 + DI - 545, 0)); amn.alpha_composite(layer(ya, 1325, 1472), (1325 + DI - 545, 0))

k = 0.92; amn = amn.resize((round(amn.width * k), round(amn.height * k)), Image.LANCZOS)
out = Image.new('RGBA', (bunker.width, amn.height + 60 + bunker.height)); out.alpha_composite(amn, ((out.width - amn.width) // 2, 0)); out.alpha_composite(bunker, (0, amn.height + 60))
out = out.crop(out.getchannel('A').getbbox()); out.save(C + '/logo_ua.png'); print(out.size)
b = Image.new('RGBA', out.size, (12, 11, 10, 255)); b.alpha_composite(out); b.convert('RGB').save(os.path.join(C, '..', '..', 'work', 'v', 'logo.png'))
