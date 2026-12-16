"""Wares the player can't gain from (Tetra's ruling, 2026-12-01; asm/fp-prog-01's WareGivesNothing), in the
emulator, on PRG0 and PRG1. fp-prog-01 is in every ROM, so the ROMs are ZORA's own output:

  - A shop shows a permanent item the player owns with a blank price (price 0; the three price tiles are blank
    while its neighbor's price is drawn), and sells it for nothing, the inventory unchanged.
  - With Progressive Items off, a graded ware at or below the level owned is free the same way: a wooden sword
    with the white sword, a blue ring with the red.
  - The reported seed (2.0.2's strings, Z1R oIlzGfv7V85bxG6s7hnqRzftj0pY47Rzxip2P and ZORA 23.HTrecF0ZMOBis,
    seed 3759644435, generated on main): after the magical sword was found elsewhere, its Magical Sword cave
    shows the sword (it looked empty in 2.0.2); taking it changes nothing and empties the cave.
  - Item Counter, on in that seed, counts a single-item cave that shows an owned ware once it is taken: the
    white-sword cave's arrows with the silver arrows held (that seed's Magical Sword cave is not a counted
    place).
  - A take-any cave with an owned ware: taking it ends the cave, the player's choice (this reopens
    tetraly/zora#13 on purpose).

A test ware is placed in the overworld level block in work RAM (LevelBlockAttrsE, which InitCaveContinue reads
when the cave opens), and each cave's screen is read from the same block (LevelBlockAttrsB's destination)."""
from functools import cache

import pytest

from tests.emulator import ITEMS
from tests.needs import needs_base_rom
from tests.test_bait_in_pool import CAVE_ITEM_IDS, CAVE_MODE, ITEM_INACTIVE, Console
from tests.test_item_counter_emulator import areas, settle, shown
from zora.flags import zora_flags
from zora.flags.fields import ThreeState
from zora.flags.presets import MVP_BASELINE_LEVEL_ENCODING_OFF
from zora.generate.pipeline import generate_rom
from zora.model.enums import Destination, Item
from zora.rom import inventory
from zora.rom.base_rom import PRG1_ROM_PATH, remember_repo_base_rom

pytestmark = [needs_base_rom, pytest.mark.slow]

REPORTED_FLAGS = "oIlzGfv7V85bxG6s7hnqRzftj0pY47Rzxip2P"
REPORTED_ZORA = "23.HTrecF0ZMOBis"
REPORTED_SEED = 3759644435
PLAIN_SEED = 1
PLAIN_ZORA = zora_flags.encode(zora_flags.ZoraFlags(item_counter=ThreeState.ON))   # Progressive Items off

# Work RAM: the overworld level block (the pinned disassembly's Variables.inc), and cave RAM (CaveVars.inc)
LEVEL_BLOCK_ATTRS_B = 0x68FE         # bits 2-7: the screen's cave
LEVEL_BLOCK_ATTRS_E = 0x6A7E         # caves $10 and on: three wares each, then their prices 60 bytes on
CAVE_PRICES_IN_BLOCK = 60
DESTINATION_SHIFT, DESTINATION_MASK = 2, 0x3F
OVERWORLD_SCREENS = 0x80
WARES = 3
CAVE_FLAG_MASK = 0xC0
CAVE_PRICES = 0x430
INV_RUPEES = 0x66D
HEART_VALUES = 0x66F                 # high nibble: heart containers - 1
PRICE_ROW = 0x22CA                   # the first ware's price digits; each ware's are 4 tiles on
PRICE_DIGITS = 3
BLANK_TILE = 0x24
TEST_PRICE = 80
SETTLE_FRAMES = 120

# Items slots (the game's Items, $0657 on)
SWORD_SLOT, ARROW_SLOT, BOW_SLOT, RING_SLOT = 0x00, 0x02, 0x03, 0x0B
WHITE_SWORD_LEVEL, MAGICAL_SWORD_LEVEL, SILVER_ARROW_LEVEL, RED_RING_LEVEL = 2, 3, 2, 2


