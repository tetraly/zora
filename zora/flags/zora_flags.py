"""The ZORA flag string: ZORA-only flags, kept apart from the Z1R flag string.

docs/zora-extras.md is the design record. In short:

  - The string is ``<version>.<payload>``: a decimal version number, a dot,
    and one whole number in the Z1R codec's base-63 alphabet (FL-ENC-01).
    The dot is outside that alphabet, so a ZORA string can never be read as
    a Z1R string, nor a Z1R string as a ZORA string.
  - The payload holds the version's fields as mixed-radix digits, the first
    field least significant (as C01 is in the Z1R string). A later version
    only appends fields, so every older string keeps its meaning.
  - The empty string means every ZORA flag at its default. Canonical
    spelling: empty when every field is at its default; otherwise the lowest
    version that holds every field away from its default, then the payload
    without leading zeros.
  - Decoding is strict, unlike the Z1R codec's clamping (FL-ENC-03): an
    unknown version, a character outside the alphabet or a payload too big
    for its version's fields is refused, so a mistyped string never turns
    into different flags silently.

The Z1R string keeps exactly its meaning: nothing here reads or changes how
it decodes. With the ZORA string at its default, generation_seed() and
level_encoding_text() return today's values, so all output is unchanged.
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, fields, replace
from enum import Enum, IntEnum

from .codec import ALPHABET, DIGIT_VALUE, RADIX
from .dependencies import UnresolvedError, magical_sword_hearts, starting_hearts
from .fields import (
    BOOK_TO_UNDERSTAND_NPCS,
    LEVEL_9_FIRST_PIN,
    LEVEL_9_REQUIREMENT,
    LEVEL_9_SECOND_PIN,
    MAGICAL_SWORD_HIGHEST,
    MAGICAL_SWORD_LOWEST,
    OPTIONS_BY_ID,
    STARTING_HEARTS_RANDOM_CHOICES,
    TOGGLES_BY_ID,
    CaveShuffle,
    DungeonLayoutSource,
    ItemShuffleScope,
    Level9Requirement,
    OverworldQuest,
    Settings,
    ThreeState,
    WoodenSwordState,
)

# ---------------------------------------------------------------------------
# The fields, by version
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ZoraField:
    """One ZORA flag: its attribute name on ZoraFlags, its radix and the
    version of the string format that introduced it."""
    name: str
    slots: int
    version: int


# The magical-sword hearts field: index 0 follows the Z1R string, index i
# (1 to 5) caps the highest requirement at 9 + i hearts (10 to 14).
HEARTS_FOLLOW_Z1R = 0
HEARTS_CAP_BASE = 9
HEARTS_CAP_CHOICES = range(10, 15)

# Version 3 (owner's 2.0 flags, docs/design/zora-flags-2.0.md): each is On / Off / ?, a base-3
# digit holding a ThreeState (0 off, 1 on, 2 "?" decided per seed). Off is the default, so every
# older string keeps its meaning and its spelling. In payload order, retired slots included.
THREE_STATE_SLOTS = 3
OWNER_2_0_SLOTS = (
    "shuffle_blue_potion",                 # §1, merged with plan §13's Phase 2B
    "add_l4_sword",                        # §2 (owner design: a level-9 room)
    "extra_raft_blocks",                   # §3
    "extra_power_bracelet_blocks",         # §4
    "speed_up_dungeon_transitions",        # §5
    "speed_up_heart_fill",                 # §6, credit: snarfblam
    "recorder_kills_pols_voice",           # §7, credit: Stratoform
    "four_potion_inventory",               # §8
    "auto_show_letter",                    # §9
    "like_like_eats_rupees",               # §10
    "magical_boomerang_damage",            # §11
    "randomize_lost_hills",                # §12
    "randomize_dead_woods",                # §13
)
# Fields that are no longer settings: their payload slot stays, so every string decodes as before;
# decode reads and drops its digit, encode writes its default, and ZoraFlags has no attribute for
# it. Auto Show Letter: always on (owner, 2026-10-17; owner_patches.ALWAYS_WRITTEN). Gatekeeper Bosses
# (version 12, released in beta 9 and 10): retired 2026-10-29 as a premature release, so a string with it
# on builds without gatekeepers (docs/reports/gatekeeper-lessons.md; a gate-based dungeon style is planned).
RETIRED_FIELDS = frozenset({"auto_show_letter", "gatekeeper_bosses"})
# The owner's 2.0 flags that are settings, in payload order.
OWNER_2_0_FIELDS = tuple(name for name in OWNER_2_0_SLOTS if name not in RETIRED_FIELDS)
# Version 6: three ZORA 1.0 flags recreated as ZORA extras (owner design, 2026-10-17; docs/
# zora-extras.md section 13), each On / Off / ? like version 3's, a "?" decided by the same coins
# after version 3's. In payload order.
ZORA_1_0_FIELDS = (
    "allow_triforces_in_stairways",        # each Triforce takes a spot of its level before the shuffle
    "shuffle_wood_sword",                  # the wood sword joins the pool; a weapon in an open cave
)
# Version 7: Pegasus Boots (owner spec, 2026-10-17), On / Off / ? like version 3's, a "?" decided
# by the same coins after version 6's; written by its asm/flags2 patch (zora/rom/owner_patches.py).
PEGASUS_BOOTS_FIELDS = (
    "pegasus_boots",                       # the wooden and magical boomerangs become L1 and L2 boots
)
# Version 8: Expanded Dungeon Locations (owner and Bogie, 2026-10-18; private design
# expanded-dungeon-locations.md), On / Off / ? like version 3's, a "?" decided by the same coins after
# version 7's. Built for a 1st or 2nd Quest overworld with Dungeons Only or All Caves
# (expanded_dungeon_locations_conflicts).
EXPANDED_DUNGEON_LOCATIONS_FIELDS = (
    "expanded_dungeon_locations",          # the nine dungeons dealt onto 9 of 15 first- and second-quest spots
)
# Version 9: Highlight No-Drop Rooms (owner decision, 2026-10-18; the research doc "Highlight No-Drop
# Rooms: Research and Implementation Plan"), On / Off / ? like version 3's, a "?" decided by the same
# coins after version 8's. Inert when Allow Universal Drops In Shapes (B91) resolves on.
HIGHLIGHT_NO_DROP_ROOMS_FIELDS = (
    "highlight_no_drop_rooms",             # block rooms that can never hold an item use inner palette 3
)
# Version 10: Do Not Segment Dungeons (owner, 2026-10-22; tetraly/zora#6 and #7, the design of
# docs/reports/research-candles-and-segments.md section 2), On / Off / ? like version 3's, a "?"
# decided by the same coins after version 9's. Acts on shapes levels only.
DO_NOT_SEGMENT_DUNGEONS_FIELDS = (
    "do_not_segment_dungeons",                  # a shapes level's rooms are all joined by doors, stairways shortcuts
)
# Version 11: Disable Custom Music (owner, 2026-10-22; docs/design/music-settings.md section 7), a
# switch for races: with it On, the player setting Music offers only Off and Vanilla. It rules the
# player settings only, never the game, so it is kept out of the game's random streams and level
# encoding key (game_string): the same seed is the same game with it on or off.
PLAYER_SETTING_RULES = frozenset({"disable_custom_music"})
# Version 13: Start With Full Health (the Zelda Hack Pack's full_health.ips; docs/zora-extras.md section
# 20), On / Off / ? like version 3's, a "?" decided by the same coins after version 10's. Written by its
# asm/flags2 patch (zora/rom/owner_patches.py).
FULL_HEALTH_FIELDS = (
    "full_health",                         # loading a save and continuing after death fill every heart
)
# Version 16: BogieSmalls' additions (features-behavior.md FP-SWAP and FP-SWL; his permission,
# 2026-10-29). Swap Swords and Rings is On / Off / ? like version 3's, a "?" decided by the same coins after
# version 13's; Swordlish has its own three values (Swordlish) and the range of N it draws from.
SWAP_SWORDS_AND_RINGS_FIELDS = (
    "swap_swords_and_rings",               # FP-SWAP-01: the White Sword and Blue Ring, Magical Sword and Red Ring
)
# Version 18: Compass Chime (owner, 2026-11-01; docs/zora-extras.md section 25), On / Off / ? like version
# 3's, a "?" decided by the same coins after version 16's. Written by its asm/flags2 patch
# (zora/rom/owner_patches.py).
COMPASS_CHIME_FIELDS = (
    "compass_chime",                       # with the level's compass, a chime where an item still waits
)
# Version 19: Universal Drops v2.0 (owner rulings, 2026-11-05; docs/zora-extras.md section 26), On / Off / ?
# like version 3's, a "?" decided by the same coins after version 18's. A beta flag (zora/flags/flags.json),
# never with Allow Universal Drops In Shapes (B91; universal_drops_v2_conflicts). Acts on shapes levels only.
UNIVERSAL_DROPS_V2_FIELDS = (
    "universal_drops_v2",            # drops at pre-B91 counts, on squares the floors allow, near the center
)
# Version 21: Wizzrobes Shoot Wallmasters (idea: Ultralavos), On / Off / ? like version 3's, a "?" decided by the
# same coins after version 19's. Written by its asm/flags2 patch (zora/rom/owner_patches.py); on, it turns
# Shuffle Enemy Groups (B42) on, whose deal keeps the Wizzrobes in a dungeon group with the Wallmasters
# (shuffle_enemy_groups.deal_enemies). Shown on the Advanced tab.
WIZZROBE_HAND_FIELD = "wizzrobes_shoot_wallmasters"
WIZZROBE_HAND_FIELDS = (
    WIZZROBE_HAND_FIELD,                   # a Wizzrobe's shot is a Wallmaster's hand that takes Link to the entrance
)
# Version 22: Item Counter (idea: Ultralavos), On / Off / ? like version 3's, a "?" decided by the same coins after
# version 21's. Written by its asm/flags2 patch (zora/rom/owner_patches.py) with the seed's table of counted places
# (zora/generate/item_counter.py): the HUD row under the rupees shows chest, found, slash, total for the area.
ITEM_COUNTER_FIELD = "item_counter"
ITEM_COUNTER_FIELDS = (
    ITEM_COUNTER_FIELD,                    # the HUD counts the area's major-item places taken out of its total
)
# Version 23: Triforce Shuffle and Map & Compass Shuffle (docs/design/archipelago-items.md pieces 6 and 7; owner,
# 2026-11-25: they replace 2.0.2's test release's two pool switches, Add Triforces and Add Maps/Compasses to the Item
# Pool, in the same two digits), each Off / Between levels / Anywhere (LevelItemShuffle), Off by default, in
# single-player and in Multiworld games. Either one away from Off puts the ROM in per-level mode
# (zora/model/level_items.py).
TRIFORCE_SHUFFLE_FIELD = "triforce_shuffle"
MAP_COMPASS_SHUFFLE_FIELD = "map_compass_shuffle"
LEVEL_ITEM_SHUFFLE_FIELDS = (TRIFORCE_SHUFFLE_FIELD, MAP_COMPASS_SHUFFLE_FIELD)
# Also version 23 (never released): Bomb Upgrades in the Item Pool (docs/design/archipelago-items.md piece 8), a
# switch, Off by default, for Multiworld games only (MULTIWORLD_ONLY_FIELDS: the page shows it in Multiworld mode,
# and a single-player ROM refuses it). The two bomb upgraders' rooms are places whose item each sells.
BOMB_UPGRADES_FIELD = "bomb_upgrades_in_pool"
MULTIWORLD_ONLY_FIELDS = frozenset({BOMB_UPGRADES_FIELD})
# Version 24: Show Item Pickups in HUD, On / Off / ? like version 3's, a "?" decided by the same coins after version
# 22's. Written by its asm/flags2 patch (zora/rom/owner_patches.py) with the texts of zora/rom/item_line.py: the
# status bar's blank top row shows "GOT <item>" for each item Link takes. Archipelago holds it back (its client
# writes the same row).
ITEM_LINE_FIELD = "show_item_pickups"
ITEM_LINE_FIELDS = (
    ITEM_LINE_FIELD,                       # the status bar's top row names each item Link takes
)
# Also version 24 (never released; Tetra's ruling, 2026-11-29): Retry Only, a switch, Off by default. Written by its
# asm/flags2 patch (zora/rom/owner_patches.py): after a death, or a death warp, the Continue, Save or Retry question
# is skipped and the game retries without saving. Until then a player setting (Skip Continue screen), never
# released, so no older setting maps onto it. Never offered in Archipelago, whose ROMs have it off
# (zora/archipelago.py ZORA_FORCED_OFF; pipeline.archipelago_owner_flags). Shown on the Advanced tab.
RETRY_ONLY_FIELD = "retry_only"
# Every On / Off / ? field, in payload order: the "?" coins are drawn in this order.
THREE_STATE_FIELDS = (*OWNER_2_0_FIELDS, *ZORA_1_0_FIELDS, *PEGASUS_BOOTS_FIELDS,
                      *EXPANDED_DUNGEON_LOCATIONS_FIELDS, *HIGHLIGHT_NO_DROP_ROOMS_FIELDS,
                      *DO_NOT_SEGMENT_DUNGEONS_FIELDS, *FULL_HEALTH_FIELDS, *SWAP_SWORDS_AND_RINGS_FIELDS,
                      *COMPASS_CHIME_FIELDS, *UNIVERSAL_DROPS_V2_FIELDS, *WIZZROBE_HAND_FIELDS,
                      *ITEM_COUNTER_FIELDS, *ITEM_LINE_FIELDS)



class OopsAllEnemies(IntEnum):
    """Oops All Enemies: the family every regular dungeon room's enemies are drawn from, per room
    (docs/design/oops-all.md section 3)."""
    OFF = 0
    WIZZROBES = 1          # red and blue
    KEESE = 2              # blue, red and dark
    BOUNCERS = 3           # Pols Voice and Vire (the owner's name: both hop)


class OopsAllBosses(IntEnum):
    """Oops All Bosses: the boss every level 1-8 boss room holds where its layout allows."""
    OFF = 0
    DODONGOS = 1           # triple and single


# Gatekeeper Bosses' retired slot (version 12): Off, Anywhere, Late, Early, a base-4 digit read and dropped
GATEKEEPER_BOSSES_SLOTS = 4


class HarderLevel(IntEnum):
    """Harder Bosses and Harder Ganon (docs/zora-extras.md section 21), from Z1M1's boss_level and
    harder_ganon: Off, or how much harder level 1, 2 or 3 makes them."""
    OFF = 0
    LEVEL_1 = 1
    LEVEL_2 = 2
    LEVEL_3 = 3


class Pacing(IntEnum):
    """Offense Item Pacing and Defense Item Pacing (docs/zora-extras.md section 22), from Z1M1's
    when_offense_items and when_defense_items: how many swords or rings the logic asks for before each
    dungeon's items count. Off asks for none, as ZORA always has; Normal is Z1M1's default, not ZORA's."""
    OFF = 0
    EARLIER = 1
    NORMAL = 2
    LATER = 3


