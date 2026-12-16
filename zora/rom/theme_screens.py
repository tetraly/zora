"""Festive's screen colors (Tetra, 2026-11-29): eight overworld screens drawn in background palette 1,
recolored (graphics_theme.SCREEN_COLOR_THEMES).

The overworld's background palette 1 is the HUD's ($0F $16 $27 $36); no screen of PRG0 draws with it.
Festive makes its last two colors $37 (the tan floor every screen has) and $30 (white), and points the
inner palette (table B bits 1-0) of the screens of PRG0's levels 1-6 and of screens $0F and $2F at it,
so their entrances and statues come out red and white on the usual floor. On $3C, $0B and $2F the
inner area's attribute blocks take in squares of the border, so their outer palette (table A bits 1-0)
moves to palette 1 too. The HUD's rupee, chest and key icons, drawn in palette 1's third color, turn
tan on the overworld (accepted, 2026-11-29); its first color, the hearts' (HEART_COLOR_OFFSETS), stays.

The screens are fixed: PRG0's, whatever the seed puts there, and their mirrors (s XOR $0F) on a
mirrored overworld. A screen the caves take their colors from (cave_palette) is left as it is.

Two parts, because the level encoding (B82) stores the screen tables encoded: the screens are written
by their own final step before it (final_steps.theme_screen_palettes), the palette colors, which it
does not cover, with the rest of the theme (graphics_theme.theme_after_generation). Neither part
changes the seed: the seed's code is computed from the world, never from the ROM."""
from __future__ import annotations

from .cave_palette import CAVE_SCREEN_OPERAND
from .layout import LEVEL_INFO_ADDRESS, OVERWORLD_DATA_ADDRESS
from .mirror_overworld import MIRROR_SCREEN, is_mirrored

Writes = list[tuple[int, bytes]]
SCREEN_COUNT = 0x80
OUTER_TABLE = OVERWORLD_DATA_ADDRESS                  # table A: bits 1-0 the outer palette
INNER_TABLE = OVERWORLD_DATA_ADDRESS + SCREEN_COUNT   # table B: bits 1-0 the inner palette
PALETTE_BITS = 0x03
FESTIVE_PALETTE = 1
# The overworld's palettes in its level information: a 3-byte transfer header, then 4 colors a palette
PALETTES_START = LEVEL_INFO_ADDRESS + 3
COLORS_PER_PALETTE = 4
PALETTE_1_COLORS = PALETTES_START + COLORS_PER_PALETTE * FESTIVE_PALETTE
# Colors 2 and 3 (color 1 is the hearts', a player setting's)
FESTIVE_COLORS = {2: 0x37, 3: 0x30}

LEVEL_SCREENS = (0x37, 0x3C, 0x74, 0x45, 0x0B, 0x22)   # PRG0's levels 1-6
INNER_SCREENS = (*LEVEL_SCREENS, 0x0F, 0x2F)
# Quirk: the inner area's attribute blocks take in border squares on these, so the border goes too
OUTER_SCREENS = (0x3C, 0x0B, 0x2F)


def screen_palette_writes(image: bytes | bytearray) -> Writes:
    """The screens, on an image whose screen tables are plain (before the level encoding)."""
    flip = MIRROR_SCREEN if is_mirrored(image) else 0
    cave_screen = image[CAVE_SCREEN_OPERAND]
    writes = []
    for table, screens in ((INNER_TABLE, INNER_SCREENS), (OUTER_TABLE, OUTER_SCREENS)):
        for screen in (screen ^ flip for screen in screens):
            if screen != cave_screen:
                old = image[table + screen]
                writes.append((table + screen, bytes([old & ~PALETTE_BITS | FESTIVE_PALETTE])))
    return writes


def palette_writes() -> Writes:
    """The theme's colors for palette 1."""
    return [(PALETTE_1_COLORS + color, bytes([value])) for color, value in FESTIVE_COLORS.items()]


def theme_screen_offsets() -> set[int]:
    """Every file offset the two parts may change (both mirrors of each screen)."""
    screens = {table + (screen ^ flip) for table, group in ((INNER_TABLE, INNER_SCREENS), (OUTER_TABLE, OUTER_SCREENS))
               for screen in group for flip in (0, MIRROR_SCREEN)}
    return screens | {offset for offset, _ in palette_writes()}
