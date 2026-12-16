"""The owner's names for the flag fields: docs/flag-names.csv <-> zora/flags/names.json.

    python3 scripts/flag_names.py generate
        Writes docs/flag-names.csv: one row per field of zora/flags/, in
        the page's order, with the spec label, a plain sentence on what the
        field does (flags-behavior.md), its values, the MVP baseline value
        and the support-matrix status. The owner's two columns (owner_name,
        owner_value_names) are kept from the existing file, so generating
        again never loses them.
    python3 scripts/flag_names.py import
        Reads docs/flag-names.csv after the owner has edited and saved it
        (from Numbers, Excel or a text editor), checks it, and writes the
        owner's names to zora/flags/names.json, which the web page uses
        (zora/flags/form.py). Nothing else in the file is read back.
    python3 scripts/flag_names.py reference
        Fills the owner's columns of docs/flag-names.csv from the original
        randomizer's names, docs/spec/flag-names-reference.csv (owner ruling
        2026-10-10: ZORA adopts the community's names): each option field's
        value names, and each on/off/random field's name. The option fields'
        names stay (the original randomizer has none), and so does Encode level data's
        label (the original randomizer's B82 is another field, Race ROM), and the
        two switches ZORA names in its own words (zora/flags/form.py
        OWN_SWITCH_NAMES). Then run import. A switch's states are named by zora/flags/fields.py
        THREE_STATE_LABELS, not the table.

The CSV is UTF-8 with a byte-order mark, so Excel and Numbers both open it
with the right characters. The import also accepts the Windows-1252 that
older Excel versions save, and a semicolon or tab instead of the comma.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from zora.flags import form as flag_form  # noqa: E402
from zora.flags.fields import ENCODE_LEVEL_DATA, OPTION_FIELDS, TOGGLE_FIELDS
from zora.flags.support import mvp_baseline_settings, support
from zora.rom import level_encoding
from zora.flags.fields import OptionField  # noqa: E402
from zora.flags.support import Support

CSV_PATH = REPO / "docs" / "flag-names.csv"
REFERENCE_PATH = REPO / "docs" / "spec" / "flag-names-reference.csv"
JSON_PATH = REPO / "zora" / "flags" / "names.json"
COLUMNS = ("page_section", "field_id", "spec_label", "what_it_does", "kind", "values", "baseline_value",
           "supported", "owner_name", "owner_value_names", "community_name", "community_source", "match")
OWNER_COLUMNS = ("owner_name", "owner_value_names")
# The community's name for each field (z1r.wiki), how it was matched, and
# where: kept like the owner's columns when generating again; the import
# reads only the owner's.
COMMUNITY_COLUMNS = ("community_name", "community_source", "match")
KEPT_COLUMNS = (*OWNER_COLUMNS, *COMMUNITY_COLUMNS)
VALUE_SEPARATOR = " | "
ENCODE_SECTION, OPTION_SECTION, TOGGLE_SECTION = "Top", "Option fields", "Three-state fields"

# What each field does, value by value: Rex (nesrex)'s descriptions (tetraly/zora PR #39, for 2.0.3),
# spelling and punctuation aside, with the claims ZORA's code did not bear out corrected (C03, C04,
# C08, C09, C10, B22, B23, B39, B41, B51, B88, B89, B90, B91; ruled 2026-11-29). The nine rows his PR
# left alone keep the earlier sentences, built from flags-behavior.md FL-ENC-04, FL-ENC-05, FL-DEP-01
# to FL-DEP-05 and the entries its support matrix cites (FL-SUP-02, FL-SUP-03).
WHAT_IT_DOES = {
    "B82": "Encodes most dungeon and overworld data so ROM editors and map viewers (like the Z1R Visualizer) "
           "can't read it. Gameplay is exactly the same. This isn't cheat-proof: a determined person can still "
           "decode the data.",
    "C01": "Chooses which Overworld the player explores: The First Quest's, the Second Quest's, A mix of the "
           "two based off 1Q/2Q, Random: One of the previous choices selected at random. For more info see "
           "wiki 8. Flags.",
    "C02": "Chooses where the dungeon layouts come from: The First Quest, The Second Quest, Mixed Quest: Some "
           "from 1Q some from 2Q, Shapes: Newly generated shapes, Mixed+Shapes: A mix of 1/2Q that could "
           "contain shapes, Random No Shapes: (1Q/2Q/or Mix of the 2), Random: One of the previous items "
           "selected at random. For more info see wiki 8. Flags.",
    "C03": "Chooses what the people in caves and dungeons say: Normal: The original lines, Helpful: Helpful "
           "Hints, Community: Community Nonsense Lines, Deception: Misleading Hints, Mixed: Helpful and "
           "Community together, Blank: Nothing at all, Tutorial: Helpful Hints in plain words; each person "
           "says who they are and what they do. For more info see wiki 8. Flags.",
    "C04": "Chooses the screen the player starts on: Normal: The usual one, Easy: A shuffled one that is not "
           "too hard to escape from, Full: Can start on most screens (90 of the 128), Wood Sword Screen: Cave "
           "holding the Wood Sword. For more info see wiki 8. Flags.",
    "C05": "Chooses which entrances lead somewhere new: Vanilla Locations: Nothing shuffled, Dungeons Only: "
           "Only Dungeons move between each other, Non-Dungeons Only: Everything but Dungeon Locations move, "
           "All Caves: Everything is randomized, Random: One of the previous options. For more info see wiki "
           "8. Flags.",
    "C06": "Chooses how widely items are shuffled: None: Not at all, Item Only: 1 Heart on floor per dungeon; "
           "stair items are shuffled between dungeons, Intra-Dungeon: 1 heart per dungeon; stair items shuffle "
           "between dungeons; but hearts may be in stairs or on floor, Full: Hearts or items could be on floor "
           "or in item staircases, Random: One of the previous selections, Random No Vanilla: (Picks Item "
           "Only, Intra-Dungeon or Full; Can never be None.)",
    "C07": "Chooses how the wooden sword works: Normal: As usual, Wood Sword Only: Other swords are replaced "
           "with bomb upgrades, No Wood Sword: Wood Sword not in shop (other swords available), Swordless: No "
           "swords at all; Replaces White Sword & Mags with bomb upgrades; There will be no swords available: "
           "You must use the Wand to damage Ganon, Random: One of the previous options selected at random.",
    "C08": "Chooses what opens level 9: A specific number of Triforces, Open Level 9: nothing (it is open), "
           "Triforce Range: A random count in a range you choose between 0-8, Specific Triforces: Specific "
           "pieces told to you by the Old Man in the Level 9 Foyer, Other Item: An item instead of a static "
           "number of Triforce Pieces, told to you by the Old Man in the Level 9 Foyer, Random: One of the "
           "previous options chosen at random.",
    "C09": "Chooses how enemies' hit points change: Normal: Not at all, +/- 2: By up to 2 HP up or down, +/-4: "
           "By up to 4 HP up or down; for each kind of enemy; some enemies won't roll up (i.e., if Vires are "
           "the only bomb dropper in 9, they will max at 4 HP), 0 HP: All to zero, Random: One of the previous "
           "items selected at random.",
    "C10": "Chooses how bosses' hit points change: Normal: Not at all, +/- 2: By up to 2 HP up or down, +/-4: "
           "By up to 4 HP up or down; for each boss, 0 HP: All to zero, Random: One of the previous choices "
           "selected at random.",
    "C11": "Chooses a Specific item that is always found at the Armos Spot, a Random Item, or A Random "
           "Non-Heart Item.",
    "C12": "Chooses a Specific item that is always found at the Coast Dock, a Random Item, or A Random "
           "Non-Heart Item.",
    "C13": "Chooses a Specific item that is always found at the White Sword Cave, a Random Item, or A Random "
           "Non-Heart Item.",
    "C14": "Chooses how dungeon rooms are shuffled: Vanilla: Not at all, In-Dungeon Shuffle: Within each "
           "dungeon, Full Shuffle: Between Dungeons, Random: One of the previous choices selected at random.",
    "C15": "Chooses how items and characters look: Normal: As usual, Fun%: All items share the same sprite, "
           "Shuffle Sprites: Shuffled sprites for things that are not enemies (i.e., Wizzrobes could shoot "
           "beams that look like ladders), Random: One of the previous choices selected at random.",
    "C16": "Chooses how many hearts the player starts with: 1 to 16, 1-5 Hearts: A random number from 1 to 5.",
    "C17": "Limits how many of the chosen starting items the player really gets: All: All of them, 0-20: A "
           "specific number between 0 to 20, Random: A random number picked between 0 to 20.",
    "C18": "Chooses how many Triforce pieces the player starts with: A specific number between 0 to 8, Random: "
           "A random number between 0-8.",
    "C19": "Chooses what a red bubble does to the player: Swordless: Takes the sword away as in the original "
           "game, Inverted Controls: Reverses the controls, Slow Speed: Slows the player's movement down, "
           "Random: One of the previous choices selected at random.",
    "C20": "Sets the fewest hearts the white-sword cave can ask for (4 to 6).",
    "C21": "Sets the most hearts the white-sword cave can ask for (4 to 6).",
    "C22": "Sets the fewest hearts the magical-sword cave can ask for (10 to 14).",
    "C23": "Sets the most hearts the magical-sword cave can ask for (10 to 14).",
    "C24": "Sets the fewest Triforce pieces level 9 can ask for when it asks for a random count or for "
           "specific pieces.",
    "C25": "Sets the most Triforce pieces level 9 can ask for when it asks for a random count or for specific "
           "pieces.",
    "C26": "Chooses a Specific item that is always found at Level 9 (First Item), a Random Item, or A Random "
           "Non-Heart Item.",
    "C27": "Chooses a Specific item that is always found at Level 9 (Second Item), a Random Item, or A Random "
           "Non-Heart Item.",
    "B01": "Off: Recorder works as usual, On: Recorder takes the player to the dungeons' shuffled entrances, "
           "Random: One of the previous choices selected at random.",
    "B02": "Off: It is not moved, On: The Wood Sword Cave can be at any hidden cave spot, Random: One of the "
           "previous choices selected at random.",
    "B03": "Off: It is in an open cave, On: The Wood Sword Cave can be blocked by certain items, Random: One "
           "of the previous choices selected at random. For more info see wiki 8. Flags.",
    "B04": "Off: They stay where they are, On: They will be shuffled in with other caves, Random: One of the "
           "previous choices selected at random.",
    "B05": "Off: They stay where they are, On: The tiles that hide secret entrances move to a new location, "
           "Random: One of the previous choices selected at random. For more info see wiki 8. Flags.",
    "B06": "Off: The Overworld is laid out as usual, On: The Overworld is mirrored, Random: One of the "
           "previous choices selected at random.",
    "B07": "Off: Recorder works as usual, On: The Recorder takes the player to dungeons not yet beaten; "
           "Random: One of the previous choices selected at random.",
    "B08": "Off: Each shop sells its usual wares, On: Shop wares move between shops and their prices vary, "
           "Random: One of the previous choices selected at random.",
    "B09": "Off: Shops are vanilla, On: a candle will be offered in the wood sword cave and take any caves, "
           "Random: One of the previous choices selected at random.",
    "B10": "Off: They ask for the usual number, On: The number of hearts the white-sword and magical-sword "
           "caves ask for changes with each seed, Random: One of the previous choices selected at random.",
    "B11": "Off: They are the usual ones, On: The money-making game's amounts change with each seed, Random: "
           "One of the previous choices selected at random.",
    "B12": "Off: They are the usual ones, On: The bomb-upgrade person's price and number of extra bombs change "
           "with each seed, Random: One of the previous choices selected at random.",
    "B13": "Off: The item is in the usual location, On: The item under the Armos is shuffled into 1 of 5 Armos "
           "locations (Only under Armos on the top row), Random: One of the previous choices selected at "
           "random.",
    "B14": "Changes nothing in the game: it is shown and kept in the flag string only.",
    "B15": "Off: Items stay in their rooms, On: Items in dungeon rooms are shuffled within each level, Random: "
           "One of the previous choices selected at random.",
    "B16": "Changes nothing in the game: it is shown and kept in the flag string only (heart containers are "
           "shuffled by the item shuffle setting instead).",
    "B17": "Off: Normal Behavior, On: Bombs, Rupees and Keys are shuffled along with the other items; multiple "
           "Major Items could be on dungeon floors, Random: One of the previous choices selected at random.",
    "B18": "Off: The game ends as usual, On: The player has to beat Ganon to rescue the kidnapped, Random: One "
           "of the previous choices selected at random.",
    "B19": "Off: Each Level keeps their Old Man Hints, On: The hints given by The Old Man in levels are "
           "swapped around between dungeons, Random: One of the previous choices selected at random.",
    "B20": "Off: Seeds use only first-quest rooms, On: Generated dungeons can also use Second Quest Rooms, "
           "Random: One of the previous choices selected at random.",
    "B21": "Off: Seeds use only first-quest doors, On: Generated dungeons also use the Second Quest's mix of "
           "doors, Random: One of the previous choices selected at random.",
    "B22": "On: 1-3 Muggers are added in dungeon rooms replacing Old Man rooms, Off: they are as usual "
           "depending on Dungeon Quest, Random: One of the previous choices selected at random.",
    "B23": "Off: it is the usual amount (-1 Heart Container or -50 Rupees), On: Different items may be "
           "required for Money or Life Rooms (-1 Heart Container, -1 Bomb capacity, -2 to -4 keys, -30 to -70 "
           "rupees), Random: One of the previous choices selected at random.",
    "B24": "Off: They are shown, On: The dungeon numbers are hidden, Random: One of the previous choices "
           "selected at random.",
    "B25": "Off: Ladder, Raft, Power Bracelet, Recorder, And Bow MUST be outside Level 9 (If playing Swordless "
           "include Wand), On: Important Items; (Ladder, Raft, Power Bracelet, Recorder, And Bow) MAY be found "
           "in Level 9; when playing swordless, the Wand is also an important item for purposes of this flag, "
           "Random: One of the previous choices selected at random.",
    "B26": "Off: Each dungeon starts in a room on the bottom row, On: A dungeon can start in any outer room, "
           "Random: One of the previous choices selected at random.",
    "B27": "Off: They keep their usual colors, On: The dungeons get different colors, Random: One of the "
           "previous choices selected at random.",
    "B28": "Off: It stays in its usual room, On: The Hungry Goriya that wants food can be in a different "
           "dungeon room, Random: One of the previous choices selected at random.",
    "B29": "Off: The people who sell bomb upgrades in dungeons stay where they are, On: The people who sell "
           "bomb upgrades in dungeons are shuffled between 1-8 (1st Quest/Shapes Only), Random: One of the "
           "previous choices selected at random.",
    "B30": "Off: Open stairs stay, On: Most open stairs (diamond/spiral/corridor) will be replaced with push "
           "block stairs, Random: One of the previous choices selected at random. For more info see "
           "https://z1r.wiki/wiki/RMOS",
    "B31": "Off: Overworld monsters are on their Vanilla screens, On: The monsters on the overworld screens "
           "are shuffled, Random: One of the previous choices selected at random.",
    "B32": "Off: They stay in their Vanilla rooms, On: Each dungeon's monsters are shuffled between its rooms, "
           "Random: One of the previous choices selected at random.",
    "B33": "Off: They stay at Vanilla Rooms, On: Ganon and Zelda are shuffled in Level 9, Random: One of the "
           "previous choices selected at random.",
    "B34": "Off: Each boss is in its Vanilla place, On: Levels 1-8 will have bosses that may not normally be "
           "found in those levels, Random: One of the previous choices selected at random.",
    "B35": "Off: Level 9 Monsters stay in level 9, On: The enemies in Level 9 may come from any set; not just "
           "the normal Wizzrobe set, Random: One of the previous choices selected at random.",
    "B36": "Off: Each dungeon keeps its own monsters, On: Monsters can move from one dungeon to another, "
           "Random: One of the previous choices selected at random.",
    "B37": "Off: Only First Quest Monsters appear, On: Second Quest Monsters can appear in generated dungeons, "
           "Random: One of the previous choices selected at random.",
    "B38": "Off: they are as usual, On: The enemies that drop items will be changed. This does not change the "
           "drop table itself. (For example, if a Red Leever is in the Bomb dropping group, it will drop Bombs "
           "the same way Blue Octoroks do in the normal game.), Random: One of the previous choices selected "
           "at random.",
    "B39": "Off: Enemies only drop bombs, rupees, hearts, fairies or clocks, On: The items normally found in "
           "dungeons can be dropped by enemies. These will only replace some rupees/hearts in the drop table; "
           "never any other items. Items will also be present in dungeons in their normal spots, Random: One "
           "of the previous choices selected at random.",
    "B40": "Off: Boss Groups are in their vanilla dungeons, On: Boss groups will be shuffled. Some bosses may "
           "even appear in every dungeon, Random: One of the previous choices selected at random.",
    "B41": "Off: Ganon's hit points are as usual, On: Ganon's HP will be set to 0. Note: If Ganon isn't "
           "finished off while brown, Ganon's HP comes back at 5 wooden-sword hits, Random: One of the "
           "previous choices selected at random.",
    "B42": "Off: they are grouped as usual. On: The enemy groups in each dungeon will be shuffled. There will "
           "always be three groups. Example: Wizzrobes and Darknuts can coexist with this flag enabled, "
           "Random: One of the previous choices selected at random. For more info see "
           "https://z1r.wiki/wiki/Enemy_Groups",
    "B43": "Off: Overworld enemy groups are as usual, On: Lynels, Tektites, and Moblins will be added to the "
           "shuffle. Note: This may cause camouflaged Blue Moblins in dungeons, Random: One of the previous "
           "choices selected at random.",
    "B44": "Off: it is the usual rate, On: The rate at which each group of enemies drops items will be "
           "randomized (from 30-70% of the time), Random: One of the previous choices selected at random.",
    "B45": "Off: Enemy health is as usual, On: All enemies will have 15 HP, Random: One of the previous "
           "choices selected at random.",
    "B46": "Off: Boss health is as usual, On: All bosses will have 15 HP, Random: One of the previous choices "
           "selected at random.",
    "B47": "Off: Book makes the Wand shoot fire as usual. On: If you have both the Book and the Wand, using "
           "the Wand will shoot a bomb instead of fire as its projectile. Book can be bought in the Rare Shop "
           "for 200 Rupees. A Big Shield replaces Book as an item in the item shuffle. (Also referred to as "
           "Boomstick.), Random: One of the previous choices selected at random.",
    "B48": "Off: Text displays as usual, On: All text, except the one at the entrance to Level 9, will say the "
           "same thing until you get the Book, Random: One of the previous choices selected at random.",
    "B49": "Off: The Book gives no maps, On: The Book will give maps to all levels, Random: One of the "
           "previous choices selected at random.",
    "B50": "Off: Rooms are as usual, On: The dungeons will be pitch black, making it virtually impossible to "
           "see aside from bomb explosions and knowing the rooms. Note: If the Reduce Flashing flag is enabled "
           "along with Blackout, Bomb explosions will not illuminate rooms, Random: One of the previous "
           "choices selected at random.",
    "B51": "None: No log, Basic: What the original randomizer log tells, Medium: Basic plus where each major "
           "item is inside its level, Full: Medium plus the levels' layouts, Random: Basic, Medium or Full, "
           "per seed. Each level changes the seed: the same seed number gives a different game at each level. "
           "Every level but None is beta, with a tracker file to download beside the log.",
    "B52": "Off: The beam works as usual, On: The sword always shoots a beam, Random: One of the previous "
           "choices selected at random.",
    "B53": "Off: Link takes damage as usual, On: Any hit kills the player, Random: One of the previous choices "
           "selected at random.",
    "B54": "Off: Text appears at the usual speed, On: Text appears faster, Random: One of the previous choices "
           "selected at random.",
    "B55": "Off: The player's health is shown, On: The player's health is hidden, Random: One of the previous "
           "choices selected at random.",
    "B56": "Off: Items can't be destroyed, On: Items that enemies drop can be destroyed, Random: One of the "
           "previous choices selected at random.",
    "B57": "On: the player starts with the Raft (within the limit on starting items); Off: it has to be found, "
           "Random: One of the previous choices selected at random.",
    "B58": "On: the player starts with the Bow (within the limit on starting items); Off: it has to be found.",
    "B59": "On: the player starts with 8 bombs; Off: bombs have to be found.",
    "B60": "On: the player starts with the Recorder (within the limit on starting items); Off: it has to be "
           "found.",
    "B61": "On: the player starts with the Bait (within the limit on starting items); Off: it has to be found.",
    "B62": "On: the player starts with the Magical Key (within the limit on starting items); Off: it has to be "
           "found.",
    "B63": "On: the player starts with the Letter (within the limit on starting items); Off: it has to be "
           "found, Random: One of the previous choices selected at random.",
    "B64": "On: the player starts with the Power Bracelet (within the limit on starting items); Off: it has to "
           "be found, Random: One of the previous choices selected at random.",
    "B65": "On: the player starts with the Ladder (within the limit on starting items); Off: it has to be "
           "found, Random: One of the previous choices selected at random.",
    "B66": "On: the player starts with the Wand (within the limit on starting items); Off: it has to be found, "
           "Random: One of the previous choices selected at random.",
    "B67": "On: the player starts with the Book of Magic (within the limit on starting items); Off: it has to "
           "be found, Random: One of the previous choices selected at random.",
    "B68": "On: the player starts with the wooden sword (within the limit on starting items); Off: it has to "
           "be found, Random: One of the previous choices selected at random.",
    "B69": "On: the player starts with the white sword (within the limit on starting items); Off: it has to be "
           "found, Random: One of the previous choices selected at random.",
    "B70": "On: the player starts with the magical sword (within the limit on starting items); Off: it has to "
           "be found, Random: One of the previous choices selected at random.",
    "B71": "On: the player starts with the wooden arrow (within the limit on starting items); Off: it has to "
           "be found, Random: One of the previous choices selected at random.",
    "B72": "On: the player starts with the Silver Arrow (within the limit on starting items); Off: it has to "
           "be found, Random: One of the previous choices selected at random.",
    "B73": "On: the player starts with the blue candle (within the limit on starting items); Off: it has to be "
           "found, Random: One of the previous choices selected at random.",
    "B74": "On: the player starts with the red candle (within the limit on starting items); Off: it has to be "
           "found, Random: One of the previous choices selected at random.",
    "B75": "On: the player starts with the blue ring (within the limit on starting items); Off: it has to be "
           "found, Random: One of the previous choices selected at random.",
    "B76": "On: the player starts with the red ring (within the limit on starting items); Off: it has to be "
           "found, Random: One of the previous choices selected at random.",
    "B77": "On: the player starts with the wooden Boomerang (within the limit on starting items); Off: it has "
           "to be found, Random: One of the previous choices selected at random.",
    "B78": "On: the player starts with the Magical Boomerang (within the limit on starting items); Off: it has "
           "to be found, Random: One of the previous choices selected at random.",
    "B79": "Off: There are the usual bosses in dungeons, On: Extra bosses are added into dungeons, Random: One "
           "of the previous choices selected at random.",
    "B80": "Off: Rupees do NOT affect Link's speed, On: Link moves faster with every rupee collected. The more "
           "rupees you have, the faster you will go. If you spend or lose rupees, your speed will decrease "
           "accordingly. Note: This flag makes it very difficult (and, above a certain threshold, impossible) "
           "to perform Screen Scroll and Block Clip maneuvers, Random: One of the previous choices selected at "
           "random.",
    "B81": "Off: Randomizer places dungeons as normal, On: The randomizer forces an overworld block for an "
           "item, Random: One of the previous choices selected at random.",
    "B83": "Off: All numbers are shown, On: Your Bomb count, Rupees, Keys, and item costs in shops will be "
           "replaced with ?; Cost for Life or Money Rooms will not be hidden, Random: One of the previous "
           "choices selected at random.",
    "B84": "Off: You can clip & scroll as normal, On: Screen scrolls and block clips will not be able to be "
           "performed, Random: One of the previous choices selected at random.",
    "B85": "On: the player starts with the magical shield (within the limit on starting items); Off: it has to "
           "be found, Random: One of the previous choices selected at random.",
    "B86": "Off: Shapes dungeon Shapes ARE sorted by Size, On: Shapes dungeon shapes are NOT sorted by size, "
           "Random: One of the previous choices selected at random. Notes: Shapes must be turned on.",
    "B87": "Off: You need a ladder, or to screen scroll over river spots, On: Bridges will be added to the two "
           "screens North of Vanilla Level 1, to facilitate Death Mountain Access without screen "
           "scrolls/ladder, Random: One of the previous choices selected at random.",
    "B88": "Off: You will need the lost woods code or screen scroll the screen above to get to the Grave, On: "
           "If selected, the left side of the screen Southwest of Vanilla Level 7 will be opened, enabling "
           "reaching the grave without traversing The Lost Woods, Random: One of the previous choices selected "
           "at random. Note: Automatically turned ON if Randomize Dead Woods is ON.",
    "B89": "Off: Overworld tiles are unchanged, On: All potential burn bushes, bombable rocks, and pushable "
           "graves/rocks on the overworld will have a slight change to their graphics to make them more "
           "visible, Random: One of the previous choices selected at random.",
    "B90": "Off: The Bomb Upgrade is the usual 4 bombs for 100 Rupees (2-6 bombs for 75-125 Rupees with Change "
           "Bomb Upgrades), On: If selected, The Bomb Upgrade Men upgrades will be increased by 2, to 6. This "
           "is in addition to the Change Bomb Upgrade flag. Meaning bomb upgrades will range from 4-8 if both "
           "are selected, Random: One of the previous choices selected at random.",
    "B91": "Off: Shapes Dungeons follow the Dungeon Drop Rooms, On: More rooms in Shapes Dungeons have a "
           "chance to drop an item, Random: One of the previous choices selected at random.",
    "B92": "On: no dungeon room holds a map; Off: the maps stay.",
    "B93": "Off: Maps are found in their dungeon as usual, On: The player starts with every level's map, "
           "Random: One of the previous choices selected at random. For more info see "
           "https://z1r.wiki/wiki/Drop_Rooms",
    "B94": "Off: Compasses are found in their dungeon as usual, On: The player starts with every level's "
           "compass, Random: One of the previous choices selected at random.",
}


class NamesError(ValueError):
    pass


def page_fields() -> list[tuple[str, flag_form.FieldDef]]:
    """Every field with its page section, in the page's order: Encode level
    data at the top, then the option fields tab, then the three-state tab."""
    encode = ENCODE_LEVEL_DATA
    fields: list[tuple[str, flag_form.FieldDef]] = [(ENCODE_SECTION, encode)]
    fields += [(OPTION_SECTION, field) for field in OPTION_FIELDS]
    fields += [(TOGGLE_SECTION, field) for field in TOGGLE_FIELDS if field != encode]
    return fields


def _spec_value_labels(field: flag_form.FieldDef) -> list[str]:
    return [flag_form.spec_value_label(field, value) for value in flag_form.field_values(field)]


def _supported_text(field: flag_form.FieldDef) -> str:
    labels = [flag_form.spec_value_label(field, value) for value in flag_form.supported_values(field)]
    if len(labels) == 1:
        return labels[0] + " only"
    return " or ".join(labels) + (" (both supported)" if len(labels) == 2 else " (all supported)")


def spec_rows() -> list[dict[str, str]]:
    baseline = mvp_baseline_settings()
    rows = []
    for section, field in page_fields():
        option = isinstance(field, OptionField)
        value = baseline.option(field) if option else int(baseline.toggle(field))
        assert support(baseline)[field.id] is Support.SUPPORTED
        rows.append({
            "page_section": section,
            "field_id": field.id,
            "spec_label": flag_form.spec_field_label(field),
            "what_it_does": WHAT_IT_DOES[field.id],
            "kind": "option" if option else "on/off" if field == ENCODE_LEVEL_DATA else "on/off/random",
            "values": VALUE_SEPARATOR.join(_spec_value_labels(field)) if option else "",
            "baseline_value": flag_form.spec_value_label(field, value),
            "supported": _supported_text(field),
            **dict.fromkeys(KEPT_COLUMNS, ""),
        })
    return rows


# ---------------------------------------------------------------------------
# Reading what the owner saved
# ---------------------------------------------------------------------------

def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252")          # older Excel "CSV (Comma delimited)"


def read_rows(path: Path = CSV_PATH) -> list[dict[str, str]]:
    """The CSV's rows as dictionaries, whatever delimiter the spreadsheet used."""
    text = _decode(path.read_bytes())
    header = text.splitlines()[0] if text else ""
    delimiter = max(",;\t", key=header.count)
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
    missing = [column for column in ("field_id", *OWNER_COLUMNS) if column not in (reader.fieldnames or [])]
    if missing:
        raise NamesError(f"{path.name}: missing column(s) {', '.join(missing)}; the first row must be the "
                         "column names")
    return [{key: (value or "").strip() for key, value in row.items() if key} for row in reader]


