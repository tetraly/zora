"""Where other patches reach into the A button item's code (asm/fp-aitem-01/)."""
from zora.rom.base_rom import piece_bytes
from zora.rom.code_patch_data import PATCHES
from zora.rom.uphill_battle import NOPS, SWORD_BLOCK_TEST

ORA_SWORD_BLOCKED = bytes.fromhex("0d2e05")      # ORA SwordBlocked


def test_the_red_bubble_curses_nops_cover_the_swords_block_test() -> None:
    """With the sword on A, AItemInput tests `LDA SwordBlockedLongTimer / ORA SwordBlocked / BNE`;
    Red Bubble Curse (FP-BUBL-01) replaces the ORA with NOPs there, so the sword ignores SwordBlocked."""
    holders = [(offset, piece_bytes(piece)) for offset, piece in PATCHES["fp-aitem-01"]
               if offset <= SWORD_BLOCK_TEST < offset + len(piece_bytes(piece))]
    assert len(holders) == 1
    offset, code = holders[0]
    start = SWORD_BLOCK_TEST - offset
    assert code[start:start + len(NOPS)] == ORA_SWORD_BLOCKED
    assert code[start - 2:start] == bytes([0xA5, 0x4C])          # LDA SwordBlockedLongTimer, just before it
    assert code.count(ORA_SWORD_BLOCKED) == 1
