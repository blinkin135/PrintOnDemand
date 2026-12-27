"""Put small drawings in the empty white parts of a roll so both scenes read as one picture."""
import io
import random


def scatter(svg, fillers, seed=1, size=3.4, clear=.45, gap=4.6, tries=6000):
    """Return [name, x, y, inches, angle] items that touch nothing, in table inches (36 x 30.25).

    Distances wrap around the 36-inch repeat. A motif fills about half of its `size` box. `gap` is the space between items.
    """
    import resvg_py
    from PIL import Image, ImageChops, ImageFilter
    d = 10  # pixels per inch is enough to find white space
    img = Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg, width=1210, height=1440))))
    img = img.convert("L").resize((round(30.25 * d), 36 * d), Image.BOX).rotate(90, expand=True)
    ink = img.point(lambda v: 255 if v < 250 else 0)
    wide = Image.new("L", (72 * d, ink.height))
    for x in (-18 * d, 18 * d, 54 * d):
        wide.paste(ink, (x, 0))
    grown = wide.filter(ImageFilter.MaxFilter(2 * round((size / 4 + clear) * d) + 1))
    rng, out = random.Random(seed), []
    for _ in range(tries):
        x, y = rng.uniform(0, 36), rng.uniform(6, 24.25)  # stay off the ground lines
        if grown.getpixel((int((x + 18) * d), int(y * d))):
            continue
        if any(min(abs(x - a), 36 - abs(x - a)) ** 2 + (y - b) ** 2 < gap ** 2 for _, a, b, *_ in out):
            continue
        out.append([fillers[len(out) % len(fillers)], round(x, 2), round(y, 2),
                    round(size * rng.uniform(.8, 1), 2), round(rng.uniform(-25, 25))])
    return out
