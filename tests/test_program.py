import hashlib
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import exe  # noqa: E402
import install  # noqa: E402


def tiny_pe():
    """One section, headers of 0x200 bytes."""
    d = bytearray(0x400)
    struct.pack_into('<I', d, 0x3c, 0x40)
    struct.pack_into('<4sHH', d, 0x40, b'PE\0\0', 0x8664, 1)
    struct.pack_into('<H', d, 0x40 + 20, 0x70)
    struct.pack_into('<I', d, 0x40 + 24 + 60, 0x200)
    struct.pack_into('<8s4I', d, 0x40 + 24 + 0x70, b'.text', 0x200, 0x1000, 0x200, 0x200)
    return bytes(d)


class ProgramTest(unittest.TestCase):
    def test_new_sections(self):
        image = exe.Image(tiny_pe())
        image.add_sections([(b'.a', 0x2000, 0x1000, b'abc', 0x60000020), (b'.b', 0x3000, 0x5000, b'', 0xc0000080)])
        self.assertEqual(image.count, 3)
        self.assertEqual(image.read(0x2000, 3), b'abc')
        self.assertEqual(len(image.data), 0x600)
        self.assertEqual(struct.unpack_from('<I', image.data, image.pe + 24 + 56)[0], 0x8000)

    def test_no_room_for_headers(self):
        image = exe.Image(tiny_pe())
        with self.assertRaises(ValueError):
            image.add_sections([(b'.x', 0x2000 + 0x1000 * i, 0x1000, b'', 0) for i in range(9)])

    def test_unknown_program_is_refused(self):
        for name in exe.EDITIONS:
            with self.assertRaises(ValueError):
                exe.patch(tiny_pe(), [], name)

    def test_code_fits_and_labels_are_inside(self):
        patches = json.loads((ROOT / 'src/patch.json').read_text(encoding='utf-8'))
        self.assertEqual(set(patches), set(exe.EDITIONS))
        for name, edition in exe.EDITIONS.items():
            with self.subTest(name):
                patch = patches[name]
                size = len(patch['code']) // 2
                self.assertLess(size, edition.data - edition.code)
                self.assertEqual({label for _, label in exe.FONT_HOOKS.values()} | {'load_package'}, set(patch['labels']))
                for rva in patch['labels'].values():
                    self.assertTrue(edition.code <= rva < edition.code + size)

    def test_program_table(self):
        rows = exe.load_program_table(ROOT / 'locales/zh-CN/program.tsv')
        known = set(exe.LEA) | set(exe.POINTERS)
        self.assertEqual(known, {r['id'] for r in rows if not r['id'].startswith('credits')})
        for row in rows:
            self.assertNotIn(None, row.values())
            self.assertNotIn('。', row['target'])


class InstallTest(unittest.TestCase):
    def test_install_and_restore(self):
        for name, edition in exe.EDITIONS.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                game, dist = Path(tmp) / 'game', Path(tmp) / 'dist'
                game.mkdir()
                dist.mkdir()
                (game / edition.program).write_bytes(b'original')
                (dist / edition.program).write_bytes(b'patched')
                (dist / install.PACKAGE).write_bytes(b'package')
                original = hashlib.sha256(b'original').hexdigest()
                for _ in range(2):  # installing again must keep the backup
                    install.install(game, dist, edition, original)
                self.assertEqual((game / edition.program).read_bytes(), b'patched')
                self.assertEqual((game / edition.kept).read_bytes(), b'original')
                install.restore(game, edition, original)
                self.assertEqual([p.name for p in game.iterdir()], [edition.program])
                self.assertEqual((game / edition.program).read_bytes(), b'original')

    def test_unknown_program_is_left_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            game, edition = Path(tmp), exe.EDITIONS['gog']
            (game / edition.program).write_bytes(b'other')
            with self.assertRaises(SystemExit):
                install.install(game, game, edition, '0' * 64)
            self.assertEqual((game / edition.program).read_bytes(), b'other')


if __name__ == '__main__':
    unittest.main()
