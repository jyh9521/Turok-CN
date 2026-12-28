import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import catalog  # noqa: E402
import fonts  # noqa: E402

LOC = '// text\r\na_1\t= "One"   \r\nb_2 = "Press $key$\\nto jump\\nnow"\r\n\r\nb_2 <ps4 ps5> = "Pad $(joy_2)"\r\n'


def table(**targets):
    src = catalog.parse_loc(LOC)
    ids = {'a': 'a_1', 'b': 'b_2', 'p': 'b_2 <ps4 ps5>'}
    return {ids[k]: dict(id=ids[k], role='other', source_sha256=catalog.sha(src[ids[k]]), target=v)
            for k, v in targets.items()}


GOOD = dict(a='一', b='按$key$\\n跳跃', p='按 $(joy_2)')


class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.src = catalog.parse_loc(LOC)

    def test_round_trip_is_exact(self):
        self.assertEqual(catalog.translate_loc(LOC, {k: {'target': v} for k, v in self.src.items()}), LOC)

    def test_good_table(self):
        self.assertEqual(catalog.check(self.src, table(**GOOD)), [])
        self.assertIn('a_1\t= "一"   \r\n', catalog.translate_loc(LOC, table(**GOOD)))

    def test_problems_are_found(self):
        cases = {'missing': dict(p=None), 'placeholders': dict(p='按键'), 'line breaks': dict(b='按$key$跳跃'),
                 'quote': dict(a='一"'), 'full stop': dict(a='保存成功。'), 'dash': dict(a='一——')}
        for word, change in cases.items():
            with self.subTest(word):
                t = table(**{k: v for k, v in {**GOOD, **change}.items() if v})
                self.assertIn(word, '\n'.join(catalog.check(self.src, t)))

    def test_changed_source(self):
        t = table(**GOOD)
        t['a_1']['source_sha256'] = '0' * 64
        self.assertIn('source text changed', catalog.check(self.src, t)[0])

    def test_kfont(self):
        text = 'texture "x"\nscale 3.0\nunicode\n\nmapchar {\n  65 0 1 22 14 -2 \t// A\n}\n'
        self.assertEqual(fonts.parse_kfont(text), (3.0, {65: (0, 1, 22, 14, -2)}))


if __name__ == '__main__':
    unittest.main()
