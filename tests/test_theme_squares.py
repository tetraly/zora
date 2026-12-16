"""A graphics theme's un-shared overworld squares (zora/rom/theme_squares.py; Festive and Halloween, Tetra, 2026-11-29):
the three squares point at B89's overworld-only tiles $30-$3B, which hold the theme's art there and the
boss tiles in a level; every overworld tile keeps its walkability (the tile test read from the ROM); the
seed is unchanged; and with B89 on the squares stay shared and B89's own bytes are untouched."""
import random
from functools import cache

import pytest

from tests.emulator import OBJ_X, OBJ_Y, ROOM_ID, Button, Emulator, Mode
from zora.flags import codec
from zora.flags.fields import ThreeState
from zora.flags.presets import MVP_BASELINE_LEVEL_ENCODING_OFF
from zora.generate.pipeline import generate_rom
from zora.rom import hidden_tiles
from zora.rom.base_rom import BASE_ROM_PATH, remember_repo_base_rom
from zora.rom.graphics_theme import GraphicsTheme, load_theme, theme_offsets
from zora.rom.layout import BOSS_SET_EXPANSION_SPRITES_ADDRESS
from zora.rom.player_settings import PlayerSettings
from zora.rom.theme_squares import (
    SQUARE_TILES_BYTES,
    TILE_TEST_AT,
    first_tiles,
    theme_square_offsets,
    tile_test,
)
from zora.rom.vanilla_overworld.layouts import primary_squares
from zora.rom.vanilla_overworld.tables import PRIMARY_SQUARES_OW
from zora.rom.vanilla_overworld.walkability import is_walkable, screen_tiles
from zora_export.seed_document import seed_document_for
from zora_export.spoiler_log import spoiler_log

pytestmark = pytest.mark.skipif(not BASE_ROM_PATH.exists(), reason="needs the base ROM")

FESTIVE = GraphicsTheme.FESTIVE
FLAGS = MVP_BASELINE_LEVEL_ENCODING_OFF
SEED = 3
SCREENS = 0x80
# Z1M1's OverworldGfxAsset.WriteData: the stump's upper right, the dungeon entrance's upper and lower right
SQUARES = (0x1E, 0x23, 0x25)


def with_b89(flags: str) -> str:
    settings = codec.decode(flags)
    return codec.encode(type(settings)(dict(settings.options), {**settings.toggles, "B89": ThreeState.ON}))


@cache
def generated(theme: GraphicsTheme, b89: bool = False) -> bytes:
    remember_repo_base_rom()
    flags = with_b89(FLAGS) if b89 else FLAGS
    return generate_rom(flags, SEED, remember_repo_base_rom(), PlayerSettings(graphics_theme=theme)).rom


def tile_test_result(code: bytes, tile: int) -> str:
    """What a tile test (theme_squares.tile_test, or B89's) does with `tile`: "solid" (SEC / RTS) or
    "normal" (on to PRG0's CMP ObjectFirstUnwalkableTile), stepped through its few instructions."""
    pc, carry, zero = 0, False, False
    while True:
        opcode = code[pc]
        if opcode == 0x20:                                  # JSR $EDFA: A is the tile
            pc += 3
        elif opcode == 0xC9:                                # CMP #n
            carry, zero, pc = tile >= code[pc + 1], tile == code[pc + 1], pc + 2
        elif opcode in (0x90, 0xB0, 0xF0):                  # BCC, BCS, BEQ
            taken = {0x90: not carry, 0xB0: carry, 0xF0: zero}[opcode]
            offset = code[pc + 1] - 0x100 if code[pc + 1] & 0x80 else code[pc + 1]
            pc += 2 + (offset if taken else 0)
        elif opcode == 0x38:                                # SEC / RTS
            assert code[pc + 1] == 0x60
            return "solid"
        elif opcode == 0xCD:                                # CMP ObjectFirstUnwalkableTile / RTS
            return "normal"
        else:
            raise AssertionError(f"opcode ${opcode:02X} at {pc}")


def game_walkable(rom: bytes, tile: int) -> bool:
    """The overworld walkability Link meets: the ROM's tile test, then PRG0's rule."""
    test = rom[hidden_tiles.SOLID_ROUTINE + TILE_TEST_AT:hidden_tiles.SOLID_ROUTINE + 0x40]
    return tile_test_result(test, tile) == "normal" and is_walkable(tile)