def owner_names(rows: list[dict[str, str]]) -> dict[str, dict[str, object]]:
    """The owner's names by field id, checked: every field once, no unknown
    field, the right number of value names, Encode level data unnamed."""
    fields = {field.id: field for _section, field in page_fields()}
    seen: dict[str, int] = {}
    problems = []
    names: dict[str, dict[str, object]] = {}
    for number, row in enumerate(rows, start=2):
        field_id = row.get("field_id", "")
        if not field_id and not any(row.values()):
            continue                           # an empty line a spreadsheet left
        if field_id not in fields:
            problems.append(f"row {number}: unknown field_id {field_id!r}")
            continue
        if field_id in seen:
            problems.append(f"row {number}: {field_id} is listed twice (also row {seen[field_id]})")
            continue
        seen[field_id] = number
        field = fields[field_id]
        name, value_text = row.get("owner_name", ""), row.get("owner_value_names", "")
        entry: dict[str, object] = {}
        if name:
            if field == ENCODE_LEVEL_DATA:
                problems.append(f"row {number}: {field_id} keeps its fixed label "
                                f"{level_encoding.LABEL!r}; leave owner_name empty")
            else:
                entry["name"] = name
        if value_text:
            if not isinstance(field, OptionField):
                problems.append(f"row {number}: {field_id} is an on/off/random field; owner_value_names "
                                "is only for option fields")
            else:
                values = [part.strip() for part in value_text.split(VALUE_SEPARATOR.strip())]
                if len(values) != field.count:
                    problems.append(f"row {number}: {field_id} has {field.count} values but owner_value_names "
                                    f"gives {len(values)}, separated by |; leave a part empty to keep the "
                                    "spec's name for it")
                else:
                    entry["values"] = values
        if entry:
            names[field_id] = entry
    absent = [field_id for field_id in fields if field_id not in seen]
    if absent:
        problems.append(f"no row for {', '.join(absent)}")
    if problems:
        raise NamesError("docs/flag-names.csv:\n  " + "\n  ".join(problems))
    return names


