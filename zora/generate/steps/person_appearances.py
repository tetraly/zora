"""FP-PERSON-01: each cave person object type takes one of four
appearances (features-behavior.md B10b).

This pass owns the appearance draws. HT-HINT-01's three name pairs read
the result (zora/generate/steps/hint_text.py) instead of drawing their own.
"""
from ...model.game_world import GameWorld
from ..rng import IntRng

# ObjAnimations entries, not object types: the game draws object type T with entry T + 1
# (DrawObjectWithType's INY), so entry E is the look of type E - 1.
FIRST_NPC_ENTRY = 0x54               # the entry of EnemyData.overworld_npc_pointers[0]
CAVE_PERSON_ENTRIES = range(0x6B, 0x7C)   # the 17 entries of cave person types $6A-$7A
FIRST_APPEARANCE = 0x58              # ObjAnimations $58-$5B: the two elders, merchant, Moblin
APPEARANCE_COUNT = 4
APPEARANCE_FRAME_LENGTH = 1          # a person's one tile; the game draws both halves from it
OLD_MAN, OLD_WOMAN = 0x58, 0x59
# The caves PRG0's person texts name, by entry, with PRG0's look: text 21 the white-sword cave
# (type $6C) and text 7 the magical-sword cave ($6D), "THE OLD MAN"; text 6 the potion shop ($74),
# "THE OLD WOMAN".
NORMAL_HINT_LOOKS = {0x6D: OLD_MAN, 0x6E: OLD_MAN, 0x75: OLD_WOMAN}


def draw_person_appearances(gw: GameWorld, rng: IntRng, normal_hints: bool = False) -> None:
    """FP-PERSON-01: one independent uniform draw per cave person entry ($6B-$7B, the looks of
    types $6A-$7A), in entry order. The secret caves' Moblin, type $7B, draws from entry $7C,
    which this never changes.

    Each type takes its appearance's frame list with the pointer. ObjAnimFrameHeap holds one list
    per pointer, written from the first type that names it, so a type keeping its old list (the
    elder's [$98] for most) overwrote the merchant's $9C and the Moblin's $F8: both are drawn as two
    unmirrored tiles, so either showed the elder's half beside $9A (2.0.2 test report, seed 123).

    Under Hints: Normal (C03 = 0), PRG0's texts 6, 7 and 21 name the person of three caves: after
    the 17 draws, those caves get PRG0's look back, so the draws and everything after them stay the
    same. Departure from FP-PERSON-01 (docs/deviations.md; 2.0.3): the spec redraws every cave
    person whatever the hint style, so these texts named someone else about 3 times in 4. The
    frame lists are read before the draws: one no entry draws afterwards is gone from the heap."""
    appearance_frames = {appearance: gw.enemies.frame_bytes(appearance, APPEARANCE_FRAME_LENGTH)
                         for appearance in range(FIRST_APPEARANCE, FIRST_APPEARANCE + APPEARANCE_COUNT)}
    for entry in CAVE_PERSON_ENTRIES:
        _set_look(gw, entry, FIRST_APPEARANCE + rng.below(APPEARANCE_COUNT), appearance_frames)
    if normal_hints:
        for entry, look in NORMAL_HINT_LOOKS.items():
            _set_look(gw, entry, look, appearance_frames)


def _set_look(gw: GameWorld, entry: int, appearance: int, appearance_frames: dict[int, list[int]]) -> None:
    """Point an entry at an appearance, with that appearance's own frame list (draw_person_appearances)."""
    gw.enemies.overworld_npc_pointers[entry - FIRST_NPC_ENTRY] = appearance
    gw.enemies.overworld_npc_frames[entry - FIRST_NPC_ENTRY] = list(appearance_frames[appearance])


def person_appearance(gw: GameWorld, entry: int) -> int:
    """The look at an ObjAnimations entry: the look of object type entry - 1."""
    return gw.enemies.overworld_npc_pointers[entry - FIRST_NPC_ENTRY]
