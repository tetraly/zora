"""Music: Random's lozft keeps every byte ZORA changed (no emulator).

lozft (zora/rom/music/lozft.py) grows the finished ROM, moves its fixed bank to bank 15, writes its own code over
parts of banks 0-7 and copies runs of the game's bytes elsewhere (an Original: a run of lozft's bytes equal to the
game's). Twice a ZORA change was lost or broke a music ROM that way: 2.0.2's level digits (ap-items' hook in the
IsrNmi code lozft moves into bank 6 went back to the game's), and 2.0.3's A button item (its status-bar hook sits
under a run lozft only happens to share with the game; copied with the hook, lozft's bank switch broke and no
Music: Random ROM reached the file select screen).

For each case, on PRG0 and PRG1: every byte where the finished ROM (with the statistics screen's lozft2 choice
lozft's step writes first) differs from the player's ROM is in lozft's ROM in place, and, where an Original copies
it, at that Original's destination too, apart from ALLOWANCES. The ROM cases without level encoding run in the
fast suite; the presets, most of which encode their levels, are slow."""
from collections.abc import Iterator
from dataclasses import dataclass, replace
from functools import cache

import pytest

from tests.archipelago_cases import EVERY_ZORA_FLAG_ON, FLAG_CASES
from tests.needs import needs_base_rom, needs_encoder
from tests.test_cave_takes_emulator import _base
from zora.flags import zora_flags
from zora.flags.codec import decode
from zora.flags.fields import ENCODE_LEVEL_DATA, ThreeState
from zora.flags.presets import ZORA_PRESETS
from zora.generate import pipeline
from zora.rom.base_rom import Original, as_player_rom, player_rom_of, using_player_rom
from zora.rom.music.importer import BANK_SIZE, HEADER
from zora.rom.music.lozft import (FIXED_SOURCE_BANK, FIXED_TARGET_BANK, SET_ITEM_ROUTINES, SET_ITEM_ROUTINES_SHIFT,
                                  with_lozft2_statistics, with_lozft_from_source)
from zora.rom.music.lozft_patch_data import PATCHES
from zora.rom.player_settings import Music, PlayerSettings
from zora.rom.revision import Revision, in_prg0_layout, prg1_offset
from zora.rom.sword_states import SET_ITEM_VALUE_STORE

FIXED_CPU_BASE = 0xC000
JMP = 0x4C

# Every case with every ZORA flag on, then with the extras Archipelago does not offer added too.
EVERY_FLAG_ON = FLAG_CASES["every ZORA flag on"]
EVERY_FLAG_ON_AND_EXTRAS = (EVERY_FLAG_ON[0], zora_flags.encode(replace(
    zora_flags.decode(EVERY_ZORA_FLAG_ON), show_item_pickups=ThreeState.ON, retry_only=True,
    compass_chime=ThreeState.ON, item_counter=ThreeState.ON)))
CASES = {"every flag on": EVERY_FLAG_ON, "every flag on and the extras": EVERY_FLAG_ON_AND_EXTRAS,
         **ZORA_PRESETS}
REVISIONS = {"PRG0": "prg0", "PRG1": "prg1"}
SEED = 1


@dataclass(frozen=True)
class Allowance:
    """Bytes ZORA changed that lozft's ROM rightly does not hold as the check expects, and what it holds."""
    first: int                              # PRG0 place, inclusive
    last: int
    why: str

    def __contains__(self, prg0_offset: int) -> bool:
        return self.first <= prg0_offset <= self.last


# A run lozft only happens to share with the game: lozft's own $FFA4-$FFA9 (LDA #5 / JSR SwitchBank / JMP, its
# bank switch's tail) equals PRG0's $E7E6-$E7EB, inside the A button item's DrawStatusBarSword hook
# (asm/fp-aitem-01). The copy is lozft's code, so it must hold the player's bytes, not ZORA's (4530e055).
COINCIDENT_RUN = Allowance(0x1E7F6, 0x1E7FB, "lozft's bank switch, not the game's code it matches")
# fp-book-01's SetItemValueAndBookMap and the bomb upgrade's routines at the fixed bank's $FFC0-$FFD2, under lozft's
# bank switch: moved_set_item_routines puts them 3 bytes on and re-points SetItemValue's JMP by the same.
SET_ITEM_ROUTINES_PLACE = HEADER + FIXED_SOURCE_BANK * BANK_SIZE - FIXED_CPU_BASE
MOVED_ROUTINES = Allowance(SET_ITEM_ROUTINES_PLACE + SET_ITEM_ROUTINES.start,
                           SET_ITEM_ROUTINES_PLACE + SET_ITEM_ROUTINES.stop - 1,
                           "moved 3 bytes on, at $FFC3-$FFD5 (moved_set_item_routines)")
REPOINTED_JUMP = Allowance(SET_ITEM_VALUE_STORE + 1, SET_ITEM_VALUE_STORE + 2,
                           "SetItemValue's JMP into the moved routines, 3 bytes on")
