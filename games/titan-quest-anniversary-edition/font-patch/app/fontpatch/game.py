"""Locating the game and the files the patch reads and writes."""
import hashlib
import io
import os
import re
import subprocess
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

GOG_ID = '1196955511'    # Titan Quest - Anniversary Edition (from goggame-1196955511.info)
STEAM_APP_ID = '475150'  # Titan Quest Anniversary Edition
STEAM_DEFAULT_DIR = 'Titan Quest Anniversary Edition'
GAME_EXE = 'TQ.exe'
FONTS_ARC = Path('Resources') / 'Fonts.arc'
TEXT_DIR = Path('Text')
STOCK_FAMILY = 'Arial'   # the patch replaces every .fnt in Fonts.arc whose family is this
MARKER = 'game-patches tq font-patch'   # in name ID 5 of every font this patch builds


class GameError(Exception):
    pass


def _registry_values(paths):
    out = []
    if sys.platform != 'win32':
        return out
    import winreg
    for hive, key, value in paths:
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view) as k:
                    out.append(winreg.QueryValueEx(k, value)[0])
            except OSError:
                pass
    return out


def _gog_dirs():
    if sys.platform != 'win32':
        return []
    import winreg
    return [Path(p) for p in _registry_values([(winreg.HKEY_LOCAL_MACHINE, rf'SOFTWARE\GOG.com\Games\{GOG_ID}', 'path')])]


def _steam_dirs():
    if sys.platform != 'win32':
        return []
    import winreg
    roots = [Path(p) for p in _registry_values([
        (winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'),
        (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Valve\Steam', 'InstallPath')])]
    libraries = []
    for root in roots:
        libraries.append(root)
        vdf = root / 'steamapps' / 'libraryfolders.vdf'
        if vdf.is_file():
            for m in re.finditer(r'"path"\s+"([^"]+)"', vdf.read_text(encoding='utf-8', errors='replace')):
                libraries.append(Path(m.group(1).replace('\\\\', '\\')))
    out = []
    for lib in libraries:
        installdir = STEAM_DEFAULT_DIR
        acf = lib / 'steamapps' / f'appmanifest_{STEAM_APP_ID}.acf'
        if acf.is_file():
            m = re.search(r'"installdir"\s+"([^"]+)"', acf.read_text(encoding='utf-8', errors='replace'))
            if m:
                installdir = m.group(1)
        out.append(lib / 'steamapps' / 'common' / installdir)
    return out


def is_game_dir(path):
    return (Path(path) / FONTS_ARC).is_file() and (Path(path) / GAME_EXE).is_file()


def find_game_dir(explicit=None):
    candidates = []
    if explicit:
        candidates.append(Path(explicit))
    if os.environ.get('TQAE_DIR'):
        candidates.append(Path(os.environ['TQAE_DIR']))
    candidates += _gog_dirs() + _steam_dirs()
    seen = set()
    for c in candidates:
        key = str(c).lower()
        if key in seen:
            continue
        seen.add(key)
        if is_game_dir(c):
            return c
    if explicit:
        raise GameError(f'no Titan Quest Anniversary Edition at "{explicit}" (expected {GAME_EXE} and {FONTS_ARC})')
    raise GameError('could not find Titan Quest Anniversary Edition through GOG or Steam; '
                    'pass --game-dir "<path to the game folder>"')


def store(game_dir):
    return 'GOG' if any(Path(game_dir).glob('goggame-*.info')) else 'Steam'


def repair_hint(game_dir):
    if store(game_dir) == 'GOG':
        return 'In GOG Galaxy: the game\'s page > Settings (the sliders icon) > Manage installation > Verify / Repair'
    return 'In Steam: right-click the game > Properties > Installed Files > Verify integrity of game files'


def build_name(game_dir):
    """The game build from its 'TQ_<date>_<version>.build' marker file, e.g. '2.10.21415'."""
    for p in Path(game_dir).glob('TQ_*.build'):
        m = re.match(r'TQ_\d+_(.+)\.build$', p.name)
        if m:
            return m.group(1)
    return 'unknown build'


def fonts_arc(game_dir):
    return Path(game_dir) / FONTS_ARC


def text_arc(game_dir, language):
    p = Path(game_dir) / TEXT_DIR / f'Text_{language}.arc'
    if not p.is_file():
        raise GameError(f'{p} not found. {repair_hint(game_dir)}')
    return p


def font_family(data):
    try:
        return TTFont(io.BytesIO(data), lazy=True)['name'].getDebugName(1) or ''
    except Exception:
        return ''


def is_patch_font(data):
    try:
        return MARKER in (TTFont(io.BytesIO(data), lazy=True)['name'].getDebugName(5) or '')
    except Exception:
        return False


def sample_language(entry_name):
    """Which game text to fit a font against: Cyrillic for the Russian Arial, English otherwise."""
    return 'RU' if 'russian' in entry_name.lower() else 'EN'


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(chunk), b''):
            h.update(block)
    return h.hexdigest()


def game_running():
    if sys.platform != 'win32':
        return False
    try:
        out = subprocess.run(['tasklist', '/FI', f'IMAGENAME eq {GAME_EXE}', '/NH'],
                             capture_output=True, text=True, creationflags=0x08000000).stdout
        return GAME_EXE.lower() in out.lower()
    except OSError:
        return False
