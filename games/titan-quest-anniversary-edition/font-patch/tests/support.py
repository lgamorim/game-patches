"""Shared test helpers. The tests need only the bundled fonts: no game files, no Arial."""
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'app'), str(ROOT / 'runtime' / 'site')]

from fontTools.ttLib import TTFont  # noqa: E402
from fontTools.varLib.instancer import instantiateVariableFont  # noqa: E402

FONTS = ROOT / 'fonts'
ROBOTO = FONTS / 'RobotoCondensed[wght].ttf'
OPEN_SANS = FONTS / 'OpenSans[wdth,wght].ttf'

TUTORIAL = ('//encoding = RAW\r\n'
            'tagTutorialTitle=Tutorial Help\r\n'
            'tagTutorialTip01TextA=Use the left mouse button to interact with the world.  Click on the ground to move.\r\n'
            'tagTutorialTip02TextB=Icons: {^n}{^y}!{^w} – Primary Quest NPC{^n}{^g}?{^w} – General Information\r\n'
            'tagTutorialTip03=Hold down the "{^B}{%t0}{^w}" key to see item names. Área de jogo, ÉÁÇ.\r\n')
TUTORIAL_RU = 'tagTutorialTitle=Обучение\r\ntagTip=Щёлкните левой кнопкой мыши, чтобы идти.\r\n'


def fake_stock_font(family='Arial'):
    """A static Open Sans that calls itself Arial: it stands in for the game's own Arial."""
    font = TTFont(OPEN_SANS)
    instantiateVariableFont(font, {'wght': 400, 'wdth': 100}, inplace=True)
    for rec in font['name'].names:
        if rec.nameID in (1, 4, 16):
            rec.string = family
    buf = io.BytesIO()
    font.save(buf)
    return buf.getvalue()


def text_entries():
    return {'tutorial.txt': '﻿'.encode('utf-16-le') + TUTORIAL.encode('utf-16-le')}


def text_entries_ru():
    return {'tutorial.txt': '﻿'.encode('utf-16-le') + TUTORIAL_RU.encode('utf-16-le')}
