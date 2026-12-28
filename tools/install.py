"""Copy the built files into the game folder, or put the original program back."""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = 'TurokCN.kpf'
PROGRAM = 'sobek_Shipping_Steam_x64.exe'
KEPT = 'sobek_Shipping_Steam_x64.original.exe'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install(game, dist, original):
    live, kept = game / PROGRAM, game / KEPT
    if digest(live) == original:
        shutil.copy2(live, kept)
    if not kept.exists() or digest(kept) != original:
        raise SystemExit(f'{live} is not the supported original and has no backup, nothing was replaced')
    shutil.copyfile(dist / PACKAGE, game / PACKAGE)
    shutil.copyfile(dist / PROGRAM, live)
    for name in (PACKAGE, PROGRAM):
        if digest(game / name) != digest(dist / name):
            raise SystemExit(f'{name} was not copied correctly')
    return [PACKAGE, PROGRAM]


def restore(game, original):
    live, kept, done = game / PROGRAM, game / KEPT, []
    if kept.exists():
        if digest(kept) != original:
            raise SystemExit(f'{kept} is damaged, use "verify integrity of game files" in Steam')
        shutil.copy2(kept, live)
        kept.unlink()
        done.append(PROGRAM)
    if (game / PACKAGE).exists():
        (game / PACKAGE).unlink()
        done.append(PACKAGE)
    return done


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--game', required=True, type=Path, help='game folder')
    ap.add_argument('--dist', type=Path, default=ROOT / 'dist')
    ap.add_argument('--restore', action='store_true', help='remove the translation')
    args = ap.parse_args()
    if not (args.game / 'game.kpf').exists() or not (args.game / PROGRAM).exists():
        raise SystemExit('game.kpf or the program was not found, check the game folder')
    original = json.loads((ROOT / 'docs/inputs.json').read_text(encoding='utf-8'))['program']
    done = restore(args.game, original) if args.restore else install(args.game, args.dist, original)
    print('\n'.join(done) or 'nothing to do')


if __name__ == '__main__':
    sys.exit(main())
