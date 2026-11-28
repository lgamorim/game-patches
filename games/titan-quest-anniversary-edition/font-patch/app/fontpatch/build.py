"""Turning a chosen font into a drop-in replacement for one of the game's .fnt files.

The game's .fnt files are plain TrueType fonts. Its windows have fixed sizes, so the
replacement is built to take the same room as the font it replaces:

  1. pin a variable font to one static instance (the game's renderers predate variable fonts);
  2. scale every glyph by one factor, so that the game's own text, set in the new font,
     is exactly as wide as it is in the stock font ("fit"), or by a factor you choose;
  3. copy the stock font's vertical metrics (ascent, descent, line gap), measured in ems,
     so line spacing and the text's place inside each box stay as they were;
  4. give it a family name of its own, as the SIL Open Font License asks of modified fonts,
     of at most 31 characters, since DirectX 9 creates the font by that name through Windows.

Scaling is done by lowering unitsPerEm, which scales outlines, advances, kerning and
hinting together without touching a single coordinate.
"""
import io
import re
from collections import Counter

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

SCALE_LIMITS = (0.6, 1.6)
NAME_SUFFIX = 'TQ'
# Windows face names hold at most 31 characters (LF_FACESIZE minus the NUL); a longer family
# name cannot be selected by name, which is how the DirectX 9 renderer finds the font.
MAX_FAMILY = 31
# Applied in order, each to whole words of the style, until the family name fits.
SHORT_STYLE = (('SemiCondensed', 'SemiCond'), ('SemiExpanded', 'SemiExp'), ('Condensed', 'Cond'),
               ('ExtraLight', 'XLight'), ('ExtraBold', 'XBold'), ('SemiBold', 'SemiBd'), ('Medium', 'Med'))
TAG = re.compile(r'\{[^}]*\}|%[-+ #0]*\d*(?:\.\d+)?[sdifuxXcg%]')


class BuildError(Exception):
    pass


def text_sample(entries):
    """Character and pair counts of the game's own text, from {file name: bytes} of a Text_XX.arc."""
    chars, pairs = Counter(), Counter()
    for name, blob in entries.items():
        if not name.lower().endswith('.txt'):
            continue
        if blob[:2] in (b'\xff\xfe', b'\xfe\xff'):
            text = blob.decode('utf-16')
        else:
            text = blob.decode('utf-8-sig', errors='replace')
        for line in text.splitlines():
            if line.startswith('//') or '=' not in line:
                continue
            value = TAG.sub(' ', line.split('=', 1)[1])
            value = re.sub(r'\s+', ' ', value).strip()
            chars.update(value)
            pairs.update(zip(value, value[1:]))
    if not chars:
        raise BuildError('the game text archive holds no text to measure with')
    return chars, pairs


def _kern_pairs(font):
    """Pair adjustments from a legacy 'kern' table, which is all that simple renderers apply."""
    out = {}
    if 'kern' not in font:
        return out
    for sub in font['kern'].kernTables:
        if getattr(sub, 'format', None) == 0 and getattr(sub, 'coverage', 1) & 1:
            out.update(sub.kernTable)
    return out


def text_width(font, sample, kerning=True):
    """Width of the sample in ems, and the characters the font lacks (with their counts)."""
    chars, pairs = sample
    cmap = font.getBestCmap()
    hmtx = font['hmtx']
    upm = font['head'].unitsPerEm
    width, missing = 0, Counter()
    for ch, n in chars.items():
        g = cmap.get(ord(ch))
        if g is None:
            missing[ch] = n
        else:
            width += hmtx[g][0] * n
    if kerning:
        kern = _kern_pairs(font)
        if kern:
            for (a, b), n in pairs.items():
                ga, gb = cmap.get(ord(a)), cmap.get(ord(b))
                if ga and gb:
                    width += kern.get((ga, gb), 0) * n
    return width / upm, missing


