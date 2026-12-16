"""Hint Type Tutorial (C03 = 6, docs/design/tutorial-hints.md): Helpful's hints in plain words.

  - the wording module: every text fits the box and uses only characters the font draws, the lead-in
    never drops from a sword-holder hint, the width agrees with hint_text's;
  - on finished ROMs: a Tutorial ROM equals the Helpful ROM of the same seed and flags outside the
    person-text bytes, their pointers and the seed code's four icons, and its texts say what the
    design says (the door repair's exact charge, each sword cave's heart count, the lead-in)."""
import itertools
import textwrap
from functools import cache

import pytest

from tests.needs import needs_base_rom
from zora.flags.codec import decode, encode
from zora.flags.fields import HINT_STYLE, HintStyle
from zora.flags.support import MVP_BASELINE_OPTIONS
from zora.generate.pipeline import Built, build, finish, plan
from zora.generate.steps import hint_text
from zora.generate.steps import tutorial_hint_text as wording
from zora.model.enums import Destination, Item
from zora.model.overworld import DoorRepairCave, ItemCave
from zora.rom.base_rom import remember_repo_base_rom
from zora.rom.code_patches import SEED_CODE_ADDRESS, SEED_CODE_LENGTH
from zora.rom.layout import QUOTE_DATA_ADDRESS, hint_text_regions
from zora.rom.parse.rom_file import parse_rom

BASELINE = "8hq4BeR1JXo89BJ2!TFpTP02u8UJ5i"      # the MVP baseline with C03 = 6
SLOTS = 45
POINTER_TABLE_BYTES = 2 * SLOTS


def style_string(style: HintStyle) -> str:
    return encode(decode(BASELINE).updated(options={"C03": style}))


# ---------------------------------------------------------------- the flag

def test_tutorial_is_index_six_and_random_is_gone() -> None:
    assert int(HintStyle.TUTORIAL) == 6
    assert decode(BASELINE).option(HINT_STYLE) == HintStyle.TUTORIAL
    assert not HINT_STYLE.is_random(HintStyle.TUTORIAL) and not HINT_STYLE.random_choices
    assert MVP_BASELINE_OPTIONS[HINT_STYLE.id] == HintStyle.MIXED


# ---------------------------------------------------------------- the wording

def test_width_agrees_with_the_hint_text_pass() -> None:
    assert (wording.LINE_WIDTH, wording.MAX_LINES) == (hint_text.LINE_WIDTH, hint_text.MAX_LINES)


def is_drawn(lines: list[str]) -> bool:
    return all(character in hint_text.SHOWN_CHARACTERS for line in lines for character in line)


def test_every_role_text_fits_with_every_number() -> None:
    for charge, white, magical in itertools.product(range(1, 100), (None, *range(4, 7)), (None, *range(10, 15))):
        for slot, lines in wording.role_texts(charge, white, magical).items():
            assert len(lines) <= wording.MAX_LINES and is_drawn(lines), (slot, lines)
            assert all(len(line) <= wording.LINE_WIDTH for line in lines), (slot, lines)
    assert wording.role_texts(None, None, None).keys() & {wording.DOOR_REPAIR_SLOT} == set()
    assert all(is_drawn([line]) for line in wording.NOTHING_TO_SAY)


def test_the_lead_in_has_no_character_the_font_lacks() -> None:
    assert is_drawn([wording.LEAD]) and ":" not in wording.LEAD and "#" not in "".join(
        line for lines in wording.role_texts(20, 5, 12).values() for line in lines)


def test_with_lead_keeps_what_does_not_fit_and_never_doubles() -> None:
    assert wording.with_lead(["LEVEL-3 LIES BY", "THE COAST."]) == ["HINT, LEVEL-3 LIES BY", "THE COAST."]
    already = ["HINT, THE BOW IS IN", "LEVEL-1."]
    assert wording.with_lead(already) == already
    too_long = ["THE PATH TO THE MAGICAL", "BOOMERANG LIES BENEATH", "A GRAVESTONE ELSEWHERE", "AND MORE"]
    assert wording.with_lead(too_long) == too_long


def test_every_sword_holder_hint_fits_with_the_lead_in() -> None:
    names = hint_text.VANILLA_NAMES
    lead = f"{wording.LEAD} "
    for region, hearts, holder, code in itertools.product(
            hint_text.REGION_PHRASES, (4, 5, 6), ("THE ELDER HAS", "THE MERCHANT HAS", "THE MOBLIN HAS", "I HAVE"),
            range(len(hint_text.ITEM_NAMES))):
        lines = hint_text.holder_hearts_lines(holder, names.phrase(code), names.label(code), region, hearts, lead=lead)
        assert lines[0].startswith(wording.LEAD), lines
        assert len(lines) <= hint_text.MAX_LINES and all(len(line) <= hint_text.LINE_WIDTH for line in lines)


