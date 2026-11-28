"""Command line: status / apply / restore.

The font to use is configured in fonts.json next to this package:

  {"font": "fonts/OpenSans[wdth,wght].ttf", "variations": {"wdth": 87.5}, "scale": "fit"}

The patch replaces every font inside Resources\\Fonts.arc whose family is Arial. Every action
hashes the installed Fonts.arc first and compares it with the cache:

  cache/<stock id>/stock/Fonts.arc        the stock archive, copied from this PC before patching
  cache/<stock id>/out-<font id>/Fonts.arc the rebuilt archive for one font configuration
  cache/<stock id>/info.json              hashes of both, plus what was built

An installed Fonts.arc that matches nothing in the cache is accepted as a new stock version
only if it parses, holds at least one Arial, and holds no font this patch built.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

from . import game
from .arc import Archive, ArcError
from .build import BuildError, build, text_sample

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / 'fonts.json'
VERSION = '1.0'


class PatchError(Exception):
    pass


class FontChoice:
    def __init__(self, path, variations=None, scale='fit'):
        self.path = Path(path)
        if not self.path.is_absolute():
            self.path = ROOT / self.path
        if not self.path.is_file():
            raise PatchError(f'font not found: {self.path}')
        self.variations = {k: float(v) for k, v in (variations or {}).items()}
        if scale != 'fit':
            try:
                scale = float(scale)
            except (TypeError, ValueError):
                raise PatchError(f'scale must be "fit" or a number, not {scale!r}')
        self.scale = scale
        recipe = json.dumps({'variations': self.variations, 'scale': self.scale, 'tool': VERSION}, sort_keys=True)
        self.id = hashlib.sha256(self.path.read_bytes() + recipe.encode()).hexdigest()[:12]

    def label(self):
        extra = [f'{k}={v:g}' for k, v in self.variations.items()]
        extra.append('scaled to fit' if self.scale == 'fit' else f'scale {self.scale:g}')
        return f'{self.path.name} ({", ".join(extra)})'


def _choice(args):
    if args.font:
        variations = {}
        for item in filter(None, (args.variations or '').split(',')):
            key, _, value = item.partition('=')
            variations[key.strip()] = value
        return FontChoice(args.font, variations, args.scale or 'fit')
    if not CONFIG.is_file():
        raise PatchError(f'{CONFIG.name} not found next to the package')
    try:
        conf = json.loads(CONFIG.read_text(encoding='utf-8'))
    except ValueError as e:
        raise PatchError(f'{CONFIG.name} is not valid JSON: {e}')
    if 'font' not in conf:
        raise PatchError(f'{CONFIG.name} needs a "font" entry')
    return FontChoice(conf['font'], conf.get('variations'), args.scale or conf.get('scale', 'fit'))


class Cache:
    def __init__(self):
        self.dir = ROOT / 'cache'

    def entries(self):
        if not self.dir.is_dir():
            return []
        out = []
        for d in sorted(self.dir.iterdir()):
            info = d / 'info.json'
            if info.is_file():
                out.append((d, json.loads(info.read_text(encoding='utf-8'))))
        return out

    def classify(self, installed, font_id=None):
        """-> (state, entry_dir, info, output): state is patched | other-font | stock | unknown."""
        for d, info in self.entries():
            for fid, o in info.get('outputs', {}).items():
                if o['sha256'] == installed:
                    return ('patched' if fid == font_id else 'other-font'), d, info, o
            if info['stock'] == installed:
                return 'stock', d, info, None
        return 'unknown', None, None, None


def _sha(blob):
    return hashlib.sha256(blob).hexdigest()


def _check_file(path, sha, game_dir):
    if not path.is_file() or game.sha256_file(path) != sha:
        raise PatchError(f'cached file {path} is damaged. {game.repair_hint(game_dir)} to get the stock '
                         f'file back, then delete the folder "{path.parent.parent}" and run again.')


def _install(src, sha, dest, game_dir):
    """Copy a verified file over the installed one, then verify the result."""
    if game.game_running():
        raise PatchError('Titan Quest is running. Close it and try again.')
    _check_file(src, sha, game_dir)
    tmp = dest.with_name(dest.name + '.fontpatch-tmp')
    shutil.copyfile(src, tmp)
    os.replace(tmp, dest)
    if game.sha256_file(dest) != sha:
        raise PatchError(f'Fonts.arc was copied but does not verify. {game.repair_hint(game_dir)} to recover.')


def _targets(archive):
    return [e.name for e in archive.entries
            if e.name.lower().endswith('.fnt') and game.font_family(e.data()) == game.STOCK_FAMILY]


def _check_stock(blob, game_dir):
    """Parse a Fonts.arc not seen before and make sure it is something this patch may treat as stock."""
    try:
        archive = Archive.parse(blob)
    except ArcError as e:
        raise PatchError(f'the installed Fonts.arc cannot be read ({e}). {game.repair_hint(game_dir)}.')
    if any(game.is_patch_font(e.data()) for e in archive.entries if e.name.lower().endswith('.fnt')):
        raise PatchError('the installed Fonts.arc already holds a font this patch built, but the cache that '
                         f'would restore it is gone. {game.repair_hint(game_dir)}, then run Apply again.')
    if not _targets(archive):
        raise PatchError(f'the installed Fonts.arc holds no Arial to replace. {game.repair_hint(game_dir)}.')
    return archive


def _build_output(entry_dir, info, choice, game_dir, log):
    if choice.id in info.get('outputs', {}):
        return entry_dir / f'out-{choice.id}' / 'Fonts.arc', info['outputs'][choice.id]
    stock_path = entry_dir / 'stock' / 'Fonts.arc'
    _check_file(stock_path, info['stock'], game_dir)
    archive = Archive.parse(stock_path.read_bytes())
    samples = {}
    replacements, built = {}, {}
    for name in _targets(archive):
        lang = game.sample_language(name)
        if lang not in samples:
            text = Archive.parse(game.text_arc(game_dir, lang).read_bytes())
            samples[lang] = text_sample({e.name: e.data() for e in text.entries})
        result = build(archive.find(name).data(), choice.path, choice.variations, choice.scale, samples[lang])
        replacements[name] = result.data
        built[name] = result.summary()
        missing = f'; lacks {len(result.missing)} character(s) the game uses: {"".join(sorted(result.missing))}' \
            if result.missing else ''
        log(f'  {name}: {result.family}, glyphs scaled {result.scale:.3f} '
            f'(fit for this text: {result.fit:.3f}){missing}')
    blob = archive.replaced(replacements).serialize()
    Archive.parse(blob)   # must read back
    out = entry_dir / f'out-{choice.id}' / 'Fonts.arc'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(blob)
    output = {'font': choice.label(), 'sha256': _sha(blob), 'fonts': built, 'tool': VERSION}
    info.setdefault('outputs', {})[choice.id] = output
    (entry_dir / 'info.json').write_text(json.dumps(info, indent=1), encoding='utf-8')
    return out, output


def cmd_status(args, log, game_dir):
    choice = _choice(args)
    log(f'Game: {game_dir} ({game.store(game_dir)}, build {game.build_name(game_dir)})')
    state, _, _, output = Cache().classify(game.sha256_file(game.fonts_arc(game_dir)), choice.id)
    text = {'patched': lambda: f'patched with {output["font"]}',
            'other-font': lambda: f'patched with {output["font"]} (fonts.json now asks for {choice.label()})',
            'stock': lambda: 'stock',
            'unknown': lambda: 'not seen before (stock from a new game version, or changed by something else)'}
    log(f'  Fonts.arc: {text[state]()}')
    return 0


def cmd_apply(args, log, game_dir):
    choice = _choice(args)
    dest = game.fonts_arc(game_dir)
    cache = Cache()
    installed = game.sha256_file(dest)
    state, entry, info, _ = cache.classify(installed, choice.id)
    log(f'Fonts.arc: {choice.label()}')
    if state == 'patched':
        log('  already applied')
        return 0
    if state == 'unknown':
        log(f'  backing up the installed Fonts.arc (build {game.build_name(game_dir)})...')
        blob = dest.read_bytes()
        if _sha(blob) != installed:
            raise PatchError('Fonts.arc changed while being read; try again')
        _check_stock(blob, game_dir)
        entry = cache.dir / installed[:16]
        (entry / 'stock').mkdir(parents=True, exist_ok=True)
        (entry / 'stock' / 'Fonts.arc').write_bytes(blob)
        info = {'stock': installed, 'outputs': {}, 'game_dir': str(game_dir),
                'build': game.build_name(game_dir), 'added': time.strftime('%Y-%m-%d')}
        (entry / 'info.json').write_text(json.dumps(info, indent=1), encoding='utf-8')
    out, output = _build_output(entry, info, choice, game_dir, log)
    _install(out, output['sha256'], dest, game_dir)
    log('  applied')
    return 0


def cmd_restore(args, log, game_dir):
    dest = game.fonts_arc(game_dir)
    cache = Cache()
    state, entry, info, _ = cache.classify(game.sha256_file(dest))
    if state == 'stock':
        log('Fonts.arc: already stock')
        return 0
    if state == 'unknown':
        if cache.entries():
            raise PatchError(f'the installed Fonts.arc is not one this package made. {game.repair_hint(game_dir)}.')
        log('Fonts.arc: never patched by this package')
        return 0
    _install(entry / 'stock' / 'Fonts.arc', info['stock'], dest, game_dir)
    log('Fonts.arc: stock fonts restored')
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog='fontpatch', description='Replace the Arial font in Titan Quest Anniversary Edition.')
    p.add_argument('command', choices=['status', 'apply', 'restore'])
    p.add_argument('--game-dir', help='game folder (default: found through GOG or Steam)')
    p.add_argument('--font', help='use this .ttf instead of the one in fonts.json')
    p.add_argument('--variations', help='with --font: variable-font axes, e.g. wght=500,wdth=87.5')
    p.add_argument('--scale', help='"fit" (default) or a glyph scale factor such as 1.05')
    p.add_argument('--quiet', action='store_true', help='only print errors')
    args = p.parse_args(argv)
    log = (lambda *a, **k: None) if args.quiet else (lambda *a: print(*a, flush=True))
    try:
        game_dir = game.find_game_dir(args.game_dir)
        return {'status': cmd_status, 'apply': cmd_apply, 'restore': cmd_restore}[args.command](args, log, game_dir)
    except (PatchError, game.GameError, BuildError, ArcError) as e:
        print(f'ERROR: {e}', file=sys.stderr, flush=True)
        return 1
