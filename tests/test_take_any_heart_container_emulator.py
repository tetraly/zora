"""A heart container taken from the take-any cave at 8 containers, and a fairy taken from it, on PRG0 and PRG1.

TakeCaveItem (zora/rom/fairy_refill.py), which every cave take runs, branched two bytes short of its RTS from
2.0 beta 9 to 2.0.3, onto BVS +6. The heart container taken at 8 containers is the one take that leaves V set
(TakeItem's ADC #$11: $77 + $11 overflows), so that take ran bank 1's bytes after the routine: in 2.0.3
WareGivesNothing's code, whose ISC $BE switched object slot $12 on at 0,0 (a boomerang flying in from the
top-left corner), and Link's state was left at $31 until he left the cave. Here no object slot switches on at
0,0 from the take until well after the lift, Link's state ends at 0 and the take gives the 9th container; and a
fairy, the routine's own item, still refills every heart.
"""
import pytest

from tests.emulator import OBJ_STATE, OBJ_X, OBJ_Y
from tests.needs import needs_base_rom
from tests.test_bait_in_pool import CAVE_ITEM_IDS, CAVE_MODE, HEART_VALUES, ITEM_INACTIVE, Console
from tests.test_cave_takes_emulator import _rom
from zora.model.enums import Destination, Item

REVISIONS = ("prg0", "prg1")
HEART_PARTIAL = 0x670
FULL_PARTIAL = 0xFF
EIGHT_FULL = 0x77                   # HeartValues: containers - 1 high, full hearts - 1 low
NINE_FULL = 0x88
THREE_CONTAINERS_NO_HEARTS = 0x20
THREE_FULL = 0x22
OBJECT_SLOTS = range(1, 0x14)       # every slot but Link's, the room item's ($13) included
LINK_SLOT = 0
LINK_STANDING = 0
AFTER_TAKE_FRAMES = 300             # the lift's $80 frames, the fanfare and two seconds more


def _take_from_take_any(revision: str, item: Item, hearts: int) -> tuple[Console, list[int]]:
    """Take ITEM as the take-any cave's first ware with HeartValues HEARTS; the slots that switched on at 0,0
    in the frames after."""
    rom, screens = _rom(revision, False)
    console = Console(rom)
    console.emu[HEART_VALUES] = hearts
    console.emu[HEART_PARTIAL] = FULL_PARTIAL
    console.enter_cave(screens[Destination.TAKE_ANY])
    position = next(position for position in range(3) if console.emu[CAVE_ITEM_IDS + position] != ITEM_INACTIVE)
    console.emu[CAVE_ITEM_IDS + position] = item
    console.take_ware(position)
    emu = console.emu
    on_at_corner = []
    for _ in range(AFTER_TAKE_FRAMES):
        emu.run(1)
        on_at_corner += [slot for slot in OBJECT_SLOTS
                         if emu[OBJ_STATE + slot] and not emu[OBJ_X + slot] and not emu[OBJ_Y + slot]]
    return console, on_at_corner


@needs_base_rom
@pytest.mark.parametrize("revision", REVISIONS)
def test_the_9th_heart_container_from_a_take_any_cave_brings_no_stray_object(revision: str) -> None:
    console, on_at_corner = _take_from_take_any(revision, Item.HEART_CONTAINER, EIGHT_FULL)
    assert not on_at_corner, sorted(set(on_at_corner))
    assert console.emu[OBJ_STATE + LINK_SLOT] == LINK_STANDING
    assert console.emu[HEART_VALUES] == NINE_FULL
    assert console.emu.mode == CAVE_MODE


@needs_base_rom
@pytest.mark.parametrize("revision", REVISIONS)
def test_a_fairy_from_a_take_any_cave_still_refills_every_heart(revision: str) -> None:
    console, on_at_corner = _take_from_take_any(revision, Item.FAIRY, THREE_CONTAINERS_NO_HEARTS)
    assert not on_at_corner, sorted(set(on_at_corner))
    assert console.emu[HEART_VALUES] == THREE_FULL
    assert console.emu[HEART_PARTIAL] == FULL_PARTIAL