class LevelItemShuffle(IntEnum):
    """Triforce Shuffle and Map & Compass Shuffle (version 23; docs/design/archipelago-items.md pieces 6 and 7).
    Off: each level's item stays in its level. Between levels: BUILD places them as Off does, then each kind's level
    numbers are shuffled among that kind's own spots (zora/generate/level_swaps.py). Anywhere: the items join the
    pool. Anywhere is 1, the digit of 2.0.2's test release's On, so its strings keep their meaning; that release's
    "?" (2) was never offered in Multiworld and now reads as Between levels."""
    OFF = 0
    ANYWHERE = 1
    BETWEEN_LEVELS = 2


class Swordlish(IntEnum):
    """Swordlish (features-behavior.md FP-SWL-01 and FP-SWL-04; from BogieSmalls): Off, On (the
    wooden sword costs N triforce pieces), or Random, one of five wooden-sword states per seed."""
    OFF = 0
    ON = 1
    RANDOM = 2


# Swordlish's N (FP-SWL-01): drawn per seed from a range of piece counts, each end 1 to 8, defaults 1 and 8.
# The low end's digit is its count less one and the high end's eight less its count, so both defaults are
# digit 0 and every older string keeps its meaning and its spelling.
SWORDLISH_PIECES = range(1, 9)
SWORDLISH_LOWEST_FIELD = "swordlish_lowest"
SWORDLISH_HIGHEST_FIELD = "swordlish_highest"


# Fields whose digit is an enum's value
ENUM_FIELDS: dict[str, type[IntEnum]] = {"oops_all_enemies": OopsAllEnemies, "oops_all_bosses": OopsAllBosses,
                                         "harder_bosses": HarderLevel, "harder_ganon": HarderLevel,
                                         "offense_pacing": Pacing, "defense_pacing": Pacing,
                                         "swordlish": Swordlish,
                                         TRIFORCE_SHUFFLE_FIELD: LevelItemShuffle,
                                         MAP_COMPASS_SHUFFLE_FIELD: LevelItemShuffle}

# Every field ever defined, in payload order (least significant first).
# Append only: a field's position and radix never change once released.
FIELDS: tuple[ZoraField, ...] = (
    ZoraField("randomize_magical_sword", 2, version=1),
    ZoraField("randomize_letter", 2, version=1),
    ZoraField("magical_sword_hearts_highest", 1 + len(HEARTS_CAP_CHOICES), version=1),
    # PI-FLAG-01 (docs/design/progressive-items-plan.md): version 2. Both off by default, so the
    # empty string and every version-1 string keep their meaning.
    ZoraField("progressive_items", 2, version=2),
    ZoraField("shop_items_in_pool", 2, version=2),
    *(ZoraField(name, THREE_STATE_SLOTS, version=3) for name in OWNER_2_0_SLOTS),
    # Version 4: All Swords No Boards (docs/design/asnb.md section 1). Add L4 Sword's released
    # three-state field keeps its radix; this one moves its sword to level 2 (the two shown as one
    # Off / Level 2 / Level 9 control). And the level-9 entrance: triforce pieces, or a level-4
    # sword. Neither has a random option. Both off by default, so every older string keeps its
    # meaning and its spelling.
    ZoraField("l4_sword_in_level_2", 2, version=4),
    ZoraField("level_9_entrance_sword", 2, version=4),
    # Version 5: Oops All Enemies and Oops All Bosses (docs/design/oops-all.md section 3). Off is
    # 0 in both, so every older string keeps its meaning and its spelling. No random value yet.
    ZoraField("oops_all_enemies", len(OopsAllEnemies), version=5),
    ZoraField("oops_all_bosses", len(OopsAllBosses), version=5),
    # Version 6: the ZORA 1.0 flags (ZORA_1_0_FIELDS), Off by default, so every older string keeps
    # its meaning and its spelling.
    *(ZoraField(name, THREE_STATE_SLOTS, version=6) for name in ZORA_1_0_FIELDS),
    # Version 7: Pegasus Boots (PEGASUS_BOOTS_FIELDS), Off by default, so every older string keeps
    # its meaning and its spelling.
    *(ZoraField(name, THREE_STATE_SLOTS, version=7) for name in PEGASUS_BOOTS_FIELDS),
    # Version 8: Expanded Dungeon Locations (EXPANDED_DUNGEON_LOCATIONS_FIELDS), Off by default, so
    # every older string keeps its meaning and its spelling.
    *(ZoraField(name, THREE_STATE_SLOTS, version=8) for name in EXPANDED_DUNGEON_LOCATIONS_FIELDS),
    # Version 9: Highlight No-Drop Rooms (HIGHLIGHT_NO_DROP_ROOMS_FIELDS), Off by default, so every
    # older string keeps its meaning and its spelling.
    *(ZoraField(name, THREE_STATE_SLOTS, version=9) for name in HIGHLIGHT_NO_DROP_ROOMS_FIELDS),
    # Version 10: Do Not Segment Dungeons (DO_NOT_SEGMENT_DUNGEONS_FIELDS), Off by default, so every older
    # string keeps its meaning and its spelling.
    *(ZoraField(name, THREE_STATE_SLOTS, version=10) for name in DO_NOT_SEGMENT_DUNGEONS_FIELDS),
    # Version 11: Disable Custom Music (PLAYER_SETTING_RULES), Off by default, so every older string
    # keeps its meaning and its spelling.
    ZoraField("disable_custom_music", 2, version=11),
    # Version 12: Gatekeeper Bosses, retired (RETIRED_FIELDS): its slot stays, so every string decodes.
    ZoraField("gatekeeper_bosses", GATEKEEPER_BOSSES_SLOTS, version=12),
    # Version 13: Start With Full Health (FULL_HEALTH_FIELDS), Off by default, so every older string keeps
    # its meaning and its spelling.
    *(ZoraField(name, THREE_STATE_SLOTS, version=13) for name in FULL_HEALTH_FIELDS),
    # Version 14: Harder Bosses and Harder Ganon (HarderLevel; from Z1M1, MetalMachine), Off by default, so
    # every older string keeps its meaning and its spelling. No random value.
    ZoraField("harder_bosses", len(HarderLevel), version=14),
    ZoraField("harder_ganon", len(HarderLevel), version=14),
    # Version 15: Offense Item Pacing, Defense Item Pacing (Pacing) and Recorder Warping (from Z1M1; the last a
    # switch), Off by default, so every older string keeps its meaning and its spelling.
    ZoraField("offense_pacing", len(Pacing), version=15),
    ZoraField("defense_pacing", len(Pacing), version=15),
    ZoraField("recorder_warping", 2, version=15),
    # Version 16: BogieSmalls' additions, Swap Swords and Rings (SWAP_SWORDS_AND_RINGS_FIELDS) and Swordlish
    # with its range, Off by default (the range at 1 to 8), so every older string keeps its meaning and its
    # spelling.
    *(ZoraField(name, THREE_STATE_SLOTS, version=16) for name in SWAP_SWORDS_AND_RINGS_FIELDS),
    ZoraField("swordlish", len(Swordlish), version=16),
    ZoraField(SWORDLISH_LOWEST_FIELD, len(SWORDLISH_PIECES), version=16),
    ZoraField(SWORDLISH_HIGHEST_FIELD, len(SWORDLISH_PIECES), version=16),
    # Version 17: Item Shuffle: Random (No Vanilla) (ITEM_SHUFFLE_NO_VANILLA_FIELD; owner, 2026-10-29), a switch
    # beside the Z1R string's Item Shuffle: Random (C06 = 4), Off by default, so every older string keeps its
    # meaning and its spelling.
    ZoraField("item_shuffle_no_vanilla", 2, version=17),
    # Version 18: Compass Chime (COMPASS_CHIME_FIELDS), Off by default, so every older string keeps its meaning
    # and its spelling.
    *(ZoraField(name, THREE_STATE_SLOTS, version=18) for name in COMPASS_CHIME_FIELDS),
    # Version 19: Universal Drops v2.0 (UNIVERSAL_DROPS_V2_FIELDS), Off by default, so every older
    # string keeps its meaning and its spelling.
    *(ZoraField(name, THREE_STATE_SLOTS, version=19) for name in UNIVERSAL_DROPS_V2_FIELDS),
    # Version 20: Detailed Spoiler Log (DETAILED_SPOILER_LOG_FIELD; owner rulings, 2026-11-06), a switch beside the
    # Z1R string's Print Quest Info (B51), Off by default, so every older string keeps its meaning and its spelling.
    ZoraField("detailed_spoiler_log", 2, version=20),
    # Version 21: Wizzrobes Shoot Wallmasters (WIZZROBE_HAND_FIELDS), Off by default, so every older string keeps
    # its meaning and its spelling.
    *(ZoraField(name, THREE_STATE_SLOTS, version=21) for name in WIZZROBE_HAND_FIELDS),
    # Version 22: Item Counter (ITEM_COUNTER_FIELDS), Off by default, so every older string keeps its meaning and
    # its spelling.
    *(ZoraField(name, THREE_STATE_SLOTS, version=22) for name in ITEM_COUNTER_FIELDS),
    # Version 23: Triforce Shuffle and Map & Compass Shuffle (LEVEL_ITEM_SHUFFLE_FIELDS, LevelItemShuffle), Off by
    # default, so every older string keeps its meaning and its spelling.
    *(ZoraField(name, len(LevelItemShuffle), version=23) for name in LEVEL_ITEM_SHUFFLE_FIELDS),
    ZoraField(BOMB_UPGRADES_FIELD, 2, version=23),
    # Version 24: Show Item Pickups in HUD (ITEM_LINE_FIELDS), Off by default, so every older string keeps its meaning
    # and its spelling.
    *(ZoraField(name, THREE_STATE_SLOTS, version=24) for name in ITEM_LINE_FIELDS),
    # Also version 24: Retry Only (RETRY_ONLY_FIELD), a switch, Off by default.
    ZoraField(RETRY_ONLY_FIELD, 2, version=24),
)
CURRENT_VERSION = max(field.version for field in FIELDS)
VERSION_SEPARATOR = "."
_STRING_PATTERN = re.compile(r"([1-9][0-9]*)\.(.+)")


