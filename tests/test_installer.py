import hashlib
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import installer


def apply(old, delta):
    """The same steps as Delta::Apply in installer/core.cpp."""
    size, at = struct.unpack_from('<I', delta, 64)[0], 68
    out = bytearray(old.ljust(size, b'\0'))
    while at < len(delta):
        where, length = struct.unpack_from('<2I', delta, at)
        out[where:where + length] = delta[at + 8:at + 8 + length]
        at += 8 + length
    return bytes(out)


class DeltaTest(unittest.TestCase):
    def test_round_trip(self):
        old = bytes(range(256)) * 40
        new = bytearray(old + b'added section')
        new[0] ^= 1
        new[500:504] = b'text'
        new[506] ^= 1
        new[len(old) - 1] ^= 1
        delta = installer.make_delta(old, bytes(new))
        self.assertEqual(apply(old, delta), bytes(new))
        self.assertEqual(delta[:64], hashlib.sha256(old).digest() + hashlib.sha256(new).digest())

    def test_only_changes_are_stored(self):
        old = b'secret' * 1000
        delta = installer.make_delta(old, b'S' + old[1:] + b'end')
        self.assertLess(len(delta), 110)
        self.assertNotIn(b'secret', delta)


if __name__ == '__main__':
    unittest.main()
