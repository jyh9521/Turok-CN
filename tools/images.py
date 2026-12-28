"""Redraw the pictures that contain English words. Every function takes the original pictures."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HUD = 'gfx/hud/'
LOGO = 'textures/special/turok_logo2.png'
WORDS = {
    'h_pause': ['暂停'], 'h_options': ['选项'], 'h_gameover': ['游戏', '结束'],
    'h_bar_air': '氧气', 'h_bar_boss': '首领', 'logo': '恐龙猎人',
    'tex0210': '弹药', 'tex0215': '霰弹', 'tex0247': '霰弹', 'tex0217': '榴弹',
    'lift': ['升降机', '通道'], 'sector': '区域',
}
HEAVY = ('NotoSansSC-VF.ttf', 900)
SIGN = ('ZCOOLQingKeHuangYou-Regular.ttf', None)
BRUSH = ('MaShanZheng-Regular.ttf', None)
ZOOM = 4  # wall and box textures are enlarged so that the characters stay readable


def tga(name):
    return f'{HUD}{name}.tga'


def tex(number):
    return f'textures/tex{number}_00.png'


SOURCES = ([tga(n) for n in ('h_pause', 'h_options', 'h_gameover', 'h_bar_air', 'h_bar_boss')] + [LOGO]
           + [tex(n) for n in ('0210', '0215', '0217', '0247', '0459', '0460', '0462', '0463')])


def blur(array, radius):
    """Gaussian blur of a 2D float array in 0..1."""
    image = Image.fromarray(np.asarray(array, np.float32), 'F')
    # PIL blurs 'F' images through resize only, so do it with a separable kernel
    n = max(1, int(radius * 3))
    k = np.exp(-0.5 * (np.arange(-n, n + 1) / radius) ** 2)
    k /= k.sum()
    a = np.pad(np.asarray(image), n, mode='edge')
    a = np.apply_along_axis(np.convolve, 0, a, k, 'valid')
    return np.apply_along_axis(np.convolve, 1, a, k, 'valid')


def shift(array, dy, dx):
    out = np.zeros_like(array)
    h, w = array.shape[:2]
    out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = \
        array[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
    return out


def mix(a, b, t):
    t = np.asarray(t, np.float32)
    return a * (1 - t[..., None]) + b * t[..., None]


def word(folder, font, text, width, height, gap=0.0):
    """Mask of a word stretched to fill width x height."""
    name, weight = font
    face = ImageFont.truetype(str(folder / name), max(64, round(height * 1.1)))
    if weight:
        face.set_variation_by_axes([weight])
    parts = []
    for char in text:
        box = face.getbbox(char)
        part = Image.new('L', (box[2] - box[0], box[3] - box[1]), 0)
        ImageDraw.Draw(part).text((-box[0], -box[1]), char, font=face, fill=255)
        parts.append(part)
    space = round(width * gap)
    each = (width - space * (len(parts) - 1)) / len(parts)
    out = Image.new('L', (width, height), 0)
    for i, part in enumerate(parts):
        out.paste(part.resize((round(each), height), Image.LANCZOS), (round(i * (each + space)), 0))
    return np.asarray(out, np.float32) / 255


def noise(rng, shape, radius):
    n = blur(rng.random(shape), radius)
    return (n - n.mean()) / n.std()


def average(rgba, factor):
    h, w = rgba.shape[0] // factor, rgba.shape[1] // factor
    a = rgba[..., 3:] / 255
    pre = np.dstack([rgba[..., :3] * a, rgba[..., 3:]])
    pre = pre.reshape(h, factor, w, factor, 4).mean((1, 3))
    pre[..., :3] *= 255 / np.maximum(pre[..., 3:], 1)
    return pre


def to_image(array, mode='RGBA'):
    return Image.fromarray(np.clip(array, 0, 255).round().astype('uint8'), mode)


def cracked_stone(folder, lines, size, seed):
    """Small grey stone letters: lit from the right, dark sides at the bottom, hard edges."""
    ss = 8
    w, h = size
    rng = np.random.default_rng(seed)
    face = np.zeros((h * ss, w * ss), np.float32)
    row = h // len(lines)
    chars = max(map(len, lines))
    tall = row - 4
    wide = min(w - 4, round(tall * 1.65 * chars))
    for i, text in enumerate(lines):
        m = word(folder, HEAVY, text, wide * ss, tall * ss, 0.045)
        top, left = (i * row + 1) * ss, (w - wide) // 2 * ss
        face[top:top + m.shape[0], left:left + m.shape[1]] = m
    face = (blur(face, 3) > 0.42).astype(np.float32)
    side = face.copy()
    for d in range(1, 2 * ss + 1):
        side = np.maximum(side, shift(face, d, 0))
    rim = (blur(side, 4) > 0.06).astype(np.float32)
    soft = blur(face, 7)
    gy, gx = np.gradient(soft)
    light = np.clip((-gx * 0.9 + gy * 0.6) * 34, -1, 1)
    warp = noise(rng, face.shape, 30)
    ys, xs = np.mgrid[0:face.shape[0], 0:face.shape[1]]
    veins = np.abs(np.sin((ys * 0.8 + xs * 0.28) / (ss * 2.6) + warp * 1.5))
    crack = np.clip(1 - veins * 3.4, 0, 1) * (noise(rng, face.shape, 22) > -0.1)
    tone = 116 + 78 * np.clip(light, 0, 1) + 62 * np.clip(light, -1, 0) + 8 * noise(rng, face.shape, 4) + 9 * warp
    tone -= 62 * blur(crack, 2)
    rgb = tone[..., None] * np.array([1.0, 0.975, 0.985])
    dark = np.array([22., 21., 27.])
    rgb = np.where(face[..., None] > 0, rgb, dark)
    out = average(np.dstack([rgb, rim * 255]), ss)
    out[..., 3] = np.where(out[..., 3] > 110, 255, 0)
    out[out[..., 3] == 0] = 0
    return to_image(out)


def lean(mask, top):
    """Make the upper edge narrower, as if the word leaned back."""
    h, w = mask.shape
    pad = (1 - top) / 2 * w
    # solve for the map from the output trapezoid to the source rectangle
    src = [(0, 0), (w, 0), (w, h), (0, h)]
    dst = [(pad, 0), (w - pad, 0), (w, h), (0, h)]
    rows = []
    for (x, y), (u, v) in zip(dst, src):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
    k = np.linalg.solve(np.array(rows, float), np.array(src, float).ravel())
    image = Image.fromarray((mask * 255).astype('uint8'))
    return np.asarray(image.transform((w, h), Image.PERSPECTIVE, tuple(k), Image.BICUBIC), np.float32) / 255


def rock(rng, shape):
    """Rough stone in the colours of the bar."""
    height = 1.6 * np.abs(noise(rng, shape, 9)) + 0.9 * noise(rng, shape, 5) + 0.35 * noise(rng, shape, 2)
    gy, gx = np.gradient(height)
    light = np.clip(gy * 1.5 + gx * 0.7, -1.4, 1.4)
    rust = np.clip(noise(rng, shape, 7) * 0.5 - 0.1, 0, 0.7)
    grey = np.array([104., 101., 105.]) * (1 + 0.34 * light)[..., None]
    return mix(grey, grey * np.array([1.12, 0.93, 0.76]), rust) + noise(rng, shape, 0.8)[..., None] * 2


def bare_bar(air):
    """The upper part of the air bar with the word removed and the mound behind it rebuilt."""
    out = air.copy()
    h, w = air.shape[:2]
    rng = np.random.default_rng(5)
    ss = 4

    def area(points):
        big = Image.new('L', (w * ss, h * ss), 0)
        ImageDraw.Draw(big).polygon([(x * ss, y * ss) for x, y in points], fill=255)
        return np.asarray(big.resize((w, h), Image.BOX), np.float32) / 255

    # everything the word and its sides cover; the slopes outside it are untouched
    letters = area([(262, 85), (264, 64), (300, 26), (326, 0), (474, 0), (482, 24), (508, 62), (510, 85)])
    hill = area([(255, 85), (262, 66), (296, 25), (318, 22), (345, 24), (372, 20), (404, 22), (431, 19), (462, 22),
                 (484, 28), (508, 58), (516, 85)])
    ys = np.arange(h, dtype=np.float32)[:, None]
    stone = np.zeros_like(out[..., :3])
    stone[:86] = rock(rng, (86, w))
    stone *= (0.5 + 0.5 * np.clip(blur(hill, 4) * 2 - 1, 0, 1))[..., None]
    stone *= (1 - 0.45 * np.clip((ys - 55) / 28, 0, 1))[..., None]
    soft = np.clip(blur(letters, 2) * 1.6 - 0.3, 0, 1)
    soft = np.maximum(soft, letters > 0.02)
    keep = np.where(letters > 0.02, 0, air[..., 3] / 255)
    alpha = np.maximum(keep, hill * soft)
    rgb = np.where(((air[..., 3] < 200) & (hill > 0))[..., None], stone, mix(air[..., :3], stone, soft))
    out[:85, :, :3], out[:85, :, 3] = rgb[:85], alpha[:85] * 255
    return out


def raised_word(folder, base, text, left, right, bottom, height, seed):
    """Light stone letters that lean back and stand on the mound."""
    ss = 4
    depth = 9
    h, w = bottom + depth + 4, right - left
    rng = np.random.default_rng(seed)
    m = lean(word(folder, HEAVY, text, w * ss, height * ss, 0.05), 0.8)
    face = np.zeros((h * ss, w * ss), np.float32)
    top = (bottom - height) * ss
    face[top:top + m.shape[0]] = m
    face = np.clip((blur(face, 3.5) - 0.38) / 0.16, 0, 1)
    solid = face.copy()
    for d in range(1, depth * ss + 1):
        solid = np.maximum(solid, shift(face, d, 0))
    ys = np.arange(h * ss, dtype=np.float32)[:, None] / (h * ss)
    soft = blur(face, 6)
    gy, gx = np.gradient(soft)
    light = np.clip((gy * 0.9 + gx * 0.5) * 20, -1, 1)
    speck, stain = noise(rng, face.shape, 1.5), noise(rng, face.shape, 16)
    front = np.array([170., 167., 175.]) + (speck * 2.5 + stain * 4 + 24 * light)[..., None] - (18 * ys)[..., None]
    edge = np.clip(1.25 - soft, 0, 1) * np.clip(stain * 0.9 + 0.1, 0, 1)
    front = mix(front, np.array([138., 113., 92.]) + speck[..., None] * 4, np.clip(edge * 1.3, 0, 0.75))
    under = np.array([74., 68., 68.]) + (speck * 5 + stain * 4)[..., None]
    rgb = mix(under, front, face)
    word_px = average(np.dstack([rgb, solid * 255]), ss)
    shade = np.zeros(base.shape[:2], np.float32)
    shade[:h, left:right] = word_px[..., 3] / 255
    shade = np.clip(blur(shift(shade, 3, 2), 3.5) * 1.05, 0, 0.8)
    out = base.copy()
    out[:86, :, :3] = (out[..., :3] * (1 - shade[..., None]))[:86]
    a = word_px[..., 3:] / 255
    old = out[:h, left:right, 3:] / 255
    new = a + old * (1 - a)
    out[:h, left:right, :3] = (word_px[..., :3] * a + out[:h, left:right, :3] * old * (1 - a)) / np.maximum(new, 1e-4)
    out[:h, left:right, 3:] = new * 255
    return out


def bars(src, folder):
    air = np.asarray(src[tga('h_bar_air')].convert('RGBA'), np.float32)
    boss = np.asarray(src[tga('h_bar_boss')].convert('RGBA'), np.float32)
    clean = bare_bar(air)
    new_air = raised_word(folder, clean, WORDS['h_bar_air'], 260, 512, 74, 73, 1)
    # the boss bar has the same upper edge, seven rows lower
    base = boss.copy()
    base[:7, 190:575] = 0
    base[7:92, 190:575] = clean[:85, 190:575]
    new_boss = raised_word(folder, base, WORDS['h_bar_boss'], 254, 518, 81, 80, 2)
    # the word must not hang over the black field of the bar
    new_air[86:] = air[86:]
    new_boss[93:] = boss[93:]
    return {tga('h_bar_air'): to_image(new_air), tga('h_bar_boss'): to_image(new_boss)}


def logo(image, folder):
    """Put the Chinese title where the 1997 logo carried its subtitle."""
    ss = 2
    a = np.asarray(image.convert('RGBA'), np.float32)
    h, w = 112, 900
    rng = np.random.default_rng(3)
    m = np.zeros((h * ss, w * ss), np.float32)
    each = 180
    for i, char in enumerate(WORDS['logo']):
        x = round((w - each) / 3 * i) * ss
        m[4 * ss:-6 * ss, x:x + each * ss] = word(folder, BRUSH, char, each * ss, (h - 10) * ss)
    m = np.clip((blur(m, 1.6) + noise(rng, m.shape, 3) * 0.05 - 0.42) / 0.18, 0, 1)
    black = np.clip(blur(m, 3) * 6, 0, 1)
    for d in range(1, 5 * ss):
        black = np.maximum(black, shift(m, d, d))
    px = average(np.dstack([np.repeat(m[..., None] * 255, 3, 2), black * 255]), ss)
    top, left = image.height - h, 720
    out = a.copy()
    part = out[top:, left:left + w]
    new, old = px[..., 3:] / 255, part[..., 3:] / 255
    alpha = new + old * (1 - new)
    part[..., :3] = (px[..., :3] * new + part[..., :3] * old * (1 - new)) / np.maximum(alpha, 1e-4)
    part[..., 3:] = alpha * 255
    return to_image(out)


def fill(rgb, hole, rounds=400):
    """Close a hole from its surroundings, then give it the grain of the picture."""
    out = rgb.copy()
    out[hole] = rgb[~hole].mean(0)
    for _ in range(rounds):
        p = np.pad(out, ((1, 1), (1, 1), (0, 0)), mode='edge')
        out[hole] = ((p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 4)[hole]
    return out


def grain(rgb, hole, donor, rng):
    d = rgb[donor]
    d = d - np.stack([blur(d[..., i], 1.5) for i in range(3)], -1)
    ys, xs = np.nonzero(hole)
    oy, ox = rng.integers(0, 50, 2)
    rgb[hole] += d[(ys + oy) % d.shape[0], (xs + ox) % d.shape[1]]
    return rgb


def grow(mask, n=1):
    for _ in range(n):
        p = np.pad(mask, 1)
        mask = p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
    return mask


def enlarge(rgb):
    h, w = rgb.shape[:2]
    return np.asarray(to_image(rgb, 'RGB').resize((w * ZOOM, h * ZOOM), Image.BICUBIC), np.float32)


def stamp(rgb, folder, text, box, colour, shadow=None, font=SIGN, gap=0.06, offset=(1.0, 1.0)):
    """Write a word into box (x0, y0, x1, y1), given in original pixels."""
    x0, y0, x1, y1 = (round(v * ZOOM) for v in box)
    m = np.zeros(rgb.shape[:2], np.float32)
    m[y0:y1, x0:x1] = word(folder, font, text, x1 - x0, y1 - y0, gap)
    m = blur(m, 0.7)
    if shadow is not None:
        dy, dx = (round(v * ZOOM) for v in offset)
        s = np.maximum(blur(shift(m, dy, dx), 1), np.clip(blur(m, 1.6) * 1.4, 0, 1) * 0.8)
        rgb = mix(rgb, np.array(shadow, np.float32), s)
    colour = np.asarray(colour, np.float32)
    return mix(rgb, colour, m)


def finish(rgb):
    return to_image(np.dstack([rgb, np.full(rgb.shape[:2], 255.)]))


def boxes(src, folder):
    out = {}
    rng = np.random.default_rng(4)
    px = lambda n: np.asarray(src[tex(n)].convert('RGB'), np.float32)
    inside = lambda a, x0, y0, x1, y1: np.pad(np.ones((y1 - y0, x1 - x0), bool),
                                              ((y0, a.shape[0] - y1), (x0, a.shape[1] - x1)))
    a = px('0210')
    hole = grow((a.max(-1) < 48) & inside(a, 9, 6, 56, 23)) & inside(a, 8, 6, 57, 24)
    a = fill(a, hole)
    out[tex('0210')] = finish(stamp(enlarge(a), folder, WORDS['tex0210'], (15, 6.5, 49, 23.5), (8, 9, 11), gap=0.1))

    a = px('0217')
    hole = grow((a.max(-1) < 30) & inside(a, 8, 7, 59, 18)) & inside(a, 7, 6, 60, 18)
    a = fill(a, hole)
    out[tex('0217')] = finish(stamp(enlarge(a), folder, WORDS['tex0217'], (18, 4.5, 46, 18), (9, 7, 9), gap=0.12))

    for number, top, low in (('0215', 4, 18), ('0247', 5, 19)):
        a = px(number)
        above, below = a[2:top - 1].mean(0), a[low]
        for y in range(top - 1, low):
            t = (y - top + 1) / (low - top + 1)
            a[y, 1:63] = (above * (1 - t) + below * t)[1:63]
        a = enlarge(a)
        out[tex(number)] = finish(stamp(a, folder, WORDS['tex' + number], (15, top - 1.5, 49, low - 0.5),
                                        (250, 250, 250), (0, 0, 0), HEAVY, 0.07))

    def pair(left, right):
        return np.concatenate([px(left), px(right)], 1)

    def split(a, left, right):
        half = a.shape[1] // 2
        out[tex(left)], out[tex(right)] = finish(a[:, :half]), finish(a[:, half:])

    a = pair('0460', '0459')
    bright = (a[..., 0] - a[..., 2] > 34) & (a[..., 0] > 95)
    letters = inside(a, 13, 2, 56, 18) | inside(a, 16, 18, 49, 33)
    letters[9, 53:] = False
    hole = grow(bright & letters, 2) & (inside(a, 12, 2, 53, 34) | inside(a, 53, 2, 56, 9))
    a = grain(fill(a, hole), hole, np.s_[34:42, 4:60], rng)
    ys = np.linspace(0, 1, 64 * ZOOM)[:, None, None]
    ink = np.array([196., 152., 112.]) * (1.02 - 0.35 * ys)
    a = stamp(enlarge(a), folder, WORDS['lift'][0], (14.5, 2.5, 49.5, 18.5), ink, (18, 15, 15), gap=0.05)
    a = stamp(a, folder, WORDS['lift'][1], (18.5, 21, 45.5, 33), ink, (18, 15, 15), gap=0.12)
    split(a, '0460', '0459')

    a = pair('0463', '0462')
    hole = inside(a, 7, 5, 56, 21)
    a[5:21, 7:56] = np.array([25., 22., 20.])
    a = grain(a, hole, np.s_[26:40, 8:56], rng)
    ink = np.array([118., 82., 50.])
    a = stamp(enlarge(a), folder, WORDS['sector'], (17, 5.5, 46, 20.5), ink, (10, 9, 9), gap=0.12)
    split(a, '0463', '0462')
    return out


def build(src, folder):
    """src: {name: picture}. Returns {name: new picture}."""
    out = {}
    for i, name in enumerate(('h_pause', 'h_options', 'h_gameover')):
        out[tga(name)] = cracked_stone(folder, WORDS[name], src[tga(name)].size, 10 + i)
    out.update(bars(src, folder))
    out[LOGO] = logo(src[LOGO], folder)
    out.update(boxes(src, folder))
    return out