class ZoraFlagStringError(ValueError):
    """A ZORA flag string that decode() refuses."""


@dataclass(frozen=True)
class ZoraFlags:
    """The decoded ZORA flags. The defaults are today's generator."""
    randomize_magical_sword: bool = False
    randomize_letter: bool = False
    # The highest heart count the magical-sword cave may ask for; None
    # follows the Z1R string (FL-DEP-03's 14 - C23 with B10 on).
    magical_sword_hearts_highest: int | None = None
    # Each sword, candle, arrow, ring or boomerang gives the next level the player lacks (§2, §5).
    progressive_items: bool = False
    # The wooden arrows, blue candle and blue ring join the major-item shuffle (§5, §6).
    shop_items_in_pool: bool = False
    # Version 3: the owner's 2.0 flags, each On / Off / ? (OWNER_2_0_FIELDS).
    shuffle_blue_potion: ThreeState = ThreeState.OFF
    add_l4_sword: ThreeState = ThreeState.OFF
    extra_raft_blocks: ThreeState = ThreeState.OFF
    extra_power_bracelet_blocks: ThreeState = ThreeState.OFF
    speed_up_dungeon_transitions: ThreeState = ThreeState.OFF
    speed_up_heart_fill: ThreeState = ThreeState.OFF
    recorder_kills_pols_voice: ThreeState = ThreeState.OFF
    four_potion_inventory: ThreeState = ThreeState.OFF
    like_like_eats_rupees: ThreeState = ThreeState.OFF
    magical_boomerang_damage: ThreeState = ThreeState.OFF
    randomize_lost_hills: ThreeState = ThreeState.OFF
    randomize_dead_woods: ThreeState = ThreeState.OFF
    # Version 4 (ASNB): Add L4 Sword's sword in a new level-2 item cellar instead of level 9; and
    # level 9 opening for a level-4 sword instead of the triforce pieces.
    l4_sword_in_level_2: bool = False
    level_9_entrance_sword: bool = False
    # Version 5: Oops All Enemies and Oops All Bosses.
    oops_all_enemies: OopsAllEnemies = OopsAllEnemies.OFF
    oops_all_bosses: OopsAllBosses = OopsAllBosses.OFF
    # Version 6: the ZORA 1.0 flags, each On / Off / ? (ZORA_1_0_FIELDS).
    allow_triforces_in_stairways: ThreeState = ThreeState.OFF
    shuffle_wood_sword: ThreeState = ThreeState.OFF
    # Version 7: Pegasus Boots, On / Off / ? (PEGASUS_BOOTS_FIELDS).
    pegasus_boots: ThreeState = ThreeState.OFF
    # Version 8: Expanded Dungeon Locations, On / Off / ? (EXPANDED_DUNGEON_LOCATIONS_FIELDS).
    expanded_dungeon_locations: ThreeState = ThreeState.OFF
    # Version 9: Highlight No-Drop Rooms, On / Off / ? (HIGHLIGHT_NO_DROP_ROOMS_FIELDS).
    highlight_no_drop_rooms: ThreeState = ThreeState.OFF
    # Version 10: Do Not Segment Dungeons, On / Off / ? (DO_NOT_SEGMENT_DUNGEONS_FIELDS).
    do_not_segment_dungeons: ThreeState = ThreeState.OFF
    # Version 11: Disable Custom Music (PLAYER_SETTING_RULES): Music offers only Off and Vanilla.
    disable_custom_music: bool = False
    # Version 13: Start With Full Health, On / Off / ? (FULL_HEALTH_FIELDS).
    full_health: ThreeState = ThreeState.OFF
    # Version 14: Harder Bosses and Harder Ganon (HarderLevel).
    harder_bosses: HarderLevel = HarderLevel.OFF
    harder_ganon: HarderLevel = HarderLevel.OFF
    # Version 15: the pacing settings, and the switch that lets the logic ask for a recorder warp
    # (docs/zora-extras.md section 22).
    offense_pacing: Pacing = Pacing.OFF
    defense_pacing: Pacing = Pacing.OFF
    recorder_warping: bool = False
    # Version 16: BogieSmalls' additions (docs/zora-extras.md section 23). Swordlish's range of N,
    # in either order (a reversed range is put in order, FP-SWL-01); resolved flags hold the drawn N at both ends.
    swap_swords_and_rings: ThreeState = ThreeState.OFF
    swordlish: Swordlish = Swordlish.OFF
    swordlish_lowest: int = SWORDLISH_PIECES[0]
    swordlish_highest: int = SWORDLISH_PIECES[-1]
    # Version 17: with Item Shuffle: Random (C06 = 4), each seed draws Item Only, Intra-Dungeon or Full, never
    # None (docs/zora-extras.md section 24); the page shows the two as Item Shuffle's sixth choice.
    item_shuffle_no_vanilla: bool = False
    # Version 18: Compass Chime, On / Off / ? (COMPASS_CHIME_FIELDS).
    compass_chime: ThreeState = ThreeState.OFF
    # Version 19: Universal Drops v2.0, On / Off / ? (UNIVERSAL_DROPS_V2_FIELDS).
    universal_drops_v2: ThreeState = ThreeState.OFF
    # Version 20: Detailed Spoiler Log, with Print Quest Info (B51) the spoiler log's information level
    # (spoiler_level; docs/design/spoiler-levels.md); the page shows the two as Spoiler Log Detail Level.
    detailed_spoiler_log: bool = False
    # Version 21: Wizzrobes Shoot Wallmasters, On / Off / ? (WIZZROBE_HAND_FIELDS).
    wizzrobes_shoot_wallmasters: ThreeState = ThreeState.OFF
    # Version 22: Item Counter, On / Off / ? (ITEM_COUNTER_FIELDS).
    item_counter: ThreeState = ThreeState.OFF
    # Version 23: Triforce Shuffle and Map & Compass Shuffle (LEVEL_ITEM_SHUFFLE_FIELDS).
    triforce_shuffle: LevelItemShuffle = LevelItemShuffle.OFF
    map_compass_shuffle: LevelItemShuffle = LevelItemShuffle.OFF
    # Also version 23: Bomb Upgrades in the Item Pool (Multiworld only), a switch.
    bomb_upgrades_in_pool: bool = False

    @property
    def per_level_items(self) -> bool:
        """The ROM's per-level mode: each level's piece, map and compass has its own code (either shuffle away
        from Off)."""
        return any(getattr(self, name) is not LevelItemShuffle.OFF for name in LEVEL_ITEM_SHUFFLE_FIELDS)
    # Version 24: Show Item Pickups in HUD, On / Off / ? (ITEM_LINE_FIELDS).
    show_item_pickups: ThreeState = ThreeState.OFF
    # Also version 24: Retry Only, a switch (RETRY_ONLY_FIELD).
    retry_only: bool = False

    def __post_init__(self) -> None:
        cap = self.magical_sword_hearts_highest
        if cap is not None and cap not in HEARTS_CAP_CHOICES:
            raise ValueError(f"magical_sword_hearts_highest must be None or in "
                             f"{HEARTS_CAP_CHOICES.start}..{HEARTS_CAP_CHOICES.stop - 1}, got {cap}")
        for name in (SWORDLISH_LOWEST_FIELD, SWORDLISH_HIGHEST_FIELD):
            if getattr(self, name) not in SWORDLISH_PIECES:
                raise ValueError(f"{name} must be in {SWORDLISH_PIECES.start}..{SWORDLISH_PIECES.stop - 1}, "
                                 f"got {getattr(self, name)}")

    @property
    def swordlish_range(self) -> range:
        """FP-SWL-01: the piece counts N is drawn from, the two ends put in order."""
        lowest, highest = sorted((self.swordlish_lowest, self.swordlish_highest))
        return range(lowest, highest + 1)

    @property
    def swordlish_pieces(self) -> int:
        """The pieces the wooden sword costs (call on resolved flags): N, or 0 when Swordlish is off."""
        if self.swordlish is not Swordlish.ON:
            return 0
        assert len(self.swordlish_range) == 1, "N is drawn when the flags are resolved"
        return self.swordlish_lowest

    @property
    def is_default(self) -> bool:
        return self == ZoraFlags()

    def is_on(self, name: str) -> bool:
        """An On / Off / ? field resolved on (call on resolved flags: a "?" is not on)."""
        return getattr(self, name) is ThreeState.ON

    @property
    def is_resolved(self) -> bool:
        return all(getattr(self, name) is not ThreeState.POSSIBLE for name in THREE_STATE_FIELDS)

    @property
    def l4_sword(self) -> L4Sword:
        """Add L4 Sword's three-way setting (call on resolved flags: a released "?" shows as Off)."""
        if self.add_l4_sword is not ThreeState.ON:
            return L4Sword.OFF
        return L4Sword.LEVEL_2 if self.l4_sword_in_level_2 else L4Sword.LEVEL_9


class L4Sword(Enum):
    """Add L4 Sword's setting (docs/design/asnb.md section 1): the page's one three-way control
    over the released field add_l4_sword and the version-4 field l4_sword_in_level_2."""
    OFF = "off"
    LEVEL_2 = "level 2"
    LEVEL_9 = "level 9"


DEFAULT = ZoraFlags()


def _index_of(flags: ZoraFlags, field: ZoraField) -> int:
    """A field's digit in the payload (a retired field's: its default, Off)."""
    if field.name in RETIRED_FIELDS:
        return int(ThreeState.OFF)
    value = getattr(flags, field.name)
    if field.name == "magical_sword_hearts_highest":
        return HEARTS_FOLLOW_Z1R if value is None else value - HEARTS_CAP_BASE
    if field.name == SWORDLISH_LOWEST_FIELD:
        return int(value) - SWORDLISH_PIECES[0]
    if field.name == SWORDLISH_HIGHEST_FIELD:
        return SWORDLISH_PIECES[-1] - int(value)
    return int(value)


def field_digits(flags: ZoraFlags) -> dict[str, int]:
    """Every field's digit in the payload, by its name (a retired field's: Off): the values the flags spec's
    conditions name (docs/flags-api.md)."""
    return {field.name: _index_of(flags, field) for field in FIELDS}


def _value_of(field: ZoraField, index: int) -> bool | int | ThreeState | None:
    """A field's value from its digit."""
    if field.name in ENUM_FIELDS:
        return ENUM_FIELDS[field.name](index)
    if field.name == "magical_sword_hearts_highest":
        return None if index == HEARTS_FOLLOW_Z1R else HEARTS_CAP_BASE + index
    if field.name == SWORDLISH_LOWEST_FIELD:
        return SWORDLISH_PIECES[0] + index
    if field.name == SWORDLISH_HIGHEST_FIELD:
        return SWORDLISH_PIECES[-1] - index
    if field.slots == THREE_STATE_SLOTS:
        return ThreeState(index)
    return bool(index)


def _fields_of(version: int) -> tuple[ZoraField, ...]:
    return tuple(field for field in FIELDS if field.version <= version)


# ---------------------------------------------------------------------------
# Decode, encode, canonical form
# ---------------------------------------------------------------------------

def _parse_payload(payload: str) -> int:
    number = 0
    for character in payload:
        if character not in DIGIT_VALUE:
            raise ZoraFlagStringError(f"invalid character {character!r}")
        number = number * RADIX + DIGIT_VALUE[character]
    return number


def _format_payload(number: int) -> str:
    digits = []
    while number:
        number, digit = divmod(number, RADIX)
        digits.append(ALPHABET[digit])
    return "".join(reversed(digits)) or ALPHABET[0]


