"""Build a coloring tablecloth as SVG and render it to a print-ready PNG.

Units are inches. Everything is composed in landscape and turned for sizes whose
print file is portrait. Art faces the nearest table edge, so every seat sees some
of it the right way up. "Draw here" boxes go one row in from the edge, because the
outer row hangs off the side of most tables.
"""
import io
import random
import re
from pathlib import Path
from xml.sax.saxutils import escape

from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
FONT = ROOT / "assets" / "PodFredoka.ttf"
CELL = 9.3  # target spacing between large motifs
MARGIN = 1.5  # kept clear for the hem
LINE = 0.085  # outline thickness, thick enough for crayons and small hands


def _text_width(text):
    font = TTFont(FONT)
    cmap, metrics = font.getBestCmap(), font["hmtx"]
    missing = sorted({c for c in text if ord(c) not in cmap})
    if missing:
        raise ValueError(f"The font has no glyph for {missing} in {text!r}")
    return sum(metrics[cmap[ord(c)]][0] for c in text) / font["head"].unitsPerEm


def _text(text, x, y, max_w, max_size, outline=True):
    size = min(max_size, max_w / _text_width(text))
    style = (f'fill="#fff" stroke="#000" stroke-width="{2 * LINE}" paint-order="stroke"' if outline
             else 'fill="#000" stroke="none"')
    return (f'<text x="{x:.2f}" y="{y + size * 0.35:.2f}" font-size="{size:.3f}" '
            f'font-family="PodFredoka" text-anchor="middle" {style}>{escape(text)}</text>')


def _place(name, x, y, inches, angle, box=200):
    body = (ROOT / "motifs" / f"{name}.svg").read_text()
    s = inches / box
    # Keep outlines the same thickness inside scaled-down details such as small hearts
    body = re.sub(r'(<path transform="[^"]*scale\(([\d.]+)\)")',
                  lambda m: f'{m[1]} stroke-width="{LINE / s / float(m[2]):.2f}"', body)
    off = "" if name.startswith("f_") else " translate(-100 -100)"
    return (f'<g transform="translate({x:.2f} {y:.2f}) rotate({angle:.1f}) scale({s:.5f}){off}" '
            f'stroke-width="{LINE / s:.2f}">{body}</g>')


def _facing(x, y, w, h):
    """Rotation that makes art upright for someone sitting at the nearest edge."""
    edges = {0: h - y, 180: y, 270: w - x, 90: x}
    return min(edges, key=edges.get)


def _prompt(text, x, y, w, h, angle):
    return (f'<g transform="translate({x:.2f} {y:.2f}) rotate({angle})">'
            f'<rect x="{-w/2:.2f}" y="{-h/2:.2f}" width="{w:.2f}" height="{h:.2f}" rx="1"/>'
            f'<rect x="{-w/2+.4:.2f}" y="{-h/2+.4:.2f}" width="{w-.8:.2f}" height="{h-.8:.2f}" rx=".7"/>'
            f'{_text(text, 0, -h/2 + 1.35, w - 2.4, 1.0, outline=False)}</g>')


