import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from support import fake_stock_font, text_entries, text_entries_ru
from fontpatch import cli, game
from fontpatch.arc import Archive, Entry


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.game = self.tmp / 'Titan Quest - Anniversary Edition'
        (self.game / 'Resources').mkdir(parents=True)
        (self.game / 'Text').mkdir()
        (self.game / 'TQ.exe').write_bytes(b'')
        (self.game / 'TQ_22072022_2.10.21415.build').write_bytes(b'')
        (self.game / 'goggame-1196955511.info').write_text('{}')
        arial = fake_stock_font('Arial')
        self.stock = Archive([Entry.from_data('albertus mt.fnt', fake_stock_font('Albertus MT'), (1, 2)),
                              Entry.from_data('arial.fnt', arial, (1, 2)),
                              Entry.from_data('arial_russian.fnt', arial, (1, 2))]).serialize()
        self.arc = self.game / 'Resources' / 'Fonts.arc'
        self.arc.write_bytes(self.stock)
        for lang, entries in (('EN', text_entries()), ('RU', text_entries_ru())):
            (self.game / 'Text' / f'Text_{lang}.arc').write_bytes(
                Archive([Entry.from_data(n, b, (1, 2)) for n, b in entries.items()]).serialize())
        self.root = self.tmp / 'patch'
        (self.root).mkdir()
        (self.root / 'fonts.json').write_text(json.dumps(
            {'font': str(Path(__file__).resolve().parents[1] / 'fonts' / 'RobotoCondensed[wght].ttf'),
             'variations': {'wght': 500}, 'scale': 'fit'}))
        self._root, self._config = cli.ROOT, cli.CONFIG
        cli.ROOT, cli.CONFIG = self.root, self.root / 'fonts.json'

    def tearDown(self):
        cli.ROOT, cli.CONFIG = self._root, self._config
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main([*args, '--game-dir', str(self.game)])
        return rc, out.getvalue(), err.getvalue()

    def installed(self):
        return Archive.parse(self.arc.read_bytes())

    def test_apply_replaces_only_arial(self):
        rc, out, err = self.run_cli('apply')
        self.assertEqual(rc, 0, err)
        arc, stock = self.installed(), Archive.parse(self.stock)
        for name in ('arial.fnt', 'arial_russian.fnt'):
            self.assertTrue(game.is_patch_font(arc.find(name).data()), name)
        self.assertEqual(arc.find('albertus mt.fnt').parts, stock.find('albertus mt.fnt').parts)
        self.assertIn('patched with', self.run_cli('status')[1])

    def test_apply_twice_is_a_no_op(self):
        self.run_cli('apply')
        before = self.arc.read_bytes()
        rc, out, _ = self.run_cli('apply')
        self.assertEqual(rc, 0)
        self.assertIn('already applied', out)
        self.assertEqual(self.arc.read_bytes(), before)

    def test_restore_is_byte_identical(self):
        self.run_cli('apply')
        rc, out, err = self.run_cli('restore')
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.arc.read_bytes(), self.stock)
        self.assertIn('already stock', self.run_cli('restore')[1])

    def test_switching_fonts_goes_through_stock(self):
        self.run_cli('apply')
        rc, _, err = self.run_cli('apply', '--scale', '1.05')
        self.assertEqual(rc, 0, err)
        self.run_cli('restore')
        self.assertEqual(self.arc.read_bytes(), self.stock)

    def test_refuses_patched_archive_without_cache(self):
        self.run_cli('apply')
        shutil.rmtree(self.root / 'cache')
        rc, _, err = self.run_cli('apply', '--scale', '1.05')
        self.assertEqual(rc, 1)
        self.assertIn('Verify / Repair', err)

    def test_refuses_archive_changed_by_something_else(self):
        self.run_cli('apply')
        self.arc.write_bytes(self.stock[:-10] + b'0123456789')
        rc, _, err = self.run_cli('restore')
        self.assertEqual(rc, 1)
        self.assertIn('not one this package made', err)

    def test_refuses_archive_without_arial(self):
        self.arc.write_bytes(Archive([Entry.from_data('x.fnt', fake_stock_font('Other'), (1, 2))]).serialize())
        rc, _, err = self.run_cli('apply')
        self.assertEqual(rc, 1)
        self.assertIn('no Arial', err)


if __name__ == '__main__':
    unittest.main()