def _base(revision: str) -> bytes:
    if revision == "prg0":
        return remember_repo_base_rom()
    if not PRG1_ROM_PATH.exists():
        pytest.skip(f"needs {PRG1_ROM_PATH.name}")
    remember_repo_base_rom()
    return PRG1_ROM_PATH.read_bytes()


@cache
def reported_rom(revision: str) -> bytes:
    return generate_rom(REPORTED_FLAGS, REPORTED_SEED, _base(revision), zora_flag_string=REPORTED_ZORA).rom


@cache
def plain_rom(revision: str) -> bytes:
    """Progressive Items off (the MVP baseline's, and no ZORA flag turns it on)."""
    return generate_rom(MVP_BASELINE_LEVEL_ENCODING_OFF, PLAIN_SEED, _base(revision), zora_flag_string=PLAIN_ZORA).rom


class Cave:
    """A console in play on a new file, with full rupees and every heart, before a cave."""

    def __init__(self, rom: bytes) -> None:
        self.console = Console(rom)
        self.emu = self.console.emu

    def screens_of(self, destination: Destination) -> list[int]:
        """The overworld screens whose cave is `destination` (two may share one)."""
        return [screen for screen in range(OVERWORLD_SCREENS)
                if self.emu[LEVEL_BLOCK_ATTRS_B + screen] >> DESTINATION_SHIFT & DESTINATION_MASK == destination]

    def screen_of(self, destination: Destination) -> int:
        return self.screens_of(destination)[0]

    def place(self, destination: Destination, position: int, item: int, price: int) -> None:
        """Put `item` at `price` in the cave's ware `position`, its cave flags kept."""
        ware = LEVEL_BLOCK_ATTRS_E + (destination - Destination.WOOD_SWORD_CAVE) * WARES + position
        self.emu[ware] = self.emu[ware] & CAVE_FLAG_MASK | item
        self.emu[ware + CAVE_PRICES_IN_BLOCK] = price

    def enter(self, destination: Destination, screen: int | None = None) -> None:
        self.console.enter_cave(self.screen_of(destination) if screen is None else screen)
        settle(self.emu, SETTLE_FRAMES)                  # the price row's transfer and the counter

    def ware(self, position: int) -> int:
        return self.emu[CAVE_ITEM_IDS + position] & DESTINATION_MASK

    def price(self, position: int) -> int:
        return self.emu[CAVE_PRICES + position]

    def price_tiles(self, position: int) -> bytes:
        return self.emu.nametable(PRICE_ROW + 4 * position, PRICE_DIGITS)

    def take(self, position: int) -> None:
        self.console.take_ware(position)
        settle(self.emu, SETTLE_FRAMES)

    def screen_taken(self, screen: int) -> bool:
        return bool(self.emu[inventory.room_flags(0) + screen] & inventory.ITEM_TAKEN)


REVISIONS = pytest.mark.parametrize("revision", ["prg0", "prg1"])


@REVISIONS
def test_a_shop_sells_an_owned_bow_free_with_a_blank_price(revision: str) -> None:
    cave = Cave(reported_rom(revision))
    cave.emu[ITEMS + BOW_SLOT] = 1
    cave.place(Destination.SHOP_1, 0, Item.BOW, TEST_PRICE)
    cave.place(Destination.SHOP_1, 1, Item.BOMBS, TEST_PRICE)
    cave.enter(Destination.SHOP_1)
    assert (cave.ware(0), cave.price(0), cave.price(1)) == (Item.BOW, 0, TEST_PRICE)
    assert set(cave.price_tiles(0)) == {BLANK_TILE}
    assert set(cave.price_tiles(1)) != {BLANK_TILE}
    rupees = cave.emu[INV_RUPEES]
    cave.take(0)
    assert cave.emu[CAVE_ITEM_IDS] == ITEM_INACTIVE
    assert (cave.emu[INV_RUPEES], cave.emu[ITEMS + BOW_SLOT]) == (rupees, 1)
    assert cave.emu.mode == CAVE_MODE and not cave.emu.nes.has_crashed


