"""Triforce Shuffle and Map & Compass Shuffle in single-player seeds (docs/design/archipelago-items.md piece 7):
BUILD, the level items' swaps (zora/generate/solo_assignment.py), then FINISH. Anywhere: Item Shuffle decides how far a
new item reaches; a pinned place keeps its item. Between levels: each level keeps one of each, of a drawn level."""
from collections import Counter
from functools import cache

import pytest

from tests.needs import needs_encoder
from tests.seed_rotation import chunk_id, chunks, sweep_seeds
from zora import archipelago
from zora.flags import zora_flags
from zora.flags.codec import decode as decode_z1r
from zora.flags.codec import encode as encode_z1r
from zora.flags.fields import ItemShuffleScope, PinnedItem, ThreeState
from zora.flags.zora_flags import LevelItemShuffle, ZoraFlags, decode, encode
from zora.generate import pipeline
from zora.generate.finish import Foreign, ItemClass, refusals
from zora.generate.pipeline import FlagsRefused
from zora.generate.places import item_pool, read_item
from zora.generate.solo_assignment import acts, identity, level_items_moved, solo_assignment
from zora.generate.steps.shuffle_items import MINOR_ITEMS
from zora.model.enums import Item, RoomType
from zora.model.level_items import LEVEL_ITEMS, LevelItemKind, level_of
from zora.model.levels import Level
from zora.rom.base_rom import BASE_ROM_PATH, remember_repo_base_rom
from zora.rom.parse.rom_file import parse_rom

BOTH_ON = encode(ZoraFlags(triforce_shuffle=LevelItemShuffle.ANYWHERE, map_compass_shuffle=LevelItemShuffle.ANYWHERE))
SEEDS = (1, 2)


@pytest.fixture(scope="module")
def base() -> bytes:
    if not BASE_ROM_PATH.exists():
        pytest.skip("needs the base ROM")
    return remember_repo_base_rom()


def z1r(scope: ItemShuffleScope, **options: int) -> str:
    return encode_z1r(decode_z1r(archipelago.DEFAULT_FLAGS).updated(options={"C06": int(scope), **options}))


@cache
def _built(flags: str, seed: int, zora: str = BOTH_ON) -> pipeline.Built:
    return pipeline.build(pipeline.plan(flags, seed, zora), remember_repo_base_rom())


def dungeon_codes(rom: bytes, flags: str, seed: int) -> list[tuple[Item, int]]:
    """Each level code a finished ROM holds in a level's room or item cellar, with that data level."""
    world = parse_rom(rom, pipeline.plan(flags, seed, BOTH_ON).config)
    found = []
    for level in world.levels:
        found += [(room.item, level.level_num) for room in level.rooms if room.item in LEVEL_ITEMS]
        found += [(stair.item, level.level_num) for stair in level.block.staircases
                  if stair.return_dest in level.room_nums and stair.item in LEVEL_ITEMS]
    return found


@pytest.mark.parametrize("seed", SEEDS)
def test_within_each_dungeon_keeps_each_item_in_its_level(base: bytes, seed: int) -> None:
    flags = z1r(ItemShuffleScope.WITHIN_EACH_DUNGEON)
    rom = pipeline.generate_rom(flags, seed, base, zora_flag_string=BOTH_ON).rom
    found = dungeon_codes(rom, flags, seed)
    assert sorted(item for item, _ in found) == sorted(LEVEL_ITEMS)       # each of the 26 once
    assert all(LEVEL_ITEMS[item][1] == level for item, level in found)


@pytest.mark.parametrize("seed", SEEDS)
def test_dungeon_items_only_never_reaches_a_heart_room(seed: int) -> None:
    built = _built(z1r(ItemShuffleScope.DUNGEON_ITEMS_ONLY), seed)
    heart_rooms = {place.name for place in built.places
                   if place.is_dungeon and read_item(built.world, place) == Item.HEART_CONTAINER}
    assignment = solo_assignment(built)
    new = level_items_moved(built)
    assert not [name for name in heart_rooms if assignment[name] in new]
    assert Counter(item for item in assignment.values() if item in new) == Counter(new)


