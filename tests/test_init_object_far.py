"""asm/flags2/init-object-far, on every ROM (owner_patches.ALWAYS_WRITTEN; docs/design/rom-space-plan.md section 5):
InitObject's jump table moves from the fixed bank to bank 4, and the block it frees ends in FarCall, the shared
far-call stub. Checked on the bytes of a single-player ROM, then in the emulator (tests/emulator.py, cynes) with a
test routine wired through FarCall: every InitObject goes bank 4 -> FarCall -> bank 6 -> back to bank 4."""
from functools import cache

from tests.emulator import Button, Emulator
from tests.test_feature_patches import vanilla
from zora.flags.presets import MVP_BASELINE_LEVEL_ENCODING_OFF
from zora.generate.pipeline import generate_rom

SEED = 12345
FIXED_BANK_FILE, FIXED_BANK_CPU = 0x1C010, 0xC000
BANK_4_FILE = 0x10010
BANK_6_FILE = 0x18010
SWITCHED_CPU = 0x8000
JSR, JMP = 0x20, 0x4C

INIT_OBJECT_HOOK = 0xFD7F               # InitObject's JSR TableJump in PRG0
OLD_TABLE, TABLE_LENGTH = 0xFD82, 190   # InitObject_JumpTable in PRG0
INIT_OBJECT_FAR = 0xBC80                # bank 4 (asm/placements.toml ZORA_F2_INIT_OBJECT_FAR)
INIT_OBJECT_FAR_SPARE = 0xBD43          # the segment's unused tail, to $BD5F
FAR_CALL = 0xFE36                       # the block's last 10 bytes
FAR_DISPATCH = 0xAEF0                   # bank 6 (ZORA_F2_FAR_CALL)
FAR_CALL_ROUTINES = FAR_DISPATCH + 17
SWITCH_BANK = 0xFFAC
TEST_ROUTINE = 0xB600                   # bank 6, unclaimed free space ($B400-$B562 is fp-aitem-01's since 83b26a18)

# The test's RAM: X and Y before the call, X and Y the far routine got, set when it ran, and A kept
SENT_X, SENT_Y, GOT_X, GOT_Y, CALLED, SAVED_A = 0x0379, 0x037A, 0x037B, 0x037C, 0x037D, 0x037E


def fixed(address: int) -> int:
    return FIXED_BANK_FILE + address - FIXED_BANK_CPU


def bank_4(address: int) -> int:
    return BANK_4_FILE + address - SWITCHED_CPU


def bank_6(address: int) -> int:
    return BANK_6_FILE + address - SWITCHED_CPU


def word(address: int) -> bytes:
    return bytes([address & 0xFF, address >> 8])


@cache
def finished() -> bytes:
    return generate_rom(MVP_BASELINE_LEVEL_ENCODING_OFF, SEED, vanilla()).rom


def test_the_table_is_in_bank_4_on_a_single_player_rom() -> None:
    rom, original = finished(), vanilla()
    table_jump = original[fixed(INIT_OBJECT_HOOK) + 1:fixed(INIT_OBJECT_HOOK) + 3]
    assert original[fixed(INIT_OBJECT_HOOK)] == JSR
    assert rom[fixed(INIT_OBJECT_HOOK):fixed(INIT_OBJECT_HOOK) + 3] == bytes([JMP]) + word(INIT_OBJECT_FAR)
    moved = rom[bank_4(INIT_OBJECT_FAR):bank_4(INIT_OBJECT_FAR) + 3 + TABLE_LENGTH]
    assert moved == bytes([JSR]) + table_jump + original[fixed(OLD_TABLE):fixed(OLD_TABLE) + TABLE_LENGTH]


def test_far_call_is_the_blocks_last_ten_bytes() -> None:
    rom = finished()
    stub = bytes([0x48, 0xA9, 0x06, JSR]) + word(SWITCH_BANK) + bytes([0x68, JMP]) + word(FAR_DISPATCH)
    assert rom[fixed(FAR_CALL):fixed(FAR_CALL) + 10] == stub
    # the routine table is empty
    assert rom[bank_6(FAR_CALL_ROUTINES):bank_6(FAR_CALL_ROUTINES) + 32] == b"\xff" * 32


