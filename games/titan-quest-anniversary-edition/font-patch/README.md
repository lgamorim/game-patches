# Font patch

Replaces the game's Arial with a more readable font. The new font is scaled so that text takes the same room as before, so it still fits the game's fixed-size windows.

| | |
|---|---|
| **Game** | Titan Quest Anniversary Edition |
| **Kind** | QoL |
| **Tested on** | Build 2.10.21415, GOG, Windows, DirectX 11 and DirectX 9. Steam should work but is untested |
| **Requires** | Windows, and an internet connection on first run: it downloads Python 3.12 from python.org (about 11 MB) and fontTools from PyPI (about 2 MB) |

## What it changes

The game draws text with TrueType fonts stored, renamed to `.fnt`, in `Resources\Fonts.arc`. Several of them are Arial, and Arial is what the help (tutorial) window uses, among others:

| File in `Fonts.arc` | Stock font | Used for |
|---|---|---|
| `arial.fnt` | Arial 2.98 | Text in Arial, in Western languages |
| `linlibertine_r.fnt` | Arial 2.98 (a byte-for-byte copy of `arial.fnt`) | Whatever the game draws with this name |
| `arial_russian.fnt` | Arial 3.00 | Text in Arial, in Russian |

The patch replaces every Arial in the archive and leaves the other fonts (Albertus, Times, DejaVu Serif, the Asian fonts) alone. By default the replacement is Open Sans SemiCondensed:

- **Same width.** The game's windows do not resize, so the new font is scaled until the game's own text is exactly as wide in it as in Arial. Each computer measures this against the installed game's English text, or Russian text for `arial_russian.fnt`. A condensed font gets taller at the same width. Open Sans SemiCondensed comes out about 10% larger than Arial, and Roboto Condensed Medium about 12%.
- **Same line spacing.** Ascent, descent and line gap are copied from the game's Arial, so lines sit where they did.
- **Same wrapping, on average.** Individual lines can wrap one word earlier or later than before, because the total width matches but individual letters differ.

Limitations:

- **Tighter leading.** Letters are bigger while lines stay the same distance apart, so leading is tighter. Accented capitals (É, Ç, Č) sit closer to the line above than they did in Arial.
- **Missing characters.** A few rare characters the game's text uses may be missing from the new font. Apply lists them. For Open Sans and Roboto Condensed it is `ǒ`, which appears three times in the English text.
- **Game updates undo it.** GOG Galaxy or Steam puts the original `Fonts.arc` back when the game updates or when you verify or repair the installation. Run `Apply.cmd` again afterwards.

## Install

1. Close the game.
2. Put this folder anywhere you like and keep it there after applying. Its `cache` folder holds this computer's backup of the original `Fonts.arc`.
3. Double-click `Apply.cmd`.

