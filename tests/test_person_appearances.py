"""FP-PERSON-01's cave person appearances keep their own tiles.

2.0.2's test build (and every release since FP-PERSON-01, 2026-10-02) drew the secret caves' Moblin
garbled: seed 123 with the flags below showed the elder's left half beside the tile after it. The draw
gave each of its 17 ObjAnimations slots ($6B-$7B) one of the four appearances ($58-$5B: the two elders,
the merchant, the Moblin) but left the slot's own frame list, the elder's [$98] for most, and
ObjAnimFrameHeap holds one list per pointer, written from the first slot that names it: a slot drawn
as the Moblin wrote $98 over the Moblin's $F8. The Moblin is drawn as two unmirrored tiles, so the
secret caves' Moblin (object type $7B, slot $7C, never drawn) showed $98 beside $9A.
"""
from functools import cache

import pytest

from tests.emulator import OBJ_TYPE, OBJ_X, OBJ_Y
from tests.needs import needs_base_rom
from tests.test_bait_in_pool import Console
from zora.flags import codec
from zora.flags.fields import Settings
from zora.flags.presets import MVP_BASELINE_LEVEL_ENCODING_OFF
from zora.generate import generation_pass, pipeline
from zora.generate.steps.person_appearances import (
    APPEARANCE_COUNT,
    CAVE_PERSON_ENTRIES,
    FIRST_APPEARANCE,
    FIRST_NPC_ENTRY,
    NORMAL_HINT_LOOKS,
    OLD_MAN,
    draw_person_appearances,
    person_appearance,
)
from zora.generate.steps.shuffle_enemy_groups import FIXED_FRAME_91
from zora.model.enums import Destination
from zora.rom.base_rom import remember_repo_base_rom
from zora.rom.code_patches import SEED_CODE_ADDRESS, SEED_CODE_LENGTH
from zora.rom.parse.rom_file import parse_rom
from zora.rom.player_settings import PlayerSettings

APPEARANCES = range(FIRST_APPEARANCE, FIRST_APPEARANCE + APPEARANCE_COUNT)
ELDER, SECOND_ELDER, MERCHANT, MOBLIN = APPEARANCES
GAME_TILES = {ELDER: 0x98, SECOND_ELDER: 0x9A, MERCHANT: 0x9C, MOBLIN: 0xF8}
# Shuffle Enemy Groups (B42) sets ObjAnimFrameHeap + 91, the Moblin's tile, to $B0 (PS-SPR).
SHUFFLED_GROUP_TILES = GAME_TILES | {FIXED_FRAME_91[0]: FIXED_FRAME_91[1]}
assert FIXED_FRAME_91[0] == MOBLIN

REPORTED = ("XYMGQYH7VTj2dNTXqGj4XU9p48AVhbD", "23.HamqMLlaU3pwF", 123)   # the 2.0.2 test report, B42 off
BASELINE = (MVP_BASELINE_LEVEL_ENCODING_OFF, "", 1)                         # B42 on
CASES = [(REPORTED, GAME_TILES), (BASELINE, SHUFFLED_GROUP_TILES)]

ANIMATION_SLOT_OFFSET = 1        # ObjAnimations slot 0 is Link: object type T is slot T + 1
PERSON_SLOT = 1                  # the cave person's object slot
SPRITE_RECORD = 4                # OAM: Y, tile, attributes, X
SPRITE_HEIGHT = 16
CAVE_SETTLE_FRAMES = 120


@cache
def _rom(case: tuple[str, str, int]) -> bytes:
    flags, zora, seed = case
    return pipeline.generate_rom(flags, seed, remember_repo_base_rom(), PlayerSettings(),
                                 zora_flag_string=zora).rom


@needs_base_rom
def test_the_game_tiles_are_the_original_games() -> None:
    enemies = parse_rom(remember_repo_base_rom()).enemies
    assert {appearance: enemies.frame_bytes(appearance, 1)[0] for appearance in APPEARANCES} == GAME_TILES


@needs_base_rom
@pytest.mark.parametrize(("case", "tiles"), CASES, ids=["reported", "baseline"])
def test_each_appearance_keeps_its_own_tile(case: tuple[str, str, int], tiles: dict[int, int]) -> None:
    enemies = parse_rom(_rom(case)).enemies
    assert {appearance: enemies.frame_bytes(appearance, 1)[0] for appearance in APPEARANCES} == tiles


@needs_base_rom
def test_the_reported_secret_cave_draws_the_moblin_with_its_own_tile() -> None:
    """In the emulator: the reported seed's secret cave draws its Moblin's left half with $F8, not the
    elder's $98."""
    rom = _rom(REPORTED)
    world = parse_rom(rom)
    screen = next(s.screen_num for s in world.overworld.screens if s.destination == Destination.MEDIUM_SECRET)
    console = Console(rom)
    console.enter_cave(screen)
    console.emu.run(CAVE_SETTLE_FRAMES)
    object_type = console.emu[OBJ_TYPE + PERSON_SLOT]
    appearance = world.enemies.overworld_npc_pointers[object_type + ANIMATION_SLOT_OFFSET - FIRST_NPC_ENTRY]
    assert appearance == MOBLIN
    x, y = console.emu[OBJ_X + PERSON_SLOT], console.emu[OBJ_Y + PERSON_SLOT]
    sprites = console.emu.sprites()
    records = [sprites[at:at + SPRITE_RECORD] for at in range(0, len(sprites), SPRITE_RECORD)]
    left = [tile for record_y, tile, _, record_x in records if record_x == x and abs(record_y - y) < SPRITE_HEIGHT]
    assert left == [GAME_TILES[MOBLIN]]


