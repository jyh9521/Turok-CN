"""Assemble src/glyphs.asm with NASM and write src/patch.json. Only needed after changing the assembly."""
import argparse
import json
import struct
import subprocess
import tempfile
from pathlib import Path

from exe import EDITIONS

ROOT = Path(__file__).resolve().parent.parent
NAMES = ['glyph_parse', 'glyph_draw', 'glyph_width', 'glyph_height', 'load_package']


def assemble(nasm, edition):
    values = dict(NEW_CODE=edition.code, NEW_DATA=edition.data, FONT=edition.font, PACKAGES=edition.packages, FILES=edition.files)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / 'glyphs.bin'
        subprocess.run([str(nasm), '-f', 'bin', *(f'-D{k}=({v})' for k, v in values.items()), '-o', str(out), str(ROOT / 'src/glyphs.asm')], check=True)
        blob = out.read_bytes()
    size = 8 * len(NAMES)
    labels = [v - 0x140000000 for v in struct.unpack(f'<{len(NAMES)}Q', blob[-size:])]
    return {'labels': dict(zip(NAMES, labels)), 'code': blob[:-size].hex()}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--nasm', default='nasm', help='path of nasm.exe')
    args = ap.parse_args()
    result = {name: assemble(args.nasm, edition) for name, edition in EDITIONS.items()}
    (ROOT / 'src/patch.json').write_text(json.dumps(result, indent=1) + '\n', encoding='utf-8', newline='\n')
    for name, part in result.items():
        print(name, part['labels'], len(part['code']) // 2, 'bytes')


if __name__ == '__main__':
    main()
