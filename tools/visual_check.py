"""Visual smoke tests. Compare small luminance grids, tolerating font rasterization noise."""
from pathlib import Path
from PIL import Image, ImageChops, ImageStat

BASE = Path(__file__).with_name("visual")


def thumbnail(path):
    with Image.open(path) as source:
        return source.convert('L').resize((72, 45), Image.Resampling.BOX)


def compare(folder):
    errors = []
    for width in (1024, 1440):
        for tab in ("overview", "editor", "strings", "gloss", "settings", "cost", "release", "check", "claude"):
            name = f"layout_{tab}_{width}.png"
            actual = thumbnail(Path(folder) / name)
            with Image.open(BASE / name) as expected:
                delta = ImageChops.difference(actual, expected)
                mean = ImageStat.Stat(delta).mean[0]
                loud = sum(delta.histogram()[32:]) / (72*45)
                if mean > 7 or loud > .045:
                    delta.save(Path(folder) / ("diff_" + name))
                    errors.append(f"{name}: visual drift {mean:.2f}, changed cells {loud:.1%}")
    if errors:
        raise AssertionError('\n'.join(errors))
