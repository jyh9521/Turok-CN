"""Add Chinese glyphs to the menu font and the small font of the game.

The original glyphs keep their pixels. Chinese glyphs are drawn in the same style
and packed into the free part of a larger atlas.
"""
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROW = re.compile(r'^\s*(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(-?\d+)')
GAP = 2
NARROW = '，。：、；'
BRACKETS = '！（）《》'


def parse_kfont(text):
    scale = float(re.search(r'(?m)^scale\s+([\d.]+)', text)[1])
    glyphs = {}
    for line in text[text.index('mapchar'):].splitlines():
        m = ROW.match(line)
        if m:
            code, *box = map(int, m.groups())
            glyphs[code] = tuple(box)
    return scale, glyphs


def mask(face, char, width, height, centre=True):
    """Draw one character with the em box centred; Latin characters use their own advance."""
    image = Image.new('L', (width, height), 0)
    em = face.size
    y = (height - em) / 2 + 0.88 * em
    x = (width - face.getlength(char)) / 2 if centre else 0
    ImageDraw.Draw(image).text((x, y), char, font=face, fill=255, anchor='ls')
    return image


def shrink(array, factor):
    h, w = array.shape[0] // factor, array.shape[1] // factor
    return array.reshape(h, factor, w, factor).mean((1, 3))


def carved(face, char, width, height, spec):
    """White strokes that darken towards a thin black rim, with rounded corners."""
    ss = 4
    big = face.font_variant(size=face.size * ss)
    shape = mask(big, char, width * ss, height * ss)
    if spec['round']:
        shape = shape.filter(ImageFilter.GaussianBlur(spec['round'] * ss)).point(lambda v: 255 if v > 118 else 0)
    core = np.asarray(shape, np.float32) / 255
    rim = np.asarray(shape.filter(ImageFilter.MaxFilter(2 * round(spec['rim'] * ss) + 1)), np.float32) / 255
    soft = np.asarray(shape.filter(ImageFilter.GaussianBlur(spec['soft'] * ss)), np.float32) / 255
    # 0.5 on a straight edge, close to 1 inside a wide stroke
    tone = np.clip((soft - spec['dark']) / (spec['light'] - spec['dark']), 0, 1) ** 0.8 * core
    alpha = shrink(rim, ss)
    light = shrink(tone * rim, ss) / np.maximum(alpha, 1e-4)
    return Image.merge('LA', [Image.fromarray((np.clip(a, 0, 1) * 255).round().astype('uint8'))
                              for a in (light, alpha)])


def flat(face, char, width, height, spec):
    alpha = mask(face, char, width, height)
    out = Image.new('RGBA', alpha.size, spec['color'] + (0,))
    out.putalpha(alpha)
    return out


def trim(image, char, spec):
    """Punctuation takes less room than a full character."""
    if char in NARROW:
        share = 0.5
    elif char in BRACKETS or ord(char) < 0x100:
        share = 0.62
    else:
        return image
    box = image.getchannel('A').getbbox()
    width = max(round(image.width * share), box[2] - box[0] + 4)
    left = min(max(0, (box[0] + box[2] - width) // 2), image.width - width)
    return image.crop((left, 0, left + width, image.height))


def build(kfont_text, atlas, chars, spec, face_path):
    scale, old = parse_kfont(kfont_text)
    zoom = spec['zoom']
    face = ImageFont.truetype(str(face_path), spec['em'])
    if spec.get('weight'):
        face.set_variation_by_axes([spec['weight']])
    mode = 'LA' if spec['style'] == 'carved' else 'RGBA'
    draw = {'carved': carved, 'flat': flat}[spec['style']]
    atlas = atlas.convert(mode)
    if zoom != 1:
        atlas = atlas.resize((atlas.width * zoom, atlas.height * zoom), Image.BICUBIC)
    rows = {c: tuple(v * zoom for v in box) for c, box in old.items()}
    for new, code in spec['alias'].items():
        rows[new] = rows[code]
    if spec.get('space'):  # the original gap is as wide as a letter, too wide next to Chinese
        x, y, w, h, off = rows[32]
        rows[32] = (x, y, spec['space'], h, off)

    images = {c: trim(draw(face, c, spec['width'], spec['height'], spec), c, spec)
              for c in sorted(chars) if ord(c) not in rows and c != ' '}
    side = spec['atlas']
    sheet = Image.new(mode, (side, 8192))
    sheet.paste(atlas, (0, 0))
    x, y = atlas.width + GAP, 0
    for char, image in images.items():
        if x + image.width + GAP > side:
            y += spec['height'] + GAP
            x = atlas.width + GAP if y < atlas.height else 0
        sheet.paste(image, (x, y))
        rows[ord(char)] = (x, y, image.width, image.height, spec['offset'])
        x += image.width + GAP
    tall = max(atlas.height, y + spec['height'])
    sheet = sheet.crop((0, 0, side, -(-tall // 256) * 256))

    name = spec['name']
    head = ['filter linear', f'texture "fonts/{name}.png"', f'scale {scale * zoom:.1f}', 'unicode']
    body = [f'    {c} {x} {y} {w} {h} {o}' for c, (x, y, w, h, o) in sorted(rows.items())]
    return '\r\n'.join(head + ['', 'mapchar', '{'] + body + ['}', '']), sheet, rows
