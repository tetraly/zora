"""Every ROM address a patch holds, as the assembler resolved it, that lands in code or data PRG1 moves or changes
is listed in zora/rom/revision.py, and each patch holding one has an emulator test on PRG0 and PRG1.

asm/address_references.json is written by the five patch builders (scripts/asm_patches.py address_references):
each relocated byte of a statement a patch changed, read from ca65's listing, is a word (an absolute operand,
`.ADDR`, `.WORD`) or half of an address (`#<X` with `#>X`, `.BYTE <X` with `.BYTE >X`, paired by their
expression however far apart), and anything else stops the build. It keeps every pair of halves and every word
into PRG1's moved or changed bytes. Each builder's check and fresh-build test keep it current, so these tests
read only the file: well under a second.

2.0.3's test build never swung the sword on PRG1 because the A button item's `LDA #>(WieldSword-1)` /
`LDY #<(WieldSword-1)` was in no list (docs/reports/postmortem-prg1-a-button.md); the byte scans in
tests/test_revision.py read only words, and the emulator tests ran on PRG0 only. Pieces written by Python rather
than assembled (NOT_ASSEMBLED) stay with test_revision.py's word scan."""
import ast
import importlib.util
import json
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from types import ModuleType

from zora.rom import asnb_patch_data, code_patch_data, flags2_patch_data, player_settings_data
from zora.rom.base_rom import piece_length
from zora.rom.revision import (
    CROSS_BANK_POINTERS,
    MOVED_POINTERS,
    PRG1_CHANGED,
    RUPEE_SPEED_BOOTS_CALL,
    SLOW_SPEED_BOOTS_CALL,
    SPLIT_POINTERS,
    Move,
    move_of,
    pointer_move,
)

REPO = Path(__file__).resolve().parent.parent
REFERENCES_FILE = REPO / "asm" / "address_references.json"
SETTINGS_BUILDER = REPO / "asm" / "settings" / "build.py"
TABLES = {"code ": code_patch_data.PATCHES, "2.0 flags ": flags2_patch_data.PATCHES, "ASNB ": asnb_patch_data.PATCHES}

# MOVED_POINTERS' sites in pieces Python writes, not the assembler (test_revision.py's word scan finds them).
NOT_ASSEMBLED = {
    SLOW_SPEED_BOOTS_CALL: "Red Bubble Curse's slow speed routine's `JSR BootsSpeed` (uphill_battle.slow_speed_code)",
    RUPEE_SPEED_BOOTS_CALL: "Rupees Affect Speed's routine's `JSR BootsSpeed` (small_settings.rupee_speed_writes)",
}

# Each patch holding an address PRG1 moves: an emulator test that runs on both releases ("FILE::TEST").
PRG1_EMULATOR_TESTS = {
    "code fp-aitem-01": "tests/test_a_item_emulator.py::test_a_swings_the_sword",
    "2.0 flags pegasus-boots": "tests/test_prg1_patches_emulator.py::test_pegasus_boots_run_faster",
    "2.0 flags retry-only": "tests/test_prg1_patches_emulator.py::test_retry_only_retries_at_once",
    "setting music=off": "tests/test_prg1_patches_emulator.py::test_music_off_silences_an_event_song_for_an_area_song",
    "setting select_swap=swap_only":
        "tests/test_prg1_patches_emulator.py::test_select_swap_only_draws_the_inventory_heading",
}
RELEASES = {"prg0", "prg1"}


@dataclass(frozen=True)
class Reference:
    """One entry of asm/address_references.json, its hex read back."""
    patch: str
    kind: str                       # "word" or "split"
    expression: str
    address: int                    # the CPU address it holds
    target: int | None              # the file offset that is (PRG0's layout), None for RAM
    sites: tuple[int, ...]          # a word's first byte; a pair's high byte then its low byte
    highs: tuple[int, ...] = ()
    lows: tuple[int, ...] = ()


def _offsets(values: list[str]) -> tuple[int, ...]:
    return tuple(int(value, 16) for value in values)


@cache
def references() -> tuple[Reference, ...]:
    found = []
    for patch, entries in json.loads(REFERENCES_FILE.read_text()).items():
        for entry in entries:
            sites = entry["sites"]
            target = int(entry["target"], 16) if entry["target"] else None
            common = {"patch": patch, "kind": entry["kind"], "expression": entry["expression"],
                      "address": int(entry["address"].lstrip("$"), 16), "target": target}
            if entry["kind"] == "split":
                highs, lows = _offsets(sites["high"]), _offsets(sites["low"])
                found.append(Reference(**common, sites=highs + lows, highs=highs, lows=lows))
            else:
                found.append(Reference(**common, sites=_offsets(sites)))
    return tuple(found)


def prg1_move(reference: Reference) -> Move | None:
    """The move holding what the address points at, or the byte after it (an address minus 1, for RTS)."""
    if reference.target is None:
        return None
    return move_of(reference.target) or move_of(reference.target + 1)


def into_prg1s_changes(reference: Reference) -> bool:
    """Whether the address points at (or one byte before) code or data PRG1 moves or changes."""
    return reference.target is not None and any(
        move_of(at) is not None or any(start <= at < end for start, end in PRG1_CHANGED)
        for at in (reference.target, reference.target + 1))


