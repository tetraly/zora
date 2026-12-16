"""The web page's flag form (zora/flags/form.py): the metadata the worker
hands the page matches zora/flags/, and the page's data path (metadata ->
controls -> string) round-trips every preset. No browser: the controls are
simulated as the page builds them, one string value per field id."""
import json
import re
from pathlib import Path

import pytest

from zora.flags import form as flag_form
from zora.flags import codec
from zora.flags import dependencies
from zora.flags import fields as flags_fields
from zora.flags import presets as flags_presets
from zora.flags import support
from zora.rom import level_encoding
from zora.flags import zora_flags
from zora.flags.fields import Level9Requirement, OptionField, ThreeState, ToggleField

REPO = Path(__file__).resolve().parent.parent
WORKER = REPO / "web" / "zora-worker.js"
PAGE_SCRIPT = REPO / "web" / "zora-web.js"


@pytest.fixture(params=["installed", "absent"])
def build(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> str:
    """Both builds: with the private level-encoding module and without it."""
    if request.param == "absent":
        monkeypatch.setattr(level_encoding, "_ENCODER", None)
    elif not level_encoding.is_available():
        pytest.skip("needs the encoder")
    return str(request.param)


def worker_metadata() -> dict:
    """The metadata as the worker receives it: through JSON."""
    received: dict = json.loads(json.dumps(flag_form.metadata()))
    return received


def worker_state(flag_string: str) -> dict:
    state: dict = json.loads(json.dumps(flag_form.form_state(flag_string)))
    return state


def controls_from(metadata: dict, state: dict) -> dict[str, str]:
    """What the page's controls hold after it renders a state: one control
    per metadata field, set to the state's value, read back as a string."""
    controls = {}
    for field in metadata["fields"]:
        value = state["fields"][field["id"]]["value"]
        assert value in [entry["value"] for entry in field["values"]], (field["id"], value)
        controls[field["id"]] = str(value)
    return controls


def page_only_values(field_id: str) -> list[int]:
    """The page's choices no Z1R string holds: Item Shuffle's Random (No Vanilla), Random with a ZORA flag
    (flag_form.ITEM_SHUFFLE_NO_VANILLA_CHOICE; tests/test_item_shuffle_no_vanilla.py)."""
    if field_id == flags_fields.PRINT_QUEST_INFO.id:       # Spoiler Log Detail Level's Medium and Full
        return [flag_form.SPOILER_MEDIUM_CHOICE, flag_form.SPOILER_FULL_CHOICE]
    return [flag_form.ITEM_SHUFFLE_NO_VANILLA_CHOICE] if field_id == flags_fields.ITEM_SHUFFLE_SCOPE.id else []


def test_metadata_fields_match_flags_module() -> None:
    metadata = worker_metadata()
    fields = metadata["fields"]
    expected: list[OptionField | ToggleField] = [*flags_fields.OPTION_FIELDS, *flags_fields.TOGGLE_FIELDS]
    assert [field["id"] for field in fields] == [field.id for field in expected]
    for entry, field in zip(fields, expected):
        assert entry["setting"] == field.setting
        if isinstance(field, OptionField):
            assert entry["kind"] == "option"
            assert entry["slots"] == field.slots
            assert [v["value"] for v in entry["values"]] == [*range(field.count), *page_only_values(field.id)]
            assert entry["randomValues"] == [*sorted(field.random_choices), *page_only_values(field.id)]
        else:
            assert entry["kind"] == "toggle"
            # Encode level data is a two-state switch (owner ruling, 2026-10-06)
            states = ((ThreeState.OFF, ThreeState.ON) if field == flags_fields.ENCODE_LEVEL_DATA
                      else tuple(ThreeState))
            values = [int(state) for state in states]
            if field == flags_fields.PRINT_QUEST_INFO:        # None, Basic, Medium, Full, Random
                values = [int(ThreeState.OFF), int(ThreeState.ON), *page_only_values(field.id), int(ThreeState.POSSIBLE)]
            assert [v["value"] for v in entry["values"]] == values
        assert all(v["label"] for v in entry["values"])
        assert len({v["label"] for v in entry["values"]}) == len(entry["values"]), field.id
    assert metadata["alphabet"] == codec.ALPHABET
    assert metadata["defaultFlags"] == flags_presets.MVP_BASELINE_LEVEL_ENCODING_OFF


def test_metadata_support_matrix_matches_flags_module() -> None:
    """The baseline value, the turn-off values (FL-OFF-07), the alternative values (FL-ALT, owner
    ruling) and, where both values of a three-state field are supported, its "?" (B23's off with B22
    on too since the 2026-10-28 export: PS-MERCH-05)."""
    baseline = support.mvp_baseline_settings()
    both = [ThreeState.OFF, ThreeState.ON, ThreeState.POSSIBLE]
    for entry in worker_metadata()["fields"]:
        field_id = entry["id"]
        if field_id == flags_fields.ENCODE_LEVEL_DATA.id:
            assert entry["supportedValues"] == [ThreeState.OFF, ThreeState.ON]     # never "?"
        elif entry["kind"] == "option":
            expected = ({baseline.option(field_id)} | support.TURN_OFF_OPTIONS.get(field_id, frozenset())
                        | support.ALTERNATIVE_OPTIONS.get(field_id, frozenset()))
            # a random index whose every outcome is produced (C01 = 4, OW-QST-06)
            expected |= {index for index, outcomes in flags_fields.OPTIONS_BY_ID[field_id].random_choices.items()
                         if set(outcomes) <= expected}
            assert entry["supportedValues"] == [*sorted(expected), *page_only_values(field_id)]
        elif field_id in support.TURN_OFF_TOGGLES_NOT_RANDOM:
            assert entry["supportedValues"] == [ThreeState.OFF, ThreeState.ON]     # B29, B02: no "?" (FL-SUP-01)
        elif (field_id in support.TURN_OFF_TOGGLES or field_id in support.OWNER_TURN_OFF_TOGGLES
              or field_id in support.SPEC_TURN_OFF_TOGGLES
              or field_id in support.ALTERNATIVE_TOGGLES):
            assert entry["supportedValues"] == [*both, *page_only_values(field_id)]
        else:
            assert entry["supportedValues"] == [baseline.toggle(field_id)]


def test_metadata_level_encoding_text_is_the_owners(build: str) -> None:
    metadata = worker_metadata()
    encode = next(f for f in metadata["fields"] if f["id"] == metadata["encodeLevelData"])
    assert encode["label"] == "Encode level data" == metadata["levelEncoding"]["label"]
    assert encode["help"] == level_encoding.HELP_TEXT == metadata["levelEncoding"]["help"]
    assert metadata["levelEncoding"]["available"] == level_encoding.is_available()
    assert metadata["levelEncoding"]["unavailable"] == "Not available in this build"


def test_metadata_presets_are_the_spec_presets(build: str) -> None:
    """The menu (owner, beta 5): the MVP baseline and variants A and C as Consternation,
    Consternation Remastered and Hopla, each with level encoding on as published; then CP-5
    (Consternation without level encoding), All Swords No Boards and Vanilla (2026-10-17), then
    OHK0HPla Remastered, TTP5: Muffle Rug and TTP5: Pick 5 (2026-10-18), then TTP5: Uphill Battle and
    SGLive Onsite 2026 (beta 8), then Zora The Explorer weeks 1 to 5 and Consternation Plus (2026-11-17), then La Hora De ZORA (2026-12-15).
    Random% (variant B) and variant A without level encoding stay in presets.py, off the menu."""
    presets = worker_metadata()["presets"]
    assert [(p["name"], p["label"]) for p in presets] == [
        ("MVP baseline", "Consternation"), ("Published variant A", "Consternation Remastered"),
        ("Published variant C", "Hopla"), ("MVP baseline, level encoding off", "Consternation without level encoding"),
        ("All Swords No Boards", "All Swords No Boards"), ("Vanilla", "Vanilla"),
        ("OHK0HPla Remastered", "OHK0HPla Remastered"), ("TTP5: Muffle Rug", "TTP5: Muffle Rug"),
        ("TTP5: Pick 5", "TTP5: Pick 5"), ("TTP5: Uphill Battle", "TTP5: Uphill Battle"),
        ("SGLive Onsite 2026", "SGLive Onsite 2026"),
        *((f"Zora The Explorer Week {week}", f"Zora The Explorer Week {week}") for week in range(1, 6)),
        ("Consternation Plus", "Consternation Plus"), ("La Hora De ZORA", "La Hora De ZORA")]
    encoded = presets[:3]
    assert [p["flags"] for p in encoded] == [codec.canonicalize(flags_presets.PRESETS[p["name"]]) for p in encoded]
    assert all(codec.decode(p["flags"]).toggle(flags_fields.ENCODE_LEVEL_DATA) is ThreeState.ON for p in encoded)
    assert presets[3]["flags"] == flags_presets.MVP_BASELINE_LEVEL_ENCODING_OFF and presets[3]["available"]
    shown = {p["flags"] for p in presets}
    assert flags_presets.PUBLISHED_VARIANT_B not in shown and flags_presets.PUBLISHED_VARIANT_A_LEVEL_ENCODING_OFF not in shown
    # variant B is produced since the beta 8 export (C03 = 6, B37 "?"); it stays off the menu
    assert not any(reason.startswith("not produced: ")
                   for reason in flag_form.generation_refusals(flags_presets.PUBLISHED_VARIANT_B, ""))
    # variants A (C01 = 2 and C06 = 2) and C (Hopla: Mixed + Shapes, C02 = 4, with level encoding on
    # second-quest dungeons since 2026-10-12) are produced and encode their level data, as
    # Consternation does
    if build == "installed":
        assert all(p["available"] and p["reason"] is None for p in encoded)
    else:
        assert presets[0]["reason"] == "Encode level data: not available in this build"
        assert all(not p["available"] and p["reason"] == presets[0]["reason"] for p in encoded)


def test_metadata_lists_every_rule_the_check_can_give() -> None:
    listed = {rule["rule"] for rule in worker_metadata()["dependencyRules"]}
    zero = flags_fields.Settings.zero()
    breaking = [
        zero.updated(options={"C12": flags_fields.PinnedItem.LADDER}),
        zero.updated(options={"C11": 3, "C13": 3}),
        zero.updated(toggles={"B41": ThreeState.ON, "B46": ThreeState.ON}),
        zero.updated(options={"C26": flags_fields.PinnedItem.BOW}),             # B25 off: rule 5
        zero.updated(toggles={"B26": ThreeState.ON}),
        zero.updated(toggles={"B36": ThreeState.ON}),
    ]
    given = {refusal.rule for settings in breaking for refusal in dependencies.check_dependencies(settings)}
    # FL-DEP-02's rules change settings instead of refusing (rule 1's coin, OW-CAVE-10; rule 2's, beta
    # 8; rule 3's, the 2026-10-22 export; rule 4 always)
    assert given == listed - {"FL-DEP-02 rule 1", "FL-DEP-02 rule 2", "FL-DEP-02 rule 3", "FL-DEP-02 rule 4"}
    assert not dependencies.check_dependencies(zero.updated(toggles={"B02": ThreeState.ON}))


@pytest.mark.parametrize("name", [*flags_presets.PRESETS, "CP-5"])
def test_preset_round_trips_through_the_controls(name: str) -> None:
    preset = flags_presets.PRESETS.get(name, flags_presets.MVP_BASELINE_LEVEL_ENCODING_OFF)
    metadata = worker_metadata()
    state = worker_state(preset)
    assert state["ok"]
    controls = controls_from(metadata, state)
    assert flag_form.flags_from_values(controls) == codec.canonicalize(preset) == state["flags"]


def test_pasted_string_is_shown_canonical_and_bad_strings_show_the_decoders_error() -> None:
    state = worker_state("0" + flags_presets.MVP_BASELINE)
    assert state["flags"] == flags_presets.MVP_BASELINE and state["preset"] == "MVP baseline"
    def without_zora(state: dict) -> dict:
        return {key: value for key, value in state.items() if key != "zora"}
    assert without_zora(worker_state("abc?")) == {"ok": False, "error": "Flag string: invalid character '?'"}
    assert without_zora(worker_state("")) == {"ok": False, "error": "Flag string: empty string"}


RANGE_FIELDS = (flags_fields.PIECE_RANGE_LOW.id, flags_fields.PIECE_RANGE_HIGH.id)


def test_fields_at_their_only_produced_value_are_disabled_with_the_reason() -> None:
    state = worker_state(flags_presets.MVP_BASELINE_LEVEL_ENCODING_OFF)
    assert state["generateRefusals"] == []
    selectable = {*support.TURN_OFF_TOGGLES, *support.SPEC_TURN_OFF_TOGGLES, *support.OWNER_TURN_OFF_TOGGLES,
                  *support.TURN_OFF_OPTIONS,
                  *support.ALTERNATIVE_OPTIONS, *support.ALTERNATIVE_TOGGLES}
    for field_id, field in state["fields"].items():
        if field_id == flags_fields.ENCODE_LEVEL_DATA.id:
            assert not field["disabled"] or not level_encoding.is_available()
        elif field_id in RANGE_FIELDS:
            # read only by Level 9 Entry's Triforce Range and Specific Triforces: locked, with why
            assert field["disabled"] and field["reason"] == flag_form.RANGE_UNUSED_TEXT, field_id
        elif field_id in selectable:
            produced = (support.TURN_OFF_OPTIONS.get(field_id, frozenset())
                        | support.ALTERNATIVE_OPTIONS.get(field_id, frozenset())
                        | support.ALTERNATIVE_TOGGLES.get(field_id, frozenset())) or {ThreeState.OFF}
            assert not field["disabled"], field_id
            assert all(text != "Not produced by ZORA yet" for value, text in field["blocked"].items()
                       if int(value) in produced), field_id
        else:
            assert field["disabled"] and field["reason"] == "Not produced by ZORA yet", field_id


def test_fl_dep_06_b23_can_be_set_whatever_b22_is_and_is_kept_as_given() -> None:
    """FL-DEP-06: the string is kept as pasted, with no note, and B23 can be set to each of its
    values, with B22 off or on (PS-MERCH-05, the 2026-10-28 export)."""
    cp5 = codec.decode(flags_presets.MVP_BASELINE_LEVEL_ENCODING_OFF)
    for merchants, toll in ((merchants, toll) for merchants in (ThreeState.OFF, ThreeState.ON) for toll in ThreeState):
        pasted = codec.encode(cp5.updated(toggles={"B22": merchants, "B23": toll}))
        state = worker_state(pasted)
        assert state["flags"] == pasted and state["adjustments"] == [] and state["generateRefusals"] == []
        b23 = state["fields"]["B23"]
        assert b23["value"] == toll and not b23["disabled"] and not b23["problem"] and b23["blocked"] == {}


def test_a_pasted_unproduced_value_stays_editable_and_generation_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """A value ZORA does not produce, pasted: the control stays editable, off can be picked, and
    generation is refused naming it. Since the 2026-10-28 export every toggle value is produced on
    the baseline (Mirrored Overworld, B06, is accepted and postponed), so Add Bridges to the River
    (B87) on is made unproduced here."""
    toggles = {**support.ALTERNATIVE_TOGGLES}
    del toggles["B87"]
    monkeypatch.setattr(support, "ALTERNATIVE_TOGGLES", toggles)
    flag_form.supported_values.cache_clear()
    try:
        pasted = codec.encode(codec.decode(flags_presets.MVP_BASELINE_LEVEL_ENCODING_OFF).updated(
            toggles={"B87": ThreeState.ON}))
        state = worker_state(pasted)
        b87 = state["fields"]["B87"]
        assert not b87["disabled"] and b87["reason"] == flag_form.CURRENT_NOT_PRODUCED_TEXT
        assert "0" not in b87["blocked"]                 # a produced value (off) can be picked
        assert state["generateRefusals"] == ["not produced: B87 (" + flags_fields.TOGGLES_BY_ID["B87"].setting + ")"]
    finally:
        flag_form.supported_values.cache_clear()


@pytest.mark.skipif(not level_encoding.is_available(), reason="needs the encoder")
def test_published_variant_c_is_produced() -> None:
    """Every value of variant C (Hopla) is produced since Mixed + Shapes (C02 = 4), and its level
    encoding works with second-quest dungeons since 2026-10-12 (GameWorld.store_second_quest_sets_in_first_quest_slots),
    so variant C generates."""
    state = worker_state(flags_presets.PUBLISHED_VARIANT_C)
    assert all(field["reason"] != flag_form.CURRENT_NOT_PRODUCED_TEXT for field in state["fields"].values())
    assert state["generateRefusals"] == []


@pytest.mark.skipif(not level_encoding.is_available(), reason="needs the encoder")
def test_published_variant_a_is_produced() -> None:
    """C01 = 2 and C06 = 2 (spec change L15) and the alternative values (FL-ALT-02 to FL-ALT-04,
    owner ruling) are produced, so variant A generates."""
    state = worker_state(flags_presets.PUBLISHED_VARIANT_A)
    assert state["generateRefusals"] == []
    for field_id in ("C01", "C03", "C06", "C16", "C20"):
        assert state["fields"][field_id]["reason"] != flag_form.CURRENT_NOT_PRODUCED_TEXT, field_id


def test_a_choice_that_breaks_a_rule_is_blocked_with_the_rules_message() -> None:
    # From the zero string: pinning the Ladder to the coast cave breaks FL-DEP-01 rule 1.
    state = worker_state("0")
    assert state["fields"]["C12"]["blocked"]["5"] == "FL-DEP-01 rule 1: the Ladder cannot be pinned to the coast cave"
    # FL-DEP-02 rule 1 flips a coin per seed (OW-CAVE-10) and never blocks
    assert "1" not in state["fields"]["B02"]["blocked"]
    values = controls_from(worker_metadata(), state)
    values["C12"] = "5"
    changed = flag_form.form_change("0", values)
    assert changed["flags"] == "0" and changed["blockedChange"].startswith("FL-DEP-01 rule 1")
    values["C12"] = "3"
    assert flag_form.form_change("0", values)["flags"] == codec.encode(
        flags_fields.Settings.zero().updated(options={"C12": 3}))


def test_level_encoding_choice_follows_the_build(build: str) -> None:
    encode = flags_fields.ENCODE_LEVEL_DATA.id
    off = worker_state(flags_presets.MVP_BASELINE_LEVEL_ENCODING_OFF)["fields"][encode]
    on = worker_state(flags_presets.MVP_BASELINE)
    if level_encoding.is_available():
        assert "1" not in off["blocked"] and on["generateRefusals"] == []
    else:
        assert off["blocked"]["1"] == "Not available in this build"
        assert on["fields"][encode]["reason"] == "Not available in this build"
        assert not on["fields"][encode]["disabled"]          # it can still be turned off
        assert on["generateRefusals"] == ["Encode level data: Not available in this build"]


def test_page_has_no_field_list_of_its_own() -> None:
    """The page builds its controls from the metadata: no field ids, option
    labels or preset strings are written in its JavaScript."""
    worker = WORKER.read_text()
    page = PAGE_SCRIPT.read_text()
    assert "flag_form.metadata()" in worker and "flag_form.form_state(" in worker
    for script in (worker, page):
        assert not re.search(r"""["'][BC]\d\d["']""", script)
        for preset in flags_presets.PRESETS.values():
            assert preset not in script


def test_a_pasted_question_mark_on_level_encoding_is_read_as_off_with_a_notice() -> None:
    """Owner rulings (2026-10-06, 2026-10-22) and FP-TOURNEY-01: Encode level data is on or off on the
    page, which never offers "?". A pasted "?" is accepted, shown with a notice, and read as off."""
    question = codec.encode(codec.decode(flags_presets.MVP_BASELINE_LEVEL_ENCODING_OFF).updated(
        toggles={flags_fields.ENCODE_LEVEL_DATA.id: ThreeState.POSSIBLE}))
    state = flag_form.form_state(question)
    field = state["fields"][flags_fields.ENCODE_LEVEL_DATA.id]
    assert not field["problem"] and field["notice"] == support.ENCODE_LEVEL_DATA_RANDOM_NOTICE
    assert state["generateRefusals"] == [] and state["notices"] == [support.ENCODE_LEVEL_DATA_RANDOM_NOTICE]
    assert ThreeState.POSSIBLE not in flag_form.field_values(flags_fields.ENCODE_LEVEL_DATA)


# Level 9 Entry (C08; FP-TRIF-02 to FP-TRIF-06): Triforce Range is read only under Triforce Range and
# Specific Triforces (and Random); Level 9 Entrance = Level 4 sword decides the entrance itself
LEVEL_4_SWORD_ENTRANCE = zora_flags.encode(zora_flags.ZoraFlags(
    progressive_items=True, add_l4_sword=ThreeState.ON, l4_sword_in_level_2=True, level_9_entrance_sword=True))


def level_9_entry_flags(c08: int) -> str:
    return codec.encode(codec.decode(flags_presets.MVP_BASELINE_LEVEL_ENCODING_OFF).updated(options={"C08": c08}))


def test_the_page_locks_triforce_range_unless_level_9_entry_reads_it() -> None:
    """The beta 7 report: a player set Triforce Range under 8 triforces and still needed eight."""
    for c08 in range(13):
        fields = flag_form.form_state(level_9_entry_flags(c08))["fields"]
        reads = c08 in (Level9Requirement.RANDOM_COUNT_IN_RANGE, Level9Requirement.SPECIFIC_PIECES,
                        Level9Requirement.RANDOM)
        for field_id in ("C24", "C25"):
            assert fields[field_id]["disabled"] is not reads, (c08, field_id)
            assert (fields[field_id]["reason"] == flag_form.RANGE_UNUSED_TEXT) is not reads
        assert not fields["C08"]["disabled"]


def test_the_page_locks_level_9_entry_under_the_level_4_sword_entrance() -> None:
    state = flag_form.form_state(level_9_entry_flags(0), LEVEL_4_SWORD_ENTRANCE)["fields"]["C08"]
    assert state["disabled"] and state["reason"] == flag_form.LEVEL_9_ENTRY_BY_SWORD_TEXT