The tool backs up the original archive to `cache\` before writing anything. Files touched:

- `Resources\Fonts.arc`

Other scripts:

- `Status.cmd` shows whether the patch is applied.
- `Restore.cmd` puts the original fonts back (see [Uninstall](#uninstall)).
- `Launch.cmd` re-applies the patch, if needed, before starting the game. It is meant for Steam: set the launch options to `"C:\full\path\to\font-patch\Launch.cmd" %command%`.

### Choosing a font

Edit `fonts.json`, then run `Apply.cmd` again:

```json
{
  "font": "fonts/OpenSans[wdth,wght].ttf",
  "variations": {"wdth": 87.5},
  "scale": "fit"
}
```

- `font`: a TrueType `.ttf`, relative to this folder or absolute. Included: `OpenSans[wdth,wght].ttf` and `RobotoCondensed[wght].ttf`.
- `variations`: for variable fonts, the instance to use. For example:
  - With `OpenSans[wdth,wght].ttf`:
    - `{"wdth": 87.5}`: Open Sans SemiCondensed, the default.
    - `{"wdth": 87.5, "wght": 500}`: Open Sans SemiCondensed Medium, heavier.
  - With `RobotoCondensed[wght].ttf`:
    - `{"wght": 500}`: Roboto Condensed Medium, narrower letters and so about 12% larger at the same width.
    - `{"wght": 400}`: Roboto Condensed Regular.
- `scale`: `"fit"` matches Arial's width. A number such as `1.05` sets the glyph scale yourself: lower if text overflows somewhere, higher if there is room to spare. Apply prints the fit value for comparison.

Each configuration is built once and cached. Switching back to one you have used before takes a second.

### Command line

`Apply.cmd`, `Restore.cmd` and `Status.cmd` pass their arguments through:

| Option | Use |
|---|---|
| `--game-dir "C:\Games\GOG Galaxy\Games\Titan Quest - Anniversary Edition"` | If GOG and Steam detection fail. The `TQAE_DIR` environment variable also works. |
| `--font "C:\path\Some.ttf" [--variations wght=500]` | A one-off font, ignoring `fonts.json`. |
| `--scale 1.05` | A one-off scale, ignoring `fonts.json`. |
| `--quiet` | Only print errors. |

## Uninstall

1. Close the game and double-click `Restore.cmd`. It copies the backed-up original from `cache\` back into the game.
2. Alternatively, or if the `cache` folder is gone, have the store repair the game:
   - **GOG Galaxy:** the game's page > the settings (sliders) icon > Manage installation > **Verify / Repair**.
   - **Steam:** right-click the game > Properties > Installed Files > **Verify integrity of game files**.

## Notes

### Safety

- Before writing, the installed `Fonts.arc` is hashed and compared with the cache. An archive that is neither stock nor one this tool made is never overwritten.
- An archive the tool has not seen before, e.g. after a game update, is treated as stock only if all of the following hold:
  - it parses;
  - it contains at least one Arial;
  - it contains no font this tool built (each one carries a marker in its name table).
- Every copy is verified by SHA-256 afterwards, and nothing is written while `TQ.exe` is running.
- On first run, `setup.ps1` downloads everything into the `runtime` folder. Nothing is installed system-wide.
  - Python is kept only if `python.exe` and `python312.dll` carry a valid Authenticode signature from the Python Software Foundation.
  - fontTools is kept only if its wheel matches the SHA-256 hash pinned in `setup.ps1`, as published on PyPI.

### How it works

1. **Read** (`arc.py`): parse `Fonts.arc`. The archive is a 2 KiB header, then each file in zlib-compressed parts of up to 256 KiB, then a table of parts, names and file records with Adler-32 checksums.
2. **Measure** (`build.py`): count the characters and letter pairs in the installed game's text (`Text\Text_EN.arc`, or `Text_RU.arc` for the Russian Arial). Use those counts to compare the total width of that text in Arial, with Arial's kerning, and in the new font.
3. **Build** (`build.py`):
   1. Pin the variable font to one static instance.
   2. Scale it by lowering its units-per-em, which scales outlines, advances, kerning and hinting together.
   3. Copy Arial's vertical metrics in ems.
   4. Rename it with a `TQ` suffix, as the SIL Open Font License asks of modified fonts. Windows, and so DirectX 9, accepts font names of at most 31 characters, so longer names have their style words shortened, e.g. `Open Sans SemiCond Medium TQ`.
4. **Write** (`arc.py`): rebuild the archive. Every untouched file keeps its exact stored bytes, so rebuilding with no changes reproduces the original byte for byte.

The game has two renderers, and the patch is built to suit both:

- **DirectX 11** (GOG's default) draws `.fnt` files with FreeType.
- **DirectX 9** registers the font with Windows and creates it by the family name in its name table.

### Tests

`tests\` holds unit tests for the archive format, the font builder and the apply/status/restore commands. They use only the bundled fonts, never game files. After a first `Apply.cmd`, run them from this folder with:

```
runtime\python.exe -m unittest discover -s tests
```

### Files

| Path | Contents |
|---|---|
| `Apply.cmd`, `Restore.cmd`, `Status.cmd`, `Launch.cmd`, `_run.cmd` | Entry points |
| `setup.ps1` | Downloads the Python runtime and fontTools on first run |
| `fonts.json` | Which font replaces Arial, and how it is scaled |
| `app\fontpatch\` | The patcher (Python) |
| `fonts\` | The included fonts and their licences, both SIL Open Font License 1.1 |
| `tests\` | Unit tests |
| `runtime\` | Created on first run: the Python runtime, with fontTools 4.60.1 in `runtime\site\` (not committed) |
| `cache\` | Created on first run: this computer's backup of `Fonts.arc` and the rebuilt archives (not committed) |
