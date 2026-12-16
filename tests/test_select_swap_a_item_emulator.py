"""Select swap skips the A button's item (asm/fp-hot-01/bank_02.s, asm/settings/select-swap-only/), in the
emulator on PRG0 and PRG1, under both Select button choices that change the B item: Toggle (the default, in its
item mode) and Swap only.

Reported on 2.0.3: with an item on A, Select could move B onto that same item, so A and B held the same item.
HotKeyFrame now searches once more from the slot it reached when that slot is A's item (AItemSlot = $80 + the
slot), which lands back on B's own slot when A's item is the only other one. Select only cycles forward, so there
is one direction to test. Select swap calls into bank 5, which PRG1 moves, hence both releases."""
from itertools import pairwise

import pytest

from tests.emulator import INV_BOMBS, INV_BOOMERANG, INV_RECORDER, PAUSED, SELECTED_ITEM_SLOT, Button, Emulator
from tests.needs import needs_base_rom
from tests.test_prg1_patches_emulator import REVISIONS, rom
from zora.rom.player_settings import PlayerSettings, SelectSwap

CHOICES = {"toggle": PlayerSettings(select_swap=SelectSwap.TOGGLE),
           "swap_only": PlayerSettings(select_swap=SelectSwap.SWAP_ONLY)}

A_ITEM_SLOT = 0x652D                # fp-aitem-01's AItemSlot: 0 the sword, $80 + slot an item
ITEM_ON_A = 0x80
SWORD_ON_A = 0
BOOMERANG_SLOT, BOMB_SLOT = 0, 1    # SelectedItemSlot values (the boomerang's is a pseudo-slot)
FACE_FRAMES, SETTLE_FRAMES = 8, 5
PRESSES = 6


def started(revision: str, choice: str, *, recorder: bool = True) -> Emulator:
    """A new file holding the boomerang and bombs (and the recorder), B on the boomerang, facing up."""
    emu = Emulator(rom(revision, "", CHOICES[choice]))
    emu.new_game()
    emu.run(FACE_FRAMES, Button.UP)
    emu[INV_BOOMERANG] = 1
    emu[INV_BOMBS] = 4
    emu[INV_RECORDER] = int(recorder)
    emu[SELECTED_ITEM_SLOT] = BOOMERANG_SLOT
    emu.run(SETTLE_FRAMES)
    return emu


def select_presses(emu: Emulator, a_item: int, count: int = PRESSES) -> list[int]:
    """B's slot after each Select press with `a_item` on A; checks Select never paused and left A alone."""
    emu[A_ITEM_SLOT] = a_item
    emu.run(2)
    slots = []
    for _ in range(count):
        for buttons, frames in ((Button.SELECT, 2), (Button(0), 6)):
            for _ in range(frames):
                emu.run(1, buttons)
                assert not emu[PAUSED]
        slots.append(emu[SELECTED_ITEM_SLOT])
    assert emu[A_ITEM_SLOT] == a_item
    return slots


def full_cycle(revision: str, choice: str) -> list[int]:
    """B's slots with the sword on A: the boomerang, bombs and the recorder in turn."""
    return select_presses(started(revision, choice), SWORD_ON_A)


@needs_base_rom
@pytest.mark.parametrize("choice", CHOICES)
@pytest.mark.parametrize("revision", REVISIONS)
def test_with_the_sword_on_a_select_skips_nothing(revision: str, choice: str) -> None:
    """A in its default mode: Select visits every B item, as before the fix."""
    cycle = full_cycle(revision, choice)
    assert len(set(cycle)) == 3 and cycle[:3] == cycle[3:], cycle
    assert cycle[0] == BOMB_SLOT and cycle[2] == BOOMERANG_SLOT, cycle


@needs_base_rom
@pytest.mark.parametrize("a_slot", [BOMB_SLOT, BOOMERANG_SLOT], ids=["bombs", "boomerang"])
@pytest.mark.parametrize("choice", CHOICES)
@pytest.mark.parametrize("revision", REVISIONS)
def test_select_skips_the_item_on_a(revision: str, choice: str, a_slot: int) -> None:
    """The report's case: an item on A, then Select until B would reach it. B never takes A's item and visits
    the other two in turn (the boomerang checks pseudo-slot 0, AItemSlot $80)."""
    others = [slot for slot in full_cycle(revision, choice)[:3] if slot != a_slot]
    emu = started(revision, choice)
    if a_slot == BOOMERANG_SLOT:
        emu[SELECTED_ITEM_SLOT] = BOMB_SLOT
    slots = select_presses(emu, ITEM_ON_A | a_slot)
    assert a_slot not in slots, slots
    assert set(slots) == set(others) and all(a != b for a, b in pairwise(slots)), slots


@needs_base_rom
@pytest.mark.parametrize("choice", CHOICES)
@pytest.mark.parametrize("revision", REVISIONS)
def test_when_a_holds_the_only_other_item_select_leaves_b(revision: str, choice: str) -> None:
    """The boomerang and bombs only, bombs on A: B stays on the boomerang at every press."""
    emu = started(revision, choice, recorder=False)
    assert select_presses(emu, ITEM_ON_A | BOMB_SLOT) == [BOOMERANG_SLOT] * PRESSES
