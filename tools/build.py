"""Build TurokCN.kpf and the patched program from installed copies of the game (Steam, GOG or both)."""
import argparse
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

from PIL import Image

import catalog
import exe
import fonts
import images
from settings import FONTS

ROOT = Path(__file__).resolve().parent.parent
LOC = 'localization/loc_english.txt'
PACKAGE = 'TurokCN.kpf'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(image, name):
    out = io.BytesIO()
    if name.endswith('.tga'):
        image.save(out, 'TGA', orientation=-1)  # bottom-up and uncompressed, like the originals
    else:
        image.save(out, 'PNG')
    return out.getvalue()


def write_kpf(path, files):
    """The engine only reads stored (uncompressed) entries. Fixed dates keep builds identical."""
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_STORED) as z:
        for name in sorted(files):
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), files[name])


def characters(table, program):
    text = {c for r in table.values() for c in r['target'].replace('\\n', '')}
    text |= {c for r in program for c in r['target']}
    return text | set(map(chr, range(33, 127)))


def verify(path, files, table, chars):
    with zipfile.ZipFile(path) as z:
        if z.testzip() or sorted(z.namelist()) != sorted(files):
            raise SystemExit('package check failed')
        if any(i.compress_type != zipfile.ZIP_STORED for i in z.infolist()):
            raise SystemExit('package has compressed entries')
        loc = catalog.parse_loc(z.read(LOC).decode('utf-8'))
        if loc != {k: r['target'] for k, r in table.items()}:
            raise SystemExit('translated text does not read back')
        for name, spec in FONTS.items():
            _, glyphs = fonts.parse_kfont(z.read(f'fonts/{name}.kfont').decode('ascii'))
            sheet = Image.open(io.BytesIO(z.read(f'fonts/{spec["name"]}.png')))
            for code, (x, y, w, h, _) in glyphs.items():
                if x + w > sheet.width or y + h > sheet.height:
                    raise SystemExit(f'{name}: glyph {code} is outside the atlas')
            missing = {c for c in chars if ord(c) not in glyphs}
            if missing:
                raise SystemExit(f'{name}: missing glyphs {"".join(sorted(missing))}')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--game', required=True, type=Path, nargs='+', help='game folder, or one for each edition')
    ap.add_argument('--fonts', required=True, type=Path, help='folder with the font files')
    ap.add_argument('--out', type=Path, default=ROOT / 'dist')
    args = ap.parse_args()

    expected = json.loads((ROOT / 'docs/inputs.json').read_text(encoding='utf-8'))
    with zipfile.ZipFile(args.game[0] / 'game.kpf') as z:
        source = {name: z.read(name) for name in expected['kpf_entries']}
    programs = {name: path.read_bytes() for name, path in map(exe.find_program, args.game)}
    wrong = [n for n, data in source.items() if digest(data) != expected['kpf_entries'][n]]
    wrong += [n for n, h in expected['fonts'].items() if digest((args.fonts / n).read_bytes()) != h]
    wrong += [exe.EDITIONS[n].program for n, data in programs.items() if digest(data) != expected['programs'][n]['sha256']]
    if wrong:
        raise SystemExit('unsupported input: ' + ', '.join(wrong))

    text = source[LOC].decode('utf-8')
    table = catalog.load_table(ROOT / 'locales/zh-CN/strings.tsv')
    problems = catalog.check(catalog.parse_loc(text), table)
    if problems:
        raise SystemExit('\n'.join(problems))
    rows = exe.load_program_table(ROOT / 'locales/zh-CN/program.tsv')

    files = {LOC: catalog.translate_loc(text, table).encode('utf-8')}
    chars = characters(table, rows)
    for name, spec in FONTS.items():
        kfont, sheet, _ = fonts.build(source[f'fonts/{name}.kfont'].decode('cp1252', 'replace'),
                                      Image.open(io.BytesIO(source[spec['source']])),
                                      chars, spec, args.fonts / spec['file'])
        files[f'fonts/{name}.kfont'] = kfont.encode('ascii')
        files[f'fonts/{spec["name"]}.png'] = encode(sheet, 'png')
    pictures = {n: Image.open(io.BytesIO(source[n])) for n in images.SOURCES}
    for name, picture in images.build(pictures, args.fonts).items():
        files[name] = encode(picture, name)

    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / PACKAGE
    write_kpf(target, files)
    verify(target, files, table, chars)
    outputs = [target]
    for name, data in programs.items():
        outputs.append(args.out / exe.EDITIONS[name].program)
        outputs[-1].write_bytes(exe.patch(data, rows, name))
    for path in outputs:
        print(f'{path}  {path.stat().st_size} bytes  sha256 {digest(path.read_bytes())}')


if __name__ == '__main__':
    sys.exit(main())