def reference_names(path: Path = REFERENCE_PATH) -> dict[str, dict[str, str]]:
    """The original randomizer's names by field id, as the owner's columns hold them: "values" for an option
    field (in value order, joined by VALUE_SEPARATOR), "name" for an on/off/random field other than
    Encode level data."""
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    names: dict[str, dict[str, str]] = {}
    for _section, field in page_fields():
        field_rows = sorted((row for row in rows if row["code"] == field.id), key=lambda row: int(row["value"]))
        if isinstance(field, OptionField):
            if [int(row["value"]) for row in field_rows] != list(range(field.count)):
                raise NamesError(f"{path.name}: {field.id} does not list values 0 to {field.count - 1}")
            names[field.id] = {"values": VALUE_SEPARATOR.join(row["value_name"] for row in field_rows)}
        elif field != ENCODE_LEVEL_DATA:
            names[field.id] = {"name": flag_form.OWN_SWITCH_NAMES.get(field.id, field_rows[0]["field_name"])}
    return names


def adopt_reference(path: Path = CSV_PATH) -> int:
    """docs/flag-names.csv with the original randomizer's names in the owner's columns; returns the fields changed."""
    rows = read_rows(path)
    reference = reference_names()
    changed = 0
    for row in rows:
        entry = reference.get(row["field_id"], {})
        before = (row["owner_name"], row["owner_value_names"])
        row["owner_name"] = entry.get("name", row["owner_name"])
        row["owner_value_names"] = entry.get("values", row["owner_value_names"])
        changed += before != (row["owner_name"], row["owner_value_names"])
    with path.open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\r\n")
        writer.writeheader()
        writer.writerows(rows)
    return changed


