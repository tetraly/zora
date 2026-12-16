"""Hint style Tutorial (C03 = 6; owner decision, 2026-11-22): plain wording for what the people say.

Tutorial is Helpful hints (HT-HINT-04) with different words and nothing else. The same facts, the
same random draws, the same selectors, prices and pointer exchange: a Tutorial ROM equals the
Helpful ROM of the same seed and flags outside the person-text bytes and their pointers. Two kinds
of text change:

- A fact hint (a level's place, an item's level, a requirement, the sword caves' holders, the
  level-9 trio) keeps its facts and starts with "HINT,", spoken plainly ("IS", not a verb of the
  hint pool's flavor). When the lead-in leaves the text too long for the box, the text keeps
  Helpful's wording without it.
- A text that Helpful draws from the random pool (the caves' and shops' own lines) says who the
  person is and what they do ("I AM DOOR REPAIR. I WILL NOW TAKE 20 RUPEES FROM YOU.").

This module holds only the wording; hint_text.py decides where each text goes. It reads no
seed data besides the numbers it is handed, and never draws.
"""
import textwrap
from collections.abc import Sequence

LINE_WIDTH = 24                  # hint_text.LINE_WIDTH (tests/test_tutorial_hints.py checks they agree)
MAX_LINES = 3
# The font has no colon (an untiled character draws nothing, HT-TEXT-01), so the lead-in ends with a
# comma, as the hint pool's own colon forms do. Neither does it have "#".
LEAD = "HINT,"
ROLE_LEAD = "I AM"

# A person with nothing true to say: a hint person whose fact is missing (fewer requirement
# candidates than texts), or a text slot no person shows.
NOTHING_TO_SAY = [f"{LEAD} NOTHING USEFUL", "TO TELL YOU."]

# Item names that are plural: "ARE" rather than "IS" (the hint pool's verbs agreed in number too).
# Pegasus Boots (ItemNames.is_boots) are plural as well.
PLURAL_ITEMS = ("SILVER ARROWS", "WOOD ARROWS", "PEGASUS BOOTS", "MAGICAL BOOTS")


def fitting_lines(text: str) -> list[str] | None:
    """The text broken at word boundaries into at most MAX_LINES lines of LINE_WIDTH, or None.
    A hyphen never breaks a line: "LEVEL-3" stays whole."""
    lines = textwrap.wrap(text, LINE_WIDTH, break_on_hyphens=False)
    return lines if len(lines) <= MAX_LINES and all(len(line) <= LINE_WIDTH for line in lines) else None


def with_lead(lines: Sequence[str]) -> list[str]:
    """A fact hint's lines with the lead-in, re-broken; the lines as they are when the lead-in does
    not leave them in the box (or when they already have one)."""
    if lines and lines[0].startswith((LEAD, ROLE_LEAD)):
        return list(lines)
    sentence = " ".join(lines).rstrip(".")
    return fitting_lines(f"{LEAD} {sentence}.") or list(lines)


def role_lines(sentence: str) -> list[str]:
    """A role text's lines; a sentence that does not fit is a bug in this module's own wording."""
    lines = fitting_lines(sentence)
    assert lines is not None, sentence
    return lines


def is_or_are(noun_phrase: str) -> str:
    """The verb that agrees with an item's name ("THE SILVER ARROWS ARE", "THE BOW IS")."""
    return "ARE" if any(name in noun_phrase for name in PLURAL_ITEMS) else "IS"


def path_hint_lines(maze_name: str, steps: Sequence[str]) -> list[str]:
    """A hint shop's maze path: "I AM A PATH HINT." / "THE LOST HILLS PATH IS" / the four steps. The
    steps have no space after their commas, so the longest, four of "NORTH" and "SOUTH" or
    four "RIGHT"s, still fit one line."""
    return [f"{ROLE_LEAD} A PATH HINT.", f"THE {maze_name.upper()} PATH IS", ",".join(steps)]


