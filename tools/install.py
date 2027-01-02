"""Copy the built files into the game folder, or put the original program back."""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

from exe import EDITIONS

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = 'TurokCN.kpf'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install(game, dist, edition, original):
    live, kept = game / edition.program, game / edition.kept
    if digest(live) == original:
        shutil.copy2(live, kept)
    if not kept.exists() or digest(kept) != original:
        raise SystemExit(f'{live} is not the supported original and has no backup, nothing was replaced')
    shutil.copyfile(dist / PACKAGE, game / PACKAGE)
    shutil.copyfile(dist / edition.program, live)
    for name in (PACKAGE, edition.program):
        if digest(game / name) != digest(dist / name):
            raise SystemExit(f'{name} was not copied correctly')
    return [PACKAGE, edition.program]


def restore(game, edition, original):
    live, kept, done = game / edition.program, game / edition.kept, []
    if kept.exists():
        if digest(kept) != original:
            raise SystemExit(f'{kept} is damaged, verify the game files in Steam or GOG GALAXY')
        shutil.copy2(kept, live)
        kept.unlink()
        done.append(edition.program)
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
    name = next((n for n, e in EDITIONS.items() if (args.game / e.program).exists()), None)
    if not name or not (args.game / 'game.kpf').exists():
        raise SystemExit('game.kpf or the program was not found, check the game folder')
    original = json.loads((ROOT / 'docs/inputs.json').read_text(encoding='utf-8'))['programs'][name]['sha256']
    edition = EDITIONS[name]
    done = restore(args.game, edition, original) if args.restore else install(args.game, args.dist, edition, original)
    print('\n'.join(done) or 'nothing to do')


if __name__ == '__main__':
    sys.exit(main())