def test_plain_item_locations_agree_in_number() -> None:
    names = hint_text.VANILLA_NAMES
    sentences = {code: hint_text.plain_item_location_sentence(code, 9, names)
                 for code in range(len(hint_text.ITEM_NAMES))}
    assert sentences[Item.SILVER_ARROWS] == "THE SILVER ARROWS ARE IN LEVEL-9."
    assert sentences[Item.BOW] == "THE BOW IS IN LEVEL-9."
    assert hint_text.plain_item_location_sentence(
        Item.WOOD_BOOMERANG, 2, hint_text.ItemNames(pegasus_boots=True)) == "THE PEGASUS BOOTS ARE IN LEVEL-2."
    assert (hint_text.plain_item_location_sentence(Item.WHITE_SWORD, 4, hint_text.PROGRESSIVE_NAMES)
            == "A SWORD UPGRADE IS IN LEVEL-4.")
    for sentence in sentences.values():
        assert textwrap.wrap(f"{wording.LEAD} {sentence}", wording.LINE_WIDTH, break_on_hyphens=False)


def test_path_hints_fit_at_their_longest() -> None:
    for name, steps in (("Lost Hills", ["RIGHT"] * 4), ("Dead Woods", ["NORTH", "SOUTH", "SOUTH", "SOUTH"])):
        lines = wording.path_hint_lines(name, steps)
        assert len(lines) == 3 and all(len(line) <= wording.LINE_WIDTH for line in lines) and is_drawn(lines)


# ---------------------------------------------------------------- finished ROMs

@cache
def built(style: HintStyle, seed: int) -> Built:
    return build(plan(style_string(style), seed), remember_repo_base_rom())


@cache
def rom(style: HintStyle, seed: int) -> bytes:
    return finish(built(style, seed), remember_repo_base_rom())


def text(data: bytes, slot: int) -> str:
    quote = parse_rom(data).quotes[slot]
    return " ".join((quote.text or "").replace("~", " ").replace("|", " ").split())


@needs_base_rom
@pytest.mark.parametrize("seed", (1, 2, 3))
def test_tutorial_differs_from_helpful_only_in_person_text(seed: int) -> None:
    tutorial, helpful = rom(HintStyle.TUTORIAL, seed), rom(HintStyle.HELPFUL, seed)
    assert len(tutorial) == len(helpful)
    allowed = [(QUOTE_DATA_ADDRESS, QUOTE_DATA_ADDRESS + POINTER_TABLE_BYTES), *hint_text_regions(SLOTS),
               (SEED_CODE_ADDRESS, SEED_CODE_ADDRESS + SEED_CODE_LENGTH)]
    stray = [offset for offset, (a, b) in enumerate(zip(tutorial, helpful, strict=True))
             if a != b and not any(low <= offset < high for low, high in allowed)]
    assert not stray, [hex(offset) for offset in stray[:20]]


@needs_base_rom
@pytest.mark.parametrize("seed", (1, 2, 3))
def test_tutorial_texts_say_what_they_are(seed: int) -> None:
    data = rom(HintStyle.TUTORIAL, seed)
    world = parse_rom(data)
    repair = world.overworld.get_cave(Destination.DOOR_REPAIR, DoorRepairCave)
    white = world.overworld.get_cave(Destination.WHITE_SWORD_CAVE, ItemCave)
    magical = world.overworld.get_cave(Destination.MAGICAL_SWORD_CAVE, ItemCave)
    assert repair is not None and white is not None and magical is not None
    assert text(data, wording.DOOR_REPAIR_SLOT) == f"I AM DOOR REPAIR. I WILL NOW TAKE {repair.cost} RUPEES FROM YOU."
    assert text(data, wording.WHITE_SWORD_SLOT) == (
        f"I AM THE WHITE SWORD CAVE. I NEED {white.heart_requirement} HEARTS.")
    assert text(data, wording.MAGICAL_SWORD_SLOT) == (
        f"I AM THE MAGICAL SWORD CAVE. I NEED {magical.heart_requirement} HEARTS.")
    assert text(data, wording.HUNGRY_GORIYA_SLOT) == "I AM THE MEAT BLOCK. FEED ME BAIT TO PASS."
    assert text(data, hint_text.SHOW_SLOT).startswith("I AM THE LETTER CAVE. SHOW THE LETTER TO ")
    for slot in (hint_text.HOLDER_SLOT, hint_text.MEET_SLOT, *hint_text.LEVEL_LOCATION_SLOTS):
        assert text(data, slot).startswith(wording.LEAD) or text(data, slot).startswith("I AM"), slot


@needs_base_rom
def test_every_tutorial_slot_has_a_text_the_font_can_draw() -> None:
    data = rom(HintStyle.TUTORIAL, 1)
    for slot, quote in enumerate(parse_rom(data).quotes[:SLOTS]):
        if slot in hint_text.UNSHOWN_SLOTS:
            continue
        assert (quote.text or "").strip("~|"), slot
        assert is_drawn(["".join(c for c in (quote.text or "") if c not in "~|")]), slot
