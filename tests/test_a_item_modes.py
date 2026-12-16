"""The item screen's two modes (asm/fp-aitem-01/): their hook sites, their slots and their mode byte.

B mode is the original game's; A switches to A mode, where left/right choose the A item. Each frame
UpdateMenuActive calls bank 5's AModeMenu in place of UpdateSubmenuSelection, and every opening of the
item screen goes through AModeOpen, which zeroes the mode byte ($0378) before UpdateMenuCommon1's
HideAllSprites. What the modes do on screen is checked in the emulator by hand.
"""
from typing import Any

import pytest

from tests.test_revision import needs_both, patch_writes, prg0, prg1
from tests.test_rom_space import rom_space
from zora.rom.base_rom import piece_bytes, remember_base_rom
from zora.rom.code_patch_data import PATCHES
from zora.rom.revision import Revision, in_prg0_layout, move_of, prg1_offset

A_ITEM = "fp-aitem-01"
JSR = 0x20

# The two hooks into bank 5's item screen: (file offset, PRG0's bytes there, the call ZORA writes).
UPDATE_SUBMENU_SELECTION = 0xB726           # bank 5, the cursor routine AModeMenu calls
HIDE_ALL_SPRITES = 0xE5F7                   # bank 7, the call AModeOpen ends with
ITEM_SCREEN_HOOK = 0x140E7                  # UpdateMenuActive's JSR UpdateSubmenuSelection ($80D7)
OPENING_HOOK = 0x14048                      # UpdateMenuCommon1's JSR HideAllSprites ($8038)
HOOK_SITES = {ITEM_SCREEN_HOOK: UPDATE_SUBMENU_SELECTION, OPENING_HOOK: HIDE_ALL_SPRITES}

# The segments and the slots they fill exactly (asm/rom_space.toml; docs/rom-map.md).
SLOTS = {"ZORA_FP_AITEM_01_MODE": (6, 0xB400, 0xB562),
         "ZORA_FP_AITEM_01_MENU": (5, 0xBDB2, 0xBDBF),
         "ZORA_FP_AITEM_01_OPEN": (5, 0xBEF7, 0xBEFE)}
AMODE_MENU = 0xBDB2
AMODE_OPEN = 0xBEF7

# The mode byte, and the reset's clear of it: ClearRam (bank 5 $B4E8) starts with
# `LDA #$07 / LDY #$FE / JSR ClearRam0300UpTo`, which zeroes $0300-$07FE.
AMODE = 0x0378
CLEAR_RAM = 0x174F8
CLEAR_RAM_CALL = bytes.fromhex("a907a0fe2008e6")
CLEARED_RAM = range(0x0300, 0x07FF)
ABSOLUTE_AMODE = AMODE.to_bytes(2, "little")
ABSOLUTE_OPCODES = frozenset({0x0D, 0x2C, 0x2D, 0x4D, 0x6D, 0x8D, 0x8E, 0x8C, 0xAD, 0xAE, 0xAC, 0xCD, 0xCE, 0xEE})


def _bank_file_offset(bank: int, cpu: int) -> int:
    return int(rom_space().file_offset(bank, cpu))


def _pieces() -> dict[int, bytes]:
    remember_base_rom(prg0())
    return {offset: piece_bytes(piece) for offset, piece in PATCHES[A_ITEM]}


def _byte_at(offset: int) -> int:
    for start, code in _pieces().items():
        if start <= offset < start + len(code):
            return code[offset - start]
    return prg0()[offset]


def _jsr(target: int) -> bytes:
    return bytes([JSR]) + target.to_bytes(2, "little")


@needs_both
@pytest.mark.parametrize("revision", list(Revision), ids=lambda revision: revision.name)
@pytest.mark.parametrize("site", HOOK_SITES, ids=hex)
def test_each_hook_site_holds_the_call_it_replaces(revision: Revision, site: int) -> None:
    """On PRG0 and on PRG1 (in PRG0's layout, which generation works in), the hook sites hold the
    game's own JSR, and neither the site nor its target is code PRG1 moves."""
    game = in_prg0_layout(prg1() if revision is Revision.PRG1 else prg0(), revision)
    assert game[site:site + 3] == _jsr(HOOK_SITES[site])
    assert move_of(site) is None
    if revision is Revision.PRG1:
        assert prg1()[prg1_offset(site):prg1_offset(site) + 3] == _jsr(HOOK_SITES[site])


def test_the_hooks_call_the_modes_routines() -> None:
    """ZORA's bytes at the two sites: JSR AModeMenu and JSR AModeOpen."""
    image = bytes(_byte_at(offset) for offset in range(ITEM_SCREEN_HOOK, ITEM_SCREEN_HOOK + 3))
    assert image == _jsr(AMODE_MENU)
    image = bytes(_byte_at(offset) for offset in range(OPENING_HOOK, OPENING_HOOK + 3))
    assert image == _jsr(AMODE_OPEN)


def test_amode_open_zeroes_the_mode_byte_then_hides_the_sprites() -> None:
    """LDA #$00 / STA $0378 / JMP HideAllSprites."""
    code = _pieces()[_bank_file_offset(5, AMODE_OPEN)]
    assert code == bytes([0xA9, 0x00, 0x8D, *ABSOLUTE_AMODE, 0x4C, *HIDE_ALL_SPRITES.to_bytes(2, "little")])


@pytest.mark.parametrize("segment", SLOTS)
def test_each_segment_fills_its_slot_exactly(segment: str) -> None:
    """The slots claim exactly what the code assembles to."""
    bank, first, last = SLOTS[segment]
    space: Any = rom_space().table()
    slot = space.slot(segment, bank, first)
    assert slot is not None and (slot.last, slot.owner) == (last, f"series:{A_ITEM}")
    start = _bank_file_offset(bank, first)
    assert len(_pieces()[start]) == last - first + 1


@needs_both
@pytest.mark.parametrize("revision", list(Revision), ids=lambda revision: revision.name)
def test_the_reset_clears_the_mode_byte(revision: Revision) -> None:
    """ClearRam, which RunGame calls at power-on and reset, zeroes $0300-$07FE, the mode byte
    included; on PRG1 too. No patch keeps ClearRam from it."""
    game = in_prg0_layout(prg1() if revision is Revision.PRG1 else prg0(), revision)
    assert game[CLEAR_RAM:CLEAR_RAM + len(CLEAR_RAM_CALL)] == CLEAR_RAM_CALL
    assert AMODE in CLEARED_RAM
    touched = {offset for _, start, piece in patch_writes()
               for offset in range(start, start + len(piece_bytes(piece)))}
    assert not touched & set(range(CLEAR_RAM, CLEAR_RAM + len(CLEAR_RAM_CALL)))


def test_only_the_modes_use_the_mode_byte() -> None:
    """No other patch reads or writes $0378 by its address (docs/rom-map.md, RAM)."""
    users = set()
    for where, _, piece in patch_writes():
        code = piece_bytes(piece)
        if any(code[at] in ABSOLUTE_OPCODES and code[at + 1:at + 3] == ABSOLUTE_AMODE
               for at in range(len(code) - 2)):
            users.add(where)
    assert users == {f"code {A_ITEM}"}