def prg1_references() -> list[Reference]:
    return [reference for reference in references() if into_prg1s_changes(reference)]


def test_every_address_into_prg1s_changes_is_listed() -> None:
    """A word must be in MOVED_POINTERS, a pair in SPLIT_POINTERS, each moved with the move holding its target
    (CROSS_BANK_POINTERS' bank and bias for a pointer into another bank); an address into bytes PRG1 changes
    but does not move has nothing to move to and fails here, to be looked at."""
    for reference in prg1_references():
        move = prg1_move(reference)
        assert move is not None, f"{reference}: points at bytes PRG1 changes without moving them"
        if reference.kind == "word":
            site = reference.sites[0]
            assert site in MOVED_POINTERS, f"{reference.patch}: {reference.expression} at 0x{site:05X} not listed"
            assert pointer_move(site, reference.address) == move, f"{reference}: listed with another bank or bias"
        else:
            listed = [pointer for pointer in SPLIT_POINTERS
                      if ((pointer.high,), (pointer.low,)) == (reference.highs, reference.lows)]
            assert listed, (f"{reference.patch}: {reference.expression}'s halves "
                            f"{[f'0x{site:05X}' for site in reference.sites]} not in SPLIT_POINTERS")
            assert listed[0].move(reference.address) == move, f"{reference}: listed with another bank or bias"


def test_every_listed_pointer_is_one_the_assembler_resolved() -> None:
    """The other way: each of MOVED_POINTERS and SPLIT_POINTERS is in the record (or written by Python), so no
    entry outlives its patch."""
    words = {reference.sites[0] for reference in prg1_references() if reference.kind == "word"}
    assert set(MOVED_POINTERS) == words | set(NOT_ASSEMBLED)
    assert set(CROSS_BANK_POINTERS) <= words
    pairs = {(reference.highs, reference.lows) for reference in prg1_references() if reference.kind == "split"}
    assert {((pointer.high,), (pointer.low,)) for pointer in SPLIT_POINTERS} == pairs


@cache
def settings_builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("settings_build_references", SETTINGS_BUILDER)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def written_by_patch() -> dict[str, set[int]]:
    """Each recorded patch's written bytes, from the patch tables ("setting NAME=CHOICE": the choices with a folder)."""
    written = {f"{prefix}{name}": {offset + index for offset, piece in pieces for index in range(piece_length(piece))}
               for prefix, table in TABLES.items() for name, pieces in table.items()}
    for setting in settings_builder().SETTINGS:
        for choice, folder in setting.choices.items():
            if folder:
                pieces = player_settings_data.SETTINGS[setting.name][choice]
                written[f"setting {setting.name}={choice}"] = {
                    offset + index for offset, piece in pieces for index in range(piece_length(piece))}
    return written


def test_the_record_covers_every_patch_and_its_sites_are_the_patchs() -> None:
    """Every assembled patch has an entry (a new patch without one fails), and each address's sites are bytes
    that patch writes, so the record is no older than the patch tables."""
    written = written_by_patch()
    recorded = {reference.patch for reference in references()}
    assert set(json.loads(REFERENCES_FILE.read_text())) == set(written)
    for reference in references():
        assert reference.patch in recorded
        assert set(reference.sites) <= written[reference.patch], reference


def _parametrized_releases(path: Path, test: str) -> set[str]:
    """The values `test` in `path` is parametrized with as "revision" (a literal, or a module-level tuple)."""
    module = ast.parse(path.read_text())
    constants = {target.id: node.value for node in module.body if isinstance(node, ast.Assign)
                 for target in node.targets if isinstance(target, ast.Name)}
    function = next((node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == test), None)
    assert function is not None, f"{path.name}::{test} is missing"
    for decorator in function.decorator_list:
        if isinstance(decorator, ast.Call) and getattr(decorator.func, "attr", "") == "parametrize" \
                and isinstance(decorator.args[0], ast.Constant) and decorator.args[0].value == "revision":
            values = decorator.args[1]
            values = constants.get(values.id, values) if isinstance(values, ast.Name) else values
            return set(ast.literal_eval(values))
    return set()


def flagged_patches() -> Iterator[str]:
    yield from sorted({reference.patch for reference in prg1_references()})


def test_each_patch_into_prg1s_moves_has_an_emulator_test_on_both_releases() -> None:
    """A patch holding an address PRG1 moves needs an emulator test that runs on PRG0 and PRG1, named in
    PRG1_EMULATOR_TESTS and parametrized over "revision" with both."""
    for patch in flagged_patches():
        assert patch in PRG1_EMULATOR_TESTS, (
            f"{patch} holds an address PRG1 moves: give it an emulator test on PRG0 and PRG1 and name it in "
            "PRG1_EMULATOR_TESTS")
        file, test = PRG1_EMULATOR_TESTS[patch].split("::")
        assert (REPO / file).exists(), f"{patch}: {file} is missing"
        assert _parametrized_releases(REPO / file, test) >= RELEASES, f"{patch}: {test} does not run on both"
    assert set(PRG1_EMULATOR_TESTS) == set(flagged_patches())