def decode(flag_string: str) -> ZoraFlags:
    """The flags a ZORA string holds; the empty string is every default."""
    if flag_string == "":
        return DEFAULT
    match = _STRING_PATTERN.fullmatch(flag_string)
    if match is None:
        raise ZoraFlagStringError(f"not a ZORA flag string (expected <version>{VERSION_SEPARATOR}<flags>): "
                                  f"{flag_string!r}")
    version = int(match.group(1))
    if version > CURRENT_VERSION:
        raise ZoraFlagStringError(f"version {version} is newer than this ZORA (knows up to {CURRENT_VERSION})")
    number = _parse_payload(match.group(2))
    values: dict[str, bool | int | ThreeState | None] = {}
    for field in _fields_of(version):
        number, index = divmod(number, field.slots)
        if field.name not in RETIRED_FIELDS:
            values[field.name] = _value_of(field, index)
    if number:
        raise ZoraFlagStringError(f"flags beyond version {version}'s fields: {flag_string!r}")
    return ZoraFlags(**values)  # type: ignore[arg-type]


def encode(flags: ZoraFlags) -> str:
    """The canonical string: empty for the defaults, else the lowest version
    holding every field away from its default."""
    changed = [field for field in FIELDS if _index_of(flags, field) != _index_of(DEFAULT, field)]
    if not changed:
        return ""
    version = max(field.version for field in changed)
    number = 0
    for field in reversed(_fields_of(version)):
        number = number * field.slots + _index_of(flags, field)
    return f"{version}{VERSION_SEPARATOR}{_format_payload(number)}"


def canonicalize(flag_string: str) -> str:
    return encode(decode(flag_string))


def game_string(flags: ZoraFlags) -> str:
    """The canonical string of the flags that shape the game: every PLAYER_SETTING_RULES field at
    its default. The game's random streams and level encoding key take this one, so a flag that
    only rules the player settings never changes the game."""
    return encode(replace(flags, **{name: getattr(DEFAULT, name) for name in PLAYER_SETTING_RULES}))


# Every ZoraFlags attribute has exactly one field; the other fields are retired.
assert {field.name for field in FIELDS} - RETIRED_FIELDS == {field.name for field in fields(ZoraFlags)}


# ---------------------------------------------------------------------------
# Validation against the Z1R settings
# ---------------------------------------------------------------------------

# The Z1R field that re-draws the sword heart requirements (FP-SWORD-01).
REDRAW_SWORD_HEARTS = TOGGLES_BY_ID["B10"]
# PRG0's requirement when B10 is off: the engine's $B0 heart value (12
# containers; Z_01 cave code, "$C is the minimum otherwise").
VANILLA_MAGICAL_SWORD_HEARTS = 12
# Owner requirement B: with Randomize Magical Sword on, the cave asks for at most 12 hearts.
RANDOMIZED_MAGICAL_SWORD_MAX_HEARTS = 12


def magical_sword_heart_range(flags: ZoraFlags, z1r: Settings) -> range:
    """The heart counts the magical-sword cave may ask for: the Z1R string's
    (FL-DEP-03, 10 + C22 to 14 - C23 with B10 on; PRG0's 12 with it off),
    capped by the ZORA field. Empty when the cap is below the lowest."""
    if z1r.is_on(REDRAW_SWORD_HEARTS):
        lowest, highest = magical_sword_hearts(z1r)
    else:
        lowest = highest = VANILLA_MAGICAL_SWORD_HEARTS
    if flags.magical_sword_hearts_highest is not None:
        highest = min(highest, flags.magical_sword_hearts_highest)
    return range(lowest, highest + 1)


def starting_heart_containers(z1r: Settings) -> int:
    """M of owner requirement B: the heart containers Link starts with
    (FL-DEP-03, C16 + 1). A random C16 counts as its fewest, 1, so a check
    made before the draw holds for every outcome."""
    try:
        return starting_hearts(z1r)
    except UnresolvedError:
        return min(STARTING_HEARTS_RANDOM_CHOICES) + 1


def _redrawn_if_random(z1r: Settings) -> Settings:
    """The Z1R settings with a "?" on B10 counted as on, for a check made before the "?" values
    are resolved (with the settings as they are, a "?" counts as off)."""
    if z1r.toggle(REDRAW_SWORD_HEARTS) is ThreeState.POSSIBLE:
        return z1r.updated(toggles={REDRAW_SWORD_HEARTS.id: ThreeState.ON})
    return z1r


def highest_magical_sword_hearts(flags: ZoraFlags, z1r: Settings) -> int:
    """The most hearts the magical-sword cave may ask for under these strings, before the "?"
    values are resolved: a "?" on B10 counts as on, so every outcome is covered."""
    hearts = magical_sword_heart_range(flags, _redrawn_if_random(z1r))
    return hearts[-1] if hearts else hearts.start


def sword_hearts_cap_conflict(flags: ZoraFlags, z1r: Settings) -> str | None:
    """The ZORA cap below the Z1R string's lowest magical-sword requirement leaves the cave no
    count to ask for (an empty magical_sword_heart_range, which change_sword_hearts cannot draw
    from). Judged before the "?" values are resolved, a "?" on B10 counted as on: a Random Change
    Sword Hearts that drew on used to pass the check and crash generation (the 2026-10-18
    Archipelago scan). Refused, never changed, as every conflict is: clamping would ask for fewer
    hearts than the Z1R string's lowest."""
    for settings in (z1r, _redrawn_if_random(z1r)):
        hearts = magical_sword_heart_range(flags, settings)
        if not hearts:
            return (f"Magical-sword hearts, highest: the cap of {flags.magical_sword_hearts_highest} hearts is "
                    f"below the {hearts.start} hearts the Z1R flags ask for at least (Magical Sword Hearts "
                    f"(min) and (max) with Change Sword Hearts on or Random). Raise the cap to {hearts.start} "
                    f"or more, lower Magical Sword Hearts (min), or turn Change Sword Hearts off.")
    return None


def sword_hearts_conflict(flags: ZoraFlags, z1r: Settings) -> str | None:
    """Owner requirement: with Randomize Magical Sword on, the sword-hearts settings must not
    allow more than 12 hearts. Refused, never changed: the player resolves it by hand, with
    B10 (Change sword hearts) off or the ZORA heart cap at 12 or lower."""
    highest = highest_magical_sword_hearts(flags, z1r)
    if not flags.randomize_magical_sword or highest <= RANDOMIZED_MAGICAL_SWORD_MAX_HEARTS:
        return None
    return (f"Randomize Magical Sword: the magical-sword cave may ask for up to {highest} hearts "
            f"(at most {RANDOMIZED_MAGICAL_SWORD_MAX_HEARTS} allowed). Turn Change Sword Hearts off, "
            f"or set the magical-sword hearts cap to {RANDOMIZED_MAGICAL_SWORD_MAX_HEARTS} or lower.")


# The settings a sword-hearts conflict names, where the page shows it: the ZORA fields and the
# Z1R field that re-draws the requirement.
SWORD_HEARTS_CONFLICT_FIELDS = ("randomize_magical_sword", "magical_sword_hearts_highest",
                                REDRAW_SWORD_HEARTS.id)
# The settings the cap conflict names: the cap, and the Z1R fields that set the lowest requirement.
SWORD_HEARTS_CAP_CONFLICT_FIELDS = ("magical_sword_hearts_highest", REDRAW_SWORD_HEARTS.id,
                                    MAGICAL_SWORD_LOWEST.id, MAGICAL_SWORD_HIGHEST.id)


# The owner's 2.0 dependencies (owner decisions, 2026-10-07). An explicit conflict (both sides set,
# neither "?") is refused and shown in red; when a "?" would make one, the "?" side resolves to off
# (resolve_owner_dependencies), never an explicit choice.
L4_SWORD_CONFLICT = "Add L4 Sword needs Progressive Items: turn Progressive Items on, or Add L4 Sword off."
L4_SWORD_CONFLICT_FIELDS = ("add_l4_sword", "progressive_items")
# The Z1R field for the old app's "Include Any Road Caves": B04, Shuffle "Take Any Road" Caves.
TAKE_ANY_ROAD_CAVES = TOGGLES_BY_ID["B04"]
# Randomize Dead Woods forces Add Lost Woods Shortcut (B88; FP-WOODS-01) on (owner rule, beta 7): its
# sequences end with a step south, so the solved maze lets Link out south, never west, and without
# the shortcut (or the bridges, B87, or the ladder) the river's west side cannot be reached on foot.
LOST_WOODS_SHORTCUT = TOGGLES_BY_ID["B88"]
# Wizzrobes Shoot Wallmasters (version 21) needs the enemy-group deal, which keeps the Wizzrobes in a dungeon group
# with the Wallmasters (shuffle_enemy_groups.deal_enemies, wallmasters_with_wizzrobes)
SHUFFLE_ENEMY_GROUPS = TOGGLES_BY_ID["B42"]
WIZZROBE_HAND_FORCED_NOTE = ("On while Wizzrobes Shoot Wallmasters is on: the enemy groups are dealt so the Wizzrobes "
                             "share a dungeon group with the Wallmasters, whose tiles draw the hand.")
DEAD_WOODS_FIELD = "randomize_dead_woods"
SHORTCUT_FORCED_NOTE = ("On while Randomize Dead Woods is on: its maze lets you out to the south, never west, "
                        "so the shortcut is the way west without the ladder.")
SHORTCUT_RANDOM_NOTE = ("On in every seed where Randomize Dead Woods (Random) comes up on: its maze lets you out to "
                        "the south, never west.")
BRACELET_BLOCKS_CONFLICT = ('Extra Power Bracelet Blocks cannot be used with Shuffle "Take Any Road" Caves '
                            "on: turn one of them off.")
BRACELET_BLOCKS_CONFLICT_FIELDS = ("extra_power_bracelet_blocks", TAKE_ANY_ROAD_CAVES.id)
# Extra Raft Blocks (§3) puts screen $34 behind the raft, and on a 2nd Quest overworld $34 is level
# 3's entrance. With the items not shuffled, the dungeons left in place and a Dungeon Quest that keeps
# the raft in level 3 (1st Quest dungeons and shapes do; 2nd Quest dungeons keep it in level 5, and
# Mixed Quest redraws the levels each attempt), the raft is inside the one level that needs it: the
# acceptance check rejects nearly every attempt (96-100% of them, 2026-10-23; the rest only by a
# rare other entrance), and a seed fails after 2,000. Each Random value that can come up into the
# combination counts, as for the other refusals.
RAFT_TRAP_OVERWORLDS = frozenset({OverworldQuest.SECOND_QUEST, OverworldQuest.MIXED_SECOND_QUEST_VARIANT,
                                  OverworldQuest.RANDOM})
RAFT_TRAP_ITEM_SHUFFLES = frozenset({ItemShuffleScope.NONE, ItemShuffleScope.RANDOM})
RAFT_TRAP_CAVE_SHUFFLES = frozenset({CaveShuffle.VANILLA, CaveShuffle.NON_DUNGEON_CAVES_ONLY, CaveShuffle.RANDOM})
RAFT_FREE_DUNGEON_QUESTS = frozenset({DungeonLayoutSource.SECOND_QUEST, DungeonLayoutSource.MIXED})
OVERWORLD_QUEST, CAVE_SHUFFLE, ITEM_SHUFFLE = OPTIONS_BY_ID["C01"], OPTIONS_BY_ID["C05"], OPTIONS_BY_ID["C06"]
DUNGEON_QUEST = OPTIONS_BY_ID["C02"]
RAFT_BLOCKS_CONFLICT = (
    "Extra Raft Blocks cannot be used with a 2nd Quest overworld (Overworld Quest 2nd Quest or Mixed Quest - 2nd), "
    "Item Shuffle None, a Cave Shuffle that leaves the dungeons in place (Vanilla or Non-dungeons Only) and a "
    "Dungeon Quest other than 2nd Quest or Mixed Quest, Random included in each: level 3's entrance then needs the "
    "raft, which stays inside level 3. Turn Extra Raft Blocks off, or change one of the others.")
RAFT_BLOCKS_CONFLICT_FIELDS = ("extra_raft_blocks", OVERWORLD_QUEST.id, ITEM_SHUFFLE.id, CAVE_SHUFFLE.id,
                               DUNGEON_QUEST.id)


def keeps_raft_behind_raft(z1r: Settings, item_shuffle_no_vanilla: bool = False) -> bool:
    """Whether the Z1R settings (asked, Random values counted, or resolved) can leave the raft in level
    3 behind its own raft-blocked entrance under Extra Raft Blocks. Item Shuffle: Random (No Vanilla) never
    draws None, so with it Item Shuffle never counts (item_shuffle_no_vanilla: the asked ZORA field)."""
    return (z1r.option(OVERWORLD_QUEST) in RAFT_TRAP_OVERWORLDS
            and z1r.option(ITEM_SHUFFLE) in RAFT_TRAP_ITEM_SHUFFLES and not item_shuffle_no_vanilla
            and z1r.option(CAVE_SHUFFLE) in RAFT_TRAP_CAVE_SHUFFLES
            and z1r.option(DUNGEON_QUEST) not in RAFT_FREE_DUNGEON_QUESTS)


