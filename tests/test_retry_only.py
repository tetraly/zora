"""Retry Only (the ZORA flag retry_only, version 24, Advanced tab; asm/flags2/retry-only/): after a death or a
death warp the Continue, Save or Retry screen picks Retry at once. Never offered in Archipelago, whose ROMs have it
off.

The bytes: the routine's first seven bytes (bank 5 $8AF4, file 0x14B04) become `LDA #$02 / STA
GameSubmode / JMP @HandleActivated`, the jump's operand at 0x14B09. Nothing else changes.
"""
from functools import cache

import pytest

from tests.emulator import CONTINUE_MODE, GAME_MODE, GAME_SUBMODE, Button, Emulator, Mode
from tests.test_feature_patches import vanilla
from tests.test_player_settings import UP_A, _hold, zora_rom
from zora import archipelago
from zora.flags import zora_flags, zora_form
from zora.flags.presets import MVP_BASELINE_LEVEL_ENCODING_OFF
from zora.generate import pipeline
from zora.rom.base_rom import piece_bytes
from zora.rom.flags2_patch_data import PATCHES
from zora.rom.owner_patches import PATCHES_BY_FLAG
from zora.rom.revision import MOVED_POINTERS

ENTRY = 0x14B04                                 # UpdateMode8ContinueQuestion_Full's first byte
SITE = range(ENTRY, ENTRY + 7)
HANDLE_ACTIVATED_OPERAND = 0x14B09              # the JMP's operand (it points into code PRG1 moves)
LDA_IMMEDIATE, STA_ZERO_PAGE, JMP_ABSOLUTE = 0xA9, 0x85, 0x4C
RETRY = 0x02
DEATH_MODE = 0x11
HEART_VALUES = 0x066F
HEART_PARTIAL = 0x0670
PRG0_ENTRY = bytes.fromhex("a5130ab03ca5f8")    # LDA GameSubmode / ASL / BCS / LDA ButtonsPressed
ON = zora_flags.encode(zora_flags.ZoraFlags(retry_only=True))


def with_retry_only(rom: bytes) -> bytes:
    """`rom` with Retry Only's patch written (PRG0's layout)."""
    image = bytearray(rom)
    for offset, piece in PATCHES["retry-only"]:
        data = piece_bytes(piece)
        image[offset:offset + len(data)] = data
    return bytes(image)


@cache
def _finished(zora: str) -> bytes:
    return pipeline.finish(pipeline.build(pipeline.plan(MVP_BASELINE_LEVEL_ENCODING_OFF, 1, zora), vanilla()),
                           vanilla())


def test_the_flag_is_an_off_on_switch_in_version_24_off_by_default() -> None:
    field = next(field for field in zora_flags.FIELDS if field.name == zora_flags.RETRY_ONLY_FIELD)
    assert (field.version, field.slots) == (24, 2)
    assert zora_flags.ZoraFlags().retry_only is False
    assert zora_flags.decode(ON).retry_only is True
    assert zora_flags.decode(zora_flags.encode(zora_flags.ZoraFlags())).retry_only is False


def test_the_page_shows_it_on_the_advanced_tab() -> None:
    row = next(field for field in zora_form.FIELDS if field["name"] == zora_flags.RETRY_ONLY_FIELD)
    assert (row["label"], row["kind"], row["flagTab"]) == ("Retry Only", "toggle", "Advanced")
    assert "Continue, Save or Retry" in row["help"]


def test_the_flag_writes_the_patch() -> None:
    assert PATCHES_BY_FLAG[zora_flags.RETRY_ONLY_FIELD] == ("retry-only",)
    assert [offset for offset, _piece in PATCHES["retry-only"]] == [ENTRY]
    on = with_retry_only(vanilla())
    assert on[ENTRY:ENTRY + 5] == bytes([LDA_IMMEDIATE, RETRY, STA_ZERO_PAGE, GAME_SUBMODE, JMP_ABSOLUTE])
    # the jump goes to @HandleActivated, $8B5D: file 0x14B6D
    assert on[HANDLE_ACTIVATED_OPERAND] | on[HANDLE_ACTIVATED_OPERAND + 1] << 8 == 0x8B5D


