import io
import unittest
from collections import Counter

from support import ROBOTO, OPEN_SANS, TTFont, fake_stock_font, text_entries
from fontpatch.build import MAX_FAMILY, BuildError, _family_name, build, text_sample, text_width
from fontpatch.game import MARKER


class BuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock = fake_stock_font()
        cls.sample = text_sample(text_entries())

    def test_sample_skips_tags_and_comments(self):
        chars = self.sample[0]
        self.assertNotIn('{', chars)
        self.assertNotIn('^', chars)
        self.assertNotIn('%', chars)
        self.assertNotIn('/', chars)
        self.assertIn('É', chars)

    def test_fit_makes_text_as_wide_as_stock(self):
        r = build(self.stock, ROBOTO, {'wght': 500}, 'fit', self.sample)
        stock_w, _ = text_width(TTFont(io.BytesIO(self.stock)), self.sample)
        new_w, _ = text_width(TTFont(io.BytesIO(r.data)), self.sample, kerning=False)
        self.assertAlmostEqual(new_w / stock_w, 1.0, delta=0.002)
        self.assertGreater(r.scale, 1.0)   # a condensed face grows to fill the same width

    def test_fixed_scale(self):
        r = build(self.stock, ROBOTO, {}, 1.05, self.sample)
        self.assertAlmostEqual(r.scale, 1.05, delta=0.001)

    def test_vertical_metrics_match_stock_in_ems(self):
        r = build(self.stock, ROBOTO, {'wght': 500}, 'fit', self.sample)
        new, stock = TTFont(io.BytesIO(r.data)), TTFont(io.BytesIO(self.stock))
        for table, attrs in (('hhea', ('ascent', 'descent', 'lineGap')),
                             ('OS/2', ('usWinAscent', 'usWinDescent', 'sTypoAscender', 'sTypoDescender'))):
            for a in attrs:
                self.assertAlmostEqual(getattr(new[table], a) / new['head'].unitsPerEm,
                                       getattr(stock[table], a) / stock['head'].unitsPerEm, delta=0.001, msg=a)

    def test_static_renamed_and_marked(self):
        r = build(self.stock, OPEN_SANS, {'wdth': 87.5}, 'fit', self.sample)
        font = TTFont(io.BytesIO(r.data))
        self.assertNotIn('fvar', font)
        self.assertNotIn('gvar', font)
        self.assertEqual(font['name'].getDebugName(1), 'Open Sans SemiCondensed TQ')
        self.assertEqual(font['name'].getDebugName(2), 'Regular')
        self.assertIn(MARKER, font['name'].getDebugName(5))
        self.assertIsNone(font['name'].getDebugName(16))

    def test_bad_axis(self):
        with self.assertRaises(BuildError):
            build(self.stock, ROBOTO, {'wdth': 80}, 'fit', self.sample)

    def test_scale_out_of_range(self):
        with self.assertRaises(BuildError):
            build(self.stock, ROBOTO, {}, 3.0, self.sample)

    def test_reports_missing_characters(self):
        stock_cmap = TTFont(io.BytesIO(self.stock)).getBestCmap()
        roboto_cmap = TTFont(ROBOTO).getBestCmap()
        lacking = chr(min(c for c in stock_cmap if c > 0x20 and c not in roboto_cmap))
        sample = (self.sample[0] + Counter({lacking: 3, 'Z': 1}), self.sample[1])
        r = build(self.stock, ROBOTO, {}, 'fit', sample)
        self.assertEqual(set(r.missing), {lacking})

    def test_long_family_name_is_shortened(self):
        r = build(self.stock, OPEN_SANS, {'wdth': 87.5, 'wght': 500}, 'fit', self.sample)
        self.assertEqual(TTFont(io.BytesIO(r.data))['name'].getDebugName(1), 'Open Sans SemiCond Medium TQ')

    def test_family_name_fits_windows_limit(self):
        self.assertEqual(_family_name('Open Sans', 'SemiCondensed'), 'Open Sans SemiCondensed TQ')
        self.assertEqual(_family_name('Roboto Condensed', 'Medium'), 'Roboto Condensed Medium TQ')
        self.assertEqual(_family_name('Open Sans', 'SemiCondensed ExtraBold'), 'Open Sans SemiCond ExtraBold TQ')
        self.assertEqual(_family_name('Noto Sans Mono', 'SemiCondensed Medium'), 'Noto Sans Mono SemiCond Med TQ')
        self.assertEqual(len(_family_name('Open Sans', 'SemiCondensed ExtraBold')), MAX_FAMILY)
        with self.assertRaises(BuildError):
            _family_name('A Family Name Far Too Long For GDI', '')


if __name__ == '__main__':
    unittest.main()