# ---------------------------------------------------------------------------

def generate(path: Path = CSV_PATH) -> int:
    kept = {row["field_id"]: row for row in read_rows(path)} if path.exists() else {}
    rows = spec_rows()
    for row in rows:
        for column in KEPT_COLUMNS:
            row[column] = kept.get(row["field_id"], {}).get(column, "")
    with path.open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\r\n")
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def json_text(names: dict[str, dict[str, object]]) -> str:
    return json.dumps(names, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def import_names(path: Path = CSV_PATH, out: Path = JSON_PATH) -> dict[str, dict[str, object]]:
    names = owner_names(read_rows(path))
    out.write_text(json_text(names), encoding="utf-8")
    return names


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("generate", "import", "reference"))
    args = parser.parse_args()
    try:
        if args.action == "generate":
            count = generate()
            print(f"{CSV_PATH.relative_to(REPO)}: {count} fields")
        elif args.action == "reference":
            count = adopt_reference()
            print(f"{CSV_PATH.relative_to(REPO)}: the original randomizer's names for {count} changed fields; "
                  "now run import")
        else:
            names = import_names()
            values = sum(1 for entry in names.values() if "values" in entry)
            print(f"{JSON_PATH.relative_to(REPO)}: owner names for {sum('name' in e for e in names.values())} "
                  f"fields, value names for {values}")
    except NamesError as exc:
        print(f"flag_names: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