def test_a_finished_rom_has_it_only_with_the_flag_on() -> None:
    off, on = _finished(""), _finished(ON)
    assert off[ENTRY:ENTRY + 7] == PRG0_ENTRY                   # the routine as the game has it
    assert on[ENTRY:ENTRY + 7] == with_retry_only(off)[ENTRY:ENTRY + 7]


def test_archipelago_never_offers_it_and_its_roms_have_it_off() -> None:
    assert zora_flags.RETRY_ONLY_FIELD in archipelago.ZORA_FORCED_OFF
    assert zora_flags.RETRY_ONLY_FIELD in archipelago.PERMANENTLY_OFF
    assert pipeline.archipelago_owner_flags(("item_counter", zora_flags.RETRY_ONLY_FIELD)) == ("item_counter",)


def test_the_jump_operand_is_listed_for_prg1() -> None:
    """Its target, $8B5D, moves by 10 in PRG1 (zora/rom/revision.py)."""
    assert HANDLE_ACTIVATED_OPERAND in MOVED_POINTERS


def _run_death(rom: bytes) -> tuple[Emulator, list[tuple[int, int]]]:
    """A new file's Link at one heart with none filled, put through the death mode ($11) as the game
    enters it, and 400 frames more. Returns the console and each frame's (mode, submode)."""
    emu = Emulator(rom)
    emu.new_game()
    emu.run(8, Button.UP)
    assert emu.mode == Mode.PLAY
    emu[HEART_VALUES] = 0x00
    emu[HEART_PARTIAL] = 0x00
    emu[GAME_MODE] = DEATH_MODE
    emu[GAME_SUBMODE] = 0
    frames = []
    for _ in range(400):
        emu.run(1)
        frames.append((emu[GAME_MODE], emu[GAME_SUBMODE]))
    return emu, frames


def test_a_death_asks_the_question_when_off() -> None:
    """Control: without the flag the Continue screen waits for the player."""
    emu, frames = _run_death(zora_rom())
    assert emu.mode == CONTINUE_MODE
    assert all(mode in (DEATH_MODE, CONTINUE_MODE) for mode, _ in frames)


def test_a_death_retries_at_once_when_on() -> None:
    """With the flag the game leaves mode 8 on its own and reaches the title screen, which is where
    Retry goes, with no button pressed."""
    emu, frames = _run_death(with_retry_only(zora_rom()))
    modes = [mode for mode, _ in frames]
    assert CONTINUE_MODE in modes                           # the screen's mode is still entered, for a frame or so
    first_screen = modes.index(CONTINUE_MODE)
    assert modes[first_screen:].count(CONTINUE_MODE) < 5    # and left at once
    assert emu.mode != CONTINUE_MODE
    assert Mode.TITLE in modes[first_screen:]


def _warp(rom: bytes) -> list[int]:
    """The modes over 200 frames after Up+A on controller 1 on the item screen."""
    emu = Emulator(rom)
    emu.new_game()
    emu.run(8, Button.UP)
    emu.open_item_screen()
    _hold(emu, UP_A)
    modes = []
    for _ in range(200):
        emu.run(1)
        modes.append(emu.mode)
    return modes


def test_the_death_warp_also_retries_at_once_when_on() -> None:
    off = _warp(zora_rom())
    assert set(off) == {CONTINUE_MODE}
    on = _warp(with_retry_only(zora_rom()))
    assert CONTINUE_MODE not in on[10:] and Mode.TITLE in on


@pytest.mark.parametrize("button", [Button.START, Button.SELECT])
def test_the_screen_ignores_buttons_when_on(button: Button) -> None:
    """Retry is not a choice any more: the screen has no input to read."""
    emu, _ = _run_death(with_retry_only(zora_rom()))
    assert emu.mode != CONTINUE_MODE
    emu.run(2, button)
    assert emu.mode != CONTINUE_MODE


def test_the_base_rom_has_the_routine_where_the_patch_writes() -> None:
    assert vanilla()[ENTRY:ENTRY + 7] == PRG0_ENTRY
