"""The A button item (asm/fp-aitem-01/) in the emulator, on PRG0 and PRG1: A swings the sword, A uses the item on
A, and the item screen's two modes choose it.

2.0.3's test build never swung the sword on PRG1: AItemInput returns into bank 5's WieldSword through
`LDA #>(WieldSword-1)` / `LDY #<(WieldSword-1)`, an address PRG1 moves 10 bytes on, and the pair of
immediates was not moved with it (revision.SPLIT_POINTERS). The case is the tester's seed (Item Counter and
Show Item Pickups in HUD on), which pins it."""
from functools import cache

import pytest

from tests.emulator import INV_BOOMERANG, ITEMS, MENU_OPEN, MENU_STATE, OBJ_STATE, Button, Emulator
from tests.needs import needs_base_rom
from tests.test_cave_takes_emulator import _base
from zora.generate import pipeline
from zora.rom.base_rom import as_player_rom, using_player_rom

FLAGS = "2I2hwMUISmzGj3B6aIikqhvty57zoeZN06mOuOW3e"
ZORA_FLAGS = "24.cP!!tQ4gGoI90"
SEED = 3304367632
REVISIONS = ("prg0", "prg1")

A_ITEM_SLOT = 0x652D                # AItemSlot: 0 the sword, $80|slot an item
A_ITEM = 0x80
A_MODE = 0x0378                     # the item screen's mode byte: bit 7 A mode
A_MODE_A = 0x80
SWORD_SLOT, ARROW_SLOT, BOW_SLOT, CANDLE_SLOT, ROD_SLOT = 0, 2, 3, 4, 8
BOOMERANG_SLOT = 0                  # SelectedItemSlot's boomerang pseudo-slot
RUPEES = 0x66D
ITEM_OBJECT_SLOTS = range(0x0D, 0x13)      # the sword, its shot and the items' objects
SWORD_OBJECT_SLOT = 0x0D
BOOMERANG_OBJECT_SLOT, FIRE_OBJECT_SLOT, ARROW_OR_ROD_OBJECT_SLOT = 0x0F, 0x10, 0x12
FACE_FRAMES, SETTLE_FRAMES, USE_FRAMES, CLEAR_FRAMES = 8, 10, 6, 90

# The items A uses: (the slot on A, the objects active in the frames after A, as PRG0 makes them). Their
# Wield routines are bank 5's; the boomerang's, the arrow's and the rod's are in the code PRG1 moves
# (revision.A_ITEM_WIELD_TABLE_SITES), the candle's is not.
A_ITEMS = {"boomerang": (BOOMERANG_SLOT, {BOOMERANG_OBJECT_SLOT}), "arrow": (ARROW_SLOT, {ARROW_OR_ROD_OBJECT_SLOT}),
           "candle": (CANDLE_SLOT, {FIRE_OBJECT_SLOT}), "rod": (ROD_SLOT, {ARROW_OR_ROD_OBJECT_SLOT})}


@cache
def rom(revision: str) -> bytes:
    base = _base(revision)
    with using_player_rom(as_player_rom(base)):
        return pipeline.generate_rom(FLAGS, SEED, base, zora_flag_string=ZORA_FLAGS).rom


@cache
def started(revision: str) -> tuple[Emulator, bytes]:
    """A console on the tester's seed, in play with the Wood Sword and every item A is tried with."""
    emu = Emulator(rom(revision))
    emu.new_game()
    for slot in (SWORD_SLOT, ARROW_SLOT, BOW_SLOT, CANDLE_SLOT, ROD_SLOT):
        emu[ITEMS + slot] = 1
    emu[INV_BOOMERANG] = 1
    emu[RUPEES] = 50
    emu.run(FACE_FRAMES, Button.UP)         # a ZORA start faces no direction (FP-ENTR-01)
    emu.run(SETTLE_FRAMES)
    return emu, emu.save()


def console(revision: str) -> Emulator:
    emu, state = started(revision)
    emu.load(state)
    return emu


def used_objects(emu: Emulator, a_item_slot: int) -> set[int]:
    """The item objects that are active after A is pressed with `a_item_slot` on A."""
    emu[A_ITEM_SLOT] = a_item_slot
    emu.run(2)
    emu.run(2, Button.A)
    active: set[int] = set()
    for _ in range(USE_FRAMES):
        emu.run(1)
        active |= {slot for slot in ITEM_OBJECT_SLOTS if emu[OBJ_STATE + slot]}
    emu.run(CLEAR_FRAMES)
    return active


@needs_base_rom
@pytest.mark.parametrize("revision", REVISIONS)
def test_a_swings_the_sword(revision: str) -> None:
    assert used_objects(console(revision), 0) == {SWORD_OBJECT_SLOT}


@needs_base_rom
@pytest.mark.parametrize("item", A_ITEMS)
@pytest.mark.parametrize("revision", REVISIONS)
def test_a_uses_the_item_on_a(revision: str, item: str) -> None:
    slot, objects = A_ITEMS[item]
    assert used_objects(console(revision), A_ITEM | slot) == objects


@needs_base_rom
@pytest.mark.parametrize("revision", REVISIONS)
def test_the_item_screens_two_modes_choose_the_item_on_a(revision: str) -> None:
    """A in the item screen switches to A mode, right chooses A's item (leaving the sword stop), A goes back to
    B mode; closed, A uses the chosen item."""
    emu = console(revision)
    emu[A_ITEM_SLOT] = 0
    emu.press(Button.START)
    emu.run_until(lambda: emu[MENU_STATE] == MENU_OPEN, limit=300)
    emu.run(SETTLE_FRAMES)
    assert not emu[A_MODE] & A_MODE_A
    emu.press(Button.A)
    assert emu[A_MODE] & A_MODE_A
    emu.press(Button.RIGHT)
    chosen = emu[A_ITEM_SLOT]
    assert chosen & A_ITEM, hex(chosen)
    emu.press(Button.A)
    assert not emu[A_MODE] & A_MODE_A and emu[A_ITEM_SLOT] == chosen
    emu.press(Button.START)
    emu.run_until(lambda: emu[MENU_STATE] == 0, limit=300)
    emu.run(SETTLE_FRAMES)
    assert used_objects(emu, chosen) - {SWORD_OBJECT_SLOT}