@pytest.mark.parametrize("seed", SEEDS)
def test_full_moves_the_items_and_holds_each_once(base: bytes, seed: int) -> None:
    flags = z1r(ItemShuffleScope.FULL)
    built = _built(flags, seed)
    assignment = solo_assignment(built)
    new = level_items_moved(built)
    assert Counter(item for item in assignment.values() if item in new) == Counter(new)
    assert assignment != identity(built)
    rom = pipeline.generate_rom(flags, seed, base, zora_flag_string=BOTH_ON).rom
    found = Counter(item for item, _ in dungeon_codes(rom, flags, seed))
    assert max(found.values()) == 1


def test_a_pinned_place_keeps_its_item() -> None:
    built = _built(z1r(ItemShuffleScope.FULL, C12=int(PinnedItem.BOW)), 1)
    assert identity(built)["Coast"] == Item.BOW
    assert solo_assignment(built)["Coast"] == Item.BOW


BETWEEN = encode(ZoraFlags(triforce_shuffle=LevelItemShuffle.BETWEEN_LEVELS,
                           map_compass_shuffle=LevelItemShuffle.BETWEEN_LEVELS))
# Race funky-vire-5714 (made on 2.0.2): Item Shuffle Random (C06 = 4) without No Vanilla, which drew None, and
# Triforce Shuffle and Map & Compass Shuffle at Between levels; 2.0.2 dropped both shuffles (decision 21, overturned)
RACE_FLAGS = "oIlzGfv7V85bxG6s7hnqRzftj0pY47Rzxip2P"
RACE_ZORA = "23.HTR!9XZ2WqLS9"
RACE_SEED = 1564377235206117137
BOTH_BETWEEN = (LevelItemShuffle.BETWEEN_LEVELS, LevelItemShuffle.BETWEEN_LEVELS)


def test_item_shuffle_none_asked_still_swaps_the_level_items() -> None:
    """Tetra's ruling (2026-11-29, overturning decision 21): under Item Shuffle: None Between levels acts: nothing
    joins the pool, the swaps are drawn, and the solo assignment runs (and moves nothing)."""
    built = _built(z1r(ItemShuffleScope.NONE), 1, BETWEEN)
    assert built.plan.settings.option("C06") == int(ItemShuffleScope.NONE)
    assert pipeline.level_item_shuffles(built.plan) == BOTH_BETWEEN
    extras = pipeline.extra_options(built.plan)
    assert not extras.add_triforces_to_pool and not extras.add_maps_compasses_to_pool
    assert not level_items_moved(built)
    assert not extras.level_swaps.is_identity
    assert acts(built)
    assert solo_assignment(built) == identity(built)


@needs_encoder
def test_item_shuffle_none_drawn_by_random_still_swaps_the_level_items() -> None:
    """The race's own case: Item Shuffle Random drew None, and Between levels acts."""
    chosen = pipeline.plan(RACE_FLAGS, RACE_SEED, RACE_ZORA)
    assert decode_z1r(RACE_FLAGS).option("C06") == int(ItemShuffleScope.RANDOM)
    assert not decode(RACE_ZORA).item_shuffle_no_vanilla
    assert chosen.settings.option("C06") == int(ItemShuffleScope.NONE)
    assert pipeline.level_item_shuffles(chosen) == BOTH_BETWEEN
    assert not pipeline.level_swaps(chosen).is_identity


ANYWHERE_ALONE = {"triforce": ZoraFlags(triforce_shuffle=LevelItemShuffle.ANYWHERE),
                  "map_compass": ZoraFlags(map_compass_shuffle=LevelItemShuffle.ANYWHERE)}


def _refusals(scope: ItemShuffleScope, flags: ZoraFlags) -> list[str]:
    try:
        pipeline.plan(z1r(scope), 1, encode(flags))
    except FlagsRefused as refused:
        return list(refused.reasons)
    return []


