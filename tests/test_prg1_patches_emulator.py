"""The patches whose code holds an address of code or data PRG1 moves, each played on PRG0 and PRG1.

tests/test_address_references.py finds them from the assembler's own record (asm/address_references.json)
and requires each to have an emulator test on both releases, named in its PRG1_EMULATOR_TESTS: the A button
item's is tests/test_a_item_emulator.py, the others are here. Each test fails on PRG1 when the address is not
moved with PRG1's code (revision.MOVED_POINTERS), as the A item's sword return was not in 2.0.3's test build
(docs/reports/postmortem-prg1-a-button.md). Only these tests run on both releases; the others stay on PRG0."""
from functools import cache

import pytest

from tests.emulator import CONTINUE_MODE, MENU_OPEN, MENU_STATE, OBJ_X, Button, Emulator, Mode
from tests.needs import needs_base_rom
from tests.test_cave_takes_emulator import _base
from tests.test_retry_only import ON as RETRY_ONLY_ON
from tests.test_retry_only import _run_death
from zora.flags import zora_flags
from zora.flags.fields import ThreeState
from zora.flags.presets import MVP_BASELINE_LEVEL_ENCODING_OFF
from zora.generate import pipeline
from zora.rom.base_rom import as_player_rom, using_player_rom
from zora.rom.player_settings import Music, PlayerSettings, SelectSwap
from zora.rom.text_encoding import BYTE_TO_CHAR

REVISIONS = ("prg0", "prg1")
SEED = 1
PEGASUS_BOOTS_ON = zora_flags.encode(zora_flags.ZoraFlags(pegasus_boots=ThreeState.ON))
DEFAULTS = PlayerSettings()
MUSIC_OFF = PlayerSettings(music=Music.OFF)
SWAP_ONLY = PlayerSettings(select_swap=SelectSwap.SWAP_ONLY)

# RAM (the pinned disassembly's labels)
LINK_QSPEED = 0x3BC
INV_BOOMERANG, SELECTED_ITEM_SLOT = 0x674, 0x656
SONG_REQUEST, SONG = 0x600, 0x609
WALKING_QSPEED = 0x60
BOOMERANG_SLOT = 0                  # the boots are used from the boomerang's slot
OVERWORLD_SONG = 0x01
EVENT_SONG = 0x10                   # any song but an area song
INVENTORY_HEADING = 0x2984          # InventoryTextTransferBuf's first record: "INVENTORY" at $2984
INVENTORY = "INVENTORY"
WALK_FRAMES, SETTLE_FRAMES = 40, 10


@cache
def rom(revision: str, zora: str = "", player: PlayerSettings = DEFAULTS) -> bytes:
    """The baseline's seed 1, made from the release's own ROM."""
    base = _base(revision)
    with using_player_rom(as_player_rom(base)):
        return pipeline.generate_rom(MVP_BASELINE_LEVEL_ENCODING_OFF, SEED, base, player, zora_flag_string=zora).rom


def started(revision: str, zora: str = "", player: PlayerSettings = DEFAULTS) -> Emulator:
    emu = Emulator(rom(revision, zora, player))
    emu.new_game()
    emu.run(SETTLE_FRAMES)
    return emu


@needs_base_rom
@pytest.mark.parametrize("revision", REVISIONS)
def test_retry_only_retries_at_once(revision: str) -> None:
    """2.0 flags retry-only: its `JMP @HandleActivated` into the Continue screen's moved code."""
    emu, frames = _run_death(rom(revision, RETRY_ONLY_ON))
    modes = [mode for mode, _ in frames]
    assert emu.mode != CONTINUE_MODE and Mode.TITLE in modes


@needs_base_rom
@pytest.mark.parametrize("revision", REVISIONS)
def test_pegasus_boots_run_faster(revision: str) -> None:
    """2.0 flags pegasus-boots: InitLinkSpeed's `JSR BootsSpeed`, in WieldBoomerang's moved old body."""
    emu = started(revision, PEGASUS_BOOTS_ON)
    emu.run(WALK_FRAMES, Button.LEFT)
    assert emu[LINK_QSPEED] == WALKING_QSPEED
    emu[INV_BOOMERANG], emu[SELECTED_ITEM_SLOT] = 1, BOOMERANG_SLOT
    x = emu[OBJ_X]
    emu.run(WALK_FRAMES, Button.LEFT | Button.B)
    assert emu[LINK_QSPEED] > WALKING_QSPEED and emu[OBJ_X] < x


@needs_base_rom
@pytest.mark.parametrize("revision", REVISIONS)
def test_music_off_silences_an_event_song_for_an_area_song(revision: str) -> None:
    """setting music=off: SongRequestUnlessAreaSong's `JSR SilenceSong`, in bank 0's moved audio code."""
    emu = started(revision, player=MUSIC_OFF)
    emu[SONG], emu[SONG_REQUEST] = EVENT_SONG, OVERWORLD_SONG
    emu.run(3)
    assert emu[SONG] == 0 and emu.mode == Mode.PLAY


@needs_base_rom
@pytest.mark.parametrize("revision", REVISIONS)
def test_select_swap_only_draws_the_inventory_heading(revision: str) -> None:
    """setting select_swap=swap_only: TransferBufAddrs' entry back to InventoryTextTransferBuf, which PRG1 moves."""
    emu = started(revision, player=SWAP_ONLY)
    emu.run(8, Button.UP)
    emu.press(Button.START)
    emu.run_until(lambda: emu[MENU_STATE] == MENU_OPEN, limit=300)
    emu.run(SETTLE_FRAMES)
    heading = emu.nametable(INVENTORY_HEADING, len(INVENTORY))
    assert "".join(BYTE_TO_CHAR.get(tile, "?") for tile in heading) == INVENTORY