def wired_through_far_call(rom: bytes) -> bytes:
    """`rom` with InitObject going through FarCall: a bank 4 wrapper in InitObjectFar's spare tail keeps A,
    records X and Y and calls far routine 0, a bank 6 routine that records the X and Y it got, sets CALLED
    and maps bank 4 again; then the wrapper runs InitObjectFar."""
    image = bytearray(rom)
    for address in (FAR_CALL_ROUTINES, TEST_ROUTINE):
        assert image[bank_6(address):bank_6(address) + 2] == b"\xff\xff"
    wrapper = (bytes([0x8D]) + word(SAVED_A) + bytes([0x8E]) + word(SENT_X) + bytes([0x8C]) + word(SENT_Y)
               + bytes([0xA9, 0x00, JSR]) + word(FAR_CALL)
               + bytes([0xAD]) + word(SAVED_A) + bytes([JMP]) + word(INIT_OBJECT_FAR))
    assert len(wrapper) <= 0xBD60 - INIT_OBJECT_FAR_SPARE
    image[bank_4(INIT_OBJECT_FAR_SPARE):bank_4(INIT_OBJECT_FAR_SPARE) + len(wrapper)] = wrapper
    image[fixed(INIT_OBJECT_HOOK) + 1:fixed(INIT_OBJECT_HOOK) + 3] = word(INIT_OBJECT_FAR_SPARE)
    routine = (bytes([0x8E]) + word(GOT_X) + bytes([0x8C]) + word(GOT_Y) + bytes([0xA9, 0x01, 0x8D]) + word(CALLED)
               + bytes([0xA9, 0x04, JMP]) + word(SWITCH_BANK))
    image[bank_6(TEST_ROUTINE):bank_6(TEST_ROUTINE) + len(routine)] = routine
    image[bank_6(FAR_CALL_ROUTINES):bank_6(FAR_CALL_ROUTINES) + 2] = word(TEST_ROUTINE - 1)
    return bytes(image)


CPU_RAM = 0x800
FAR_CALL_SAVED_X = 0x0377                # FarDispatch's own byte
TEST_RAM = range(FAR_CALL_SAVED_X, SAVED_A + 1)
PLAY_FRAMES = 600


def played(rom: bytes, called: list[int]) -> bytes:
    """CPU RAM after a new game, the recorder's whirlwind (an object InitObject creates) and PLAY_FRAMES frames
    of walking left and up; `called` gets CALLED and the X and Y sent and got, read before FarCall's and the
    test's bytes are cleared from the RAM image."""
    emu = Emulator(rom)
    emu.new_game()
    for address in TEST_RAM:
        emu[address] = 0
    emu.play_recorder(triforce_pieces=1)
    emu.run(PLAY_FRAMES // 2, Button.LEFT)
    emu.run(PLAY_FRAMES // 2, Button.UP)
    called.extend((emu[CALLED], emu[SENT_X], emu[GOT_X], emu[SENT_Y], emu[GOT_Y]))
    return bytes(0 if address in TEST_RAM else emu[address] for address in range(CPU_RAM))


def test_far_call_reaches_bank_6_and_returns_in_the_emulator() -> None:
    """Every object the game creates goes through FarCall: the far routine runs, X and Y reach it unchanged, and
    the call returns to bank 4 with nothing else changed: the same inputs leave the same CPU RAM as on the ROM
    without the wiring."""
    plain_calls: list[int] = []
    wired_calls: list[int] = []
    plain = played(finished(), plain_calls)
    wired = played(wired_through_far_call(finished()), wired_calls)
    called, sent_x, got_x, sent_y, got_y = wired_calls
    assert called == 1
    assert (got_x, got_y) == (sent_x, sent_y)
    assert plain_calls[0] == 0
    assert wired == plain
