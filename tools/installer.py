"""Build the single-file installer from the files in dist/. Needs the Visual Studio C++ build tools."""
import argparse
import hashlib
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
from fontTools import subset
from fontTools.pens.recordingPen import RecordingPen
from fontTools.svgLib.path import parse_path

import backdrop
from build import PACKAGE, digest
from exe import EDITIONS, find_program

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / 'installer'
MENU_FONT = 'ZCOOLQingKeHuangYou-Regular.ttf'
LIBRARIES = 'user32 gdi32 gdiplus shell32 shlwapi ole32 advapi32 bcrypt'.split()


def make_delta(old, new):
    """Hashes and size, then the changed ranges. Nothing of the unchanged program is included."""
    a, b = np.frombuffer(old, 'u1'), np.frombuffer(new, 'u1')
    changed = np.flatnonzero(a != b[:len(a)])
    ranges = [(int(r[0]), int(r[-1]) + 1) for r in np.split(changed, np.flatnonzero(np.diff(changed) > 8) + 1) if len(r)]
    ranges.append((len(old), len(new)))
    out = hashlib.sha256(old).digest() + hashlib.sha256(new).digest() + struct.pack('<I', len(new))
    return out + b''.join(struct.pack('<2I', s, e - s) + new[s:e] for s, e in ranges if e > s)


def make_font(path, out):
    """Keep the characters used in the window. The name table keeps the licence."""
    text = (SOURCE / 'main.cpp').read_text(encoding='utf-8')
    options = subset.Options(name_IDs=['*'], name_languages=['*'], hinting=False, notdef_outline=True)
    font = subset.load_font(str(path), options)
    worker = subset.Subsetter(options)
    worker.populate(text=''.join({c for c in text if ord(c) > 126} | set(map(chr, range(32, 127)))))
    worker.subset(font)
    subset.save_font(font, str(out), options)


def icon_curves(path):
    """The outline of a single-path SVG as cubic curves: (first, last, eight coordinates)."""
    svg = path.read_text(encoding='utf-8')
    if 'viewBox="0 0 512 512"' not in svg or svg.count('<path') != 1:
        raise SystemExit(f'{path.name}: expected one path in a 512 x 512 box')
    pen = RecordingPen()
    parse_path(re.search(r' d="([^"]+)"', svg).group(1), pen)
    out, figure = [], []
    for name, points in pen.value:
        if name == 'moveTo':
            start = here = points[0]
        elif name in ('closePath', 'endPath'):
            if here != start:
                figure.append((here, here, start, start))
            out += [(i == 0, i == len(figure) - 1, sum(map(tuple, c), ())) for i, c in enumerate(figure)]
            figure = []
        else:
            if name == 'lineTo':
                curve = (here, here, points[0], points[0])
            elif name == 'curveTo' and len(points) == 3:
                curve = (here, *points)
            else:
                raise SystemExit(f'{path.name}: {name} is not supported')
            figure.append(curve)
            here = curve[3]
    return out


def write_icons(out):
    lines = ['#pragma once', 'const float ICON_BOX = 512;', 'struct Curve {', '    bool first, last;', '    float p[8];', '};']
    for path in sorted((SOURCE / 'icons').glob('*.svg')):
        lines.append(f'const Curve ICON_{path.stem.upper()}[] = {{')
        lines += [f'    {{{int(a)}, {int(b)}, {{' + ', '.join(f'{v:.3f}f' for v in p) + '}},' for a, b, p in icon_curves(path)]
        lines.append('};')
    out.write_text('\n'.join(lines) + '\n')


def visual_studio():
    where = Path(r'C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe')
    found = subprocess.run([where, '-latest', '-products', '*', '-requires', 'Microsoft.VisualStudio.Component.VC.Tools.x86.x64',
                            '-property', 'installationPath'], capture_output=True, text=True, check=True).stdout.strip()
    if not found:
        raise SystemExit('Visual Studio C++ build tools were not found')
    return Path(found) / 'VC/Auxiliary/Build/vcvars64.bat'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--game', required=True, type=Path, nargs='+', help='the Steam and the GOG game folder')
    ap.add_argument('--fonts', required=True, type=Path, help='folder with the font files')
    ap.add_argument('--version', required=True, help='for example 1.0.0')
    ap.add_argument('--dist', type=Path, default=ROOT / 'dist')
    args = ap.parse_args()
    if not re.fullmatch(r'\d+\.\d+\.\d+', args.version):
        raise SystemExit('the version must look like 1.0.0')

    expected = json.loads((ROOT / 'docs/inputs.json').read_text(encoding='utf-8'))
    originals = {name: path.read_bytes() for name, path in map(find_program, args.game)}
    if set(originals) != set(EDITIONS):
        raise SystemExit('the installer needs the program of every edition: ' + ', '.join(EDITIONS))
    for name, old in originals.items():
        if digest(old) != expected['programs'][name]['sha256']:
            raise SystemExit('unsupported input: ' + EDITIONS[name].program)

    work = ROOT / 'build/installer'
    work.mkdir(parents=True, exist_ok=True)
    write_icons(work / 'icons.h')
    for path in SOURCE.glob('*.*'):
        (work / path.name).write_bytes(path.read_bytes())
    (work / PACKAGE).write_bytes((args.dist / PACKAGE).read_bytes())
    for name, old in originals.items():
        (work / f'{name}.delta').write_bytes(make_delta(old, (args.dist / EDITIONS[name].program).read_bytes()))
    make_font(args.fonts / MENU_FONT, work / 'menu.ttf')
    backdrop.backdrop().save(work / 'backdrop.jpg', quality=90)
    backdrop.icon(args.fonts / MENU_FONT).save(work / 'setup.ico', sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
    (work / 'version.h').write_text(f'#pragma once\n#define VERSION L"{args.version}"\n#define VERSION_TEXT "{args.version}"\n'
                                    f'#define VERSION_NUMBERS {args.version.replace(".", ",")},0\n')

    out = args.dist / f'TurokCN-Setup-{args.version}.exe'
    script = work / 'compile.cmd'
    script.write_text('\r\n'.join([
        '@echo off', f'call "{visual_studio()}" >nul || exit /b 1', 'rc /nologo setup.rc || exit /b 1',
        'cl /nologo /std:c++17 /utf-8 /W4 /O1 /MT /EHsc /GS /guard:cf /DUNICODE /D_UNICODE /D_WIN32_WINNT=0x0A00 '
        'main.cpp core.cpp setup.res /Fe:setup.exe /link /SUBSYSTEM:WINDOWS /MANIFEST:NO /guard:cf /DEPENDENTLOADFLAG:0x800 '
        + ' '.join(f'{n}.lib' for n in LIBRARIES) + ' || exit /b 1', '']), encoding='utf-8')
    subprocess.run(['cmd', '/c', str(script)], cwd=work, check=True)
    out.write_bytes((work / 'setup.exe').read_bytes())
    print(f'{out}  {out.stat().st_size} bytes  sha256 {digest(out.read_bytes())}')


if __name__ == '__main__':
    sys.exit(main())