ALLOWANCES = (COINCIDENT_RUN, MOVED_ROUTINES, REPOINTED_JUMP)


def lozft_place(offset: int) -> int:
    """Where a byte of the finished ROM is on lozft's 256 KB ROM: banks 0-6 stay, the fixed bank is bank 15."""
    bank = (offset - HEADER) // BANK_SIZE
    return offset + (FIXED_TARGET_BANK - FIXED_SOURCE_BANK) * BANK_SIZE if bank == FIXED_SOURCE_BANK else offset


def own_place(prg0_offset: int, revision: Revision) -> int:
    return prg0_offset if revision is Revision.PRG0 else prg1_offset(prg0_offset)


@cache
def roms(case: str, revision_name: str) -> tuple[bytes, bytes, bytes]:
    """The finished ROM as lozft's step starts from it (the lozft2 statistics choice written), the player's ROM
    and lozft's ROM, for the case made with Music: Random."""
    base = _base(REVISIONS[revision_name])
    flags, zora = CASES[case]
    with using_player_rom(as_player_rom(base)):
        rom = pipeline.generate_rom(flags, SEED, base, PlayerSettings(music=Music.RANDOM_STANDARD),
                                    zora_flag_string=zora).rom
        out = with_lozft_from_source(rom, base)
    return with_lozft2_statistics(rom, player_rom_of(base)), base, bytes(out)


def lost_bytes(finished: bytes, base: bytes, out: bytes, revision: Revision) -> Iterator[str]:
    """Each byte ZORA changed that lozft's ROM `out` does not hold where it should."""
    moved = {own_place(offset, revision) for offset in range(MOVED_ROUTINES.first, MOVED_ROUTINES.last + 1)}
    store = own_place(SET_ITEM_VALUE_STORE, revision)
    target = finished[store + 1] | finished[store + 2] << 8
    repointed: dict[int, int] = {}
    if finished[store] == JMP and target in SET_ITEM_ROUTINES:
        target += SET_ITEM_ROUTINES_SHIFT
        repointed = {store + 1: target & 0xFF, store + 2: target >> 8}
    for offset in range(HEADER, len(finished)):
        if finished[offset] == base[offset]:
            continue
        expected = repointed.get(offset, finished[offset])
        at = lozft_place(offset) + (SET_ITEM_ROUTINES_SHIFT if offset in moved else 0)
        if out[at] != expected:
            yield f"{offset:#07x}: {expected:02X} expected at {at:#07x}, lozft's ROM has {out[at]:02X}"
    finished_prg0, base_prg0 = in_prg0_layout(finished, revision), in_prg0_layout(base, revision)
    for destination, piece in PATCHES[revision.value]:
        if not isinstance(piece, Original):
            continue
        for index in range(piece.length):
            source = piece.source + index
            if finished_prg0[source] == base_prg0[source]:
                continue
            expected = base_prg0[source] if source in COINCIDENT_RUN else finished_prg0[source]
            if out[destination + index] != expected:
                yield (f"{source:#07x} (PRG0 place), copied to {destination + index:#07x}: {expected:02X} expected, "
                       f"lozft's ROM has {out[destination + index]:02X}")


def check(case: str, revision_name: str) -> None:
    finished, base, out = roms(case, revision_name)
    lost = list(lost_bytes(finished, base, out, Revision[revision_name]))
    assert not lost, f"{len(lost)} bytes: {lost[:8]}"


def encodes_levels(case: str) -> bool:
    return decode(CASES[case][0]).toggles[ENCODE_LEVEL_DATA.id] is not ThreeState.OFF


FAST_CASES = [case for case in CASES if case not in ZORA_PRESETS]
SLOW_CASES = [pytest.param(case, marks=needs_encoder) if encodes_levels(case) else case
              for case in ZORA_PRESETS]


@needs_base_rom
@pytest.mark.parametrize("revision", REVISIONS)
@pytest.mark.parametrize("case", FAST_CASES)
def test_lozft_keeps_every_zora_byte(case: str, revision: str) -> None:
    check(case, revision)


@pytest.mark.slow
@needs_base_rom
@pytest.mark.parametrize("revision", REVISIONS)
@pytest.mark.parametrize("case", SLOW_CASES)
def test_lozft_keeps_every_zora_byte_of_the_presets(case: str, revision: str) -> None:
    check(case, revision)


@needs_base_rom
@pytest.mark.parametrize("revision", REVISIONS)
def test_every_allowance_is_still_needed(revision: str) -> None:
    """Each allowance covers bytes ZORA changes on the every-flag ROM, so none outlives its reason."""
    finished, base, _ = roms("every flag on and the extras", revision)
    for allowance in ALLOWANCES:
        changed = [offset for offset in range(allowance.first, allowance.last + 1)
                   if finished[own_place(offset, Revision[revision])] != base[own_place(offset, Revision[revision])]]
        assert changed, allowance.why