@pytest.mark.parametrize("scope", [ItemShuffleScope.NONE, ItemShuffleScope.RANDOM])
@pytest.mark.parametrize("which", sorted(ANYWHERE_ALONE))
def test_anywhere_is_refused_with_item_shuffle_none_or_random(scope: ItemShuffleScope, which: str) -> None:
    """Tetra's ruling (2026-11-30): Anywhere needs a pool to join, so with Item Shuffle: None, or plain Random, which
    may draw None, scripts are refused before generation with a reason naming both settings and the way out."""
    flags = ANYWHERE_ALONE[which]
    label = {"triforce": "Triforce Shuffle", "map_compass": "Map & Compass Shuffle"}[which]
    expected = zora_flags.level_items_anywhere_conflict_message(
        {"triforce": zora_flags.TRIFORCE_SHUFFLE_FIELD, "map_compass": zora_flags.MAP_COMPASS_SHUFFLE_FIELD}[which])
    assert _refusals(scope, flags) == [expected]
    assert expected.startswith(f"{label}: Anywhere cannot be used with Item Shuffle: None or Random")
    assert "Random (No Vanilla), Item Only, Intra-Dungeon or Full" in expected
    assert expected.endswith(f"or set {label} to Between levels or Off.")


def test_both_at_anywhere_give_both_reasons() -> None:
    assert len(_refusals(ItemShuffleScope.NONE, ZoraFlags(triforce_shuffle=LevelItemShuffle.ANYWHERE,
                                                          map_compass_shuffle=LevelItemShuffle.ANYWHERE))) == 2


@pytest.mark.parametrize("scope", [ItemShuffleScope.DUNGEON_ITEMS_ONLY, ItemShuffleScope.WITHIN_EACH_DUNGEON,
                                   ItemShuffleScope.FULL, ItemShuffleScope.RANDOM])
def test_anywhere_is_allowed_with_a_pool(scope: ItemShuffleScope) -> None:
    """Item Only, Intra-Dungeon and Full, and Random (No Vanilla), which never draws None, allow Anywhere; Between
    levels is allowed with every Item Shuffle."""
    from dataclasses import replace
    for flags in ANYWHERE_ALONE.values():
        asked = replace(flags, item_shuffle_no_vanilla=True) if scope is ItemShuffleScope.RANDOM else flags
        assert _refusals(scope, asked) == [], (scope, asked)
    for every in ItemShuffleScope:
        assert _refusals(every, decode(BETWEEN)) == [], every


def test_the_page_shows_the_refusal_and_keeps_generate_off() -> None:
    """The page (form_state, which the worker answers with): the combination is a conflict named at both settings,
    and generateRefusals holds its reason, which keeps Generate off (canGenerate). A link or race room with it
    loads as it is: both strings are kept, nothing is changed for the player."""
    from zora.flags import form
    flags, zora = z1r(ItemShuffleScope.RANDOM), encode(ANYWHERE_ALONE["triforce"])
    state = form.form_state(flags, zora)
    message = zora_flags.level_items_anywhere_conflict_message(zora_flags.TRIFORCE_SHUFFLE_FIELD)
    assert state["ok"] and state["flags"] == flags and state["zora"]["flags"] == zora
    assert state["fields"]["C06"]["value"] == int(ItemShuffleScope.RANDOM)
    assert state["zora"]["values"][zora_flags.TRIFORCE_SHUFFLE_FIELD] == int(LevelItemShuffle.ANYWHERE)
    assert {"message": message, "fields": [zora_flags.TRIFORCE_SHUFFLE_FIELD, "C06"]} in state["zora"]["conflicts"]
    assert message in state["generateRefusals"]
    allowed = form.form_state(z1r(ItemShuffleScope.FULL), zora)
    assert allowed["zora"]["conflicts"] == [] and allowed["generateRefusals"] == []


