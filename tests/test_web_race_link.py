"""The page's ?race= link (web/zora-web.js raceRoom, raceSettings, lookupRace): zora.gg/?race=<room>
loads a racetime.gg zora room's seed and both flag strings from the race info the race bot wrote
(TTPBot's and ZoraBot's formats), reads only the bot's part of it, and says why when it can't."""
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parent.parent
PAGE_SCRIPT = (REPO / "web" / "zora-web.js").read_text()
CONSTANTS = ("MULTIWORLD", "LINK_FLAGS", "LINK_ZORA_FLAGS", "LINK_MODE", "LINK_SEED", "SEED_LIMIT", "LINK_RACE",
             "RACETIME_CATEGORY", "RACE_LOOKUP_TIMEOUT_MS")

TTPBOT = ("Seed: 6400298810089217922 - Flags: 143oNtDD4PAvB!U8nSk4mxFW0br2w5YUspe7sx - ZORA: 10.JpaUYAv - "
          "https://zora.gg/?flags=143oNtDD4PAvB%21U8nSk4mxFW0br2w5YUspe7sx&zora=10.JpaUYAv&seed=6400298810089217922"
          " - Hash: Compass Bow Meat PB")
TTPBOT_NO_ZORA = ("Seed: 1234 - Flags: oIbnRjuMUKqwdnOXzOMO7PuDtwAvU3boJnaXW - ZORA: none - "
                  "https://zora.gg/?flags=oIbnRjuMUKqwdnOXzOMO7PuDtwAvU3boJnaXW&seed=1234")
ZORABOT = ("Zora The Explorer Week 1 - Seed: 8880925278126447828 - Z1R Flags: 143oNtDD4PAvB!U8nSk4yS8L09lgT10vRVe7sx"
           " - ZORA Flags: 10.J2EGOED - https://zora.gg/?flags=143oNtDD4PAvB%21U8nSk4yS8L09lgT10vRVe7sx"
           "&zora=10.J2EGOED&seed=8880925278126447828")
ROOM = "magic-boomstick-5167"


def page_function(name: str) -> str:
    match = re.search(rf"^(?:async )?function {name}\(.*?^}}\n", PAGE_SCRIPT, re.MULTILINE | re.DOTALL)
    assert match, name
    return match.group(0)