def raft_blocks_conflict(flags: ZoraFlags, z1r: Settings) -> str | None:
    if flags.extra_raft_blocks is ThreeState.ON and keeps_raft_behind_raft(z1r, flags.item_shuffle_no_vanilla):
        return RAFT_BLOCKS_CONFLICT
    return None


def l4_sword_conflict(flags: ZoraFlags) -> str | None:
    if flags.add_l4_sword is ThreeState.ON and not flags.progressive_items:
        return L4_SWORD_CONFLICT
    return None


# All Swords No Boards (docs/design/asnb.md section 2): each refused, never changed for the player.
SHAPES_ONLY = DungeonLayoutSource.GENERATED_SHAPES
DUNGEON_LAYOUT_SOURCE = OPTIONS_BY_ID["C02"]
WOODEN_SWORD_STATE = OPTIONS_BY_ID["C07"]
# Owner ruling (2026-10-08): released strings keep working. Beta 1's "?" on Add L4 Sword's released
# field keeps its meaning, Off or Level 9 decided per seed by its coin (resolve_question_marks), and
# the page does not offer it; only with Level 2 or the level-4-sword entrance is it refused.
L4_SWORD_RANDOM_WITH_ASNB = ("Add L4 Sword's random setting (Off or Level 9, from released flag strings) cannot "
                             "be combined with Level 2 or Level 9 Entrance = Level 4 sword: choose Off, Level 2 "
                             "or Level 9.")
L4_SWORD_RANDOM_WITH_ASNB_FIELDS = ("add_l4_sword", "level_9_entrance_sword")
LEVEL_2_WITHOUT_L4_SWORD = ("The ZORA string asks for Add L4 Sword's level-2 sword with Add L4 Sword off: "
                            "choose Off, Level 2 or Level 9.")
LEVEL_2_WITHOUT_L4_SWORD_FIELDS = ("add_l4_sword",)
ENTRANCE_NEEDS_LEVEL_2 = ("Level 9 Entrance = Level 4 sword needs Add L4 Sword = Level 2: a level-9 sword "
                          "would sit behind its own gate.")
ENTRANCE_NEEDS_LEVEL_2_FIELDS = ("level_9_entrance_sword", "add_l4_sword")
LEVEL_2_NEEDS_SHAPES = ("Add L4 Sword = Level 2 needs generated dungeon shapes (Dungeon layout source = "
                        "Generated shapes): only a generated level 2 can get a new item staircase.")
LEVEL_2_NEEDS_SHAPES_FIELDS = ("add_l4_sword", DUNGEON_LAYOUT_SOURCE.id)
ENTRANCE_NEEDS_NORMAL_SWORD = ("Level 9 Entrance = Level 4 sword needs the wooden sword in its cave (Wooden-sword "
                               "state = Normal): the other states remove swords.")
ENTRANCE_NEEDS_NORMAL_SWORD_FIELDS = ("level_9_entrance_sword", WOODEN_SWORD_STATE.id)
# Level 9 Entry (C08 = 1 to 12, FP-TRIF-02 to FP-TRIF-06) rewrites the same entrance check as the
# level-4-sword entrance (asm/asnb/level-9-gate), so the two never go together.
ENTRANCE_NEEDS_EIGHT_PIECES = ("Level 9 Entrance = Level 4 sword needs Level 9 Entry = 8 triforces: both choose "
                               "what level 9's entrance asks for.")
ENTRANCE_NEEDS_EIGHT_PIECES_FIELDS = ("level_9_entrance_sword", LEVEL_9_REQUIREMENT.id)


def asnb_conflicts(flags: ZoraFlags, z1r: Settings) -> list[tuple[str, tuple[str, ...]]]:
    """Section 2's refusals, and the two the encoding allows but the control cannot show: the
    released "?" on Add L4 Sword with Level 2 or the level-4-sword entrance, and its level-2 field
    set with it off. (Add L4 Sword without Progressive Items is l4_sword_conflict.)"""
    found: list[tuple[str, tuple[str, ...]]] = []
    random_l4 = flags.add_l4_sword is ThreeState.POSSIBLE
    if random_l4 and (flags.l4_sword_in_level_2 or flags.level_9_entrance_sword):
        found.append((L4_SWORD_RANDOM_WITH_ASNB, L4_SWORD_RANDOM_WITH_ASNB_FIELDS))
    elif flags.l4_sword_in_level_2 and flags.add_l4_sword is ThreeState.OFF:
        found.append((LEVEL_2_WITHOUT_L4_SWORD, LEVEL_2_WITHOUT_L4_SWORD_FIELDS))
    if flags.level_9_entrance_sword and not random_l4 and flags.l4_sword is not L4Sword.LEVEL_2:
        found.append((ENTRANCE_NEEDS_LEVEL_2, ENTRANCE_NEEDS_LEVEL_2_FIELDS))
    if flags.l4_sword is L4Sword.LEVEL_2 and z1r.option(DUNGEON_LAYOUT_SOURCE) != SHAPES_ONLY:
        found.append((LEVEL_2_NEEDS_SHAPES, LEVEL_2_NEEDS_SHAPES_FIELDS))
    if flags.level_9_entrance_sword and z1r.option(WOODEN_SWORD_STATE) != WoodenSwordState.NORMAL:
        found.append((ENTRANCE_NEEDS_NORMAL_SWORD, ENTRANCE_NEEDS_NORMAL_SWORD_FIELDS))
    if flags.level_9_entrance_sword and z1r.option(LEVEL_9_REQUIREMENT) != Level9Requirement.EIGHT_PIECES:
        found.append((ENTRANCE_NEEDS_EIGHT_PIECES, ENTRANCE_NEEDS_EIGHT_PIECES_FIELDS))
    return found


# Level 9 Item 1 and 2 (C26, C27; PS-ITEM-12): two pins that put an item in level 9 that level 9's
# own door needs first, so no pass is ever accepted (the 2026-10-18 Archipelago scan: 5-12% of
# seeds failed after 2,000 attempts, every rejection E1's). Refused, as the spec refuses the pins
# the long items (VA-REJ-08) would need to collect themselves (support.LEVEL_9_PINS). The values
# are FORCED_ITEM_OPTIONS' indices (zora/generate/steps/shuffle_items.py).
# Each pin with its name on the page (form.field_label; tests/test_pinned_items.py checks them)
LEVEL_9_PIN_NAMES = {LEVEL_9_FIRST_PIN: "Level 9 Item 1", LEVEL_9_SECOND_PIN: "Level 9 Item 2"}
BOOK_PIN = 1
RED_RING_PIN = 12
WHITE_SWORD_PIN = 15
# Level 9 Entrance = Level 4 sword opens level 9 on four swords (wood, white, magical and Add L4
# Sword's level-2 one): a white sword in level 9 never counts toward it.
WHITE_SWORD_PIN_CONFLICT = ("{pin} = White Sword cannot be used with Level 9 Entrance = Level 4 sword: level 9 "
                            "opens on four swords, the White Sword among them, so it cannot wait inside. Choose "
                            "another item for {pin}, or set Level 9 Entrance to Triforce pieces.")
# Defense Item Pacing: Earlier asks for two rings to enter level 9, and only the blue and the red ring exist: the red
# ring inside level 9 can never be held first (measured 2026-10-28: 4 of 4 seeds ran to the generation limit).
RED_RING_PIN_CONFLICT = ("{pin} = Red Ring cannot be used with Defense Item Pacing: Earlier: level 9 asks for both "
                         "rings, so the Red Ring cannot wait inside it. Choose another item for {pin}, or set "
                         "Defense Item Pacing to Normal, Later or Off.")
# Offense Item Pacing: every value asks for two swords to enter level 9: the wooden sword and one more, which the
# White Sword inside level 9 cannot be; only the Magical Sword could, from its cave (10 to 14 hearts first) or, with
# Randomize Magical Sword, from the pool. Measured 2026-10-28 with the pin: Earlier 7 of 7 seeds ran to the generation
# limit (4 of 4 with Randomize Magical Sword off, 3 of 3 on), Normal 3 of 4 with it off, Later 0 of 3 with it on and
# 7 of 8 built with it off, and the 100-seed rescan lost one more Later seed (msword off). Refused with every value.
WHITE_SWORD_PACING_CONFLICT = ("{pin} = White Sword cannot be used with Offense Item Pacing: level 9 asks for two "
                               "swords, so the White Sword cannot wait inside it, and the seeds that remain often "
                               "never generate. Choose another item for {pin}, or set Offense Item Pacing to Off.")
# Book to Understand NPCs (B48) hides a randomized maze's path until the book is held
# (AcceptanceCheck.knows_maze_path), and a dungeon door can lie past either maze (level 5's at $0B,
# past the Lost Hills, on the 1st Quest overworld; under a dungeon shuffle, some door past the Lost
# Hills or the Dead Woods in 3 to 24 of 40 seeds): its Triforce, which level 9 needs, then waits
# for a book that waits in level 9.
BOOK_PIN_CONFLICT = ("{pin} = Book cannot be used with Book to Understand NPCs on or Random and Randomize Lost "
                     "Hills or Randomize Dead Woods on or Random: a maze's path is sold only to a player with the "
                     "Book, and a dungeon past the maze may hold a Triforce level 9 needs. Choose another item "
                     "for {pin}, or turn one of the others off.")


def level_9_pin_conflicts(flags: ZoraFlags, z1r: Settings) -> list[tuple[str, tuple[str, ...]]]:
    """The pins of Level 9 Item 1 and 2 that put level 9's own key inside it (a "?" or Random
    counted as on, so every outcome is covered)."""
    found: list[tuple[str, tuple[str, ...]]] = []
    book_hides_a_maze = (z1r.toggle(BOOK_TO_UNDERSTAND_NPCS) is not ThreeState.OFF
                         and (flags.randomize_lost_hills is not ThreeState.OFF
                              or flags.randomize_dead_woods is not ThreeState.OFF))
    for pin, name in LEVEL_9_PIN_NAMES.items():
        value = z1r.option(pin)
        if value == WHITE_SWORD_PIN and flags.level_9_entrance_sword:
            found.append((WHITE_SWORD_PIN_CONFLICT.format(pin=name), (pin.id, "level_9_entrance_sword")))
        if value == RED_RING_PIN and flags.defense_pacing is Pacing.EARLIER:
            found.append((RED_RING_PIN_CONFLICT.format(pin=name), (pin.id, "defense_pacing")))
        if value == WHITE_SWORD_PIN and flags.offense_pacing is not Pacing.OFF:
            found.append((WHITE_SWORD_PACING_CONFLICT.format(pin=name),
                          (pin.id, "offense_pacing", "randomize_magical_sword")))
        if value == BOOK_PIN and book_hides_a_maze:
            found.append((BOOK_PIN_CONFLICT.format(pin=name),
                          (pin.id, BOOK_TO_UNDERSTAND_NPCS.id, "randomize_lost_hills", "randomize_dead_woods")))
    return found


def bracelet_blocks_conflict(flags: ZoraFlags, z1r: Settings) -> str | None:
    if flags.extra_power_bracelet_blocks is ThreeState.ON and z1r.toggle(TAKE_ANY_ROAD_CAVES) is ThreeState.ON:
        return BRACELET_BLOCKS_CONFLICT
    return None


# Pegasus Boots (owner spec, 2026-10-17) replaces both boomerangs, so Magical Boomerang Does 1 HP
# Damage would do nothing: both on is refused; a "?" that comes up into it resolves off
# (resolve_owner_dependencies).
PEGASUS_BOOTS_CONFLICT = ("Pegasus Boots cannot be used with Magical Boomerang Does 1 HP Damage: the boots replace "
                          "both boomerangs. Turn one of them off.")
PEGASUS_BOOTS_CONFLICT_FIELDS = ("pegasus_boots", "magical_boomerang_damage")


