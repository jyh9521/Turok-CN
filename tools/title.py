"""Draw the title 恐龙猎人 in the style of the TUROK logo: cut shapes, green ramp, yellow, black and white rims."""
import numpy as np
from PIL import Image, ImageDraw
from shapely import affinity, transform
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

SCOPE = (1388, 363.5)  # the sight in the original picture. An arrow of the title scene hits its centre
RIM, BLACK, WHITE = 4.5, 36, 5
DARK, LIGHT = (36, 95, 26), (156, 199, 1)
YELLOW, INK = (238, 251, 14), (9, 8, 6)
CORNERS = dict(join_style='mitre', mitre_limit=2.1)


def shape(*numbers):
    return Polygon(list(zip(numbers[::2], numbers[1::2]))).buffer(0)


# strokes in a box of about 100 x 100
GLYPHS = {
    '恐': [shape(-10, 8.7, 50, 1, 46, 15, 3, 20), shape(17, 14, 31, 13, 31, 46, 17, 48),
          shape(-3, 47, 45, 38, 43, 50, 1, 60), shape(53, 2, 94, 2, 94, 15, 66, 15, 66, 38, 58, 60, 41, 60, 53, 36),
          shape(81, 8, 94, 2, 94, 42, 97, 42, 98, 32, 106, 28, 104, 56, 87, 56, 81, 50), shape(68, 20, 76.5, 18, 79.5, 35, 71, 40),
          shape(7, 67, 20, 65, 11, 97, -8, 104), shape(25, 67, 38, 65, 38, 87, 63, 87, 66, 77, 77, 74, 74, 100, 30, 100, 25, 94),
          shape(46, 67, 56, 64, 64, 76, 54, 80), shape(79, 66, 91, 62, 108, 92, 94, 98)],
    '龙': [shape(-6, 29, 104, 20, 99, 34, -1, 43), shape(32, 0, 48, -3, 46, 38, 38, 64, 16, 96, -14, 108, 20, 64, 31, 36),
          shape(66, 0, 79, -4, 93, 12, 81, 18), shape(53, 34, 67, 33, 67, 82, 71, 86, 85, 86, 88, 71, 102, 67, 99, 100, 60, 100, 53, 92),
          shape(82, 42, 96, 50, 70, 76, 34, 92, 40, 78, 64, 64)],
}
# x, y, width, height of the characters
CELLS = {'恐': (102, 88, 372, 530), '龙': (556, 88, 376, 530)}
# 猎 is drawn in place: the sight is its 日, with the cross line as the stroke in the middle
HUNT = [affinity.affine_transform(unary_union([
            shape(27, -4, 41, 1, 24, 20, 2, 33, -4, 25, 14, 13),
            shape(6, 4, 18, 3, 34, 28, 39, 46, 39, 90, 31, 100, 14, 100, 18, 87, 26, 86, 26, 48, 20, 28),
            shape(24, 42, 30, 52, 18, 69, 0, 82, -5, 71, 12, 60)]), [4.15, 0, 0, 5.75, 1014, 84]),
        shape(1200, 88, 1592, 76, 1580, 118, 1200, 124), shape(1272, 50, 1334, 48, 1334, 166, 1272, 166),
        shape(1442, 46, 1504, 44, 1504, 166, 1442, 166), shape(1190, 150, 1606, 142, 1594, 184, 1190, 188)]
MAN = [shape(1700, 80, 1804, 72, 1798, 250, 1772, 400, 1716, 545, 1596, 668, 1642, 500, 1692, 360, 1704, 240),
       shape(1768, 200, 1806, 310, 1858, 420, 1968, 602, 1848, 622, 1784, 520, 1738, 420)]
RING = 166       # outer radius of the round 日
STROKE = 24
POST = 40        # what is left of the middle stroke on each side, like the posts of a sight
VIEW = 219       # radius of the sight with its white ring in the original picture


def parts(area):
    return list(area.geoms) if hasattr(area, 'geoms') else [area]


def mask(area, size, ss=4):
    image = Image.new('L', (size[0] * ss, size[1] * ss))
    draw = ImageDraw.Draw(image)
    for part in parts(area):
        if not part.is_empty:
            draw.polygon([(x * ss, y * ss) for x, y in part.exterior.coords], fill=255)
            for hole in part.interiors:
                draw.polygon([(x * ss, y * ss) for x, y in hole.coords], fill=0)
    return np.asarray(image.resize(size, Image.BOX), 'f4')[..., None] / 255


def title(image, bend=.14):
    """The letters become characters. The dinosaur moves from the O into 猎."""
    source = image.convert('RGBA')
    size = w, h = source.size
    letters = []
    for char, (x, y, cw, ch) in CELLS.items():
        g = affinity.affine_transform(unary_union(GLYPHS[char]), [cw / 100, 0, 0, ch / 100, x, y]).segmentize(20)
        # taller towards both ends, like the T and the K
        letters.append(transform(g, lambda p: np.column_stack(
            [p[:, 0], SCOPE[1] + (p[:, 1] - SCOPE[1]) * (1 - bend / 2 + bend * ((p[:, 0] - w * .5) / (w * .5)) ** 2)])))
    disc, view = (Point(SCOPE).buffer(r, 128) for r in (RING, RING - STROKE))
    x, y = SCOPE
    posts = [shape(x + s * RING * .95, y - 13, x + s * RING * .95, y + 13, x + s * (RING - STROKE - POST), y + 5,
                   x + s * (RING - STROKE - POST), y - 5) for s in (-1, 1)]
    letters = unary_union([unary_union(letters + HUNT + MAN + [disc]).difference(view)] + posts)
    black = letters.union(view).buffer(BLACK, **CORNERS).buffer(26, **CORNERS).buffer(-26, **CORNERS)
    black = unary_union([Polygon(p.exterior, [r for r in p.interiors if Polygon(r).area > 60000]) for p in parts(black)])
    white = black.buffer(WHITE, **CORNERS)

    ramp = np.interp(np.arange(h), [270, 370, 450, 540], [0, .38, .84, 1])[:, None, None]
    ramp = np.array(DARK) * (1 - ramp) + np.array(LIGHT) * ramp
    colour = np.full((h, w, 3), 255, 'f4')
    for area, paint in ((black, INK), (letters, YELLOW), (letters.buffer(-RIM, **CORNERS), ramp)):
        m = mask(area, size)
        colour = colour * (1 - m) + np.array(paint) * m
    zoom, (cx, cy) = (RING - STROKE - 1) / VIEW, SCOPE
    moved = source.convert('RGB').transform(size, Image.AFFINE, (1 / zoom, 0, cx - cx / zoom, 0, 1 / zoom, cy - cy / zoom),
                                            Image.BICUBIC)
    m = mask(view.difference(letters), size)
    colour = colour * (1 - m) + np.asarray(moved, 'f4') * m
    out = np.dstack([colour, mask(white, size) * 255])
    return Image.fromarray(np.clip(out + .5, 0, 255).astype('uint8'), 'RGBA')
