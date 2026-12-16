"""A graphics theme's un-shared overworld squares (Festive and Halloween, Tetra, 2026-11-29): Z1M1's own look for the
squares whose tiles the game shares between two places.

PRG0 draws some squares with tiles another square draws too: the stump's (the big tree's) upper right
shares its right column with its lower left's left column, and the dungeon entrance's upper and lower
right share theirs with the entrance's left edge. Nintendo's art fits both places; a theme's art fits
one, so Z1M1 points those squares (PrimarySquaresOW) at twelve new tiles. ZORA draws the same twelve
tiles, but from Change Hidden OW Tiles' overworld-only tiles $30-$3B (B89, zora/rom/hidden_tiles.py),
because Z1M1's $50-$5B hold ZORA's own tiles (graphics_theme.RESERVED_BACKGROUND_TILES):

  1. The swap (FP-VIS-01 step 4, the same routine, at the same site): each level load sends background
     tiles $30-$3F from one of two 256-byte copies, the theme's squares (and the ROM's own $3C-$3F) on
     the overworld, else the ROM's own tiles $30-$3F (the boss tiles).
  2. The squares: each moved square's PrimarySquaresOW entry becomes its first new tile.
  3. Collision as before: the game tells walkable tiles by number (below $89, or one of WalkableTiles),
     and $30-$3B are below $89, so Link's shove and step tests go through FP-VIS-01 step 2's hooks to a
     tile test that treats $30-$3F as unwalkable except the new tiles whose old tiles were walkable
     (WALKABLE_EXCEPTIONS). Every overworld tile keeps its walkability, so ZORA's walk model and the
     seed are unchanged.

B89 uses the same tiles, routines and sites for its secret squares, so with B89 on (its swap already in
the ROM) the theme leaves the squares shared, its tiles as they are. Written after generation
(graphics_theme.theme_after_generation), so the generation never sees it."""
from __future__ import annotations

from .hidden_tiles import (
    BOSS_TILES_SIZE,
    BOSSES_COPY,
    FIX_03_JMP_OPERAND,
    SHOVE_HOOK,
    SHOVE_TEST,
    SOLID_ROUTINE,
    SOLID_ROUTINE_CODE,
    SQUARE_TILES,
    SQUARES_COPY,
    STEP_HOOK,
    STEP_TEST,
    SWAP_ROUTINE,
    SWAP_ROUTINE_CODE,
    SWAP_ROUTINE_CPU,
    TRANSFER_LEVEL_PATTERN_BLOCKS,
)
from .layout import BOSS_SET_EXPANSION_SPRITES_ADDRESS
from .vanilla_overworld.layouts import TILES_PER_SQUARE, square_tiles
from .vanilla_overworld.tables import PRIMARY_SQUARES_OW
from .vanilla_overworld.walkability import is_walkable

Writes = list[tuple[int, bytes]]
TILE_BYTES = 16
FIRST_TILE = SQUARE_TILES.start                     # the squares' tiles start at background tile $30
# FP-VIS-01 step 2's routine: its two callers, then the tile test they JSR to (bank 4 $BE16)
TILE_TEST_AT = 0x16
FETCH_TILE = bytes.fromhex("20faed")                # JSR $EDFA, the test's first instruction
assert SOLID_ROUTINE_CODE[TILE_TEST_AT:TILE_TEST_AT + len(FETCH_TILE)] == FETCH_TILE
# The space the routine may take (bank 4 $BE00-$BE3F, site "hidden-tiles-solid" in asm/rom_space.toml)
SOLID_ROUTINE_SPACE = 0x40
CMP_IMMEDIATE, BCC, BCS, BEQ = 0xC9, 0x90, 0xB0, 0xF0
SEC_RTS = bytes.fromhex("3860")
COMPARE_FIRST_UNWALKABLE_RTS = bytes.fromhex("cd4a0360")     # CMP ObjectFirstUnwalkableTile / RTS


def first_tiles(squares: tuple[int, ...]) -> dict[int, int]:
    """Each moved square's first new tile: four per square, from $30, in the theme's order."""
    return {square: FIRST_TILE + TILES_PER_SQUARE * place for place, square in enumerate(squares)}


