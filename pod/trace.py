"""Turn an AI-generated line drawing (PNG) into clean black vector lines.

A 4K image is only about 70 dots per inch across a 60-inch table. Tracing makes the
lines sharp at any size and removes gray smudges that would print as dots.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path


def join_ends(gray):
    """Tilt a scene very slightly so its ground line leaves at the height it enters."""
    from PIL import Image

    def ground(x):
        rows = [y for y in range(gray.height * 6 // 10, gray.height) if gray.getpixel((x, y)) < 128]
        if not rows or rows[-1] - rows[0] > gray.height * .03:
            raise ValueError("Each end of the drawing must have exactly one line crossing it: the ground")
        return (rows[0] + rows[-1]) / 2

    w, h = gray.size
    inset = 6  # generated lines can stop a few pixels short of the edge
    gray = gray.crop((inset, 0, w - inset, h)).resize((w, h), Image.LANCZOS)
    left, right = ground(1), ground(w - 2)
    slope = (right - left) / w
    if abs(slope) > .04:
        raise ValueError("The ground line's two ends are too far apart to join; redraw the scene")
    return gray.transform((w, h), Image.AFFINE, (1, 0, 0, slope, 1, -slope * w / 2), Image.BICUBIC, fillcolor=255)


def trace(src, dst, threshold=128, speck=12, join=False):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    if not shutil.which("potrace"):
        raise ValueError("Install the potrace program first: apt-get install -y potrace (or brew install potrace)")
    gray = Image.open(src).convert("L")
    if join:
        gray = join_ends(gray)
    hist, total = gray.histogram(), gray.width * gray.height
    with tempfile.TemporaryDirectory() as tmp:
        bitmap = Path(tmp) / "ink.pbm"
        gray.point(lambda v: 0 if v < threshold else 255).convert("1").save(bitmap)
        subprocess.run(["potrace", "-s", "-t", str(speck), "-o", str(dst), str(bitmap)], check=True)
    # Potrace's header uses point units and has no background; replace it with plain ones
    w, h = gray.size
    text = Path(dst).read_text()
    body = text[text.index("<g "):]
    Path(dst).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" '
                         f'height="{h}"><rect width="{w}" height="{h}" fill="#fff"/>\n{body}')
    return {"size": gray.size, "ink": sum(hist[:threshold]) / total, "gray": sum(hist[60:200]) / total}