def test_no_draw_of_settings_makes_the_combination() -> None:
    """The places that draw or pick settings for a player never give Anywhere with Item Shuffle None or plain Random:
    the presets (the page's and the race bots' presets.json, made from them), Archipelago (Item Shuffle is always
    Full there, whatever its own random draws for the two shuffles), and the ZORA "?" draws (the two shuffles have
    no "?" value; Item Shuffle's own Random is the asked value the refusal reads)."""
    from zora.flags import form
    for preset in form.presets():
        conflicts = zora_flags.level_items_anywhere_conflicts(decode(preset["zoraFlags"]), decode_z1r(preset["flags"]))
        assert not conflicts, preset["name"]
    assert archipelago.FIXED_OPTIONS["C06"] == ItemShuffleScope.FULL
    for value in LevelItemShuffle:
        flags = ZoraFlags(triforce_shuffle=value, map_compass_shuffle=value)
        assert not zora_flags.level_items_anywhere_conflicts(flags, decode_z1r(archipelago.DEFAULT_FLAGS)), value
    assert not set(zora_flags.THREE_STATE_FIELDS) & set(zora_flags.LEVEL_ITEM_SHUFFLE_FIELDS)


@needs_encoder
def test_the_race_seed_swaps_its_level_items(base: bytes) -> None:
    """Seed-pinned: race funky-vire-5714's flags and seed. Each level holds the drawn level's piece, map and compass
    at the spot it held in the race (which kept every level's own). Read from the seed's plain twin (its level data
    is encoded): the ROM generate_rom writes for a seed with a spoiler log, finished from the same build."""
    from dataclasses import replace
    chosen = pipeline.plan(RACE_FLAGS, RACE_SEED, RACE_ZORA)
    swaps = pipeline.level_swaps(chosen)
    assert swaps.triforce == (2, 4, 8, 6, 7, 5, 1, 3)
    assert swaps.map == (6, 1, 3, 4, 9, 7, 8, 2, 5)
    assert swaps.compass == (4, 5, 8, 9, 2, 7, 3, 1, 6)
    pipeline.generate_rom(RACE_FLAGS, RACE_SEED, base, zora_flag_string=RACE_ZORA)    # the race ROM still finishes
    built = pipeline.build(chosen, base)
    plain_plan = pipeline.unencoded(chosen)
    plain = pipeline.finish(replace(built, plan=plain_plan), base, solo_assignment(built), solo=True,
                            finish_seed=chosen.generation_seed)
    world = parse_rom(plain, plain_plan.config)
    found: dict[int, dict[str, tuple[LevelItemKind, int]]] = {}
    for level in world.levels:
        spots = [(f"${room.room_num:02X}", room.item) for room in level.rooms if room.item in LEVEL_ITEMS]
        spots += [(f"stair ${stair.return_dest:02X}", stair.item) for stair in level.block.staircases
                  if stair.return_dest in level.room_nums and stair.item in LEVEL_ITEMS]
        for spot, item in spots:
            kind_level = level_of(item)
            assert kind_level is not None
            found.setdefault(level.level_num, {})[spot] = kind_level
    T, M, C = LevelItemKind.TRIFORCE, LevelItemKind.MAP, LevelItemKind.COMPASS
    assert found == {
        1: {"stair $38": (T, 2), "$5B": (M, 6), "$2A": (C, 4)},
        2: {"$55": (T, 4), "$73": (M, 1), "$25": (C, 5)},
        3: {"stair $48": (T, 8), "$48": (M, 3), "$78": (C, 8)},
        4: {"$5C": (T, 6), "$19": (M, 4), "$1C": (C, 9)},
        5: {"stair $1E": (T, 7), "$5E": (M, 9), "$3E": (C, 2)},
        6: {"$30": (T, 5), "$50": (M, 7), "$20": (C, 7)},
        7: {"$48": (T, 1), "$2A": (M, 8), "$19": (C, 3)},
        8: {"$5E": (T, 3), "$6A": (M, 2), "$6D": (C, 1)},
        9: {"$67": (M, 5), "$75": (C, 6)},
    }


