"""Festive's screen palettes (zora/rom/theme_screens.py; Tetra, 2026-11-29): eight overworld screens in
background palette 1, whose last two colors become $37 and $30, written before the level encoding."""
from functools import cache

import pytest

from tests.emulator import Emulator
from zora.flags import codec
from zora.flags.fields import ThreeState
from zora.flags.presets import MVP_BASELINE, MVP_BASELINE_LEVEL_ENCODING_OFF
from zora.generate.pipeline import generate_rom
from zora.rom import level_encoding
from zora.rom.base_rom import BASE_ROM_PATH, remember_repo_base_rom
from zora.rom.cave_palette import CAVE_SCREEN_OPERAND
from zora.rom.graphics_theme import GraphicsTheme
from zora.rom.layout import HEART_COLOR_OFFSETS
from zora.rom.mirror_overworld import MIRROR_SCREEN
from zora.rom.player_settings import PlayerSettings
from zora.rom.theme_screens import (
    INNER_SCREENS,
    INNER_TABLE,
    OUTER_SCREENS,
    OUTER_TABLE,
    PALETTE_1_COLORS,
    PALETTE_BITS,
    screen_palette_writes,
)

pytestmark = pytest.mark.skipif(not BASE_ROM_PATH.exists(), reason="needs the base ROM")

SEED = 3
FESTIVE_PALETTE = 1
OVERWORLD_PALETTE_1 = bytes([0x0F, 0x16, 0x37, 0x30])
RAM_TABLE_A, RAM_TABLE_B = 0x687E, 0x68FE      # LevelBlockAttrsA and B: the game's (decoded) copy


def _mirrored(flag_string: str) -> str:
    settings = codec.decode(flag_string)
    return codec.encode(type(settings)(dict(settings.options), {**settings.toggles, "B06": ThreeState.ON}))


@cache
def generated(flags: str, theme: GraphicsTheme) -> bytes:
    return generate_rom(flags, SEED, remember_repo_base_rom(), PlayerSettings(graphics_theme=theme)).rom


def palette(byte: int) -> int:
    return byte & PALETTE_BITS


@pytest.mark.parametrize("mirrored", [False, True])
def test_festive_points_the_screens_at_palette_1(mirrored: bool) -> None:
    """The eight screens' inner palette and three outer palettes are 1, at their mirrors on a mirrored
    overworld; nothing else in those bytes, and no other screen, changes."""
    flags = _mirrored(MVP_BASELINE_LEVEL_ENCODING_OFF) if mirrored else MVP_BASELINE_LEVEL_ENCODING_OFF
    off, on = generated(flags, GraphicsTheme.OFF), generated(flags, GraphicsTheme.FESTIVE)
    flip = MIRROR_SCREEN if mirrored else 0
    for table, screens in ((INNER_TABLE, INNER_SCREENS), (OUTER_TABLE, OUTER_SCREENS)):
        moved = {screen ^ flip for screen in screens}
        assert all(palette(on[table + screen]) == FESTIVE_PALETTE for screen in moved)
        assert [on[table + screen] & ~PALETTE_BITS for screen in moved] == [off[table + screen] & ~PALETTE_BITS
                                                                            for screen in moved]
        assert all(on[table + screen] == off[table + screen] for screen in range(0x80) if screen not in moved)


def test_festive_recolors_palette_1_but_the_hearts() -> None:
    off, on = (generated(MVP_BASELINE_LEVEL_ENCODING_OFF, theme)
               for theme in (GraphicsTheme.OFF, GraphicsTheme.FESTIVE))
    assert on[PALETTE_1_COLORS:PALETTE_1_COLORS + 4] == OVERWORLD_PALETTE_1
    assert PALETTE_1_COLORS + 1 == HEART_COLOR_OFFSETS[0] and on[HEART_COLOR_OFFSETS[0]] == off[HEART_COLOR_OFFSETS[0]]


def test_halloween_leaves_the_screens() -> None:
    off, on = (generated(MVP_BASELINE_LEVEL_ENCODING_OFF, theme)
               for theme in (GraphicsTheme.OFF, GraphicsTheme.HALLOWEEN))
    assert on[INNER_TABLE:INNER_TABLE + 0x80] == off[INNER_TABLE:INNER_TABLE + 0x80]
    assert on[OUTER_TABLE:OUTER_TABLE + 0x80] == off[OUTER_TABLE:OUTER_TABLE + 0x80]
    assert on[PALETTE_1_COLORS:PALETTE_1_COLORS + 4] == off[PALETTE_1_COLORS:PALETTE_1_COLORS + 4]


def test_the_caves_screen_keeps_its_colors() -> None:
    """The screen the caves take their colors from is left as it is (cave_palette.py)."""
    image = bytearray(generated(MVP_BASELINE_LEVEL_ENCODING_OFF, GraphicsTheme.OFF))
    image[CAVE_SCREEN_OPERAND] = INNER_SCREENS[0]
    written = {offset for offset, _ in screen_palette_writes(image)}
    assert INNER_TABLE + INNER_SCREENS[0] not in written and INNER_TABLE + INNER_SCREENS[1] in written


@pytest.mark.skipif(not level_encoding.is_available(), reason="needs the level encoder")
def test_the_game_reads_them_through_the_level_encoding() -> None:
    """With Encode level data on, the step runs first: the game's decoded tables hold palette 1."""
    emulator = Emulator(generated(MVP_BASELINE, GraphicsTheme.FESTIVE))
    emulator.new_game()
    assert all(palette(emulator[RAM_TABLE_B + screen]) == FESTIVE_PALETTE for screen in INNER_SCREENS)
    assert all(palette(emulator[RAM_TABLE_A + screen]) == FESTIVE_PALETTE for screen in OUTER_SCREENS)
