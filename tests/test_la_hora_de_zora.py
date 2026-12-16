"""La Hora De ZORA (Tetra's ruling, 2026-12-15; Prompt 856): Consternation with Community hints, no Extra Candles,
Intra-Dungeon Item Shuffle and the starting wood arrow, with thirteen ZORA extras and Show Item Pickups in HUD. Tetra
gave the strings oIcvPD4avxVX6Dp2A3GR3TKC3ncf2PZFmNSTB and 22.ioO7cp2B2eFH; the preset's ZORA string is that one
with Show Item Pickups in HUD on.

In the same ruling Item Counter, Triforce Shuffle, Map & Compass Shuffle and Show Item Pickups in HUD left beta
(zora/flags/flags.json): each can be turned on with Enable Beta Flags off, so the preset needs no beta switch.
Their flag-string fields are unchanged (tests/test_flag_string_compatibility.py)."""
from dataclasses import fields, replace

import pytest

from tests.needs import needs_base_rom, needs_encoder
from tests.test_revision import needs_both, prg1
from zora.flags import form
from zora.flags.codec import decode
from zora.flags.fields import ThreeState
from zora.flags.presets import LA_HORA_DE_ZORA_FLAGS, LA_HORA_DE_ZORA_ZORA_FLAGS, MVP_BASELINE, PRESET_LIST
from zora.flags.zora_flags import ZoraFlags
from zora.flags.zora_flags import decode as decode_zora
from zora.generate.pipeline import generate_rom
from zora.rom import level_encoding
from zora.rom.base_rom import remember_repo_base_rom
from zora.rom.revision import Revision, identify_rom

NAME = "La Hora De ZORA"
TETRAS_ZORA_FLAGS = "22.ioO7cp2B2eFH"
# The Z1R fields that differ from Consternation (the MVP baseline), each (code, Consternation's value, the preset's)
FROM_CONSTERNATION = {
    "C03": (4, 2),      # Hint Type: Mixed -> Community
    "C06": (3, 2),      # Item Shuffle: Full -> Intra-Dungeon
    "C17": (1, 2),      # Max Start Items: 0 -> 1, so the one chosen start item, the wood arrow, is kept
    "B09": (1, 0),      # Extra Candles: On -> Off
    "B71": (0, 1),      # Start Wood Arrow: Off -> On
}
# Every ZORA flag away from its default, by field name
ZORA_ON = {
    "randomize_magical_sword": 1, "randomize_letter": 1, "magical_sword_hearts_highest": 11,
    "progressive_items": 1, "shop_items_in_pool": 1, "shuffle_blue_potion": 1, "extra_raft_blocks": 1,
    "speed_up_dungeon_transitions": 1, "speed_up_heart_fill": 1, "recorder_kills_pols_voice": 1,
    "compass_chime": 1, "item_counter": 1, "pegasus_boots": 1, "show_item_pickups": 1,
}
GRADUATED = ("item_counter", "triforce_shuffle", "map_compass_shuffle", "show_item_pickups")
SEEDS = (1, 2, 3)
# Without the private encoder (the release tree) every string with Encode level data on, Consternation's and this
# preset's, is refused for that alone; that refusal is not the preset's.
ENCODER_MISSING = f"{level_encoding.LABEL}: {form.NOT_AVAILABLE_TEXT}"


def _differences(first: ZoraFlags, second: ZoraFlags) -> dict[str, tuple[object, object]]:
    return {field.name: (getattr(first, field.name), getattr(second, field.name)) for field in fields(first)
            if getattr(first, field.name) != getattr(second, field.name)}


def _refusals(state: dict) -> list[str]:
    """The page's generation refusals, the missing encoder's aside."""
    return [reason for reason in state["generateRefusals"] if reason != ENCODER_MISSING]


def test_the_preset_is_on_the_menu_last_with_its_two_strings() -> None:
    preset = PRESET_LIST[-1]
    assert (preset.key, preset.name, preset.flags, preset.zora, preset.hidden) == (
        "lahoradezora", NAME, "oIcvPD4avxVX6Dp2A3GR3TKC3ncf2PZFmNSTB", "24.cP!!Rg3Y5kUV!", False)
    menu = form.presets()[-1]
    assert (menu["name"], menu["label"], menu["flags"], menu["zoraFlags"]) == (
        NAME, NAME, LA_HORA_DE_ZORA_FLAGS, LA_HORA_DE_ZORA_ZORA_FLAGS)