def run(script: str) -> Any:
    """The page's link constants and race functions, then `script`, in Node; its JSON output."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is not installed")
    constants = [re.search(rf"^const {name} = .*;$", PAGE_SCRIPT, re.MULTILINE) for name in CONSTANTS]
    assert all(constants)
    functions = map(page_function, ("validSeed", "raceRoom", "raceSettings", "lookupRace", "askRacetime"))
    source = "\n".join([*(match.group(0) for match in constants if match), *functions, script])
    return json.loads(subprocess.run([node, "-e", source], capture_output=True, text=True, check=True).stdout)


def test_the_room_a_link_names() -> None:
    cases = {
        f"?race={ROOM}": ROOM,
        f"?race=zora/Magic-Boomstick-5167": ROOM,
        f"?race=zora%2F{ROOM}&pyodide=0.29.5": ROOM,
        "": None,
        "?race=": None,
        "?race=magic": None,
        "?race=../etc": None,
        "?race=evil.example/x-1": None,
        "?race=" + "a-" * 50 + "a": None,
        # A link that names a flag string or a seed is that link, not the race's.
        f"?race={ROOM}&flags=abc": None,
        f"?race={ROOM}&zora=1.a": None,
        f"?race={ROOM}&seed=1": None,
        # Multiworld mode ignores it: Archipelago draws a multiworld's seed.
        f"?race={ROOM}&mode=multiworld": None,
        f"?mode=multiworld&race={ROOM}": None,
        f"?race={ROOM}&mode=single": ROOM,
    }
    answers = run(f"console.log(JSON.stringify({json.dumps(list(cases))}.map(raceRoom)));")
    assert dict(zip(cases, answers, strict=True)) == cases


def test_the_race_bots_race_info() -> None:
    answers = run(f"console.log(JSON.stringify({json.dumps([TTPBOT, TTPBOT_NO_ZORA, ZORABOT])}.map(raceSettings)));")
    assert answers == [
        {"flags": "143oNtDD4PAvB!U8nSk4mxFW0br2w5YUspe7sx", "zoraFlags": "10.JpaUYAv", "seed": "6400298810089217922"},
        {"flags": "oIbnRjuMUKqwdnOXzOMO7PuDtwAvU3boJnaXW", "zoraFlags": "", "seed": "1234"},
        {"flags": "143oNtDD4PAvB!U8nSk4yS8L09lgT10vRVe7sx", "zoraFlags": "10.J2EGOED", "seed": "8880925278126447828"},
    ]


def test_race_info_without_a_seed() -> None:
    cases = ["", "ZORA Weekly Race! Seed @ 6:50pm.", "Flags: abc", "Seed: 18446744073709551616 - Flags: abc",
             "Seed: 12 - ZORA: 10.Jpa"]
    assert run(f"console.log(JSON.stringify({json.dumps(cases)}.map(raceSettings)));") == [None] * len(cases)


def test_the_last_roll_counts() -> None:
    info = "Seed: 1 - Flags: old - ZORA: 1.old then Seed: 2 - Flags: new - ZORA: none"
    assert run(f"console.log(JSON.stringify(raceSettings({json.dumps(info)})));") == {
        "flags": "new", "zoraFlags": "", "seed": "2"}


LOOKUPS = """
const answer = (status, body) => async () => ({ status, ok: status >= 200 && status < 300, json: async () => body });
const blocked = (categoryUp) => async (url) => {
  if (url.endsWith("/zora/data") && categoryUp) return { status: 200, ok: true };
  throw new TypeError("Failed to fetch");
};
const room = "magic-boomstick-5167", name = "zora/" + room;
const urls = [];
const recording = async (url, options) => { urls.push([url, options]); return answer(200, { name, info_bot: TTPBOT })(); };
(async () => console.log(JSON.stringify({
  found: await lookupRace(room, recording),
  urls,
  hostOnly: await lookupRace(room, answer(200, { name, info_bot: "", info_user: TTPBOT, info: TTPBOT })),
  missing: await lookupRace(room, answer(404)),
  missingBlocked: await lookupRace(room, blocked(true)),
  down: await lookupRace(room, blocked(false)),
  error: await lookupRace(room, answer(500)),
  otherCategory: await lookupRace(room, answer(200, { name: "z1r/" + room, info_bot: TTPBOT })),
  unreadable: await lookupRace(room, async () => ({ status: 200, ok: true, json: async () => { throw new SyntaxError(); } })),
})))();
"""


def test_looking_a_race_up() -> None:
    answers = run(f"const TTPBOT = {json.dumps(TTPBOT)};\n" + LOOKUPS)
    assert answers["found"] == {"settings": {"flags": "143oNtDD4PAvB!U8nSk4mxFW0br2w5YUspe7sx",
                                             "zoraFlags": "10.JpaUYAv", "seed": "6400298810089217922"}}
    # The signal (lookupRace's time limit) is an AbortSignal, which JSON writes as {}.
    assert answers["urls"] == [[f"https://racetime.gg/zora/{ROOM}/data",
                                {"headers": {"Accept": "application/json"}, "signal": {}}]]
    assert answers["hostOnly"] == {"problem": f"No seed has been rolled in zora/{ROOM} yet."}
    assert answers["missing"] == answers["missingBlocked"] == {"problem": f"There is no race zora/{ROOM} on racetime.gg."}
    assert answers["down"] == {"problem": f"Could not reach racetime.gg to look up zora/{ROOM}."}
    assert answers["error"] == {"problem": f"racetime.gg answered 500 for zora/{ROOM}."}
    assert answers["otherCategory"] == {"problem": f"zora/{ROOM} is not a ZORA race."}
    assert answers["unreadable"] == {"problem": f"racetime.gg's answer for zora/{ROOM} could not be read."}


def test_the_page_starts_from_the_race() -> None:
    """The lookup starts with the page, and once Python is ready the race's settings load in place of
    the shared link's; they then replace ?race= in the address."""
    assert "const raceRequest = sharedRace ? lookupRace(sharedRace) : null;" in PAGE_SCRIPT
    assert re.search(r"if \(raceRequest\) \{\n\s+Promise\.all\(\[raceRequest, romRestored\]\)\.then\(\(\[race\]\) => "
                     r"applyRace\(race\)\);\n\s+\} else if \(sharedLink\.flags", PAGE_SCRIPT)
    apply = page_function("applyRace")
    assert "params.delete(LINK_RACE);" in apply
    assert "linkSeed = seed;" in apply