# Hints: Normal (C03 = 0) keeps PRG0's texts 6, 7 and 21, which name three caves' people: those
# caves keep PRG0's look (2.0.3, a departure from FP-PERSON-01; docs/deviations.md).
HINT_STYLES = {"Normal": 0, "Helpful": 1, "Community": 2, "Deceptive": 3, "Mixed": 4, "Blank": 5, "Tutorial": 6}
OBJ_ANIMATIONS_FILE_OFFSET = 0x6E14      # headered; one byte per entry (HT-HINT-01)
NORMAL_HINT_OFFSETS = {OBJ_ANIMATIONS_FILE_OFFSET + entry for entry in NORMAL_HINT_LOOKS}
# The file-select code hashes the world, these looks included (FP-HASH-01), so it follows them.
SEED_CODE_OFFSETS = set(range(SEED_CODE_ADDRESS, SEED_CODE_ADDRESS + SEED_CODE_LENGTH))


def _with_hints(flags: str, value: int) -> str:
    settings = codec.decode(flags)
    return codec.encode(Settings({**settings.options, "C03": value}, settings.toggles))


def _style_rom(style: str, seed: int) -> bytes:
    flags, zora, _seed = REPORTED
    return pipeline.generate_rom(_with_hints(flags, HINT_STYLES[style]), seed, remember_repo_base_rom(),
                                 PlayerSettings(), zora_flag_string=zora).rom


@needs_base_rom
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_normal_hints_keep_the_looks_their_texts_name(seed: int) -> None:
    rom = _style_rom("Normal", seed)
    world = parse_rom(rom)
    assert {entry: person_appearance(world, entry) for entry in NORMAL_HINT_LOOKS} == NORMAL_HINT_LOOKS
    # the base ROM's own texts 6, 7 and 21 (read, never quoted here: tests ship with the release)
    original = parse_rom(remember_repo_base_rom()).quotes
    assert [world.quotes[slot].text for slot in (6, 7)] == [original[slot].text for slot in (6, 7)]
    assert original[21].text in {quote.text for quote in world.quotes}     # B19 may move it


@needs_base_rom
@pytest.mark.parametrize("style", HINT_STYLES)
def test_only_normal_hints_change_and_only_those_three_bytes(style: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Against the same seed made without the write-back: under Normal at most the three bytes
    differ, and the file-select code that hashes them; under every other style nothing does (the
    draws and everything after them stay)."""
    kept = _style_rom(style, 1)
    monkeypatch.setattr(generation_pass, "draw_person_appearances",
                        lambda world, rng, _normal_hints=False: draw_person_appearances(world, rng))
    drawn = _style_rom(style, 1)
    assert len(kept) == len(drawn)
    changed = {offset for offset, (a, b) in enumerate(zip(kept, drawn, strict=True)) if a != b}
    if style == "Normal":
        assert changed <= NORMAL_HINT_OFFSETS | SEED_CODE_OFFSETS
    else:
        assert not changed


# Seed 44 of the report's flags under Normal hints draws the old man for none of the 17 entries (and
# none of the three caves its PRG0 person): the first such seed of 1-2,000, 12 in all.
NO_OLD_MAN_SEED = 44


@needs_base_rom
def test_normal_hints_restore_a_look_no_cave_drew(monkeypatch: pytest.MonkeyPatch) -> None:
    """The report's flags with Hints: Normal, seed 44, draw the old man ($58) for none of the 17
    entries: his frame list is then gone from the heap, so the write-back reads the lists from before
    the draws (a first draft of this change raised IndexError there). Such a seed is rare (3/4 to the
    17th, under 1%); Hint style 6, once Random and able to resolve to Normal, is Tutorial since 2.0.3."""
    world = parse_rom(_style_rom("Normal", NO_OLD_MAN_SEED))
    assert {entry: person_appearance(world, entry) for entry in NORMAL_HINT_LOOKS} == NORMAL_HINT_LOOKS
    assert {appearance: world.enemies.frame_bytes(appearance, 1)[0] for appearance in APPEARANCES} == GAME_TILES
    # the seed still is the case: without the write-back, no entry has the old man and no cave its person
    monkeypatch.setattr(generation_pass, "draw_person_appearances",
                        lambda world, rng, _normal_hints=False: draw_person_appearances(world, rng))
    drawn = parse_rom(_style_rom("Normal", NO_OLD_MAN_SEED))
    looks = {entry: person_appearance(drawn, entry) for entry in CAVE_PERSON_ENTRIES}
    assert OLD_MAN not in looks.values()
    assert all(looks[entry] != look for entry, look in NORMAL_HINT_LOOKS.items())