# The slots whose texts Helpful draws from the pool and Tutorial writes (the people they belong to
# are in docs/design/tutorial-hints.md). Slot numbers are the person-text slots (HT-TEXT-02).
WOOD_SWORD_SLOT = 0
MAGICAL_SWORD_SLOT = 1
ANY_ROAD_SLOT = 2
MONEY_GAME_SLOT = 4
DOOR_REPAIR_SLOT = 5
POTION_SHOP_SLOT = 8
HINT_SHOP_SLOT = 9
SHOPS_ONE_AND_TWO_SLOT = 14
SHOPS_THREE_AND_FOUR_SLOT = 15
TAKE_ANY_SLOT = 16
MONEY_SECRET_SLOT = 17
HUNGRY_GORIYA_SLOT = 18
WHITE_SWORD_SLOT = 19
BOMB_UPGRADE_SLOT = 25


def sword_cave_lines(sword: str, hearts: int | None) -> list[str]:
    """A sword cave's own text: who it is and how many heart containers it asks for."""
    if hearts is None:
        return role_lines(f"I AM THE {sword} SWORD CAVE.")
    return role_lines(f"I AM THE {sword} SWORD CAVE. I NEED {hearts} HEARTS.")


def role_texts(door_repair_charge: int | None, white_sword_hearts: int | None,
               magical_sword_hearts: int | None) -> dict[int, list[str]]:
    """The role texts by slot. The numbers are the seed's own: the door repair's charge (one exact
    amount, 20 in the original game) and the two sword caves' heart counts. A text with no number
    to give is left out."""
    texts = {
        WOOD_SWORD_SLOT: role_lines("I AM THE FIRST CAVE. TAKE THE ITEM HERE."),
        MAGICAL_SWORD_SLOT: sword_cave_lines("MAGICAL", magical_sword_hearts),
        ANY_ROAD_SLOT: role_lines("I AM A WARP CAVE. PICK ANY ROAD TO WARP ELSEWHERE."),
        MONEY_GAME_SLOT: role_lines("I AM THE MONEY GAME. PICK ONE OF THREE. YOU MAY WIN OR LOSE."),
        POTION_SHOP_SLOT: role_lines("I AM THE POTION SHOP. SHOW ME THE LETTER TO BUY POTIONS."),
        HINT_SHOP_SLOT: role_lines("I AM A HINT SHOP. PAY ME AND I WILL SELL YOU A HINT."),
        SHOPS_ONE_AND_TWO_SLOT: role_lines("I AM SHOP 1 OR 2. WE SHARE THIS MESSAGE. BUY SOMETHING!"),
        SHOPS_THREE_AND_FOUR_SLOT: role_lines("I AM SHOP 3 OR 4. WE SHARE THIS MESSAGE. BUY SOMETHING!"),
        TAKE_ANY_SLOT: role_lines("I AM A TAKE-ANY CAVE. TAKE ONE ITEM. THE OTHERS VANISH."),
        MONEY_SECRET_SLOT: role_lines("I AM A MONEY SECRET. I GIVE A SMALL, MEDIUM OR LARGE RUPEE AMOUNT."),
        HUNGRY_GORIYA_SLOT: role_lines("I AM THE MEAT BLOCK. FEED ME BAIT TO PASS."),
        WHITE_SWORD_SLOT: sword_cave_lines("WHITE", white_sword_hearts),
        BOMB_UPGRADE_SLOT: role_lines("I AM THE BOMB UPGRADE PERSON. I CAN GIVE YOU MORE BOMB CAPACITY."),
    }
    if door_repair_charge is not None:
        texts[DOOR_REPAIR_SLOT] = role_lines(f"I AM DOOR REPAIR. I WILL NOW TAKE {door_repair_charge} RUPEES FROM YOU.")
    return texts


def letter_cave_lines(whom: str) -> list[str]:
    """The letter cave: what it is, and whom the letter goes to (the hint of Helpful's entry 10)."""
    return role_lines(f"I AM THE LETTER CAVE. SHOW THE LETTER TO {whom}.")