HUNG = """
const signals = [];
const hanging = (url, options) => { signals.push(options.signal); return new Promise(() => {}); };
const roomHangs = (url, options) => url.endsWith("/zora/data") ? hanging(url, options) : Promise.reject(new TypeError());
const room = "magic-boomstick-5167";
(async () => {
  const started = Date.now();
  const hung = await lookupRace(room, hanging, 50);
  const categoryHung = await lookupRace(room, roomHangs, 50);
  console.log(JSON.stringify({ hung, categoryHung, aborted: signals.map((signal) => signal.aborted),
                               ms: Date.now() - started, limit: RACE_LOOKUP_TIMEOUT_MS }));
})();
"""


def test_a_hung_racetime_gives_up() -> None:
    """A request that never answers ends after the time limit, cancelled, with the unreachable message;
    the page's limit is 10 s."""
    answers = run(HUNG)
    unreachable = {"problem": f"Could not reach racetime.gg to look up zora/{ROOM}."}
    assert answers["hung"] == answers["categoryHung"] == unreachable
    assert answers["aborted"] == [True, True]
    assert answers["ms"] < 2000
    assert answers["limit"] == 10000


def test_the_status_line_while_and_after_looking_up() -> None:
    """While the lookup runs the ready line says so, and says it again once the remembered ROM has been
    checked (useRom itself is unchanged); the race's outcome
    is written once the remembered ROM has been checked, so a failed lookup's reason is the line left
    showing (loadFlags and showState never write it)."""
    assert "let raceWaiting = sharedRace ? `Looking up race zora/${sharedRace}…` : null;" in PAGE_SCRIPT
    assert "(raceWaiting ? raceWaiting" in PAGE_SCRIPT
    assert "raceWaiting" not in page_function("useRom")
    assert ("const romRestored = restoreBaseRom().catch(() => {}).then(() => { if (raceWaiting) status(raceWaiting); });"
            in PAGE_SCRIPT)
    assert "Promise.all([raceRequest, romRestored]).then(([race]) => applyRace(race));" in PAGE_SCRIPT
    apply = page_function("applyRace")
    assert apply.index("raceWaiting = null;") < apply.index("status(")
    failed = apply[:apply.index("return;")]
    assert failed.index('status(`${race.problem} Starting with the default flags.`, "error");') \
        < failed.index("loadFlags(metadata.defaultFlags")
    for writer in ("loadFlags", "showState"):
        assert "status(" not in page_function(writer), writer


def test_generate_waits_for_the_flags() -> None:
    """Until a flag string has loaded (the race's, or the defaults after a failed lookup) there is no
    form, and Generate stays off: only showState sets it."""
    assert re.search(r"^let form = null;", PAGE_SCRIPT, re.MULTILINE)
    assert PAGE_SCRIPT.count("  form = state;") == 1 and "  form = state;" in page_function("showState")
    assert "return ready && baseRom && form && !flagsPending" in page_function("canGenerate")