def pegasus_boots_conflict(flags: ZoraFlags) -> str | None:
    if flags.is_on("pegasus_boots") and flags.is_on("magical_boomerang_damage"):
        return PEGASUS_BOOTS_CONFLICT
    return None


# Expanded Dungeon Locations (owner and Bogie, 2026-10-18): its mode follows Cave Shuffle, Dungeons
# Only giving "Expanded Brackets" and All Caves "Expanded + shuffle everything else", over the 1st
# Quest or (phase 2) the 2nd Quest overworld. Refused (on or "?"), never changed: Overworld Quest Mixed
# Quest - 1st, Mixed Quest - 2nd or Random (Mixed waits for Bogie's confirmation of its rules), and
# Cave Shuffle Vanilla, Non-dungeons Only or Random. Warned, not
# refused: Dungeons Only with Shuffle Wood Sword Cave or Shuffle Take Any Road Caves on or "?", whose
# coin turns about half those seeds into All Caves (FL-DEP-02 rule 1).
EXPANDED_DUNGEON_LOCATIONS_FIELD = "expanded_dungeon_locations"
OVERWORLD_QUEST = OPTIONS_BY_ID["C01"]
CAVE_SHUFFLE = OPTIONS_BY_ID["C05"]
WOOD_SWORD_CAVE_SHUFFLE = TOGGLES_BY_ID["B02"]
EXPANDED_CAVE_SHUFFLES = frozenset({CaveShuffle.DUNGEON_DOORS_ONLY, CaveShuffle.ALL_CAVES})
EXPANDED_QUESTS = frozenset({OverworldQuest.FIRST_QUEST, OverworldQuest.SECOND_QUEST})
EXPANDED_QUEST_CONFLICT = ("Expanded Dungeon Locations needs Overworld Quest: 1st Quest or 2nd Quest for now "
                           "(Mixed Quest - 1st, Mixed Quest - 2nd and Random are refused).")
EXPANDED_CAVES_CONFLICT = ("Expanded Dungeon Locations needs Cave Shuffle: Dungeons Only (Expanded Brackets) or "
                           "All Caves (Expanded + shuffle everything else); Vanilla, Non-dungeons Only and Random "
                           "are refused.")
EXPANDED_COIN_WARNING = ("With Cave Shuffle: Dungeons Only, Shuffle Wood Sword Cave or Shuffle Take Any Road Caves "
                         "on (or Random) makes about half the seeds shuffle every other cave too, as All Caves "
                         "does. Turn both off for Expanded Brackets in every seed.")


def expanded_dungeon_locations_conflicts(flags: ZoraFlags, z1r: Settings) -> list[tuple[str, tuple[str, ...]]]:
    """The settings Expanded Dungeon Locations (on or "?") is refused with, each with the fields it names."""
    if flags.expanded_dungeon_locations is ThreeState.OFF:
        return []
    found: list[tuple[str, tuple[str, ...]]] = []
    if z1r.option(OVERWORLD_QUEST) not in EXPANDED_QUESTS:
        found.append((EXPANDED_QUEST_CONFLICT, (EXPANDED_DUNGEON_LOCATIONS_FIELD, OVERWORLD_QUEST.id)))
    if z1r.option(CAVE_SHUFFLE) not in EXPANDED_CAVE_SHUFFLES:
        found.append((EXPANDED_CAVES_CONFLICT, (EXPANDED_DUNGEON_LOCATIONS_FIELD, CAVE_SHUFFLE.id)))
    return found


# Universal Drops v2.0 (owner ruling 2, 2026-11-05): never with Allow Universal Drops In Shapes (B91),
# which keeps its meaning. Refused when both are on or "?", so a "?" coin can never turn both on.
UNIVERSAL_DROPS_V2_FIELD = "universal_drops_v2"
UNIVERSAL_DROPS = TOGGLES_BY_ID["B91"]
UNIVERSAL_DROPS_V2_CONFLICT = ("Universal Drops v2.0 cannot be used with Allow Universal Drops In Shapes: each "
                               "places the dungeon drops its own way. Turn one of them off.")


def universal_drops_v2_conflicts(flags: ZoraFlags, z1r: Settings) -> list[tuple[str, tuple[str, ...]]]:
    """Universal Drops v2.0 (on or "?") with Allow Universal Drops In Shapes (on or "?")."""
    if flags.universal_drops_v2 is ThreeState.OFF or z1r.toggle(UNIVERSAL_DROPS) is ThreeState.OFF:
        return []
    return [(UNIVERSAL_DROPS_V2_CONFLICT, (UNIVERSAL_DROPS_V2_FIELD, UNIVERSAL_DROPS.id))]


WIZZROBE_HAND_CONFLICT = ("Wizzrobes Shoot Wallmasters cannot be used with Oops All Enemies: Wizzrobes: the hand "
                          "is drawn with the Wallmaster's tiles, which a level without Wallmasters does not hold.")


def wizzrobe_hand_conflicts(flags: ZoraFlags, z1r: Settings) -> list[tuple[str, tuple[str, ...]]]:
    """Wizzrobes Shoot Wallmasters (on or "?") with Oops All Enemies: Wizzrobes, which puts Wizzrobes in every
    level, most of them without the Wallmaster's tiles."""
    if flags.wizzrobes_shoot_wallmasters is ThreeState.OFF or flags.oops_all_enemies is not OopsAllEnemies.WIZZROBES:
        return []
    return [(WIZZROBE_HAND_CONFLICT, (WIZZROBE_HAND_FIELD, "oops_all_enemies"))]


# Triforce Shuffle or Map & Compass Shuffle at Anywhere in a single-player game (owner, 2026-11-25): no item tracker
# follows a level's piece, map or compass outside its level yet. Not in Multiworld mode, whose client tracks them.
LEVEL_ITEMS_ANYWHERE_WARNING = ("Warning: This is an advanced setting that may make tracking items tricky. No tracker "
                                "currently supports this setting! If you enable this setting, enabling "
                                '"Item Counter" in addition is strongly recommended.')


def single_player_warnings(flags: ZoraFlags) -> list[tuple[str, tuple[str, ...]]]:
    """Settings the page warns about in single-player mode only, with the fields each names."""
    return [(LEVEL_ITEMS_ANYWHERE_WARNING, (name,)) for name in LEVEL_ITEM_SHUFFLE_FIELDS
            if getattr(flags, name) is LevelItemShuffle.ANYWHERE]


def warnings(flags: ZoraFlags, z1r: Settings) -> list[tuple[str, tuple[str, ...]]]:
    """Settings the page warns about but generation accepts, with the fields each names: Expanded
    Dungeon Locations (on or "?") with Dungeons Only and B02 or B04 on or "?"; Randomize Dead Woods
    "?" with Add Lost Woods Shortcut not on (on in the seeds where the maze comes up on)."""
    found: list[tuple[str, tuple[str, ...]]] = []
    expanded = flags.expanded_dungeon_locations is not ThreeState.OFF
    coin = any(z1r.toggle(toggle) is not ThreeState.OFF for toggle in (WOOD_SWORD_CAVE_SHUFFLE, TAKE_ANY_ROAD_CAVES))
    if expanded and coin and z1r.option(CAVE_SHUFFLE) == CaveShuffle.DUNGEON_DOORS_ONLY:
        found.append((EXPANDED_COIN_WARNING, (EXPANDED_DUNGEON_LOCATIONS_FIELD, WOOD_SWORD_CAVE_SHUFFLE.id,
                                              TAKE_ANY_ROAD_CAVES.id)))
    if flags.randomize_dead_woods is ThreeState.POSSIBLE and z1r.toggle(LOST_WOODS_SHORTCUT) is not ThreeState.ON:
        found.append((SHORTCUT_RANDOM_NOTE, (LOST_WOODS_SHORTCUT.id,)))
    return found


# Swords (C07; features-behavior.md FP-WOOD-01 to FP-WOOD-04) at any value but Normal, Random
# included, changes or removes swords, so the ZORA flags that place, add or upgrade swords are
# refused with it (owner decision, 2026-10-17): each named with its own message at both settings.
SWORD_FLAG_LABELS = {"add_l4_sword": "Add L4 Sword", "randomize_magical_sword": "Randomize Magical Sword",
                     "shuffle_wood_sword": "Shuffle Wood Sword", "progressive_items": "Progressive Items",
                     "offense_pacing": "Offense Item Pacing"}


def sword_state_conflicts(flags: ZoraFlags, z1r: Settings) -> list[tuple[str, tuple[str, ...]]]:
    """Each of Add L4 Sword (on or random), Randomize Magical Sword, Shuffle Wood Sword (on or
    random) and Progressive Items (its sword upgrades) with Swords at any value but Normal."""
    if z1r.option(WOODEN_SWORD_STATE) == WoodenSwordState.NORMAL:
        return []
    asked = {"add_l4_sword": flags.add_l4_sword is not ThreeState.OFF,
             "randomize_magical_sword": flags.randomize_magical_sword,
             "shuffle_wood_sword": flags.shuffle_wood_sword is not ThreeState.OFF,
             "progressive_items": flags.progressive_items,
             "offense_pacing": flags.offense_pacing is not Pacing.OFF}
    return [(sword_state_message(label), (name, WOODEN_SWORD_STATE.id))
            for name, label in SWORD_FLAG_LABELS.items() if asked[name]]


def sword_state_message(label: str) -> str:
    return (f"{label} cannot be used with Swords set to anything but Normal (Random included): Swords changes "
            f"or removes the swords {label} works with. Set Swords to Normal, or turn {label} off.")


# BogieSmalls' additions (features-behavior.md FP-SWAP-03 and FP-SWL-01; owner rulings,
# 2026-10-29): each refused, never changed for the player.
SWAP_FIELD = "swap_swords_and_rings"
SWORDLISH_FIELD = "swordlish"
# FP-SWAP-03: these states take the White Sword and the Magical Sword out of the game, so the swap never happens
SWORDS_WITHOUT_SWAP = frozenset({WoodenSwordState.WOODEN_SWORD_ONLY, WoodenSwordState.SWORDLESS})
SWAP_NEEDS_SWORDS = ("Swap Swords and Rings (on or Random) cannot be used with Swords: Wood Sword Only or "
                     "Swordless: those take the White Sword and the Magical Sword out of the game, so there "
                     "is nothing to swap. Set Swords to Normal, No Wood Sword or Random, or turn the swap off.")
SWAP_NEEDS_SWORDS_FIELDS = (SWAP_FIELD, WOODEN_SWORD_STATE.id)
# Level 9 Entrance = Level 4 sword counts the magical-sword cave as a sword (LogicRules.magical_sword_cave_counts),
# which the swap would make the Red Ring's cave.
SWAP_WITH_SWORD_ENTRANCE = ("Swap Swords and Rings (on or Random) cannot be used with Level 9 Entrance = Level 4 "
                            "sword: the entrance counts the magical-sword cave's sword, which the swap moves.")
SWAP_WITH_SWORD_ENTRANCE_FIELDS = (SWAP_FIELD, "level_9_entrance_sword")
SWORDLISH_NEEDS_NORMAL = ("Swordlish (On or Random) needs Swords: Normal: it is a wooden-sword state of its "
                          "own, and Random picks among Swords' first four and Swordlish.")
SWORDLISH_NEEDS_NORMAL_FIELDS = (SWORDLISH_FIELD, WOODEN_SWORD_STATE.id)
SWORDLISH_SWORD_FLAG_LABELS = {**SWORD_FLAG_LABELS, "level_9_entrance_sword": "Level 9 Entrance = Level 4 sword"}


def swap_and_swordlish_conflicts(flags: ZoraFlags, z1r: Settings) -> list[tuple[str, tuple[str, ...]]]:
    """FP-SWAP-03's refusal, the swap with the level-4-sword entrance, and Swordlish's: Swords other than
    Normal and the ZORA flags that place, add or upgrade swords (as sword_state_conflicts
    refuses them with Swords other than Normal)."""
    found: list[tuple[str, tuple[str, ...]]] = []
    if flags.swap_swords_and_rings is not ThreeState.OFF:
        if z1r.option(WOODEN_SWORD_STATE) in SWORDS_WITHOUT_SWAP:
            found.append((SWAP_NEEDS_SWORDS, SWAP_NEEDS_SWORDS_FIELDS))
        if flags.level_9_entrance_sword:
            found.append((SWAP_WITH_SWORD_ENTRANCE, SWAP_WITH_SWORD_ENTRANCE_FIELDS))
    if flags.swordlish is Swordlish.OFF:
        return found
    if z1r.option(WOODEN_SWORD_STATE) != WoodenSwordState.NORMAL:
        found.append((SWORDLISH_NEEDS_NORMAL, SWORDLISH_NEEDS_NORMAL_FIELDS))
    asked = {"add_l4_sword": flags.add_l4_sword is not ThreeState.OFF,
             "randomize_magical_sword": flags.randomize_magical_sword,
             "shuffle_wood_sword": flags.shuffle_wood_sword is not ThreeState.OFF,
             "progressive_items": flags.progressive_items,
             "offense_pacing": flags.offense_pacing is not Pacing.OFF,
             "level_9_entrance_sword": flags.level_9_entrance_sword}
    found += [(swordlish_message(label), (name, SWORDLISH_FIELD))
              for name, label in SWORDLISH_SWORD_FLAG_LABELS.items() if asked[name]]
    return found


