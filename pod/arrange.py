"""Lay out two generated scenes and a sheet of small drawings as one seamless roll picture.

One scene faces each long side. The small drawings fill the middle, turned toward the nearer
side. The result repeats every 36 inches with nothing cut at the join.
"""
import random

LENGTH, WIDTH = 36.0, 30.25  # inches in one repeat


def _ink(path):
    import numpy as np
    from PIL import Image
    return np.array(Image.open(path).convert("L")) < 128


def ground_row(ink):
    """Height of the ground line at the left and right end of a scene.

    Drawings hold other flat edges, so take the lowest pair that sits level on both sides.
    """
    import numpy as np
    from scipy import ndimage as nd
    n, half = ink.shape[1] // 60, ink.shape[0] // 2
    ends = [np.where(e[half:].all(1))[0] for e in (ink[:, 8:20], ink[:, -20:-8])]
    if all(len(e) for e in ends):  # the line already reaches both ends
        return tuple(int(e[-1]) + half for e in ends)
    sides = []
    for part in (ink[half:, :6 * n], ink[half:, ::-1][:, :6 * n]):
        near = nd.maximum_filter1d(part.astype("uint8"), 7, axis=0)  # allow for a slightly uneven line
        best = np.max([near[:, x:x + n].mean(1) for x in range(0, 5 * n, n // 3)], 0)
        labels, count = nd.label(best > .95)
        sides.append([int(box[0].stop) - 4 + half for box in nd.find_objects(labels)])
    pairs = [(abs(l - r), l, r) for l in sides[0] for r in sides[1]]
    if not pairs:
        raise ValueError("No ground line found near an end of the scene")
    level = min(pairs)[0]
    return max((p for p in pairs if p[0] <= level + 6), key=lambda p: p[1] + p[2])[1:]


def scene(path, ground=None):
    """Make a scene's ground line run edge to edge and leave at the height it enters."""
    import numpy as np
    from PIL import Image
    ink = _ink(path)
    h, w = ink.shape
    left, right = ground or ground_row(ink)
    if abs(left - right) > .04 * w:
        raise ValueError("The ground line's ends are too far apart to join; redraw the scene")
    for flip, y in ((False, left), (True, right)):
        side = ink[:, ::-1] if flip else ink  # a view, so changes land in the scene
        reach = np.where(side[y - 6:y + 1, :w // 4].any(0))[0]
        start = int(reach[0]) + 14
        band = side[y - 40:y + 8, start:start + 8].mean(1) > .5
        thick = max(4, min(20, int(band[-20:].sum())))
        side[y - thick + 1:y + 1, :start] = True
    gray = Image.fromarray(np.where(ink, 0, 255).astype("uint8"))
    slope = (right - left) / w
    gray = gray.transform((w, h), Image.AFFINE, (1, 0, 0, slope, 1, -slope * w / 2), Image.BICUBIC, fillcolor=255)
    ink = np.array(gray) < 128
    rows = np.where(ink.any(1))[0]
    return ink[rows[0]:rows[-1] + 1], (left + right) // 2 - int(rows[0])


def pieces(path, cols=4, rows=3):
    """Cut a sheet of separate small drawings into one image each."""
    import numpy as np
    from scipy import ndimage as nd
    ink = _ink(path)
    ys, xs = np.where(ink)
    top, left, high, wide = ys.min(), xs.min(), np.ptp(ys) + 1, np.ptp(xs) + 1
    labels, n = nd.label(ink, np.ones((3, 3)))
    cell = np.zeros(n + 1, int)
    for i, box in enumerate(nd.find_objects(labels), 1):
        y, x = (box[0].start + box[0].stop) / 2 - top, (box[1].start + box[1].stop) / 2 - left
        cell[i] = 1 + min(int(y * rows / high), rows - 1) * cols + min(int(x * cols / wide), cols - 1)
    owner = cell[labels]
    out = []
    for k in range(1, rows * cols + 1):
        m = owner == k
        if m.any():
            y, x = np.where(m)
            out.append(m[y.min():y.max() + 1, x.min():x.max() + 1])
    return out


def arrange(a, b, sheet, dst, seed=1, sizes=(4.8, 4.2, 3.6, 3.0, 2.5), gap=.45, skip=(), grounds=(None, None)):
    import numpy as np
    from PIL import Image
    from scipy import ndimage as nd
    rng = random.Random(seed)
    (sa, ga), (sb, gb) = scene(a, grounds[0]), scene(b, grounds[1])
    w = sa.shape[1]
    ppi = w / LENGTH
    h, edge = round(WIDTH * ppi), round(.6 * ppi)
    if sa.shape[0] + sb.shape[0] + 2 * edge > h:
        raise ValueError("The two scenes overlap; redraw one with a shorter arrangement")
    tile = np.zeros((h, w), bool)
    tile[h - edge - sa.shape[0]:h - edge] |= sa
    # shift the far scene half a repeat so both scenes don't pause in the same place
    tile[edge:edge + sb.shape[0]] |= np.roll(sb[::-1, ::-1], w // 2, 1)

    k = 16  # look for free space on a smaller copy
    sh, sw = h // k, w // k
    busy = tile[:sh * k, :sw * k].reshape(sh, k, sw, k).any((1, 3))
    floor = 2.2  # nothing floats down among the feet
    busy[int((h - edge - sa.shape[0] + ga - floor * ppi) / k):] = True
    busy[:int((edge + sb.shape[0] - gb + floor * ppi) / k)] = True
    art = [p for i, p in enumerate(pieces(sheet)) if i not in skip]
    used, spots, grow = [0] * len(art), [], round(gap * ppi / k)
    m = sw // 4  # look past the join
    for size in sizes:
        misses = 0
        while misses < 240:
            wide = np.hstack([busy[:, -m:], busy, busy[:, :m]])
            room = nd.distance_transform_edt(~wide)[:, m:m + sw]
            ys, xs = np.where(room > .4 * size * ppi / k)
            if not len(ys):
                break
            hit = False
            for _ in range(60):
                misses += 1
                j = rng.randrange(len(ys))
                cy, cx = int(ys[j]), int(xs[j])
                far = lambda i: min([min(abs(cx - x), sw - abs(cx - x)) + abs(cy - y) for n, x, y in spots if n == i] or [9999])
                i = max(range(len(art)), key=lambda i: (-used[i], far(i), rng.random()))
                p = art[i]
                scale = size * ppi / max(p.shape)
                angle = rng.uniform(-16, 16) + (180 if cy < sh / 2 else 0)

                def turned(s):
                    img = Image.fromarray(np.where(p, 255, 0).astype("uint8"))
                    img = img.resize((max(1, round(p.shape[1] * s)), max(1, round(p.shape[0] * s))), Image.LANCZOS)
                    return np.array(img.rotate(angle, Image.BICUBIC, expand=True))

                small = turned(scale / k) > 20
                pad = np.pad(small, grow + 2)
                solid = nd.binary_dilation(nd.binary_fill_holes(nd.binary_dilation(pad, iterations=2)), iterations=grow)
                y0, x0 = cy - pad.shape[0] // 2, cx - pad.shape[1] // 2
                cols = np.arange(x0, x0 + pad.shape[1]) % sw
                if y0 < 0 or y0 + pad.shape[0] > sh or (busy[y0:y0 + pad.shape[0]][:, cols] & solid).any():
                    continue
                img = turned(scale) > 127
                ph, pw = img.shape
                Y, X = (y0 + grow + 2) * k, (x0 + grow + 2) * k
                tile[np.ix_(np.arange(Y, Y + ph), np.arange(X, X + pw) % w)] |= img
                fill = nd.binary_fill_holes(nd.binary_dilation(pad, iterations=2))
                busy[np.ix_(np.arange(y0, y0 + pad.shape[0]), cols)] |= fill
                used[i] += 1
                spots.append((i, cx, cy))
                hit = True
                break
            if hit:
                misses = 0
    Image.fromarray(np.where(tile, 0, 255).astype("uint8")).save(dst)
    return len(spots)