def test_the_festive_file_holds_three_squares() -> None:
    theme = load_theme(FESTIVE)
    assert theme.overworld_squares == SQUARES
    assert len(theme.overworld_square_tiles) == 3 * 4 * 16
    halloween = load_theme(GraphicsTheme.HALLOWEEN)
    assert halloween.overworld_squares == SQUARES and len(halloween.overworld_square_tiles) == 3 * 4 * 16
    assert halloween.overworld_square_tiles != theme.overworld_square_tiles


def test_the_tile_test_without_exceptions_is_b89s() -> None:
    b89 = hidden_tiles.SOLID_ROUTINE_CODE[TILE_TEST_AT:]
    for tile in range(0x100):
        assert tile_test_result(tile_test(()), tile) == tile_test_result(b89, tile), hex(tile)
    assert {tile for tile in range(0x100) if tile_test_result(tile_test((0x32, 0x36)), tile) == "solid"} == (
        set(range(0x30, 0x40)) - {0x32, 0x36})


def test_festive_points_the_squares_at_its_tiles() -> None:
    rom = generated(FESTIVE)
    assert [primary_squares(rom)[square] for square in SQUARES] == [0x30, 0x34, 0x38]
    assert first_tiles(SQUARES) == {0x1E: 0x30, 0x23: 0x34, 0x25: 0x38}
    tiles = load_theme(FESTIVE).overworld_square_tiles
    boss = rom[BOSS_SET_EXPANSION_SPRITES_ADDRESS:BOSS_SET_EXPANSION_SPRITES_ADDRESS + SQUARE_TILES_BYTES]
    assert rom[hidden_tiles.SQUARES_COPY:hidden_tiles.SQUARES_COPY + SQUARE_TILES_BYTES] == tiles + boss[len(tiles):]
    assert rom[hidden_tiles.BOSSES_COPY:hidden_tiles.BOSSES_COPY + SQUARE_TILES_BYTES] == boss


@pytest.mark.parametrize("theme", [GraphicsTheme.HALLOWEEN, FESTIVE])
def test_every_overworld_tile_keeps_its_walkability(theme: GraphicsTheme) -> None:
    off, on = generated(GraphicsTheme.OFF), generated(theme)
    moved = 0
    for screen in range(SCREENS):
        for row_off, row_on in zip(screen_tiles(off, screen), screen_tiles(on, screen), strict=True):
            for tile_off, tile_on in zip(row_off, row_on, strict=True):
                assert game_walkable(on, tile_on) == is_walkable(tile_off), (hex(screen), hex(tile_off), hex(tile_on))
                moved += tile_off != tile_on
    assert moved


def test_the_seed_and_its_spoiler_log_are_unchanged() -> None:
    off, on = generated(GraphicsTheme.OFF), generated(FESTIVE)
    assert {offset for offset, (a, b) in enumerate(zip(off, on, strict=True)) if a != b} <= theme_offsets(FESTIVE)
    assert spoiler_log(seed_document_for(on, FLAGS, SEED, "")) == spoiler_log(seed_document_for(off, FLAGS, SEED, ""))


def test_with_b89_on_the_squares_stay_shared() -> None:
    off, on = generated(GraphicsTheme.OFF, b89=True), generated(FESTIVE, b89=True)
    assert [primary_squares(on)[square] for square in SQUARES] == [primary_squares(remember_repo_base_rom())[square]
                                                                   for square in SQUARES]
    changed = {offset for offset, (a, b) in enumerate(zip(off, on, strict=True)) if a != b}
    # B89's copy of the boss tiles holds the theme's boss art, as the boss tiles themselves do
    bosses_copy = set(range(hidden_tiles.BOSSES_COPY, hidden_tiles.BOSSES_COPY + hidden_tiles.BOSS_TILES_SIZE))
    assert changed and not changed & (theme_square_offsets(SQUARES) - bosses_copy)
    boss = on[BOSS_SET_EXPANSION_SPRITES_ADDRESS:BOSS_SET_EXPANSION_SPRITES_ADDRESS + hidden_tiles.BOSS_TILES_SIZE]
    assert on[hidden_tiles.BOSSES_COPY:hidden_tiles.BOSSES_COPY + hidden_tiles.BOSS_TILES_SIZE] == boss