def _static(path, variations):
    font = TTFont(path)
    if 'fvar' in font:
        axes = {a.axisTag: a.defaultValue for a in font['fvar'].axes}
        unknown = set(variations) - set(axes)
        if unknown:
            raise BuildError(f'{path.name} has no axis {", ".join(sorted(unknown))} (it has {", ".join(axes)})')
        axes.update(variations)
        instantiateVariableFont(font, axes, inplace=True, updateFontNames=False)
    elif variations:
        raise BuildError(f'{path.name} is not a variable font, so "variations" cannot apply')
    if 'glyf' not in font:
        raise BuildError(f'{path.name} has PostScript (CFF) outlines; use a TrueType-flavoured .ttf')
    return font


def _style_name(font, variations):
    weight = font['OS/2'].usWeightClass
    names = {100: 'Thin', 200: 'ExtraLight', 300: 'Light', 400: '', 500: 'Medium',
             600: 'SemiBold', 700: 'Bold', 800: 'ExtraBold', 900: 'Black'}
    parts = []
    if 'wdth' in variations and variations['wdth'] != 100:
        w = variations['wdth']
        parts.append({75: 'Condensed', 87.5: 'SemiCondensed', 112.5: 'SemiExpanded'}.get(w, f'Width{w:g}'))
    parts.append(names.get(weight, f'W{weight}'))
    return ' '.join(p for p in parts if p)


def _family_name(base, style):
    """'<base> <style> TQ', with the style abbreviated as far as needed to fit MAX_FAMILY."""
    words = style.split()
    family = ' '.join(p for p in (base, *words, NAME_SUFFIX) if p)
    for long, short in SHORT_STYLE:
        if len(family) <= MAX_FAMILY:
            return family
        words = [short if w == long else w for w in words]
        family = ' '.join(p for p in (base, *words, NAME_SUFFIX) if p)
    if len(family) > MAX_FAMILY:
        raise BuildError(f'the font name "{family}" is longer than the {MAX_FAMILY} characters Windows '
                         'allows for a font name; choose a font with a shorter family name')
    return family


def _rename(font, variations, scale):
    name = font['name']
    base = name.getDebugName(16) or name.getDebugName(1)
    family = _family_name(base, _style_name(font, variations))
    version = name.getDebugName(5) or 'Version 1.000'
    for rec_id in (16, 17, 21, 22, 25):
        name.removeNames(nameID=rec_id)
    for platform, enc, lang in ((3, 1, 0x409), (1, 0, 0)):
        name.setName(family, 1, platform, enc, lang)
        name.setName('Regular', 2, platform, enc, lang)
        name.setName(f'{family};{version}', 3, platform, enc, lang)
        name.setName(family, 4, platform, enc, lang)
        name.setName(f'{version}; game-patches tq font-patch, scaled {scale:.3f}', 5, platform, enc, lang)
        name.setName(family.replace(' ', '') + '-Regular', 6, platform, enc, lang)
    os2 = font['OS/2']
    os2.fsSelection = (os2.fsSelection & ~0b100001) | 0b1000000   # not bold/italic; regular
    font['head'].macStyle = 0
    return family


def _copy_vertical_metrics(font, stock):
    su, upm = stock['head'].unitsPerEm, font['head'].unitsPerEm

    def conv(v):
        return round(v * upm / su)

    hh, shh = font['hhea'], stock['hhea']
    hh.ascent, hh.descent, hh.lineGap = conv(shh.ascent), conv(shh.descent), conv(shh.lineGap)
    os2, sos2 = font['OS/2'], stock['OS/2']
    os2.usWinAscent, os2.usWinDescent = conv(sos2.usWinAscent), conv(sos2.usWinDescent)
    os2.sTypoAscender, os2.sTypoDescender = conv(sos2.sTypoAscender), conv(sos2.sTypoDescender)
    os2.sTypoLineGap = conv(sos2.sTypoLineGap)
    use_typo = 1 << 7
    os2.fsSelection = (os2.fsSelection & ~use_typo) | (sos2.fsSelection & use_typo)