@pytest.mark.parametrize("seed", SEEDS)
def test_between_levels_gives_each_level_one_of_each_drawn_level(base: bytes, seed: int) -> None:
    """Between levels: each level holds exactly one piece (1-8), map and compass, at the spot Off puts it, written as
    the code of the level the swaps drew; the swaps are no identity, and the same seed draws the same."""
    from zora.model.level_items import level_item
    flags = z1r(ItemShuffleScope.FULL)
    swaps = pipeline.extra_options(pipeline.plan(flags, seed, BETWEEN)).level_swaps
    assert swaps == pipeline.extra_options(pipeline.plan(flags, seed, BETWEEN)).level_swaps
    assert not swaps.is_identity
    off = encode(ZoraFlags())
    off_world = _built(flags, seed, off).world
    rom = pipeline.generate_rom(flags, seed, base, zora_flag_string=BETWEEN).rom
    found = dungeon_codes(rom, flags, seed)
    assert sorted(item for item, _ in found) == sorted(LEVEL_ITEMS)       # each of the 26 once
    kinds: dict[int, set[LevelItemKind]] = {}
    for item, data_level in found:
        kind_level = level_of(item)
        assert kind_level is not None
        kind = kind_level[0]
        assert item == level_item(kind, swaps.code_in(kind, data_level)), (item, data_level)
        kinds.setdefault(data_level, set()).add(kind)
    # the spots are Off's: the same levels hold a piece, a map or a compass as in the seed with both Off
    generic = {LevelItemKind.TRIFORCE: Item.TRIFORCE, LevelItemKind.MAP: Item.MAP, LevelItemKind.COMPASS: Item.COMPASS}
    for off_level in off_world.levels:
        held = {room.item for room in off_level.rooms} | {stair.item for stair in off_level.block.staircases
                                                           if stair.return_dest in off_level.room_nums}
        expected = {kind for kind, code in generic.items() if code in held}
        assert kinds.get(off_level.level_num, set()) == expected, off_level.level_num


def test_the_test_releases_on_reads_as_anywhere() -> None:
    """2.0.2's test release's On (digit 1) is Anywhere, so its strings keep their meaning."""
    assert LevelItemShuffle.ANYWHERE == int(ThreeState.ON)
    assert decode(BOTH_ON).triforce_shuffle is LevelItemShuffle.ANYWHERE


def test_the_same_seed_gives_the_same_rom(base: bytes) -> None:
    flags = z1r(ItemShuffleScope.FULL)
    first = pipeline.generate_rom(flags, 3, base, zora_flag_string=BOTH_ON).rom
    assert pipeline.generate_rom(flags, 3, base, zora_flag_string=BOTH_ON).rom == first


@pytest.mark.parametrize("seed", SEEDS)
def test_a_compass_spot_never_holds_bombs_rupees_or_a_key(base: bytes, seed: int) -> None:
    """Per-level mode (owner, 2026-11-25): the room or item cellar each level's compass marks (Place.compass_spot,
    the piece's original spot) never holds Shuffle Minor Dungeon Drops' filler; the swaps draw again, as for any
    place's forbids. Under Full with the drops on, every place, minor ones too, is a swap partner."""
    flags = encode_z1r(decode_z1r(archipelago.DEFAULT_FLAGS).updated(options={"C06": int(ItemShuffleScope.FULL)},
                                                                    toggles={"B17": ThreeState.ON}))
    built = _built(flags, seed)
    spots = [place for place in built.places if place.compass_spot]
    assert spots and all(place.level in range(1, 9) for place in spots)
    assert any(place.minor for place in built.places)
    assignment = solo_assignment(built)
    assert not [place.name for place in spots if assignment[place.name] in MINOR_ITEMS]
    pool = item_pool(pipeline.extra_options(built.plan))
    for item in MINOR_ITEMS:
        assert refusals(built.places, {**assignment, spots[0].name: item}, pool), item