def walkable_exceptions(rom: bytes | bytearray, squares: tuple[int, ...]) -> tuple[int, ...]:
    """The new tiles whose old tiles were walkable, read from the squares as the ROM draws them now."""
    return tuple(first + position for square, first in first_tiles(squares).items()
                 for position, tile in enumerate(square_tiles(bytes(rom), square)) if is_walkable(tile))


def tile_test(exceptions: tuple[int, ...]) -> bytes:
    """Carry set for a tile $30-$3F not in `exceptions` (unwalkable), else PRG0's own test (CMP
    ObjectFirstUnwalkableTile): JSR $EDFA, then each CMP #n / branch to the last four bytes."""
    checks = [(SQUARE_TILES.start, BCC), (SQUARE_TILES.stop, BCS), *((tile, BEQ) for tile in exceptions)]
    code = bytearray(FETCH_TILE)
    normal_at = len(FETCH_TILE) + 4 * len(checks) + len(SEC_RTS)
    for value, branch in checks:
        code += bytes([CMP_IMMEDIATE, value, branch, normal_at - (len(code) + 4)])
    return bytes(code + SEC_RTS + COMPARE_FIRST_UNWALKABLE_RTS)


def b89_is_on(rom: bytes | bytearray) -> bool:
    """FP-FIX-03's jump already goes to the swap: B89 wrote it (or this theme did)."""
    jump = int.from_bytes(rom[FIX_03_JMP_OPERAND:FIX_03_JMP_OPERAND + 2], "little")
    assert jump in (TRANSFER_LEVEL_PATTERN_BLOCKS, SWAP_ROUTINE_CPU), "FP-FIX-03's jump is not its own"
    return jump == SWAP_ROUTINE_CPU


def theme_square_writes(rom: bytes | bytearray, squares: tuple[int, ...], tiles: bytes) -> Writes:
    """Steps 1 to 3 on a finished image in PRG0's layout; nothing with B89 on."""
    if not squares or b89_is_on(rom):
        return []
    assert len(tiles) == TILE_BYTES * TILES_PER_SQUARE * len(squares) <= SQUARE_TILES_BYTES
    boss_tiles = bytes(rom[BOSS_SET_EXPANSION_SPRITES_ADDRESS:BOSS_SET_EXPANSION_SPRITES_ADDRESS + BOSS_TILES_SIZE])
    overworld = tiles + boss_tiles[len(tiles):]
    routine = SOLID_ROUTINE_CODE[:TILE_TEST_AT] + tile_test(walkable_exceptions(rom, squares))
    assert len(routine) <= SOLID_ROUTINE_SPACE
    writes = [(SWAP_ROUTINE, SWAP_ROUTINE_CODE), (SQUARES_COPY, overworld), (BOSSES_COPY, boss_tiles),
              (FIX_03_JMP_OPERAND, SWAP_ROUTINE_CPU.to_bytes(2, "little")),
              (SHOVE_TEST, SHOVE_HOOK), (STEP_TEST, STEP_HOOK), (SOLID_ROUTINE, routine)]
    writes += [(PRIMARY_SQUARES_OW.file_offset + square, bytes([first]))
               for square, first in first_tiles(squares).items()]
    return writes


SQUARE_TILES_BYTES = TILE_BYTES * len(SQUARE_TILES)


def theme_square_offsets(squares: tuple[int, ...]) -> set[int]:
    """Every file offset theme_square_writes may change."""
    if not squares:
        return set()
    sites = [(SWAP_ROUTINE, len(SWAP_ROUTINE_CODE)), (SQUARES_COPY, SQUARE_TILES_BYTES),
             (BOSSES_COPY, BOSS_TILES_SIZE), (FIX_03_JMP_OPERAND, 2), (SHOVE_TEST, len(SHOVE_HOOK)),
             (STEP_TEST, len(STEP_HOOK)), (SOLID_ROUTINE, SOLID_ROUTINE_SPACE),
             *((PRIMARY_SQUARES_OW.file_offset + square, 1) for square in squares)]
    return {offset + position for offset, length in sites for position in range(length)}