# --- in the emulator -------------------------------------------------------------------------------

CUR_LEVEL, IS_UPDATING_MODE, GAME_MODE, GAME_SUBMODE = 0x10, 0x11, 0x12, 0x13
UNDERGROUND_EXIT_TYPE, LEAVE_CAVE_MODE, HEART_VALUES, MANY_HEARTS = 0x5A, 0x0A, 0x66F, 0xFF
PPU_CONTROL = 0xFF
BACKGROUND_TABLE_BIT = 0x10
TILE_BYTES = 16
WALK_STEPS, STEP_FRAMES, WALKS, WALKED_SCREENS = 250, 12, 3, 2


def _play(emu: Emulator) -> None:
    emu.run_until(lambda: emu.mode == Mode.PLAY and emu[IS_UPDATING_MODE] == 1, limit=900)


def _background_tiles(emu: Emulator, first: int, count: int) -> bytes:
    table = 0x1000 if emu[PPU_CONTROL] & BACKGROUND_TABLE_BIT else 0
    start = table + first * TILE_BYTES
    return emu.pattern_tables()[start:start + count * TILE_BYTES]


def _on_screen(rom: bytes, screen: int) -> Emulator:
    emu = Emulator(rom)
    emu.new_game()
    _play(emu)
    emu[ROOM_ID], emu[CUR_LEVEL], emu[UNDERGROUND_EXIT_TYPE] = screen, 0, 1
    emu[GAME_MODE], emu[GAME_SUBMODE], emu[IS_UPDATING_MODE] = LEAVE_CAVE_MODE, 0, 0
    _play(emu)
    return emu


def _walk(rom: bytes, screen: int, seed: int) -> list[tuple[int, int, int]]:
    """Link's place each frame over a seeded random walk (a direction held for STEP_FRAMES frames at a
    time), with his hearts kept full."""
    emu = _on_screen(rom, screen)
    rng = random.Random(seed)
    trace = []
    for _ in range(WALK_STEPS):
        direction = rng.choice((Button.UP, Button.DOWN, Button.LEFT, Button.RIGHT))
        for _ in range(STEP_FRAMES):
            emu[HEART_VALUES] = MANY_HEARTS
            emu.run(1, direction)
            trace.append((emu[ROOM_ID], emu[OBJ_X], emu[OBJ_Y]))
    return trace


def _screens_with_moved_squares(rom: bytes) -> list[int]:
    """The screens that draw the moved squares, the most first."""
    new_tiles = set(range(0x30, 0x3C))
    counts = {screen: sum(tile in new_tiles for row in screen_tiles(rom, screen) for tile in row)
              for screen in range(SCREENS)}
    return sorted((screen for screen, count in counts.items() if count), key=lambda screen: -counts[screen])


@pytest.mark.slow
def test_the_overworld_draws_the_squares_and_a_level_the_bosses() -> None:
    rom = generated(FESTIVE)
    emu = _on_screen(rom, _screens_with_moved_squares(rom)[0])
    assert _background_tiles(emu, 0x30, 12) == load_theme(FESTIVE).overworld_square_tiles
    emu[CUR_LEVEL] = 1
    emu[GAME_MODE], emu[GAME_SUBMODE], emu[IS_UPDATING_MODE] = Mode.LOAD_LEVEL, 0, 0
    _play(emu)
    boss = rom[BOSS_SET_EXPANSION_SPRITES_ADDRESS:BOSS_SET_EXPANSION_SPRITES_ADDRESS + SQUARE_TILES_BYTES]
    assert _background_tiles(emu, 0x30, 16) == boss


@pytest.mark.slow
def test_link_walks_as_with_the_squares_shared() -> None:
    """The same walk on screens with the moved squares, against the same ROM with PRG0's squares back
    (the same code, so the same timing): Link goes exactly the same way."""
    rom = generated(FESTIVE)
    shared = bytearray(rom)
    for square in SQUARES:
        shared[PRIMARY_SQUARES_OW.file_offset + square] = primary_squares(remember_repo_base_rom())[square]
    for screen in _screens_with_moved_squares(rom)[:WALKED_SCREENS]:
        for seed in range(WALKS):
            assert _walk(rom, screen, seed) == _walk(bytes(shared), screen, seed), (hex(screen), seed)