def swordlish_message(label: str) -> str:
    return (f"{label} cannot be used with Swordlish (On or Random): Swordlish changes the swords {label} "
            f"works with. Turn Swordlish or {label} off.")


# The spoiler log's information level (owner rulings, 2026-11-06; docs/design/spoiler-levels.md): two one-bit
# flags, Print Quest Info (B51) in the Z1R string and Detailed Spoiler Log in this one. The page shows the pair as
# one setting, Spoiler Log Detail Level.
DETAILED_SPOILER_LOG_FIELD = "detailed_spoiler_log"


class SpoilerLevel(IntEnum):
    """What the spoiler log and the tracker file hold; each level holds everything the one before it does."""
    NONE = 0        # both off: no log, no tracker file
    BASIC = 1       # Print Quest Info on: the original randomizer's log (FP-SPOIL-01)
    MEDIUM = 2      # Detailed Spoiler Log on: Basic, and where each major item stands inside its level
    FULL = 3        # both on: Medium, and the level layouts


DETAILED_SPOILER_BIT = 2


def spoiler_level(print_quest_info: bool, detailed_spoiler_log: bool) -> SpoilerLevel:
    """The level the two bits give: Print Quest Info is its low bit, Detailed Spoiler Log its high bit."""
    return SpoilerLevel(int(print_quest_info) | (DETAILED_SPOILER_BIT if detailed_spoiler_log else 0))


# Item Shuffle: Random (No Vanilla) (owner, 2026-10-29): the ZORA field narrows the Z1R string's Item Shuffle: Random
# (C06 = 4) to Item Only, Intra-Dungeon and Full; with any other Item Shuffle it means nothing, and is refused (the
# page never writes it so: it sets both, or neither).
ITEM_SHUFFLE_NO_VANILLA_FIELD = "item_shuffle_no_vanilla"
NO_VANILLA_ITEM_SHUFFLES = (ItemShuffleScope.DUNGEON_ITEMS_ONLY, ItemShuffleScope.WITHIN_EACH_DUNGEON,
                            ItemShuffleScope.FULL)
NO_VANILLA_NEEDS_RANDOM = ("Item Shuffle: Random (No Vanilla) needs the Z1R string's Item Shuffle at Random: the ZORA "
                           "flag only narrows Random's draw. Choose Random (No Vanilla) in Item Shuffle again, or "
                           "another Item Shuffle value.")
NO_VANILLA_NEEDS_RANDOM_FIELDS = (ITEM_SHUFFLE_NO_VANILLA_FIELD, ITEM_SHUFFLE.id)


# Defense Item Pacing: Earlier asks for both rings before level 9, and Item Shuffle: None leaves the Red Ring in level
# 9 (Random may draw None; Random (No Vanilla) never does). Measured 2026-10-30 (beta 11 batch run, the invariant
# sample): None with Earlier 0 of 3 seeds generated (2,000 attempts each), Within each dungeon and Item Only 3 of 3,
# None with Normal or Later 3 of 3.
DEFENSE_PACING_ITEM_SHUFFLES = frozenset({ItemShuffleScope.NONE, ItemShuffleScope.RANDOM})
DEFENSE_PACING_CONFLICT = ("Defense Item Pacing: Earlier cannot be used with Item Shuffle: None or Random: level 9 "
                           "asks for both rings, and with the items left in place the Red Ring waits inside level 9, "
                           "so the seed can never be made. Choose another Item Shuffle (Random (No Vanilla) works), "
                           "or set Defense Item Pacing to Normal, Later or Off.")
DEFENSE_PACING_CONFLICT_FIELDS = ("defense_pacing", ITEM_SHUFFLE.id)


def defense_pacing_conflicts(flags: ZoraFlags, z1r: Settings) -> list[tuple[str, tuple[str, ...]]]:
    if (flags.defense_pacing is Pacing.EARLIER and z1r.option(ITEM_SHUFFLE) in DEFENSE_PACING_ITEM_SHUFFLES
            and not flags.item_shuffle_no_vanilla):
        return [(DEFENSE_PACING_CONFLICT, DEFENSE_PACING_CONFLICT_FIELDS)]
    return []


# Triforce Shuffle or Map & Compass Shuffle at Anywhere (Tetra's ruling, 2026-11-30, replacing d58b361e's fallback to
# Between levels): Anywhere puts the level's items into Item Shuffle's pool, and Item Shuffle: None has none, so it is
# refused with None and with plain Random, which may draw None. Random (No Vanilla) never draws None, and Item Only,
# Intra-Dungeon and Full have a pool. Between levels needs no pool and acts under every Item Shuffle.
LEVEL_ITEMS_ANYWHERE_ITEM_SHUFFLES = frozenset({ItemShuffleScope.NONE, ItemShuffleScope.RANDOM})
LEVEL_ITEM_SHUFFLE_NAMES = {TRIFORCE_SHUFFLE_FIELD: "Triforce Shuffle",
                            MAP_COMPASS_SHUFFLE_FIELD: "Map & Compass Shuffle"}


def level_items_anywhere_conflict_message(field: str) -> str:
    label = LEVEL_ITEM_SHUFFLE_NAMES[field]
    return (f"{label}: Anywhere cannot be used with Item Shuffle: None or Random: Anywhere shuffles these items with "
            "the other items, and Item Shuffle: None (which Random may draw) shuffles nothing. Choose Item Shuffle: "
            f"Random (No Vanilla), Item Only, Intra-Dungeon or Full, or set {label} to Between levels or Off.")


def level_items_anywhere_conflicts(flags: ZoraFlags, z1r: Settings) -> list[tuple[str, tuple[str, ...]]]:
    if z1r.option(ITEM_SHUFFLE) not in LEVEL_ITEMS_ANYWHERE_ITEM_SHUFFLES or flags.item_shuffle_no_vanilla:
        return []
    return [(level_items_anywhere_conflict_message(name), (name, ITEM_SHUFFLE.id))
            for name in LEVEL_ITEM_SHUFFLE_FIELDS if getattr(flags, name) is LevelItemShuffle.ANYWHERE]


def no_vanilla_conflicts(flags: ZoraFlags, z1r: Settings) -> list[tuple[str, tuple[str, ...]]]:
    if flags.item_shuffle_no_vanilla and z1r.option(ITEM_SHUFFLE) != ItemShuffleScope.RANDOM:
        return [(NO_VANILLA_NEEDS_RANDOM, NO_VANILLA_NEEDS_RANDOM_FIELDS)]
    return []


def conflicts(flags: ZoraFlags, z1r: Settings) -> list[tuple[str, tuple[str, ...]]]:
    """Every conflict between the strings, with the settings it names (the page shows each in
    red at them). Never resolved for the player."""
    cap = sword_hearts_cap_conflict(flags, z1r)
    found = [(cap, SWORD_HEARTS_CAP_CONFLICT_FIELDS),
             (None if cap else sword_hearts_conflict(flags, z1r), SWORD_HEARTS_CONFLICT_FIELDS),
             (l4_sword_conflict(flags), L4_SWORD_CONFLICT_FIELDS),
             (bracelet_blocks_conflict(flags, z1r), BRACELET_BLOCKS_CONFLICT_FIELDS),
             (raft_blocks_conflict(flags, z1r), RAFT_BLOCKS_CONFLICT_FIELDS),
             (pegasus_boots_conflict(flags), PEGASUS_BOOTS_CONFLICT_FIELDS)]
    return ([(message, names) for message, names in found if message is not None] + asnb_conflicts(flags, z1r)
            + sword_state_conflicts(flags, z1r) + expanded_dungeon_locations_conflicts(flags, z1r)
            + level_9_pin_conflicts(flags, z1r) + swap_and_swordlish_conflicts(flags, z1r)
            + no_vanilla_conflicts(flags, z1r) + defense_pacing_conflicts(flags, z1r)
            + level_items_anywhere_conflicts(flags, z1r)
            + universal_drops_v2_conflicts(flags, z1r) + wizzrobe_hand_conflicts(flags, z1r))


def validate(flags: ZoraFlags, z1r: Settings) -> list[str]:
    """Every reason the pair of strings is refused (empty when accepted)."""
    reasons = []
    if (cap := sword_hearts_cap_conflict(flags, z1r)) is not None:
        reasons.append(cap)
    elif (sword := sword_hearts_conflict(flags, z1r)) is not None:
        reasons.append(sword)
    reasons.extend(owner_conflict for owner_conflict in (l4_sword_conflict(flags), bracelet_blocks_conflict(flags, z1r),
                                                         raft_blocks_conflict(flags, z1r),
                                                         pegasus_boots_conflict(flags))
                   if owner_conflict is not None)
    reasons.extend(message for message, _names in asnb_conflicts(flags, z1r))
    reasons.extend(message for message, _names in sword_state_conflicts(flags, z1r))
    reasons.extend(message for message, _names in expanded_dungeon_locations_conflicts(flags, z1r))
    reasons.extend(message for message, _names in level_9_pin_conflicts(flags, z1r))
    reasons.extend(message for message, _names in swap_and_swordlish_conflicts(flags, z1r))
    reasons.extend(message for message, _names in no_vanilla_conflicts(flags, z1r))
    reasons.extend(message for message, _names in defense_pacing_conflicts(flags, z1r))
    reasons.extend(message for message, _names in level_items_anywhere_conflicts(flags, z1r))
    reasons.extend(message for message, _names in universal_drops_v2_conflicts(flags, z1r))
    reasons.extend(message for message, _names in wizzrobe_hand_conflicts(flags, z1r))
    return reasons


# ---------------------------------------------------------------------------
# The "?" values (versions 3 and 6): their own stream, then the dependencies
# ---------------------------------------------------------------------------

QUESTION_MARK_STREAM = b"zora ZORA ? vals"      # 16 bytes at most (BLAKE2b's person)