def _overhang(font, sample):
    """How far, in ems, glyphs in the sample reach above the ascent or below the descent.

    Informational: the game draws each glyph's own bitmap, so glyphs are not cut at these
    lines, but tall accented capitals sit closer to the line above than they did in Arial."""
    cmap = font.getBestCmap()
    gs = font.getGlyphSet()
    glyf = font['glyf']
    upm = font['head'].unitsPerEm
    os2 = font['OS/2']
    top, bottom, worst = 0.0, 0.0, ['', '']
    for ch in sample[0]:
        g = cmap.get(ord(ch))
        if g is None or g not in gs:
            continue
        glyph = glyf[g]
        if not hasattr(glyph, 'yMax'):
            glyph.recalcBounds(glyf)
        if not hasattr(glyph, 'yMax'):
            continue
        over = (glyph.yMax - os2.usWinAscent) / upm
        under = (-os2.usWinDescent - glyph.yMin) / upm
        if over > top:
            top, worst[0] = over, ch
        if under > bottom:
            bottom, worst[1] = under, ch
    return top, bottom, worst


class Result:
    def __init__(self, data, family, scale, fit, missing, overhang):
        self.data = data
        self.family = family
        self.scale = scale          # glyph scale actually applied
        self.fit = fit              # the scale that would match the stock text width
        self.missing = missing      # Counter of sample characters the new font lacks
        self.overhang = overhang    # (above, below, (char, char)) in ems

    def summary(self):
        return {'family': self.family, 'scale': round(self.scale, 4), 'fit': round(self.fit, 4),
                'missing': ''.join(sorted(self.missing))}


def build(stock_bytes, font_path, variations=None, scale='fit', sample=None):
    """-> Result with the replacement font's bytes, built to stand in for stock_bytes."""
    variations = dict(variations or {})
    stock = TTFont(io.BytesIO(stock_bytes))
    font = _static(font_path, variations)

    # only text the stock font draws itself counts; the game falls back to other fonts for the rest
    stock_cmap = stock.getBestCmap()
    sample = (Counter({c: n for c, n in sample[0].items() if ord(c) in stock_cmap and c != '\ufffd'}), sample[1])
    if not sample[0]:
        raise BuildError('none of the game text is drawn with this font')
    stock_w, _ = text_width(stock, sample, kerning=True)
    font_w, missing = text_width(font, sample, kerning=False)
    if missing:
        # measure both fonts on the characters they share, so a few missing glyphs do not skew the fit
        shared = (Counter({c: n for c, n in sample[0].items() if c not in missing}), sample[1])
        stock_w, _ = text_width(stock, shared, kerning=True)
        font_w, _ = text_width(font, shared, kerning=False)
    fit = stock_w / font_w
    applied = fit if scale == 'fit' else float(scale)
    if not SCALE_LIMITS[0] <= applied <= SCALE_LIMITS[1]:
        raise BuildError(f'scale {applied:.3f} is outside {SCALE_LIMITS[0]}..{SCALE_LIMITS[1]}')

    head = font['head']
    new_upm = round(head.unitsPerEm / applied)
    if not 16 <= new_upm <= 16384:
        raise BuildError(f'scale {applied:.3f} needs unitsPerEm {new_upm}, outside what TrueType allows')
    applied = head.unitsPerEm / new_upm
    head.unitsPerEm = new_upm

    _copy_vertical_metrics(font, stock)
    for tag in ('DSIG', 'STAT', 'MVAR', 'HVAR', 'avar', 'fvar', 'gvar', 'cvar'):
        if tag in font:
            del font[tag]
    family = _rename(font, variations, applied)
    over = _overhang(font, sample)

    buf = io.BytesIO()
    font.save(buf)
    data = buf.getvalue()
    TTFont(io.BytesIO(data)).getBestCmap()   # must load back
    return Result(data, family, applied, fit, missing, over)