def test_the_z1r_string_is_consternation_with_tetras_five_changes() -> None:
    page = form.form_state(LA_HORA_DE_ZORA_FLAGS)["fields"]
    baseline = form.form_state(MVP_BASELINE)["fields"]
    changed = {field_id: (baseline[field_id]["value"], state["value"]) for field_id, state in page.items()
               if state["value"] != baseline[field_id]["value"]}
    assert changed == FROM_CONSTERNATION
    assert decode(LA_HORA_DE_ZORA_FLAGS) == decode(MVP_BASELINE).updated(
        options={code: new for code, (_, new) in FROM_CONSTERNATION.items() if code.startswith("C")},
        toggles={code: new for code, (_, new) in FROM_CONSTERNATION.items() if code.startswith("B")})


def test_the_zora_string_is_tetras_with_show_item_pickups_on() -> None:
    tetras, preset = decode_zora(TETRAS_ZORA_FLAGS), decode_zora(LA_HORA_DE_ZORA_ZORA_FLAGS)
    assert _differences(tetras, preset) == {"show_item_pickups": (0, 1)}
    assert preset == replace(tetras, show_item_pickups=ThreeState.ON)
    assert {name: value for name, (_, value) in _differences(ZoraFlags(), preset).items()} == ZORA_ON


def test_the_preset_loads_whole_with_no_beta_setting_and_no_refusal() -> None:
    state = form.form_state(LA_HORA_DE_ZORA_FLAGS, LA_HORA_DE_ZORA_ZORA_FLAGS)
    assert (state["flags"], state["zora"]["flags"]) == (LA_HORA_DE_ZORA_FLAGS, LA_HORA_DE_ZORA_ZORA_FLAGS)
    assert (state["refusals"], state["adjustments"], _refusals(state), state["beta"]) == ([], [], [], [])
    assert state["preset"] == NAME
    assert form.beta_settings_used(LA_HORA_DE_ZORA_FLAGS, LA_HORA_DE_ZORA_ZORA_FLAGS) == []


@pytest.mark.parametrize("value", (1, 2))
@pytest.mark.parametrize("name", GRADUATED)
def test_each_graduated_flag_is_out_of_beta(name: str, value: int) -> None:
    """No value of the flag is beta, so the page offers every value with Enable Beta Flags off: each value away from
    Off (On and Random; Between levels and Anywhere for the two level-item shuffles) loads on Consternation using no
    beta setting and with no refusal."""
    assert name not in form.beta_values()
    assert name not in form.metadata()["beta"]["values"]
    state = form.zora_form_change(MVP_BASELINE, {name: value})
    assert state["zora"]["values"][name] == value
    assert (state["beta"], _refusals(state)) == ([], [])
    assert form.beta_settings_used(MVP_BASELINE, state["zora"]["flags"]) == []


@needs_base_rom
@needs_encoder
@pytest.mark.parametrize("seed", SEEDS)
def test_the_preset_generates_on_prg0(seed: int) -> None:
    rom = generate_rom(LA_HORA_DE_ZORA_FLAGS, seed, remember_repo_base_rom(),
                       zora_flag_string=LA_HORA_DE_ZORA_ZORA_FLAGS)
    assert (rom.flag_string, rom.zora_flag_string, rom.encode_level_data) == (
        LA_HORA_DE_ZORA_FLAGS, LA_HORA_DE_ZORA_ZORA_FLAGS, True)


@needs_both
@needs_encoder
@pytest.mark.parametrize("seed", SEEDS)
def test_the_preset_generates_on_prg1_as_the_same_game(seed: int) -> None:
    """A PRG1 base makes the same game: the same seed code, a ROM of the same size, read as PRG1's."""
    prg0_rom = generate_rom(LA_HORA_DE_ZORA_FLAGS, seed, remember_repo_base_rom(),
                            zora_flag_string=LA_HORA_DE_ZORA_ZORA_FLAGS)
    prg1_base = prg1()
    assert identify_rom(prg1_base).revision is Revision.PRG1
    prg1_rom = generate_rom(LA_HORA_DE_ZORA_FLAGS, seed, prg1_base, zora_flag_string=LA_HORA_DE_ZORA_ZORA_FLAGS)
    assert prg1_rom.code == prg0_rom.code
    assert len(prg1_rom.rom) == len(prg0_rom.rom) and prg1_rom.rom != prg0_rom.rom