def question_mark_draws(seed: int, z1r_canonical: str, zora_canonical: str) -> Iterator[int]:
    """The coins that decide the "?" values of the On / Off / ? fields: derived only from the seed number and both
    canonical strings, separate from the generation's stream and from FL-DEP-04's (the Z1R
    "?" values), so neither changes. Each coin is one bit of a BLAKE2b counter stream."""
    counter = 0
    while True:
        message = KEY_SEPARATOR.join((str(seed), z1r_canonical, zora_canonical, str(counter))).encode("utf-8")
        digest = hashlib.blake2b(message, digest_size=SEED_BITS // 8, person=QUESTION_MARK_STREAM).digest()
        number = int.from_bytes(digest, "little")
        for _ in range(SEED_BITS):
            yield number & 1
            number >>= 1
        counter += 1


def resolve_question_marks(flags: ZoraFlags, seed: int, z1r_canonical: str, zora_canonical: str) -> ZoraFlags:
    """Each "?" of an On / Off / ? field decided for this seed by a fair coin, in payload order
    (THREE_STATE_FIELDS: version 3's, then version 6's, 7's, 8's, 9's and 10's, so an older "?" keeps its coin). The
    resolved values are never shown to the page."""
    if flags.is_resolved:
        return flags
    coins = question_mark_draws(seed, z1r_canonical, zora_canonical)
    decided = {name: ThreeState.ON if next(coins) else ThreeState.OFF
               for name in THREE_STATE_FIELDS if getattr(flags, name) is ThreeState.POSSIBLE}
    return replace(flags, **decided)  # type: ignore[arg-type]


SWORDLISH_STREAM = b"zora swordlish"       # 16 bytes at most (BLAKE2b's person)
# FP-SWL-04: Random's five states, C07's first four and Swordlish, each with equal chance
SWORDLISH_RANDOM_STATES = (WoodenSwordState.NORMAL, WoodenSwordState.WOODEN_SWORD_ONLY,
                           WoodenSwordState.NO_WOODEN_SWORD, WoodenSwordState.SWORDLESS, None)


def swordlish_rng_key(seed: int, z1r_canonical: str, zora_canonical: str) -> int:
    """The key of Swordlish's own draws (Random's state, then N): derived only from the seed number and
    both canonical strings, so they move nothing in the other streams (FP-SWL-04: not normative)."""
    message = KEY_SEPARATOR.join((str(seed), z1r_canonical, zora_canonical)).encode("utf-8")
    digest = hashlib.blake2b(message, digest_size=SEED_BITS // 8, person=SWORDLISH_STREAM).digest()
    return int.from_bytes(digest, "little")


def resolve_swordlish(resolved: ZoraFlags, resolved_z1r: Settings, below: Callable[[int], int]
                      ) -> tuple[ZoraFlags, Settings]:
    """FP-SWL-01 and FP-SWL-04 after the "?" values: Random picks one of five states (`below(n)`, a uniform
    draw from 0 to n - 1), a pick of Swords' four setting C07 and turning Swordlish off; Swordlish then draws N
    from its range, held at both ends of the resolved range (a range of one value takes no draw)."""
    if resolved.swordlish is Swordlish.RANDOM:
        state = SWORDLISH_RANDOM_STATES[below(len(SWORDLISH_RANDOM_STATES))]
        if state is not None:
            return (replace(resolved, swordlish=Swordlish.OFF),
                    resolved_z1r.updated(options={WOODEN_SWORD_STATE.id: int(state)}))
        resolved = replace(resolved, swordlish=Swordlish.ON)
    if resolved.swordlish is Swordlish.ON:
        pieces = resolved.swordlish_range
        drawn = pieces[below(len(pieces))] if len(pieces) > 1 else pieces[0]
        resolved = replace(resolved, swordlish_lowest=drawn, swordlish_highest=drawn)
    return resolved, resolved_z1r


NO_VANILLA_STREAM = b"zora no vanilla"     # 16 bytes at most (BLAKE2b's person)


def no_vanilla_rng_key(seed: int, z1r_canonical: str, zora_canonical: str) -> int:
    """The key of Item Shuffle: Random (No Vanilla)'s draw: derived only from the seed number and both canonical
    strings, so it moves nothing in the other streams (the Z1R string's own draw for Random still happens)."""
    message = KEY_SEPARATOR.join((str(seed), z1r_canonical, zora_canonical)).encode("utf-8")
    digest = hashlib.blake2b(message, digest_size=SEED_BITS // 8, person=NO_VANILLA_STREAM).digest()
    return int.from_bytes(digest, "little")


def resolve_item_shuffle_no_vanilla(asked: ZoraFlags, asked_z1r: Settings, resolved_z1r: Settings,
                                    below: Callable[[int], int]) -> Settings:
    """Item Shuffle: Random (No Vanilla): with the field on and Item Shuffle asked at Random, Item Shuffle is
    Item Only, Intra-Dungeon or Full, one in three each (`below(n)`, a uniform draw from 0 to n - 1), in place of
    the value Random drew from the four; anything else is left as resolved."""
    if not asked.item_shuffle_no_vanilla or asked_z1r.option(ITEM_SHUFFLE) != ItemShuffleScope.RANDOM:
        return resolved_z1r
    drawn = NO_VANILLA_ITEM_SHUFFLES[below(len(NO_VANILLA_ITEM_SHUFFLES))]
    return resolved_z1r.updated(options={ITEM_SHUFFLE.id: int(drawn)})


def swaps_swords_and_rings(resolved: ZoraFlags, resolved_z1r: Settings) -> bool:
    """FP-SWAP-01 and FP-SWAP-03 on resolved flags: the swap is on, and Swords resolved to a state with the
    White Sword and the Magical Sword (Normal or No Wood Sword; Swordlish is generated as Normal)."""
    return (resolved.is_on(SWAP_FIELD)
            and resolved_z1r.option(WOODEN_SWORD_STATE) not in SWORDS_WITHOUT_SWAP)


def resolve_owner_dependencies(resolved: ZoraFlags, asked: ZoraFlags, resolved_z1r: Settings,
                               asked_z1r: Settings) -> tuple[ZoraFlags, Settings]:
    """The owner's 2.0 dependencies after both strings' "?" values are drawn (explicit conflicts
    were refused before): a "?" that comes up into a conflict resolves to off.
      - Add L4 Sword without Progressive Items: Add L4 Sword is off.
      - Extra Power Bracelet Blocks with B04 on: the side that was "?" is off (Bracelet Blocks
        when both were).
    (Allow Triforces in Stairways has had no dependency since the owner's redesign, 2026-10-18:
    its Triforces take their spots before any Item Shuffle.)
    And Pegasus Boots' (owner spec, 2026-10-17):
      - Pegasus Boots with Magical Boomerang Does 1 HP Damage: the side that was "?" is off
        (Magical Boomerang Does 1 HP Damage when both were: it would do nothing with the boots).
    And beta 8's:
      - Extra Raft Blocks with a 2nd Quest overworld, Item Shuffle None, the dungeons left in place and
        the raft kept in level 3 (keeps_raft_behind_raft, on the resolved settings): Extra Raft Blocks is off.
    And beta 7's (owner rule):
      - Randomize Dead Woods on: Add Lost Woods Shortcut (B88) is on, whatever the Z1R string asks
        (shortcut_forced_on).
    And version 21's:
      - Wizzrobes Shoot Wallmasters on (or "?" landing on): Shuffle Enemy Groups (B42) is on, whatever the Z1R
        string asks, so the deal puts the Wizzrobes with the Wallmasters."""
    if resolved.is_on("pegasus_boots") and resolved.is_on("magical_boomerang_damage"):
        if asked.pegasus_boots is ThreeState.POSSIBLE and asked.magical_boomerang_damage is ThreeState.ON:
            resolved = replace(resolved, pegasus_boots=ThreeState.OFF)
        else:
            resolved = replace(resolved, magical_boomerang_damage=ThreeState.OFF)
    if resolved.is_on("add_l4_sword") and not resolved.progressive_items:
        resolved = replace(resolved, add_l4_sword=ThreeState.OFF)
    if resolved.is_on("extra_power_bracelet_blocks") and resolved_z1r.is_on(TAKE_ANY_ROAD_CAVES):
        if asked.extra_power_bracelet_blocks is ThreeState.POSSIBLE:
            resolved = replace(resolved, extra_power_bracelet_blocks=ThreeState.OFF)
        else:
            assert asked_z1r.toggle(TAKE_ANY_ROAD_CAVES) is ThreeState.POSSIBLE
            resolved_z1r = resolved_z1r.updated(toggles={TAKE_ANY_ROAD_CAVES.id: ThreeState.OFF})
    if resolved.is_on("extra_raft_blocks") and keeps_raft_behind_raft(resolved_z1r):
        # asked on with these settings is refused (raft_blocks_conflict), so only a "?" gets here
        resolved = replace(resolved, extra_raft_blocks=ThreeState.OFF)
    if shortcut_forced_on(resolved):
        resolved_z1r = resolved_z1r.updated(toggles={LOST_WOODS_SHORTCUT.id: ThreeState.ON})
    if resolved.is_on(WIZZROBE_HAND_FIELD):
        resolved_z1r = resolved_z1r.updated(toggles={SHUFFLE_ENEMY_GROUPS.id: ThreeState.ON})
    return resolved, resolved_z1r


def shortcut_forced_on(flags: ZoraFlags) -> bool:
    """Whether Randomize Dead Woods (resolved, or asked on) forces Add Lost Woods Shortcut on."""
    return flags.randomize_dead_woods is ThreeState.ON


def forced_z1r_values(flags: ZoraFlags) -> list[tuple[str, ThreeState, str]]:
    """The Z1R fields the ZORA flags as asked set whatever the Z1R string holds, each with its
    value and the page's note: Add Lost Woods Shortcut on while Randomize Dead Woods is on."""
    forced = []
    if shortcut_forced_on(flags):
        forced.append((LOST_WOODS_SHORTCUT.id, ThreeState.ON, SHORTCUT_FORCED_NOTE))
    if flags.wizzrobes_shoot_wallmasters is ThreeState.ON:
        forced.append((SHUFFLE_ENEMY_GROUPS.id, ThreeState.ON, WIZZROBE_HAND_FORCED_NOTE))
    return forced


# The version-3 and version-7 fields whose behavior this build produces; any other one on or "?" is
# refused (FlagsRefused), never ignored.
PRODUCED_OWNER_FIELDS: frozenset[str] = frozenset((*OWNER_2_0_FIELDS, *PEGASUS_BOOTS_FIELDS, *FULL_HEALTH_FIELDS,
                                                   *COMPASS_CHIME_FIELDS, *WIZZROBE_HAND_FIELDS,
                                                   *ITEM_COUNTER_FIELDS, *ITEM_LINE_FIELDS))
PATCHED_OWNER_FIELDS = (*OWNER_2_0_FIELDS, *PEGASUS_BOOTS_FIELDS, *FULL_HEALTH_FIELDS, *COMPASS_CHIME_FIELDS,
                        *WIZZROBE_HAND_FIELDS, *ITEM_COUNTER_FIELDS, *ITEM_LINE_FIELDS)


# Fields refused on or "?" until their generation is built (none now: Expanded Dungeon Locations'
# unbuilt settings are refused as conflicts, expanded_dungeon_locations_conflicts).
UNBUILT_FIELDS: tuple[str, ...] = ()


def unproduced_fields(flags: ZoraFlags) -> list[str]:
    return [name for name in (*PATCHED_OWNER_FIELDS, *UNBUILT_FIELDS)
            if getattr(flags, name) is not ThreeState.OFF and name not in PRODUCED_OWNER_FIELDS]



# ---------------------------------------------------------------------------
# Seed derivation and the level-encoding key
# ---------------------------------------------------------------------------

SEED_BITS = 64
SEED_DOMAIN = b"ZORA flags v1"
# Joins the two strings in the level-encoding key: outside both alphabets
# (the Z1R string's has no space, the ZORA string's none either).
KEY_SEPARATOR = " "


def generation_seed(seed: int, z1r_canonical: str, zora_canonical: str) -> int:
    """The number the generator's Rng is seeded with.

    Today the Rng takes the seed number as it is (the Z1R string reaches
    generation through its decoded settings only), and with the ZORA string
    at its default that stays so exactly. Any other ZORA string mixes both
    canonical strings and the seed through BLAKE2b into a new 64-bit seed,
    so turning on a ZORA flag moves the whole random stream (and with it the
    finished ROM and its file-select code, FP-HASH-01)."""
    if zora_canonical == "":
        return seed
    message = KEY_SEPARATOR.join((str(seed), z1r_canonical, zora_canonical)).encode("utf-8")
    digest = hashlib.blake2b(message, digest_size=SEED_BITS // 8, person=SEED_DOMAIN).digest()
    return int.from_bytes(digest, "little")


OOPS_ALL_STREAM = b"zora oops all"         # 16 bytes at most (BLAKE2b's person)


def oops_all_seed(seed: int, z1r_canonical: str, zora_canonical: str) -> int:
    """The key of Oops All's own random stream (docs/design/oops-all.md 2.8): derived only from
    the seed number and both canonical strings, so its draws move nothing in the generation's
    stream. (Turning Oops on still changes the whole seed: its fields are in generation_seed's
    key like every ZORA flag, owner decision 1.)"""
    message = KEY_SEPARATOR.join((str(seed), z1r_canonical, zora_canonical)).encode("utf-8")
    digest = hashlib.blake2b(message, digest_size=SEED_BITS // 8, person=OOPS_ALL_STREAM).digest()
    return int.from_bytes(digest, "little")


def level_encoding_text(z1r_canonical: str, zora_canonical: str) -> str:
    """The flag text of the level-encoding key (FP-TOURNEY-01's settings
    bytes, LevelEncodingKey.flag_string): the Z1R string alone while the
    ZORA string is at its default, else both, so the key covers both."""
    if zora_canonical == "":
        return z1r_canonical
    return f"{z1r_canonical}{KEY_SEPARATOR}{zora_canonical}"