def compose(design, width_in, height_in, family_name=None):
    portrait = height_in > width_in
    w, h = (height_in, width_in) if portrait else (width_in, height_in)
    rng = random.Random(design.get("seed", 1))
    iw, ih = w - 2 * MARGIN, h - 2 * MARGIN
    cols, rows = round(iw / CELL), round(ih / CELL)
    cw, ch = iw / cols, ih / rows
    pos = lambda c, r: (MARGIN + (c + .5) * cw, MARGIN + (r + .5) * ch)
    out, taken, boxes = [], set(), []

    # Center banner
    bc = min(cols - 2, 5)
    if (cols - bc) % 2:
        bc -= 1
    br = 2 if rows % 2 == 0 else 1
    c0, r0 = (cols - bc) // 2, (rows - br) // 2
    taken |= {(c, r) for c in range(c0, c0 + bc) for r in range(r0, r0 + br)}
    bw, bh = bc * cw - 1.2, br * ch - 1.2
    boxes.append((w / 2, h / 2, bw, bh))
    title = (design["personalized_title"].format(name=family_name) if family_name
             else design["title"])
    out.append(f'<rect x="{w/2-bw/2:.2f}" y="{h/2-bh/2:.2f}" width="{bw:.2f}" height="{bh:.2f}" rx="3"/>'
               f'<rect x="{w/2-bw/2+.7:.2f}" y="{h/2-bh/2+.7:.2f}" width="{bw-1.4:.2f}" height="{bh-1.4:.2f}" rx="2.4"/>')
    out.append(_text(title, w / 2, h / 2 - bh * .01, bw - 4, bh * .42))
    out.append(_text(design["subtitle"], w / 2, h / 2 + bh * .3, bw - 7, bh * .11, outline=False))
    n = int((bw - 4) // 4.6)
    for i in range(n):
        out.append(_place(design["fillers"][i % len(design["fillers"])],
                          w / 2 + (i - (n - 1) / 2) * 4.6, h / 2 - bh * .33, 3.2, 0))

    # Prompt boxes, second row from each long edge
    prompts = list(design["prompts"])
    starts = [1, cols - 3] if cols < 9 else [1, (cols - 2) // 2, cols - 3]
    slots = [(c, r) for c in starts for r in (rows - 2, 1)]
    for i, (c, r) in enumerate(slots):
        cells = {(c, r), (c + 1, r)}
        if cells & taken:
            continue
        taken |= cells
        x, y = pos(c, r)
        x += cw / 2
        pw, ph = 2 * cw - 1.4, ch - .8
        boxes.append((x, y, pw, ph))
        out.append(_prompt(prompts[i % len(prompts)], x, y, pw, ph, 0 if r > rows / 2 else 180))

    # Large motifs: evenly used, never the same one next to itself
    placed, used = {}, {m: 0 for m in design["motifs"]}
    for r in range(rows):
        for c in range(cols):
            if (c, r) in taken:
                continue
            near = {placed.get((c + dc, r + dr)) for dc in (-1, 0, 1) for dr in (-1, 0, 1)}
            options = [m for m in used if m not in near] or list(used)
            low = min(used[m] for m in options)
            m = rng.choice([m for m in options if used[m] == low])
            used[m] += 1
            placed[(c, r)] = m
            x, y = pos(c, r)
            out.append(_place(m, x, y, min(cw, ch) * .97, _facing(x, y, w, h) + rng.uniform(-6, 6)))

    # Small fillers in the gaps between cells, and along the hem
    for r in range(rows + 1):
        for c in range(1, cols) if r in (0, rows) else range(cols + 1):
            x = min(max(MARGIN + c * cw, MARGIN + 1.3), w - MARGIN - 1.3)
            y = min(max(MARGIN + r * ch, MARGIN + 1.3), h - MARGIN - 1.3)
            if any(abs(x - bx) < bw_ / 2 + 1.3 and abs(y - by) < bh_ / 2 + 1.3
                   for bx, by, bw_, bh_ in boxes):
                continue
            out.append(_place(rng.choice(design["fillers"]), x, y, 2.9, rng.uniform(0, 360)))

    art = (f'<g fill="#fff" stroke="#000" stroke-width="{LINE}" stroke-linejoin="round" '
           f'stroke-linecap="round">{"".join(out)}</g>')
    if portrait:
        art = f'<g transform="translate({width_in} 0) rotate(90)">{art}</g>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width_in} {height_in}" '
            f'width="{width_in}" height="{height_in}"><rect width="{width_in}" height="{height_in}" '
            f'fill="#fff"/>{art}</svg>')


def compose_runner(design, folder, family_name=None):
    """One 36-inch repeat of a paper roll: a scene facing each long side.

    Rolls repeat the same print every 36 inches. Scenes run edge to edge with no border, so
    their left and right ends must join up (`pod art --join`). "tile" is one drawing that
    already holds both sides. "scatter" fills the space between scenes (`pod scatter`).
    A design with a "title" keeps the older framed layout with a name strip down the middle.
    """
    length, width = 36.0, 30.25
    named = "title" in design
    edge, end, ph = (.6, .4, 12.9) if named else (.5, 0, (width - 1) / 2)
    pw = length - 2 * end
    out = []

    def art(name, x, y, w, h, fit):
        text = (Path(folder) / f"{name}.svg").read_text()
        box = re.search(r'viewBox="0 0 (\d+) (\d+)"', text)
        body = text[text.index(">") + 1:text.rindex("</svg>")]
        return (f'<svg x="{x}" y="{y}" width="{w}" height="{h}" viewBox="0 0 {box[1]} {box[2]}" '
                f'stroke="none" preserveAspectRatio="{fit}">{body}</svg>')

    if "tile" in design:
        out.append(art(design["tile"], 0, 0, length, width, "none"))
    for i, name in enumerate(design.get("scenes", [])):
        panel = art(name, end, width - edge - ph, pw, ph, "xMidYMax slice")
        if named:
            panel += (f'<rect x="{end}" y="{width - edge - ph}" width="{pw}" height="{ph}" fill="none" '
                      f'stroke="#000" stroke-width="{LINE}"/>')
        out.append(panel if i == 0 else f'<g transform="rotate(180 {length/2} {width/2})">{panel}</g>')
    for name, x, y, size, angle in design.get("scatter", []):
        for shift in (-length, 0, length):  # an item on the join appears at both ends
            if -size < x + shift < length + size:
                out.append(_place(name, x + shift, y, size, angle))
    if family_name and not named:
        raise ValueError("This design has no name strip")
    if named:
        title = (design["personalized_title"].format(name=family_name) if family_name else design["title"])
        lane = _text(title, length / 4, width / 2, 14, 2.0)
        out.append(lane + f'<g transform="rotate(180 {length/2} {width/2})">{lane}</g>')
        fill = design["fillers"]
        out.append(_place(fill[0], length / 2, width / 2, 2.0, 0))
        for x in (0, length):  # half on each end, so it joins up where the print repeats
            out.append(_place(fill[1], x, width / 2, 2.0, 90))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {length}" width="{width}" '
            f'height="{length}"><rect width="{width}" height="{length}" fill="#fff"/>'
            f'<g transform="translate({width} 0) rotate(90)" stroke-width="{LINE}" fill="#fff" stroke="#000" '
            f'stroke-linejoin="round" stroke-linecap="round">{"".join(out)}</g></svg>')


def render(svg, path, width_px, height_px):
    import resvg_py
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    # resvg rounds the SVG's own size to whole units, so 30.25 in would lose its last quarter inch.
    # Stating the size in pixels avoids that.
    svg = re.sub(r'(<svg [^>]*?) width="[^"]*" height="[^"]*"',
                 rf'\1 width="{width_px}" height="{height_px}"', svg, count=1)
    data = bytes(resvg_py.svg_to_bytes(svg_string=svg, width=width_px, height=height_px,
                                       font_files=[str(FONT)], skip_system_fonts=True))
    img = Image.open(io.BytesIO(data)).convert("L")
    if img.size != (width_px, height_px):
        img = img.resize((width_px, height_px), Image.LANCZOS)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # 16 grays keep the edges smooth and the upload small
    # with white staying exactly white: any tint would print as a gray background.
    small = img.point([(v + 8) // 17 for v in range(256)])
    out = Image.new("P", img.size)
    out.putpalette([i * 17 for i in range(16) for _ in range(3)])
    out.paste(small)
    out.save(path, optimize=True, bits=4, dpi=(150, 150))
    return path
