# Titan Quest Anniversary Edition

Patches for *Titan Quest Anniversary Edition* (2016), the remaster of the 2006 action RPG and its *Immortal Throne* expansion.

| | |
|---|---|
| **Stores** | GOG (game ID 1196955511), Steam (app 475150) |
| **Versions covered** | Each patch lists the game build it was tested on |

## Where things live

- **Game install (GOG Galaxy):** `<Galaxy games folder>\Titan Quest - Anniversary Edition\`. The folder is listed in the registry under `HKLM\SOFTWARE\WOW6432Node\GOG.com\Games\1196955511`.
- **Game install (Steam):** `<Steam library>\steamapps\common\Titan Quest Anniversary Edition\`
- **Game resources:** `Resources\*.arc` and `Text\Text_<language>.arc`, archives of zlib-compressed files
- **Build:** the `TQ_<date>_<version>.build` file in the install folder, e.g. `TQ_22072022_2.10.21415.build`
- **Per-user settings and saves:** `Documents\My Games\Titan Quest - Immortal Throne\`

Patches that edit files in the install folder should say so. A game update, GOG Galaxy's "Verify / Repair" or Steam's "Verify integrity of game files" will undo them.

## Patches

| Patch | Kind | Summary |
|---|---|---|
| [font-patch](font-patch/) | QoL | Replaces Arial (help window and other text) with Open Sans SemiCondensed, scaled to take the same width so it fits the fixed-size windows |