@REVISIONS
@pytest.mark.parametrize(("slot", "level", "item"), [(SWORD_SLOT, WHITE_SWORD_LEVEL, Item.WOOD_SWORD),
                                                     (RING_SLOT, RED_RING_LEVEL, Item.BLUE_RING)],
                         ids=["wooden-sword-with-white", "blue-ring-with-red"])
def test_with_progressive_items_off_a_lower_graded_ware_is_free(revision: str, slot: int, level: int,
                                                                 item: Item) -> None:
    cave = Cave(plain_rom(revision))
    cave.emu[ITEMS + slot] = level
    cave.place(Destination.SHOP_2, 0, item, TEST_PRICE)
    cave.enter(Destination.SHOP_2)
    assert (cave.ware(0), cave.price(0)) == (item, 0)
    assert set(cave.price_tiles(0)) == {BLANK_TILE}
    rupees = cave.emu[INV_RUPEES]
    cave.take(0)
    assert (cave.emu[INV_RUPEES], cave.emu[ITEMS + slot]) == (rupees, level)


@REVISIONS
def test_the_reported_magical_sword_cave_shows_its_sword_after_the_magical_sword_was_found(revision: str) -> None:
    """In 2.0.2 the cave looked empty once the magical sword was found in a level."""
    cave = Cave(reported_rom(revision))
    cave.emu[ITEMS + SWORD_SLOT] = MAGICAL_SWORD_LEVEL
    cave.enter(Destination.MAGICAL_SWORD_CAVE)
    position = next(position for position in range(WARES) if cave.ware(position) != DESTINATION_MASK)
    assert cave.ware(position) == Item.MAGICAL_SWORD
    cave.take(position)
    assert cave.emu[ITEMS + SWORD_SLOT] == MAGICAL_SWORD_LEVEL
    assert cave.screen_taken(cave.screen_of(Destination.MAGICAL_SWORD_CAVE))


@REVISIONS
def test_item_counter_counts_a_single_item_cave_that_shows_an_owned_ware(revision: str) -> None:
    """The reported seed's white-sword cave, one of the overworld's counted places, holds the arrows. With the
    silver arrows held it shows them free; taken, the counter goes up one. In 2.0.2 the ware was hidden, and
    the overworld's count never reached its total."""
    rom = reported_rom(revision)
    cave = Cave(rom)
    screen = cave.screen_of(Destination.WHITE_SWORD_CAVE)
    overworld_places = areas(rom)[0][1]
    assert screen in overworld_places
    cave.emu[ITEMS + ARROW_SLOT] = SILVER_ARROW_LEVEL
    cave.enter(Destination.WHITE_SWORD_CAVE)
    position = next(position for position in range(WARES) if cave.ware(position) != DESTINATION_MASK)
    assert cave.ware(position) == Item.SILVER_ARROWS
    assert shown(cave.emu) == (0, len(overworld_places))
    cave.take(position)
    assert cave.emu[ITEMS + ARROW_SLOT] == SILVER_ARROW_LEVEL
    assert cave.screen_taken(screen)
    assert shown(cave.emu) == (1, len(overworld_places))


@REVISIONS
def test_a_take_any_cave_with_an_owned_ware_ends_when_it_is_taken(revision: str) -> None:
    """The player's choice: an owned bow in the take-any cave costs the cave's one take (tetraly/zora#13,
    reopened by Tetra's ruling of 2026-12-01)."""
    cave = Cave(reported_rom(revision))
    cave.emu[ITEMS + BOW_SLOT] = 1
    cave.place(Destination.TAKE_ANY, 0, Item.BOW, 0)
    cave.place(Destination.TAKE_ANY, 2, Item.HEART_CONTAINER, 0)
    containers = cave.emu[HEART_VALUES]
    cave.enter(Destination.TAKE_ANY)
    assert (cave.ware(0), cave.ware(2)) == (Item.BOW, Item.HEART_CONTAINER)
    cave.take(0)
    assert cave.screen_taken(cave.screen_of(Destination.TAKE_ANY))
    assert (cave.emu[ITEMS + BOW_SLOT], cave.emu[HEART_VALUES]) == (1, containers)
    assert cave.ware(2) == Item.HEART_CONTAINER and cave.emu[CAVE_ITEM_IDS] == ITEM_INACTIVE