def test_a_compass_spot_refuses_another_players_filler(base: bytes) -> None:
    """In Archipelago, FINISH refuses any world's filler at a compass spot (the world's item rule keeps it out), and
    takes another player's progression or useful item there."""
    built = _built(z1r(ItemShuffleScope.FULL), SEEDS[0])
    spot = next(place for place in built.places if place.compass_spot)
    assignment = identity(built)
    pool = item_pool(pipeline.extra_options(built.plan))
    assert refusals(built.places, {**assignment, spot.name: Foreign(ItemClass.FILLER)}, pool)
    for item_class in (ItemClass.PROGRESSION, ItemClass.USEFUL):
        assert not refusals(built.places, {**assignment, spot.name: Foreign(item_class)}, pool)


GUARD_SEEDS = range(1, 201)
SHUFFLE_PAIRS = [(triforce, map_compass) for triforce in (LevelItemShuffle.OFF, LevelItemShuffle.BETWEEN_LEVELS)
                 for map_compass in (LevelItemShuffle.OFF, LevelItemShuffle.BETWEEN_LEVELS)]


def level_spots(level: Level) -> dict[str, tuple[int, Item | None]]:
    """Each room and item cellar of LEVEL by a label, with the room it belongs to (a cellar's, the room above it)
    and its item."""
    spots: dict[str, tuple[int, Item | None]] = {f"room ${room.room_num:02X}": (room.room_num, room.item)
                                                 for room in level.rooms}
    spots |= {f"cellar ${stair.room_num:02X}": (stair.return_dest, stair.item) for stair in level.block.staircases
              if stair.return_dest in level.room_nums and stair.room_type == RoomType.ITEM_STAIRCASE}
    return spots


def spot_kind(item: Item | None) -> LevelItemKind | None:
    """The kind of a level item, a level's own code or BUILD's generic one."""
    generic = {Item.TRIFORCE: LevelItemKind.TRIFORCE, Item.MAP: LevelItemKind.MAP, Item.COMPASS: LevelItemKind.COMPASS}
    if item is None:
        return None
    found = level_of(item)
    return found[0] if found else generic.get(item)


@pytest.mark.slow
@pytest.mark.parametrize("triforce, map_compass", SHUFFLE_PAIRS, ids=lambda shuffle: shuffle.name.lower())
@pytest.mark.parametrize("seeds", chunks(sweep_seeds(GUARD_SEEDS)), ids=chunk_id)
def test_each_compass_marks_its_piece_and_each_spot_keeps_its_kind(base: bytes, triforce: LevelItemShuffle,
                                                                   map_compass: LevelItemShuffle,
                                                                   seeds: range) -> None:
    """Guard for the 2026-11-26 report (a compass that seemed to point at a map): Off or Between levels, each,
    with Item Counter On. In each finished ROM every level 1-8's compass marks a room holding a piece, in the room
    itself or in the item cellar under it (Allow Triforces in Stairways, on for odd seeds, can put the piece in the
    cellar while the room holds another item), and every spot BUILD gave a piece, a map or a compass holds a code
    of the same kind."""
    flags = z1r(ItemShuffleScope.FULL)
    for seed in seeds:
        zora = encode(ZoraFlags(triforce_shuffle=triforce, map_compass_shuffle=map_compass,
                                item_counter=ThreeState.ON,
                                allow_triforces_in_stairways=ThreeState.ON if seed % 2 else ThreeState.OFF))
        chosen = pipeline.plan(flags, seed, zora)
        built = pipeline.build(chosen, base)
        world = parse_rom(pipeline.generate_rom(flags, seed, base, zora_flag_string=zora).rom, chosen.config)
        for level in (level for level in world.levels if level.level_num in range(1, 9)):
            marked = [item for room, item in level_spots(level).values() if room == level.triforce_room_ptr]
            assert LevelItemKind.TRIFORCE in map(spot_kind, marked), (seed, level.level_num, marked)
        finished = {level.level_num: level_spots(level) for level in world.levels}
        for level in built.world.levels:
            for label, (_room, item) in level_spots(level).items():
                if spot_kind(item):
                    held = finished[level.level_num][label][1]
                    assert spot_kind(held) is spot_kind(item), (seed, level.level_num, label, item, held)
