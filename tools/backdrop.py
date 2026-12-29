"""Draw the installer's backdrop and icon. Everything is generated, no picture of the game is used."""
import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1920, 1200


def noise(rng, width, height, across, down):
    """Smooth noise with cells of the given size, 0 to 1."""
    grid = rng.random((max(2, height // down + 2), max(2, width // across + 2)))
    image = Image.fromarray((grid * 255).astype('uint8')).resize((width, height), Image.BICUBIC)
    return np.asarray(image, 'f4') / 255


def sky(rng):
    """Purple storm: bands get thinner towards the horizon."""
    cloud = np.zeros((H, W), 'f4')
    for across, down, share in ((900, 90, .45), (420, 34, .3), (160, 14, .17), (60, 6, .08)):
        cloud += share * noise(rng, W, H, across, down)
    y = np.linspace(0, 1, H)[:, None]
    light = np.clip((cloud - .4) * 3.2, 0, 1) ** 1.4 * np.clip(1.25 - y * 1.5, 0, 1)
    low, high = np.array([24, 3, 38], 'f4'), np.array([186, 22, 214], 'f4')
    out = low * (1.1 - .5 * y[..., None]) + light[..., None] * (high - low)
    return Image.fromarray(np.clip(out, 0, 255).astype('uint8'))


def ridge(image, rnd, base, rough, color):
    points, y = [], base
    for x in range(0, W + 24, 24):
        y += rnd.uniform(-rough, rough) + (base - y) * .12
        points.append((x, y))
    draw = ImageDraw.Draw(image)
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        for k in range(14):
            shade = (1.25 - k * .07) * (1 + max(-.12, min(.12, (y1 - y0) / 120)))
            step = (H - base) / 14
            draw.polygon([(x0, y0 + k * step), (x1, y1 + k * step), (x1, H), (x0, H)],
                         fill=tuple(int(min(255, c * shade)) for c in color))


def leaf(draw, rnd, x, y, angle, length, width, droop, color, veins=9):
    """A broad leaf made of shaded facets along a bent spine."""
    steps, spine = (64, []) if width > 60 else (22, [])
    a = angle
    for i in range(steps + 1):
        spine.append((x, y, a))
        x += math.cos(a) * length / steps
        y += math.sin(a) * length / steps
        a += droop / steps * (math.cos(a) if abs(math.cos(a)) > .15 else rnd.choice((-.15, .15)))
    count = 23 if width > 60 else 7
    lanes = [-1 + 2 * k / count for k in range(count + 1)]
    light = []
    for k in range(count):
        at = -1 + (2 * k + 1) / count  # lit side, bright rib, shaded side
        light.append(1.5 if abs(at) < 1 / count else .5 + .45 * (1 + at) if at < 0 else .66 - .28 * at)

    def point(i, lane):
        px, py, pa = spine[i]
        t = i / steps
        half = width / 2 * math.sin(math.pi * min(1, t * .93 + .07) ** .8) ** .8 if t < 1 else 0
        return px - math.sin(pa) * half * lane, py + math.cos(pa) * half * lane

    for i in range(steps):
        for k in range(len(lanes) - 1):
            wave = 1 + .22 * math.sin((i / steps * veins + abs(lanes[k]) * 1.1) * 2 * math.pi)
            tip = .55 + .6 * i / steps
            c = tuple(int(min(255, v * light[k] * wave * tip)) for v in color)
            draw.polygon([point(i, lanes[k]), point(i + 1, lanes[k]), point(i + 1, lanes[k + 1]), point(i, lanes[k + 1])], fill=c)


def frond(draw, rnd, x, y, angle, length, color, droop=1.0):
    """A fern: narrow leaflets on both sides of a bent stem."""
    a, steps = angle, 30
    for i in range(steps):
        nx, ny = x + math.cos(a) * length / steps, y + math.sin(a) * length / steps
        draw.line([(x, y), (nx, ny)], fill=tuple(int(c * .6) for c in color), width=5)
        size = length * .3 * math.sin(math.pi * (.12 + .88 * i / steps)) + 8
        for side in (-1, 1):
            leaf(draw, rnd, nx, ny, a + side * 1.05, size, size * .24, .5, tuple(c * (.95 if side < 0 else .7) for c in color), 2)
        x, y = nx, ny
        a += droop / steps * math.cos(a)


def plant(image, rnd, x, y, size, color, count):
    draw = ImageDraw.Draw(image)
    order = sorted(range(count), key=lambda i: -abs(i - (count - 1) / 2))
    for i in order:
        a = -math.pi / 2 + (i - (count - 1) / 2) * (2.3 / count) + rnd.uniform(-.1, .1)
        tone = rnd.uniform(.7, 1.1)
        leaf(draw, rnd, x + rnd.uniform(-20, 20), y, a, size * rnd.uniform(.8, 1.1), size * .27, rnd.uniform(.5, 1.0),
             tuple(c * tone for c in color))


def vines(image, rnd, left, right, color):
    draw = ImageDraw.Draw(image)
    for _ in range(26):
        x = rnd.uniform(left, right)
        edge = min(x, W - x) / 420
        length = rnd.uniform(160, 620) * max(.15, 1 - edge)
        y, tone = -30, rnd.uniform(.55, 1.05)
        while y < length:
            for side in (0, 1):
                leaf(draw, rnd, x, y, math.pi / 2 + rnd.uniform(-.9, .9), rnd.uniform(60, 110), rnd.uniform(24, 40), .3,
                     tuple(c * tone for c in color), 3)
            y += rnd.uniform(26, 46)
            x += rnd.uniform(-7, 7)


def backdrop():
    rng, rnd = np.random.default_rng(1997), random.Random(1997)
    image = sky(rng)
    ridge(image, rnd, 650, 15, (40, 28, 54))
    ridge(image, rnd, 790, 12, (22, 30, 24))
    dim, mid, near = (30, 74, 30), (44, 112, 38), (66, 158, 44)
    vines(image, rnd, -20, 330, mid)
    vines(image, rnd, W - 330, W + 20, mid)
    for x, y, size, n in ((60, 1000, 430, 7), (1840, 980, 430, 7), (560, 1230, 400, 7), (1380, 1230, 400, 7)):
        plant(image, rnd, x, y, size, dim, n)
    draw = ImageDraw.Draw(image)
    for x, y, a, size in ((-20, 760, -.7, 460), (W + 20, 740, math.pi + .7, 460), (-30, 960, -.35, 420), (W + 30, 940, math.pi + .35, 420)):
        frond(draw, rnd, x, y, a, size, mid, 1.3 if a > -1 and a < 1 else 1.3)
    for x, y, size, n in ((230, 1260, 600, 8), (1690, 1270, 600, 8), (960, 1330, 330, 8)):
        plant(image, rnd, x, y, size, near, n)

    pixels = np.asarray(image, 'f4')
    grain = noise(rng, W, H, 5, 5)[..., None]
    pixels = pixels * (.86 + .28 * grain)
    y, x = np.mgrid[0:H, 0:W]
    glow = np.exp(-(((x - W / 2) / 760) ** 2 + ((y - 230) / 250) ** 2))[..., None]
    edge = np.clip(1.18 - (((x - W / 2) / W) ** 2 + ((y - H / 2) / H) ** 2) * 1.5, .35, 1)[..., None]
    pixels = pixels * edge + glow * np.array([58, 6, 74], 'f4')
    floor = np.clip((y - (H - 110)) / 110, 0, 1)[..., None] * .72
    return Image.fromarray(np.clip(pixels * (1 - floor), 0, 255).astype('uint8'))


def icon(font):
    """The character 恐 in the title's green, on the purple sky inside a sight."""
    size = 1024
    ground = backdrop().crop((610, 0, 1310, 700)).resize((size, size), Image.LANCZOS).filter(ImageFilter.GaussianBlur(3))
    disc = Image.new('L', (size, size))
    ImageDraw.Draw(disc).ellipse((24, 24, size - 24, size - 24), fill=255)
    out = Image.new('RGBA', (size, size))
    out.paste(ground, (0, 0), disc)
    draw = ImageDraw.Draw(out)
    draw.ellipse((24, 24, size - 24, size - 24), outline=(12, 8, 14, 255), width=54)
    draw.ellipse((66, 66, size - 66, size - 66), outline=(240, 240, 240, 255), width=14)
    for box in ((size / 2 - 9, 24, size / 2 + 9, 150), (size / 2 - 9, size - 150, size / 2 + 9, size - 24),
                (24, size / 2 - 9, 150, size / 2 + 9), (size - 150, size / 2 - 9, size - 24, size / 2 + 9)):
        draw.rectangle(box, fill=(240, 240, 240, 255))
    face = ImageFont.truetype(str(font), 700)
    where = dict(xy=(size / 2, size / 2), text='恐', font=face, anchor='mm')
    draw.text(**where, fill=(10, 10, 8, 255), stroke_width=58, stroke_fill=(10, 10, 8, 255))
    shape = Image.new('L', (size, size))
    ImageDraw.Draw(shape).text(**where, fill=255, stroke_width=8)
    ramp = np.linspace(0, 1, size)[:, None, None]
    ramp = np.clip((ramp - .2) / .6, 0, 1)
    colour = np.array([44, 128, 34]) * (1 - ramp) + np.array([206, 236, 0]) * ramp
    out.paste(Image.fromarray(np.broadcast_to(colour, (size, size, 3)).astype('uint8')), (0, 0), shape)
    return out
