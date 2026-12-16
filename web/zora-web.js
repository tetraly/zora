// ZORA in the browser: the page side. Pyodide and the generator run in a
// Web Worker (zora-worker.js), so the page stays responsive while a seed
// generates. The ROM is read from a file input (never uploaded) and the
// finished ROM is offered as a download. Timings are kept on
// window.zoraTimings for measurement (docs/packaging.md).
//
// The flag controls are built from the metadata the worker sends
// (zora/flag_form.py): this file has no field list, option labels, presets
// or dependency rules of its own. Every edit goes back to Python, which
// answers with the canonical string and, per field, its value, whether it
// can change and why not. The look is web/zora.css ("Deep current",
// docs/design/web-ui-water.md); generic widgets are in widgets.js.

// The Pyodide release; ?pyodide=<version> overrides it (for the
// cross-version check in docs/packaging.md).
const PYODIDE_VERSION = new URLSearchParams(location.search).get("pyodide") || "0.29.5";
// web/build.sh names the wheel after ZORA's version and writes that name here.
const WHEEL_INFO_URL = new URL("dist/wheel.json", location.href).href;
// The single-file beta (scripts/build_site.py --single-file) carries the
// worker, the wheel and a version label inside the page, so it runs when
// opened from disk: the worker starts from a Blob URL and the wheel goes to
// it as bytes. Absent in the served site.
const EMBEDDED = document.getElementById("zora-embedded");
const EMBEDDED_INFO = EMBEDDED ? JSON.parse(EMBEDDED.textContent) : null;
const FLAGS_TYPING_DELAY_MS = 250;
const SEED_CODE_LENGTH = 4;
// A switch's "on" and "off" values. Each switch's states and their words (Off, On, Random) come with the
// metadata, in field.values, like an option field's.
const TOGGLE_ON = 1;
const TOGGLE_OFF = 0;
// The flag tabs, in order; web/flag-tabs.json maps each field id to one, with its column and row there
// (issue #15: the original program's tabs and places, from z1r.wiki/wiki/Flags), and to its help text
// (docs/flag-names.csv, what_it_does). A field it does not name goes to the fallback tab. TOP_SECTION's
// fields sit above the tabs. ZORA extras and Look and feel follow the tabs.
const TOP_SECTION = "Quests and hints";
const START_TAB = "Start Items";
const ADVANCED_TAB = "Advanced";
const FLAG_TABS = ["Shops", "Dungeon Items", "Dungeons", "Monsters", "Misc", "Overworld", START_TAB, ADVANCED_TAB];
// Flag tabs shown after ZORA extras (and before Look and feel), not with the others.
const AFTER_ZORA_TABS = [ADVANCED_TAB];
const FALLBACK_TAB = "Misc";
const ZORA_TAB = "ZORA extras";
const LOOK_TAB = "Look and feel";
const CONFLICT_TAB_NOTE = "Holds a setting that conflicts with another; see the red note.";
const FLAG_TABS_URL = "flag-tabs.json";
const FLAG_TABS_EMBEDDED_ID = "zora-embedded-flag-tabs";
// zora.generate.NOT_PRODUCED_PREFIX: the generator's refusal of values ZORA
// does not produce yet. The page words those per field instead.
const NOT_PRODUCED_REFUSAL = "not produced: ";
// Generate's time limit (owner decisions, 2026-10-28; 30 s from 15 s, 2026-11-02): most seeds take
// 2-3 s, and players will not wait much longer. The number in the seed box is the seed made, whoever
// chose it (owner decision, 2026-11-08): a seed either generates with that number or stops here, and
// the page never changes the number itself. Generation stops between attempts
// (zora/generate/deadline.py), so a seed that finishes in time is the same ROM with or without the limit.
const GENERATION_LIMIT_MS = 30000;
const STOPPED = /GenerationStopped/;
// A background tab gets less of the processor, and the limit is wall-clock time (owner decision, 2026-11-08).
const BACKGROUND_TAB_NOTE = "This tab was in the background, which can slow generation down, so keep it in front.";
const GENERATION_FAILED = /generation failed after/;
const NOT_IMPLEMENTED = "Not yet implemented";
const BETA_SUFFIX = " (beta)";          // a beta value's label in its control
// A music problem (zora.rom.music's MusicError: a library, playlist or size problem) as Python names it.
const MUSIC_PROBLEM = /^zora\.rom\.music\.(?:library|importer|playlist)\.\w+: /;
const PASTED_FLAGS = "pasted flags";
// The player's own presets: this many slots, kept in this browser. 8 since 2026-10-17 (owner; 4 before):
// a list saved with fewer slots reads as its slots followed by empty ones (readCustomPresets).
const CUSTOM_PRESETS_KEY = "zora.customPresets";
const CUSTOM_SLOT_COUNT = 8;
// How the player plays: single player (the default: generate a ROM here) or multiworld (export an
// Archipelago YAML, zora_web/multiworld.py). A shared link carries it, with both flag strings:
// ?flags=...&zora=...&mode=multiworld (and &seed=... in single player, LINK_SEED below); a default
// part is left out, so the default page's address stays bare.
const SINGLE = "single";
const MULTIWORLD = "multiworld";
const LINK_FLAGS = "flags";
const LINK_ZORA_FLAGS = "zora";
const LINK_MODE = "mode";
// The seed a shared link names (single player only): a decimal whole number below ZORA's limit,
// 2^64 (zora/generate/pipeline.py SEED_LIMIT); anything else is ignored and the seed stays random.
const LINK_SEED = "seed";
const SEED_LIMIT = 2n ** 64n;
const SHARED_LINK = "the shared link";
// ?race=<room>: a racetime.gg zora room (?race=magic-boomstick-5167), whose seed and both flag strings
// the page reads from the room's race info, as the race bot (TTPBot, ZoraBot before it) wrote them
// there. Only when the link names neither flag string nor a seed (those win) and only in single player:
// a multiworld race draws its seed in Archipelago, so there ?race= is ignored (raceRoom).
const LINK_RACE = "race";
const RACETIME_CATEGORY = "https://racetime.gg/zora/";
// How long the page waits for racetime.gg before starting with the default flags: a hung request
// otherwise leaves the page with no flags at all, and Generate off.
const RACE_LOOKUP_TIMEOUT_MS = 10000;
// zora.apworld's link comes with the metadata (zora_web.multiworld.apworld_url: this version's GitHub
// release asset). The test channel has no GitHub release until promotion: its page links the
// zora.apworld and release notes published beside it (TEST_CHANNEL_ASSETS, from the same commit;
// docs/releasing.md "Channels"). The Archipelago guide is a page beside this one (scripts/guide_page.py,
// from docs/archipelago-guide.md); a single file opened from disk has none beside it, so it links its
// channel's on the site.
const SITE_URL = "https://zora.gg/";
const CHANNEL_URL = PAGE_CHANNEL === TEST_CHANNEL ? `${SITE_URL}${TEST_CHANNEL}/` : SITE_URL;
const GUIDE_PAGE = "archipelago-guide.html";
const TEST_CHANNEL_ASSETS = { apworld: "zora.apworld", notes: "zora-apworld-notes.txt" };
const besideThisPage = (file) => (location.protocol === "file:" ? CHANNEL_URL + file : file);
const ARCHIPELAGO_GUIDE_URL = besideThisPage(GUIDE_PAGE);
const PLAYER_NAME_KEY = "zora.playerName";
const THEME_KEY = "zora-theme";         // widgets.js initThemeToggle
const TAB_KEY = "zora-tab";             // widgets.js initTabs

const $ = (id) => document.getElementById(id);
window.zoraTimings = { seeds: [] };

// Opened from disk, Chrome refuses a MODULE worker from a Blob URL ("Refused
// to cross-origin redirects of the top-level worker script"), so the beta
// starts a classic one, which loads Pyodide with importScripts.
function startWorker() {
  if (!EMBEDDED_INFO) return new Worker("zora-worker.js", { type: "module" });
  const source = document.getElementById("zora-embedded-worker").textContent;
  return new Worker(URL.createObjectURL(new Blob([source], { type: "text/javascript" })));
}

function embeddedWheel() {
  const text = atob(document.getElementById("zora-embedded-wheel").textContent.trim());
  return Uint8Array.from(text, (ch) => ch.charCodeAt(0));
}

const worker = startWorker();
const pending = new Map();      // request id -> {resolve, reject}
let nextId = 0;
let ready = false;
let baseRom = null;             // Uint8Array of the recognized base ROM
let romIdentity = null;         // its zora_web.api.identify_rom answer
let romChecks = 0;              // ROMs taken so far (chosen, restored or forgotten); a newer one wins
const BASE_ROM_DB = "zora-base-rom";     // IndexedDB: the remembered base ROM, this browser only
const BASE_ROM_KEY = "rom";
const ROM_LABEL = $("rom-label").textContent;     // the step's line before a ROM is chosen
const REMEMBERED_NOW = "Remembered in this browser for your next visit (never uploaded).";
const REMEMBERED_BEFORE = "Remembered from your last visit (kept in this browser, never uploaded).";
let metadata = null;            // zora.flag_form.metadata()
let form = null;                // the current zora.flag_form.form_state()
// The state the changed-dots compare with: the last preset or pasted string
// loaded ({fields: id -> value, zora: name -> value}).
let startState = null;
let startName = "";
// The start-item fields and Max Start Items, from web/flag-tabs.json (startItemRules); null without it.
let startRules = null;
let flagTabsMap = {};           // web/flag-tabs.json, once loaded (buildForm)
// field id -> {kind: "select" | "segments", input (a select), buttons (value ->
// button), row, reason, value, field, supported (a Set of the values ZORA
// produces), shown (one of Consternation's fields), tab}
const controls = new Map();
// ZORA extras field name -> {kind, input, buttons, row, reason, value} (metadata.zora.fields)
const zoraControls = new Map();

function status(text, dot = null) {
  $("status").textContent = text;
  setStatusDot($("status-dot"), dot);
}

worker.onmessage = (event) => {
  const message = event.data;
  if (message.type === "ready") {
    ready = true;
    window.zoraTimings.readyMs = performance.now() - bootStart;
    window.zoraTimings.workerInitMs = message.ms;
    window.zoraTimings.python = message.python;
    window.zoraTimings.pyodide = message.pyodide;
    metadata = message.metadata;
    metadata.multiworld = message.multiworld;
    showWorldLinks();
    // A race's outcome is written after the remembered ROM's own status line, so it is the one left showing;
    // while the lookup still waits, that line gives way to the lookup's again.
    const romRestored = restoreBaseRom().catch(() => {}).then(() => { if (raceWaiting) status(raceWaiting); });
    flagTabsRequest.then((flagTabs) => {
      buildForm(flagTabs);
      status(`Ready in ${(window.zoraTimings.readyMs / 1000).toFixed(1)} s. ` +
             (raceWaiting ? raceWaiting
              : mode === MULTIWORLD ? "Choose your settings and player name."
              : baseRom ? "Base ROM remembered from your last visit." : "Choose the base ROM."));
      if (raceRequest) {
        Promise.all([raceRequest, romRestored]).then(([race]) => applyRace(race));
      } else if (sharedLink.flags !== null || sharedLink.zoraFlags !== null) {
        $("zora-flags").value = sharedLink.zoraFlags || "";
        loadFlags(sharedLink.flags || metadata.defaultFlags, { rewrite: true, start: true, name: SHARED_LINK });
      } else {
        loadFlags(metadata.defaultFlags, { rewrite: true, start: true });
      }
      checkPlayerName();
    });
    return;
  }
  const request = pending.get(message.id);
  if (!request) {
    if (message.type === "error") status(`Could not load Python: ${message.message}`, "error");
    return;
  }
  pending.delete(message.id);
  if (message.type === "error") request.reject(new Error(pythonError(message.message)));
  else request.resolve(message);
};

// A Python exception arrives with its traceback; the last line is the message.
function pythonError(text) {
  const lines = text.trim().split("\n");
  return lines[lines.length - 1];
}

function ask(type, fields) {
  const id = nextId++;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    worker.postMessage({ type, id, ...fields });
  });
}

function element(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

// ---------------------------------------------------------------------------
// Text shown to the player: no spec IDs (owner, 2026-10-07)
// ---------------------------------------------------------------------------

// A field id as Python's texts write it, and a rule id ("FL-DEP-02 rule 1: ").
const FIELD_ID = /\b[BC]\d{2}\b/g;
const FIELD_ID_WITH_NAME = /\b[BC]\d{2} \(([^)]+)\)/g;
const FIELD_IDS_IN_BRACKETS = /\s*\((?:[BC]\d{2}(?:,\s*)?)+\)/g;
const RULE_ID = /(?:;\s*)?\b[A-Z]{2,}-[A-Z]{2,}-\d{2}(?: rule \d+)?(?::\s*)?/g;

// The text without spec IDs: "B10 (Change sword hearts)" keeps the name,
// "(B28, B29)" after a description goes, and a bare id becomes the field's name.
function plainText(text) {
  if (!text) return "";
  const labels = new Map((metadata ? metadata.fields : []).map((field) => [field.id, field.label]));
  return text.replace(RULE_ID, "").replace(FIELD_ID_WITH_NAME, "$1").replace(FIELD_IDS_IN_BRACKETS, "")
    .replace(FIELD_ID, (id) => labels.get(id) || "this setting");
}

// A field's name as shown: its label without spec IDs.
function fieldName(field) {
  return plainText(field.label).trim();
}

// ---------------------------------------------------------------------------
// Building the controls from the metadata
// ---------------------------------------------------------------------------

// field id -> {tab, help, hidden}, from web/flag-tabs.json. `hidden` marks the
// fields that have no effect (FL-DEP-05): they stay in the flag string for
// compatibility, but the page never shows them (owner). The single-file beta
// opened from disk cannot fetch it: it reads the copy embedded under
// FLAG_TABS_EMBEDDED_ID when the build adds one; without either, every field
// goes to the fallback tab, without help text.
async function loadFlagTabs() {
  try {
    const embedded = document.getElementById(FLAG_TABS_EMBEDDED_ID);
    if (embedded) return JSON.parse(embedded.textContent);
    const response = await fetch(FLAG_TABS_URL);
    if (!response.ok) return {};
    const mapping = await response.json();
    return mapping && typeof mapping === "object" ? mapping : {};
  } catch {
    return {};
  }
}
const flagTabsRequest = loadFlagTabs();

function tabOf(flagTabs, fieldId) {
  const tab = flagTabs[fieldId] && flagTabs[fieldId].tab;
  return FLAG_TABS.includes(tab) || tab === TOP_SECTION ? tab : FALLBACK_TAB;
}

// A field's place in its tab: [column, row], both from 1 (flag-tabs.json); an unplaced field goes last
// in the first column.
function placeOf(flagTabs, fieldId) {
  const entry = flagTabs[fieldId] || {};
  return [entry.column || 1, entry.row || Infinity];
}

function isHiddenField(flagTabs, fieldId) {
  return Boolean(flagTabs[fieldId] && flagTabs[fieldId].hidden);
}

function helpOf(flagTabs, field) {
  return (flagTabs[field.id] && flagTabs[field.id].help) || field.help || "";
}

// Consternation's fields: those the MVP baseline sets, i.e. whose produced
// value is not the zero one. Every other field stays hidden.
function isConsternationField(field) {
  return field.supportedValues.some((value) => value !== 0);
}

// A setting row: changed-dot, name, "?" help, the control; a reason line under it.
// A whole flag in beta gets the beta tag beside its name.
function settingRow(name, help, control, betaFlag = false) {
  const dot = element("span", { className: "setting-dot", ariaHidden: "true" });
  const changed = element("span", { className: "visually-hidden", textContent: " (changed)" });
  const label = element("span", { className: "setting-label", textContent: name });
  const nameBox = element("span", { className: "setting-name" }, label);
  if (betaFlag) nameBox.append(element("span", { className: "beta-tag", textContent: "beta" }));
  if (help) nameBox.append(helpButton(name, plainText(help)));
  nameBox.append(changed);
  const reason = element("p", { className: "setting-reason" });
  const row = element("div", { className: "setting" }, dot, nameBox,
                      element("span", { className: "setting-control" }, control), reason);
  return { row, reason, changed };
}

let helpCount = 0;
function helpButton(name, text) {
  const tipId = `help-tip-${helpCount++}`;
  const button = element("button", { type: "button", className: "help", textContent: "?",
                                     ariaLabel: `About ${name}` });
  button.setAttribute("aria-describedby", tipId);
  const tip = element("span", { className: "tip", id: tipId, role: "tooltip", textContent: text });
  const wrap = element("span", { className: "help-wrap" }, button, tip);
  initHelpTip(wrap, tip);
  return wrap;
}

// The label the metadata gives a value of a field (`values` is the field's value list).
function labelIn(values, value) {
  const entry = values.find((v) => v.value === value);
  return entry ? entry.label : String(value);
}

// The note the metadata gives a value, where its label alone could mislead ("" for none).
function noteIn(values, value) {
  const entry = values.find((v) => v.value === value);
  return (entry && entry.note) || "";
}

// A segmented control: one button per value, labeled by `labelOf`.
// `textOf` gives the button's text when it differs from the label (a beta value's tag).
function segments(name, values, labelOf, onPick, textOf = labelOf) {
  const group = element("div", { className: "seg", role: "group", ariaLabel: name });
  const buttons = new Map();
  for (const value of values) {
    const button = element("button", { type: "button", textContent: textOf(value) });
    button.dataset.choice = labelOf(value).toLowerCase();
    button.setAttribute("aria-pressed", "false");
    button.addEventListener("click", () => onPick(value));
    group.append(button);
    buttons.set(value, button);
  }
  return { group, buttons };
}

function selectControl(id, name, values, onChange) {
  const input = element("select", { id, className: "select", ariaLabel: name });
  for (const value of values) {
    input.append(element("option", { value: String(value.value), textContent: value.label }));
  }
  input.addEventListener("change", onChange);
  return input;
}

function fieldRow(field, help, hidden) {
  let input = null;
  let buttons = null;
  let controlNode;
  let note = null;
  if (field.kind === "option") {
    input = controlNode = selectControl(`field-${field.id}`, fieldName(field), betaTagged(field.id, field.values),
                                        onControlChanged);
    if (field.values.some((entry) => entry.note)) {        // the chosen value's note, beside the select
      note = element("span", { className: "value-note" });
      controlNode = element("span", { className: "value-noted" }, note, input);
    }
  } else {
    ({ group: controlNode, buttons } = segments(fieldName(field), field.values.map((entry) => entry.value),
                                               (value) => labelIn(field.values, value),
                                               (value) => onToggled(field.id, value)));
    controlNode.id = `field-${field.id}`;
  }
  const { row, reason, changed } = settingRow(fieldName(field), help, controlNode, isBetaFlag(field.id));
  return { row, control: { kind: field.kind === "option" ? "select" : "segments", input, buttons, note, row, reason,
                           changed, value: 0, field, supported: new Set(field.supportedValues),
                           shown: !hidden && (field.id === metadata.encodeLevelData || isConsternationField(field)) } };
}

function slug(name) {
  return name.toLowerCase().replace(/[^a-z0-9]+/g, "-");
}

// A tab button and its (empty) panel.
function addTab(name) {
  const panelId = `panel-${slug(name)}`;
  const button = element("button", { type: "button", className: "tab", role: "tab",
                                     id: `tab-${slug(name)}`, textContent: name });
  button.setAttribute("aria-controls", panelId);
  const panel = element("div", { id: panelId, role: "tabpanel", hidden: true });
  panel.setAttribute("aria-labeledby", button.id);
  $("tabs").append(button);
  $("panels").append(panel);
  return panel;
}

function settingGrid() {
  return element("div", { className: "setting-grid" });
}

function buildForm(flagTabs) {
  $("version").textContent = EMBEDDED_INFO ? EMBEDDED_INFO.label : `v${metadata.version}`;
  buildPresets();
  // Each flag tab: its columns, each field in its column and row (flag-tabs.json; issue #15), the
  // TOP_SECTION's fields above the tabs. Encode level data is a two-state field of the Misc tab (owner).
  flagTabsMap = flagTabs;
  startRules = startItemRules(flagTabs);
  const columns = new Map([[TOP_SECTION, $("top-flags")]]);
  const flagTab = (name) => {
    const panel = addTab(name);
    if (name === START_TAB) panel.append(...startItemNotes(), startAllRow());
    columns.set(name, panel.appendChild(element("div", { className: "setting-columns" })));
  };
  FLAG_TABS.filter((name) => !AFTER_ZORA_TABS.includes(name)).forEach(flagTab);
  buildZoraPanel(addTab(ZORA_TAB));
  AFTER_ZORA_TABS.forEach(flagTab);
  const placed = [];
  for (const field of metadata.fields) {
    const help = field.id === metadata.encodeLevelData ? metadata.levelEncoding.help : helpOf(flagTabs, field);
    const { row, control } = fieldRow(field, help, isHiddenField(flagTabs, field.id));
    control.tab = tabOf(flagTabs, field.id);
    row.hidden = !control.shown;
    placed.push([control.tab, ...placeOf(flagTabs, field.id), row]);
    controls.set(field.id, control);
  }
  placed.sort((a, b) => a[1] - b[1] || a[2] - b[2]);
  for (const [tab, column, , row] of placed) {
    const holder = columns.get(tab);
    while (holder.children.length < column) holder.append(element("div", { className: "setting-column" }));
    holder.children[column - 1].append(row);
  }
  // Each (min, max) pair on one line (flag-tabs.json's summaryRange: White Sword Hearts, Triforce Range)
  // A ZORA field whose row names a flag tab (flagTab, flagColumn: Wizzrobes Shoot Wallmasters on Advanced) sits
  // last in that tab's column; it stays a ZORA field, carried by the ZORA string.
  for (const field of metadata.zora.fields) {
    const holder = field.flagTab && columns.get(field.flagTab);
    if (!holder) continue;
    const column = field.flagColumn || 1;
    while (holder.children.length < column) holder.append(element("div", { className: "setting-column" }));
    holder.children[column - 1].append(zoraControls.get(field.name).row);
  }
  for (const field of metadata.fields) {
    const range = flagTabs[field.id] && flagTabs[field.id].summaryRange;
    if (range && controls.has(range.max)) pairRows(controls.get(field.id).row, controls.get(range.max).row);
  }
  // The Enable Beta Flags switch beside Hint Type, under Dungeon Quest; its warning under the whole section.
  $("top-flags").firstElementChild.append($("beta-bar"));
  $("top-flags").after($("beta-warning"));
  buildLookPanel(addTab(LOOK_TAB));
  initTabs($("tabs"));
  initFlagSummary();
  initBetaSwitch();
  $("flags").disabled = false;
  $("zora-flags").disabled = false;
  $("form").hidden = false;
}

// ---------------------------------------------------------------------------
// Starting Items: how the start fields and Max Start Items work together (FP-START-02)
// ---------------------------------------------------------------------------

const START_ITEMS_INTRO = "Each Start setting at On adds its item to a new file; at Random, a coin decides for " +
                          "each seed. Max Start Items then sets how many of those items the player really gets: " +
                          "All keeps every one, a number keeps at most that many (picked at random, all equally " +
                          "likely), and Random draws a limit from 0 to 20 for each seed.";
const START_LIMIT_NOTE = "Max Start Items is 0, so the player starts with none of the items chosen here. " +
                         "Set Max Start Items to All or to a number to keep them.";

// flag-tabs.json marks each start-item field ("startItem") and Max Start Items, with its value that
// keeps no start items ("keepsNoStartItems"). Null when it marks no limit (the tabs did not load).
function startItemRules(flagTabs) {
  const ids = Object.keys(flagTabs);
  const limit = ids.find((id) => flagTabs[id].keepsNoStartItems !== undefined);
  if (limit === undefined) return null;
  return { items: ids.filter((id) => flagTabs[id].startItem), limit, keepsNone: flagTabs[limit].keepsNoStartItems };
}

// Whether a start field is On or Random while Max Start Items keeps none of them (`fields`: a
// form state's fields, id -> {value}).
function startItemsAllDropped(rules, fields) {
  return rules !== null && fields[rules.limit].value === rules.keepsNone
    && rules.items.some((id) => fields[id] && fields[id].value !== TOGGLE_OFF);
}

function startItemNotes() {
  return [element("p", { className: "panel-note", textContent: START_ITEMS_INTRO }),
          element("p", { id: "start-limit-note", className: "callout", role: "status", hidden: true,
                         textContent: START_LIMIT_NOTE })];
}

// "Set all to" (tetraly/zora#22): one action that sets every start-item field to Off, On or Random, each as a
// click on it would (onToggled's checks, then one onControlChanged for all), so the flag string, the saved
// preferences, the Max Start Items note and every rule update as after a manual change. Max Start Items is left
// as it is. An action, not a setting: nothing of it goes into a flag string or is remembered, and its buttons
// never show a value as chosen. No two start fields exclude each other (every sword and ring may start
// together: the game uses the best), so On is always a state the generator takes.
const START_ALL_LABEL = "Set all to";
const START_ALL_HELP = "Sets every Start setting on this tab at once, as if you clicked each one. " +
                       "Max Start Items stays as it is.";

function startAllRow() {
  const sample = metadata.fields.find((field) => startRules && field.id === startRules.items[0]);
  const values = sample ? sample.values : [];
  const { group } = segments(START_ALL_LABEL, values.map((entry) => entry.value),
                             (value) => labelIn(values, value), setAllStartItems);
  group.id = "start-all";
  const { row } = settingRow(START_ALL_LABEL, START_ALL_HELP, group);
  row.classList.add("start-all");
  row.hidden = !sample;
  return row;
}

// Every start field to `value` where the page would let a click set it (a value it refuses stays as it is).
function setAllStartItems(value) {
  if (!form || !startRules) return;
  let changed = false;
  for (const id of startRules.items) {
    const field = form.fields[id];
    if (!field || field.value === value || blockedReason(id, field, value) !== undefined) continue;
    controls.get(id).value = value;
    changed = true;
  }
  if (changed) onControlChanged();
}

// ---------------------------------------------------------------------------
// The flag summary: the settings in words, one section per tab (a player request, 2026-10-26)
// ---------------------------------------------------------------------------

const SUMMARY_KEY = "zora-flag-summary";      // whether the summary is open, this browser only
// The sections' order: the tabs', but Start Items just before Misc and Advanced (owner, 2026-10-26),
// ZORA extras last.
const SUMMARY_ORDER = [TOP_SECTION, ...FLAG_TABS.filter((tab) => ![START_TAB, "Misc", ADVANCED_TAB].includes(tab)),
                       START_TAB, "Misc", ADVANCED_TAB, ZORA_TAB];
// ZORA extras' one line when every one is Off.
const SUMMARY_NO_EXTRAS = "None";

// Each (min, max) pair (flag-tabs.json's summaryRange on the min field: its max field, and the switch it
// needs) reads as one line, "White Sword Hearts (min)" and "(max)" as "White Sword Hearts: 4 to 6". A
// pair is left out while it has no effect: the sword hearts with Change Sword Hearts Off (the caves ask
// for the usual number), the Triforce Range while the form locks it (Level 9 Entry reads no range).
// The summary's sections: [{tab, lines}], in SUMMARY_ORDER; ZORA extras always, the other tabs when not empty.
// fields: metadata.fields; flagTabs: web/flag-tabs.json; values: a form state's fields (id -> {value,
// disabled}); zora: {fields: metadata.zora.fields, values (name -> value, or null), forced}. Every
// choice field is listed; a switch only when it is On or Random; a field the page never shows only
// when it is not at its first value; a ZORA extra only when it is not Off.
function flagSummary(fields, flagTabs, values, zora) {
  const value = new Map(fields.map((field) => [field.id, values[field.id].value]));
  for (const forced of zora.forced || []) if (value.has(forced.field)) value.set(forced.field, forced.value);
  const byId = new Map(fields.map((field) => [field.id, field]));
  const name = (field) => plainText(field.label).trim();
  const ranges = new Map(fields.filter((field) => flagTabs[field.id] && flagTabs[field.id].summaryRange)
    .map((field) => [field.id, flagTabs[field.id].summaryRange]));
  const paired = new Set([...ranges.values()].map((range) => range.max));
  const lines = new Map(SUMMARY_ORDER.map((tab) => [tab, []]));
  for (const field of fields) {
    const current = value.get(field.id);
    const shown = field.id === metadata.encodeLevelData || field.supportedValues.some((v) => v !== 0);
    if (paired.has(field.id) || (flagTabs[field.id] && flagTabs[field.id].hidden)) continue;
    if (!shown && current === 0) continue;
    const tab = lines.get(tabOf(flagTabs, field.id));
    const range = ranges.get(field.id);
    if (range) {
      const max = byId.get(range.max);
      const unused = values[field.id].disabled || values[range.max].disabled
        || (range.needs && value.get(range.needs) === TOGGLE_OFF);
      if (unused) continue;
      const [low, high] = [labelIn(field.values, current), labelIn(max.values, value.get(range.max))];
      tab.push(`${name(field).replace(/ \(min\)$/, "")}: ${low === high ? low : `${low} to ${high}`}`);
    } else if (field.kind === "option") {
      tab.push(`${name(field)}: ${labelIn(field.values, current)}`);
    } else if (current !== TOGGLE_OFF) {
      tab.push(current === TOGGLE_ON ? name(field) : `${name(field)}: ${labelIn(field.values, current)}`);
    }
  }
  // A ZORA (min, max) pair (its min field's summaryRange) is one line too, left out while the extra it
  // needs is Off: Swordlish's pieces, whose max control stands at 8 with Swordlish Off.
  const zoraByName = new Map((zora.values ? zora.fields : []).map((field) => [field.name, field]));
  const zoraPaired = new Set([...zoraByName.values()].filter((field) => field.summaryRange)
    .map((field) => field.summaryRange.max));
  for (const field of zora.values ? zora.fields : []) {
    const current = Number(zora.values[field.name]);
    if (field.summaryRange) {
      const range = field.summaryRange;
      if (Number(zora.values[range.needs]) === 0) continue;
      const max = zoraByName.get(range.max);
      const [low, high] = [labelIn(field.values, current), labelIn(max.values, Number(zora.values[range.max]))];
      lines.get(ZORA_TAB).push(`${field.label.replace(/ \(min\)$/, "")}: ${low === high ? low : `${low} to ${high}`}`);
      continue;
    }
    if (current === 0 || field.hidden || zoraPaired.has(field.name)) continue;  // a hidden field's line is its own tab's
    const label = labelIn(field.values, current);
    lines.get(field.flagTab || ZORA_TAB).push(field.kind !== "option" && current === TOGGLE_ON ? field.label
      : `${field.label}: ${label}`);
  }
  if (!lines.get(ZORA_TAB).length) lines.get(ZORA_TAB).push(SUMMARY_NO_EXTRAS);
  return [...lines].filter(([, tabLines]) => tabLines.length).map(([tab, tabLines]) => ({ tab, lines: tabLines }));
}

// The summary as text to paste (Discord, a race room): the strings, then each section.
function flagSummaryText(sections, flags, zoraFlags) {
  return [`Flags: ${flags}`, ...(zoraFlags ? [`ZORA flags: ${zoraFlags}`] : []),
          ...sections.flatMap(({ tab, lines }) => ["", tab, ...lines.map((line) => `- ${line}`)])].join("\n");
}

let summarySections = [];
function showFlagSummary(state) {
  const zora = { fields: metadata.zora.fields, values: state.zora.ok ? state.zora.values : null,
                 forced: state.zora.ok ? state.zora.forced : [] };
  summarySections = flagSummary(metadata.fields, flagTabsMap, state.fields, zora);
  $("flag-summary-sections").replaceChildren(...summarySections.map(({ tab, lines }) =>
    element("section", { className: "summary-section" }, element("h3", { textContent: tab }),
            element("ul", {}, ...lines.map((line) => element("li", { textContent: line }))))));
}

function initFlagSummary() {
  const details = $("flag-summary");
  details.open = getSetting(SUMMARY_KEY) === "open";
  details.addEventListener("toggle", () => setSetting(SUMMARY_KEY, details.open ? "open" : "closed"));
  $("flag-summary-copy").addEventListener("click", async () => {
    if (!form) return;
    const zoraFlags = form.zora.ok ? form.zora.flags : currentZoraFlags();
    const copied = await copyText(flagSummaryText(summarySections, form.flags, zoraFlags));
    $("flag-summary-note").textContent = copied ? "Copied." : "Your browser did not allow copying.";
  });
}

// ---------------------------------------------------------------------------
// ZORA extras (the ZORA flag string)
// ---------------------------------------------------------------------------

// The ZORA extras tab, from metadata.zora (zora/flags/zora_form.py): ZORA's
// own flags, carried by the ZORA flag string beside the Z1R one. The first
// switches are on or off (no Random); the owner's 2.0 flags (kind
// "three_state") are Off, On or Random, like the Z1R toggles; the hearts cap is
// a choice.
// The ZORA extras tab's groups (issue #15), each two columns of extras by field name. An extra no group
// names goes under ZORA_OTHER_GROUP, so none can go missing.
const ZORA_GROUPS = [
  ["Items", [["progressive_items", "randomize_magical_sword", "randomize_letter", "add_l4_sword", "shuffle_blue_potion",
              "magical_boomerang_damage", "swap_swords_and_rings", "offense_pacing", "defense_pacing",
              "triforce_shuffle", "bomb_upgrades_in_pool"],
             ["shop_items_in_pool", "magical_sword_hearts_highest", "allow_triforces_in_stairways",
              "shuffle_wood_sword", "four_potion_inventory", "pegasus_boots", "swordlish", "swordlish_lowest",
              "swordlish_highest", "map_compass_shuffle"]]],
  ["Locations", [["extra_raft_blocks", "randomize_lost_hills", "expanded_dungeon_locations", "level_9_entrance_sword",
                  "recorder_warping"],
                 ["extra_power_bracelet_blocks", "randomize_dead_woods", "do_not_segment_dungeons",
                  "universal_drops_v2"]]],
  ["Enemies", [["recorder_kills_pols_voice", "oops_all_enemies", "harder_bosses"],
               ["like_like_eats_rupees", "oops_all_bosses", "harder_ganon"]]],
  ["Miscellaneous", [["speed_up_dungeon_transitions", "highlight_no_drop_rooms", "full_health"],
                ["speed_up_heart_fill", "disable_custom_music", "compass_chime", "item_counter",
                 "show_item_pickups"]]],
];
const ZORA_OTHER_GROUP = "Other";

function buildZoraPanel(panel) {
  panel.append(element("p", { className: "panel-note",
    textContent: "ZORA's own settings, kept in the ZORA flag string beside the Z1R one." }));
  const rows = new Map();
  for (const field of metadata.zora.fields) {
    let input = null;
    let buttons = null;
    let controlNode;
    if (field.kind === "option") {
      input = controlNode = selectControl(`zora-${field.name}`, field.label, betaTagged(field.name, field.values),
                                          onZoraControlChanged);
    } else {
      const choices = field.values.map((entry) => entry.value);
      ({ group: controlNode, buttons } = segments(field.label, choices, (value) => labelIn(field.values, value),
                                                 (value) => onZoraToggled(field.name, value)));
      controlNode.id = `zora-${field.name}`;
    }
    const { row, reason, changed } = settingRow(field.label, field.help, controlNode, isBetaFlag(field.name));
    // A hidden field is set from another tab (Item Shuffle's Random (No Vanilla)); its control only carries the value.
    row.hidden = Boolean(field.hidden);
    // A Multiworld-only field (zora_flags.MULTIWORLD_ONLY_FIELDS) shows only in Multiworld mode
    // (showMultiworldSettings); a single-player ROM refuses it.
    if (field.multiworldOnly) {
      row.classList.add("multiworld-only");
      row.hidden = mode !== MULTIWORLD;
    }
    rows.set(field.name, row);
    // tab: where the row shows, ZORA extras or the flag tab it names (flagTab; buildForm moves it there)
    zoraControls.set(field.name, { kind: field.kind === "option" ? "select" : "segments", input, buttons, row,
                                   reason, changed, value: 0, tab: field.flagTab || ZORA_TAB, field });
  }
  const grouped = new Set(ZORA_GROUPS.flatMap(([, columns]) => columns.flat()));
  const flagTabbed = new Set(metadata.zora.fields.filter((field) => field.flagTab).map((field) => field.name));
  const others = [...rows.keys()].filter((name) => !grouped.has(name) && !flagTabbed.has(name));
  for (const [heading, names] of [...ZORA_GROUPS, [ZORA_OTHER_GROUP, [others]]]) {
    const shown = names.map((column) => column.filter((name) => rows.has(name)).map((name) => rows.get(name)));
    if (!shown.flat().some((row) => !row.hidden)) {
      panel.append(...shown.flat());                       // hidden rows only: no heading
      continue;
    }
    panel.append(element("h3", { className: "setting-heading", textContent: heading }),
                 element("div", { className: "setting-columns" },
                         ...shown.map((column) => element("div", { className: "setting-column" }, ...column))));
  }  // Swordlish pieces (min, max) on one line, as the Z1R pairs
  for (const field of metadata.zora.fields) {
    const max = field.summaryRange && rows.get(field.summaryRange.max);
    if (max) pairRows(rows.get(field.name), max);
  }
}

// A (min, max) pair as one line (issue #15): "White Sword Hearts (min/max)  4 … 6". Each keeps its own
// row, so its changed dot, lock and notes work as before; the max row loses its name (kept for screen
// readers) and sits beside the min row, whose help then holds both.
const PAIR_SEPARATOR = "…";
function pairRows(minRow, maxRow) {
  const label = minRow.querySelector(".setting-label");
  const name = label.textContent.replace(/ \(min\)$/, " (min/max)");
  label.textContent = name;
  const tips = [minRow, maxRow].map((row) => row.querySelector(".tip")?.textContent || "");
  const sentences = tips[0].split(/(?<=\.) /);
  const help = [...sentences, ...tips[1].split(/(?<=\.) /).filter((part) => !sentences.includes(part))].join(" ");
  minRow.querySelector(".help-wrap")?.replaceWith(helpButton(name, help));
  maxRow.querySelector(".setting-name").classList.add("visually-hidden");
  const separator = element("span", { className: "pair-separator", ariaHidden: "true", textContent: PAIR_SEPARATOR });
  maxRow.querySelector(".setting-control").prepend(separator);
  const pair = element("div", { className: "setting-pair" });
  minRow.replaceWith(pair);
  // Both rows' notes go under the whole line, the max row's only when it says something the min row's
  // doesn't (both are locked by the same setting, with the same note).
  const [minReason, maxReason] = [minRow, maxRow].map((row) => row.querySelector(".setting-reason"));
  const showMaxReason = () => { maxReason.hidden = maxReason.textContent === minReason.textContent; };
  for (const reason of [minReason, maxReason]) {
    new MutationObserver(showMaxReason).observe(reason, { childList: true, characterData: true, subtree: true });
  }
  pair.append(minRow, maxRow, minReason, maxReason);
}

function zoraValues() {
  const values = {};
  for (const [name, control] of zoraControls) {
    values[name] = control.kind === "select" ? control.input.value : String(control.value);
  }
  return values;
}

async function onZoraControlChanged() {
  if (!form) return;
  const { state } = await ask("zoraChange", { flags: form.flags, zoraValues: zoraValues() });
  showState(state, { rewrite: true });
}

function onZoraToggled(name, value) {
  const control = zoraControls.get(name);
  if (control.value === value) return;
  control.value = value;
  onZoraControlChanged();
}

function paintSegments(buttons, value) {
  for (const [choice, button] of buttons) button.setAttribute("aria-pressed", String(choice === value));
}

function markChanged(control, changed) {
  control.row.classList.toggle("setting--changed", changed);
  control.changed.textContent = changed ? " (changed)" : "";
}

// The ZORA box and tab. Each conflict (the sword hearts, Add L4 Sword
// without Progressive Items) is shown at every setting it names (ZORA extras fields
// and Z1R fields alike), and every tab holding one of those settings turns
// red, so the player can find both halves; it blocks generation, and nothing
// is changed for the player.
function showZoraState(zora, { rewrite }) {
  markConflictTabs([]);
  $("zora-flags").classList.toggle("flag-bar-input--error", !zora.ok);
  $("zora-flags-error").textContent = zora.ok ? "" : plainText(zora.error);
  if (!zora.ok) return;
  if (rewrite) $("zora-flags").value = zora.flags;
  $("zora-flags-note").textContent = $("zora-flags").value.trim() === zora.flags ? ""
    : zora.flags ? `ZORA string, canonical form: ${zora.flags}` : "ZORA string, canonical form: empty (every ZORA setting off)";
  for (const [name, control] of zoraControls) {
    control.value = zora.values[name];
    if (control.kind === "select") control.input.value = String(control.value);
    else paintSegments(control.buttons, control.value);
    // Multiworld mode: the values Archipelago does not take yet; single-player mode offers every one.
    const choices = control.kind === "select" ? [...control.input.options] : [...control.buttons.values()];
    const values = control.kind === "select" ? choices.map((option) => Number(option.value)) : [...control.buttons.keys()];
    if (control.kind === "select") {
      choices.forEach((option, index) => { option.textContent = betaLabel(name, values[index], labelIn(control.field.values, values[index])); });
    }
    control.row.classList.toggle("multiworld-left-out", hiddenInMultiworld(name));
    choices.forEach((choice, index) => {
      const why = values[index] === control.value ? undefined
        : multiworldReason(name, values[index]) ?? betaReason(name, values[index]);
      choice.disabled = why !== undefined;
      choice.title = why || "";
    });
    const refusedHere = multiworldReason(name, control.value);
    const betaHere = betaReason(name, control.value);
    control.row.classList.toggle("setting--problem", refusedHere !== undefined || betaHere !== undefined);
    control.reason.textContent = refusedHere !== undefined ? `${refusedHere} Choose another value to export.`
      : betaHere !== undefined ? `${metadata.beta.current}.` : "";
    markChanged(control, startState !== null && startState.zora[name] !== control.value);
  }
  showUnavailable(zora.unavailable || []);
  const messages = new Map();      // setting -> the conflicts that name it
  const conflicts = appliedConflicts(zora.conflicts);
  for (const { message, fields } of conflicts) {
    for (const name of fields) messages.set(name, [...(messages.get(name) || []), plainText(message)]);
  }
  for (const [name, texts] of messages) {
    const control = zoraControls.get(name) || controls.get(name);
    if (!control) continue;
    control.row.hidden = false;
    control.row.classList.add("setting--problem");
    control.reason.textContent = texts.join(" ");
  }
  showWarnings(zora.warnings || [], messages);
  showForced(zora.forced || []);
  markConflictTabs(conflictTabs(conflicts));
  musicLocked = Number(zora.values.disable_custom_music) === 1;     // Disable Custom Music
  refreshMusicRows();
}

// Z1R settings a ZORA setting sets whatever the Z1R string holds (Randomize Dead Woods turns Add Lost
// Woods Shortcut on): shown at that value, locked, with the note. showState repaints every Z1R
// setting first, so one no longer forced shows its own value again.
function showForced(forced) {
  for (const { field, value, message } of forced) {
    const control = controls.get(field);
    if (!control || control.kind === "select") continue;
    paintSegments(control.buttons, value);
    for (const button of control.buttons.values()) button.disabled = true;
    control.row.hidden = false;
    control.row.classList.add("setting--locked");
    control.reason.textContent = plainText(message);
  }
}

// ZORA settings that do nothing under the Z1R settings now chosen (Recorder Warping without both of the
// recorder's warps): greyed out, with the note, until the settings they need are on. The value stays.
function showUnavailable(unavailable) {
  for (const control of zoraControls.values()) control.row.classList.remove("setting--locked");
  for (const { field, message } of unavailable) {
    const control = zoraControls.get(field);
    if (!control) continue;
    const choices = control.kind === "select" ? [control.input] : [...control.buttons.values()];
    for (const choice of choices) choice.disabled = true;
    control.row.classList.add("setting--locked");
    control.reason.textContent = plainText(message);
  }
}

// Warnings: accepted settings worth a note beside each setting they name, in the plain note color (not
// red). A setting a conflict names keeps only its red note; a note already shown is not repeated. A
// single-player warning (zora_flags.single_player_warnings) is not shown in multiworld mode; a caution
// shows in amber, as its own line (the reason's text is reset on every repaint, which removes it).
function showWarnings(warnings, refused) {
  for (const { message, fields, singlePlayer, caution } of warnings) {
    if (singlePlayer && mode === MULTIWORLD) continue;
    const text = plainText(message);
    for (const name of fields) {
      const control = zoraControls.get(name) || controls.get(name);
      if (!control || refused.has(name) || control.reason.textContent.includes(text)) continue;
      control.row.hidden = false;
      if (caution) control.reason.append(element("span", { className: "setting-caution", textContent: text }));
      else control.reason.textContent = [control.reason.textContent, text].filter(Boolean).join(" ");
    }
  }
}

// The conflicts that apply in this mode. In multiworld mode a conflict naming a setting Archipelago leaves out
// (hiddenInMultiworld: Item Shuffle, which is always Full there) does not: the YAML never carries that setting, as
// with Anywhere beside the page's Item Shuffle: None or Random (zora_flags.level_items_anywhere_conflicts).
function appliedConflicts(conflicts) {
  return conflicts.filter(({ fields }) => !fields.some((id) => hiddenInMultiworld(id)));
}

// The tabs holding a setting some conflict names: ZORA extras for ZORA's own, the flag's tab for a Z1R one.
function conflictTabs(conflicts) {
  const tabs = new Set();
  for (const { fields } of conflicts) {
    for (const name of fields) {
      if (zoraControls.has(name)) tabs.add(zoraControls.get(name).tab || ZORA_TAB);
      else if (controls.has(name)) tabs.add(controls.get(name).tab);
    }
  }
  return [...tabs];
}

// The tabs named get the conflict mark; every other tab loses it.
function markConflictTabs(tabNames) {
  const marked = new Set(tabNames.map((name) => `tab-${slug(name)}`));
  for (const tab of $("tabs").querySelectorAll(".tab")) {
    const conflict = marked.has(tab.id);
    tab.classList.toggle("tab--conflict", conflict);
    tab.title = conflict ? CONFLICT_TAB_NOTE : "";
  }
}

function currentZoraFlags() {
  return $("zora-flags").value.trim();
}

// ---------------------------------------------------------------------------
// Player settings (the Look and feel tab)
// ---------------------------------------------------------------------------

// The Look and feel tab: the player's own settings (buttons, sound, colors).
// They are not part of the flag string, so two players can race the same
// flags with different settings; the page remembers them per browser, and
// they are not part of a preset. The page sends them with each generate
// request; zora_web.api maps them to PlayerSettings, written into the finished
// ROM (FP-SET-01).

// The NES (2C02) palette, entries $00 to $3F as RGB, emphasis bits off. Source:
// the first 64 entries of PALETTE_COLORS in src/ppu.cpp of cynes (the emulator
// ZORA's tests use), https://github.com/Youlixx/cynes, commit 6f8d3a4 (read
// 2026-10-06). Used under cynes' license, which follows:
//
// MIT License
//
// Copyright (c) 2021 - 2025 Combey Theo
//
// Permission is hereby granted, free of charge, to any person obtaining a copy
// of this software and associated documentation files (the "Software"), to deal
// in the Software without restriction, including without limitation the rights
// to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
// copies of the Software, and to permit persons to whom the Software is
// furnished to do so, subject to the following conditions:
//
// The above copyright notice and this permission notice shall be included in all
// copies or substantial portions of the Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
// IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
// FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
// AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
// LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
// OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
// SOFTWARE.
const NES_PALETTE = [
  "#545454", "#001e74", "#081090", "#300088", "#440064", "#5c0030", "#540400", "#3c1800",
  "#202a00", "#083a00", "#004000", "#003c00", "#00323c", "#000000", "#000000", "#000000",
  "#989698", "#084cc4", "#3032ec", "#5c1ee4", "#8814b0", "#a01464", "#982220", "#783c00",
  "#545a00", "#287200", "#087c00", "#007628", "#006678", "#000000", "#000000", "#000000",
  "#eceeec", "#4c9aec", "#787cec", "#b062ec", "#e454ec", "#ec58b4", "#ec6a64", "#d48820",
  "#a0aa00", "#74c400", "#4cd020", "#38cc6c", "#38b4cc", "#3c3c3c", "#000000", "#000000",
  "#eceeec", "#a8ccec", "#bcbcec", "#d4b2ec", "#ecaeec", "#ecaed4", "#ecb4b0", "#e4c490",
  "#ccd278", "#b4de78", "#a8e290", "#98e2b4", "#a0d6e4", "#a0a2a0", "#000000", "#000000",
];
// $0D is darker than black; some TVs take it for the sync signal.
const BLACKER_THAN_BLACK = 0x0D;
// A color slot's Random: one past the palette (metadata.randomColor, zora/rom/player_settings.py's
// RANDOM_COLOR; needed before the worker answers, to read the saved settings).
const RANDOM_COLOR = NES_PALETTE.length;
const EXCLUDED_COLORS = { [BLACKER_THAN_BLACK]: "Not used: can upset TV picture sync" };

const PLAYER_SETTINGS_KEY = "zora-player-settings";
// The Link sprite's choices and the key of the set this browser keeps (linkSpriteRow).
const LINK_SPRITE_LINK = "link";
const LINK_SPRITE_SET = "set";
const LINK_SPRITE_RANDOM = "random";
const LINK_SPRITES = [LINK_SPRITE_LINK, LINK_SPRITE_SET, LINK_SPRITE_RANDOM];
// A built-in set's choice: this, then its id (metadata.linkSpriteSet.builtIn; the page sends it as "set"
// with the set itself, as a loaded one).
const LINK_SPRITE_BUILT_IN = "built-in:";
const LINK_SPRITE_SET_KEY = "zora-link-sprite-set";

// The choices, in the order the tab shows them: [value, label] pairs, and the help text.
const PLAYER_CHOICES = [
  { key: "selectButton", label: "Select button", default: "toggle",
    choices: [["off", "Off"], ["swap", "Swap only"], ["toggle", "Toggle"]],
    help: "What Select does in play. Off: it pauses the game, as in the original. Swap only: it moves the " +
          "B button to your next item and never pauses. Toggle: you switch between the two on the item screen." },
  { key: "lowHealthBeep", label: "Low-health beep", default: "removed",
    choices: [["removed", "Removed"], ["kept", "Kept"], ["half-speed", "Half speed"],
              ["quarter-speed", "Quarter speed"], ["random", "Random"]],
    help: "Whether the warning beep sounds while your hearts are low, and how often. Half speed: it beeps " +
          "half as often as in the original game. Quarter speed: a quarter as often. Random: removed or kept, picked by the seed number (the " +
          "same seed always gives the same)." },
  { key: "deathWarp", label: "Death-warp", default: "p1-up-a",
    choices: [["p2-up-a", "Controller 2 Up+A"], ["p1-up-a", "Controller 1 Up+A"],
              ["p1-up-select", "Controller 1 Up+Select"]],
    help: "The buttons that, held on the item screen, end the game and go to the Continue question. " +
          "The original game uses controller 2's Up and A." },
  { key: "reduceFlashing", label: "Reduce flashing", default: "off", choices: [["off", "Off"], ["on", "On"]],
    help: "Tones down the screen flashes, for players sensitive to flashing light." },
  { key: "cropGuide", label: "Crop guide", default: "on", choices: [["on", "On"], ["off", "Off"]],
    help: "A white square in each corner of the file-select screen and a blue one just inside each. Crop " +
          "your emulator's or capture setup's overscan until the white squares are gone and the blue ones " +
          "still show. Off: the corners are plain." },
  { key: "graphicsTheme", label: "Graphics theme", default: "off", choices: [["off", "Off"], ["halloween", "Halloween"], ["festive", "Festive"]],
    help: "Halloween: ZeroMeaning's Halloween art from Z1M1 for the overworld, the dungeons, the bosses and " +
          "Ganon, with Ganon's own colors. Festive: ZeroMeaning's Christmas art from Z1M1 for the same, with " +
          "Ganon as a roast turkey, and the first quest's level 1-6 screens in red and white. " +
          "With Change Hidden OW Tiles off, either draws the stumps and dungeon entrances " +
          "whole, as in Z1M1. Either changes only how the game looks: the same seed plays the same." },
  { key: "music", label: "Music", default: "on", choices: [["on", "On"], ["off", "Off"]],
    help: "Turns the game's music on or off. Sound effects stay." },
];
// Randomized music (docs/design/music-settings.md): Music's random values, which the Music row offers
// outside multiworld mode and not under the ZORA flag Disable Custom Music (Archipelago's Music is the
// list above's On and Off), and the switches shown with them. Not in PLAYER_CHOICES: Archipelago's
// player settings mirror that list, and Archipelago has no randomized music.
const MUSIC_RANDOM_CHOICES = [["random-standard", "Random (standard library)"], ["random-local", "Random (local library)"]];
const RANDOM_MUSIC = MUSIC_RANDOM_CHOICES.map(([value]) => value);
const MUSIC_HELP = "Off: no music; sound effects stay. On: the game's own music. Random (standard library): " +
  "each area (the title screen, the overworld, each level, the ending) gets a FamiTracker track from Quantam's " +
  "library, downloaded from his repository with the first " +
  "seed. Random (local library): tracks from library files you choose. Randomized music changes how often the " +
  "game lags a little, so races may turn it off with the ZORA flag Disable Custom Music.";
const MUSIC_CHOICES = [
  { key: "musicStreamingSafeOnly", label: "Streaming-safe tracks only", default: "on",
    choices: [["on", "On"], ["off", "Off"]],
    help: "Only tracks the library marks safe for streaming. Off adds the others, which may draw copyright " +
          "claims on a stream or video. A local library's track without that mark counts as safe." },
  { key: "musicHideTrackList", label: "Hide track list", default: "off", choices: [["off", "Off"], ["on", "On"]],
    help: "On: the page does not show which tracks the seed got, so you can be surprised; a button shows " +
          "them if you want to look later. It changes nothing in the ROM." },
];
// The statistics screen is no longer a choice: every ROM has it (owner, 2026-10-17). A saved
// statisticsScreen value is not loaded (loadPlayerSettings reads only these keys).
const RANDOM_TUNIC_HELP = "Random: any of the palette's colors, picked by the seed number, never a tunic above's color.";
// The color slots, as NES palette indexes, under their headings.
const PLAYER_COLORS = [
  { heading: "Tunic colors", slots: [
    { key: "greenTunic", label: "Green tunic", default: 0x29,
      help: "The color of Link's tunic before he finds a ring. " + RANDOM_TUNIC_HELP },
    { key: "blueRingTunic", label: "Blue ring", default: 0x32,
      help: "The color of Link's tunic with the blue ring. " + RANDOM_TUNIC_HELP },
    { key: "redRingTunic", label: "Red ring", default: 0x16,
      help: "The color of Link's tunic with the red ring. " + RANDOM_TUNIC_HELP },
  ] },
  // Link's colors 2 and 3 (zora/rom/player_settings.py link_other_colors): for sprite sets drawn in other
  // colors. Advanced (folded away), no Random, single player only.
  { heading: "Playable character's other colors", advanced: true, noRandom: true, slots: [
    { key: "linkColor2", label: "Color 2", default: 0x27,
      help: "The playable character's second color: Link's skin in the original art ($27; level 3 uses the " +
            "lighter $37). Changing it sets it everywhere the character is drawn, and it also changes the items " +
            "and people the game draws in the character's colors." },
    { key: "linkColor3", label: "Color 3", default: 0x17,
      help: "The playable character's third color: Link's hair, belt and shield in the original art ($17; the " +
            "file-select screen uses $07). Changing it sets it everywhere the character is drawn, and it also " +
            "changes the items and people the game draws in the character's colors." },
  ] },
  { heading: "Heart color", slots: [{ key: "heart", label: "Hearts", default: 0x16,
                                       help: "The color of the hearts in the life meter. Random: one of seven " +
                                             "colors, picked by the seed number." }] },
];
const COLOR_SLOTS = PLAYER_COLORS.flatMap((group) => group.slots);
// The Archipelago games' own settings (zora/archipelago.py MULTIWORLD_SETTINGS): shown and sent only
// in multiworld mode, where the exported YAML carries them; they change nothing in the ROM.
const MULTIWORLD_CHOICES = [
  { key: "itemArrivalSound", label: "Sound when an item arrives", default: "item-appears",
    choices: [["item-appears", "Item appears"], ["item-taken", "Item taken"], ["none", "None"]],
    help: "When another player sends you an item, the game plays this sound. Item appears: the sound of an " +
          "item appearing in a room. Item taken: the sound of picking up an item. It plays over the music " +
          "and never stops Link." },
  // Archipelago's own option, not a ZORA setting: the YAML names it death_link (zora_web/multiworld.py).
  { key: "deathLink", label: "DeathLink", default: "off", choices: [["off", "Off"], ["on", "On"]],
    help: "On: when Link dies, every other DeathLink player dies too, and when one of them dies, so does " +
          "Link. A death that arrives with no file in play, or while Link is already dying, is dropped. " +
          "With OHKO it is harsh, but it works." },
];
const ALL_CHOICES = [...PLAYER_CHOICES, ...MUSIC_CHOICES, ...MULTIWORLD_CHOICES];

// The test channel's first load (docs/releasing.md "Channels"): the regular channel's saved settings,
// copied into the test page's own keys in this page's format; the regular keys are only read, never
// written. Marked done, so later loads (or a cleared test setting) copy nothing again.
const COPIED_FROM_REGULAR_KEY = "copiedFromRegular";
function copyRegularChannelSettings(storage = localStorage, channel = PAGE_CHANNEL) {
  if (channel !== TEST_CHANNEL) return [];
  const copied = [];
  try {
    if (storage.getItem(channelKey(COPIED_FROM_REGULAR_KEY, channel)) !== null) return copied;
    const translate = {
      [PLAYER_SETTINGS_KEY]: (value) => JSON.stringify(checkedPlayerSettings(JSON.parse(value))),
      [CUSTOM_PRESETS_KEY]: (value) => JSON.stringify(checkedCustomPresets(JSON.parse(value))),
      [PLAYER_NAME_KEY]: (value) => value, [THEME_KEY]: (value) => value, [TAB_KEY]: (value) => value,
    };
    for (const [key, newer] of Object.entries(translate)) {
      const value = storage.getItem(channelKey(key, REGULAR_CHANNEL));
      if (value === null || storage.getItem(channelKey(key, channel)) !== null) continue;
      try { storage.setItem(channelKey(key, channel), newer(value)); copied.push(key); } catch { /* unreadable: left */ }
    }
    storage.setItem(channelKey(COPIED_FROM_REGULAR_KEY, channel), new Date().toISOString());
  } catch { /* this browser keeps nothing for the page */ }
  return copied;
}

// Playable character's colors (zora/rom/player_settings.py CharacterColors, shown_link_colors): a set's own, the
// default, or the player's. Picking a tunic or other color switches it to My own.
const CHARACTER_COLORS_SET = "set";
const CHARACTER_COLORS_MINE = "mine";
// The tunic and other color slots of the player's settings (defined before the settings load below).
const TUNIC_SLOTS = ["greenTunic", "blueRingTunic", "redRingTunic"];
const LINK_COLOR_SLOTS = ["linkColor2", "linkColor3"];

function defaultPlayerSettings() {
  const settings = {};
  for (const choice of ALL_CHOICES) settings[choice.key] = choice.default;
  for (const slot of COLOR_SLOTS) settings[slot.key] = slot.default;
  settings.levelWord = "LEVEL";        // metadata.levelWord.default
  settings.bossSoundWord = "ROAR";     // metadata.bossSoundWord.default
  settings.linkSprite = LINK_SPRITE_LINK;
  settings.linkSpriteSwap = "off";
  settings.characterColors = CHARACTER_COLORS_SET;
  return settings;
}

function isPickableColor(value) {
  return value === RANDOM_COLOR ||
    (Number.isInteger(value) && value >= 0 && value < NES_PALETTE.length && !(value in EXCLUDED_COLORS));
}

// The saved settings, each value checked; anything unknown or missing takes its default.
function loadPlayerSettings() {
  let saved = null;
  try { saved = JSON.parse(pageStorage.getItem(PLAYER_SETTINGS_KEY) || "null"); } catch { saved = null; }
  return checkedPlayerSettings(saved);
}

// Player settings as this page keeps them, from any earlier page's saved object: each value checked,
// anything unknown or missing at its default.
function checkedPlayerSettings(saved) {
  const settings = defaultPlayerSettings();
  if (!saved || typeof saved !== "object") return settings;
  for (const choice of ALL_CHOICES) {
    if (choice.choices.some(([value]) => value === saved[choice.key])) settings[choice.key] = saved[choice.key];
  }
  if (RANDOM_MUSIC.includes(saved.music)) settings.music = saved.music;
  for (const group of PLAYER_COLORS) {
    for (const slot of group.slots) {
      const allowed = isPickableColor(saved[slot.key]) && !(group.noRandom && saved[slot.key] === RANDOM_COLOR);
      if (allowed) settings[slot.key] = saved[slot.key];
    }
  }
  // Checked against metadata.levelWord when the panel is built (the worker sends the rule).
  if (typeof saved.levelWord === "string") settings.levelWord = saved.levelWord;
  if (typeof saved.bossSoundWord === "string") settings.bossSoundWord = saved.bossSoundWord;
  // The loaded set's choice needs the set this browser keeps (a settings file from another browser may
  // not); a built-in set's is checked against the metadata when the row is built (linkSpriteRow).
  if ((LINK_SPRITES.includes(saved.linkSprite) && (saved.linkSprite !== LINK_SPRITE_SET || loadLinkSpriteSet()))
      || (typeof saved.linkSprite === "string" && saved.linkSprite.startsWith(LINK_SPRITE_BUILT_IN))) {
    settings.linkSprite = saved.linkSprite;
  }
  if (saved.linkSpriteSwap === "on" || saved.linkSpriteSwap === "off") settings.linkSpriteSwap = saved.linkSpriteSwap;
  // A page saved before the choice: its own Link colors, if any, mean My own (player_settings.own_colors_picked).
  if (saved.characterColors === CHARACTER_COLORS_SET || saved.characterColors === CHARACTER_COLORS_MINE) {
    settings.characterColors = saved.characterColors;
  } else if ([...TUNIC_SLOTS, ...LINK_COLOR_SLOTS].some((key) =>
    settings[key] !== COLOR_SLOTS.find((slot) => slot.key === key).default)) {
    settings.characterColors = CHARACTER_COLORS_MINE;
  }
  return settings;
}

copyRegularChannelSettings();
const playerSettings = loadPlayerSettings();

function savePlayerSettings() {
  try { pageStorage.setItem(PLAYER_SETTINGS_KEY, JSON.stringify(playerSettings)); } catch { /* not remembered */ }
  refreshMultiworld();      // the YAML carries them: check them again
}

// A copy for the worker's messages; the multiworld settings only in multiworld mode. The Link sprite
// only outside it (Archipelago's player settings do not offer it), with the loaded set when the choice
// uses it (withSet: the settings file keeps the choice alone).
function currentPlayerSettings(withSet = true) {
  const settings = { ...playerSettings };
  if (mode !== MULTIWORLD) for (const choice of MULTIWORLD_CHOICES) delete settings[choice.key];
  // The swap only with a person set that has one (zora/rom/link_art.py has_swap); Random never swaps.
  if (!linkSpriteHasSwap(settings.linkSprite)) settings.linkSpriteSwap = "off";
  if (mode === MULTIWORLD) {
    delete settings.linkSprite;
    delete settings.linkSpriteSwap;
    delete settings.characterColors;
    for (const key of LINK_COLOR_SLOTS) delete settings[key];
  } else if (settings.linkSprite.startsWith(LINK_SPRITE_BUILT_IN)) {
    const builtIn = builtInLinkSpriteSet(settings.linkSprite);
    settings.linkSprite = builtIn ? LINK_SPRITE_SET : LINK_SPRITE_LINK;
    if (withSet && builtIn) settings.linkSpriteSet = builtIn;
  } else if (withSet && settings.linkSprite !== LINK_SPRITE_LINK) {
    settings.linkSpriteSet = loadLinkSpriteSet();
  }
  return settings;
}

// A choice's select, kept in playerSettings and this browser.
function choiceRow(choice) {
  const select = selectControl(`player-${choice.key}`, choice.label,
                               choice.choices.map(([value, label]) => ({ value, label })), () => {
                                 playerSettings[choice.key] = select.value;
                                 savePlayerSettings();
                               });
  select.value = playerSettings[choice.key];
  return settingRow(choice.label, choice.help, select).row;
}

// Fills the Look and feel panel: the choices as selects, then the Music section, then the Colors section.
function buildLookPanel(panel) {
  panel.append(element("p", { className: "panel-note",
    textContent: "Look and feel settings change only how the game looks and sounds, so they are not part " +
                 "of the flag strings. This browser remembers them." }));
  const grid = settingGrid();
  for (const choice of PLAYER_CHOICES) if (choice.key !== "music") grid.append(choiceRow(choice));
  grid.append(levelWordRow());
  grid.append(bossSoundWordRow());
  grid.append(element("h3", { className: "setting-heading", textContent: "Music" }));
  grid.append(musicRow(PLAYER_CHOICES.find((choice) => choice.key === "music")));
  for (const choice of MUSIC_CHOICES) {
    const row = choiceRow(choice);
    row.classList.add("music-random-only");
    // The playlist editor marks unsafe songs by this switch.
    row.querySelector("select").addEventListener("change", refreshMusicPlaylistEditor);
    grid.append(row);
  }
  grid.append(musicLibraryRow(), musicPlaylistRow());
  // The playable character's sprite and its colors together: the sprite, then the tunic colors, the
  // character's other colors (advanced, folded away), and the hearts.
  grid.append(element("h3", { className: "setting-heading", textContent: "Playable character and colors" }));
  grid.append(linkSpriteRow());
  const markerNote = element("p", { id: "marker-note", className: "panel-note color-note", textContent: MARKER_NOTE });
  for (const group of PLAYER_COLORS) {
    const rows = group.slots.map((slot) => {
      const host = element("span", { className: "setting-control" });
      const show = initColorPicker(host, {
        palette: NES_PALETTE, excluded: EXCLUDED_COLORS, value: playerSettings[slot.key],
        label: `${group.heading}: ${slot.label}`, random: group.noRandom ? null : metadata.randomColor,
        onChange: (index) => {
          playerSettings[slot.key] = index;
          // A Link color picked is the player's own: the set's colors no longer apply.
          if (TUNIC_SLOTS.includes(slot.key) || LINK_COLOR_SLOTS.includes(slot.key)) {
            playerSettings.characterColors = CHARACTER_COLORS_MINE;
          }
          savePlayerSettings();
          showLinkSpriteInfo();
          showColorChange(markerNote);
        },
      });
      colorPickers.set(slot.key, show);
      host.querySelector(".color-picker-toggle").id = `player-${slot.key}`;
      return settingRow(slot.label, slot.help, host).row;
    });
    if (group.advanced) {
      const advanced = element("details", { id: "link-colors-advanced", className: "advanced-colors single-only" },
        element("summary", { textContent: `Advanced: ${group.heading}` }),
        element("p", { className: "panel-note", textContent: "For sprite sets drawn in other colors. These " +
          "also change the items and people the game draws in the playable character's colors." }),
        element("div", { className: "setting-grid" }, ...rows));
      advanced.open = LINK_COLOR_SLOTS.some((key, index) => playerSettings[key] !== metadata.linkSpriteSet.fixedColors[index]);
      grid.append(advanced);
    } else {
      grid.append(...rows);
    }
    if (group.slots.some((slot) => TUNIC_SLOTS.includes(slot.key))) grid.append(markerNote);
  }
  showMarkerNote(markerNote);
  grid.append(element("h3", { className: "setting-heading multiworld-only", textContent: "Multiworld" }));
  for (const choice of MULTIWORLD_CHOICES) {
    const row = choiceRow(choice);
    row.classList.add("multiworld-only");
    grid.append(row);
  }
  panel.append(grid);
  showMultiworldSettings();
}

// The multiworld settings' rows show only in multiworld mode, the single-player ones only outside it.
function showMultiworldSettings() {
  for (const node of document.querySelectorAll(".multiworld-only")) node.hidden = mode !== MULTIWORLD;
  for (const node of document.querySelectorAll(".single-only")) node.hidden = mode === MULTIWORLD;
  refreshMusicRows();
}

// ---------------------------------------------------------------------------
// Randomized music (docs/design/music-settings.md): the Music row, the local library, the playlist
// ---------------------------------------------------------------------------

const MUSIC_PLAYLIST_KEY = "zora-music-playlist";
const MUSIC_TAGGED_ONLY_KEY = "zora-music-playlist-tagged-only";   // the editor's Only show tagged tracks
const MUSIC_LIBRARY_DB = "zora-music-library";     // IndexedDB: the local library's files, this browser only
let musicSelect = null;
let musicLibraryFiles = [];                         // [{name, bytes}], read from the files the player chose
let musicPlaylist = loadMusicPlaylist();            // area key -> a song's title or "original"
let musicPlaylistEditor = null;                     // the Playlist row's editor (hidden until opened)
let musicPlaylistFills = 0;                         // the editor's fills so far: only the latest one shows
let musicTaggedOnly = loadMusicTaggedOnly();        // the editor lists only the songs tagged for each area
let musicLocked = false;                            // the ZORA flag Disable Custom Music is on
let musicPlaylistSummary = null;                    // the Playlist row's "n areas pinned"
let musicLibraryShown = null;                       // the Library row's list of files
let musicLibraryNotes = null;                       // the Library row's problem and warnings
let musicLibraryCheck = null;                       // {problem, warnings} of the chosen files, once checked
let musicLibraryChecks = 0;                         // the checks so far: only the latest one counts

// The Music row: the list's On and Off, then the random values.
function musicRow(choice) {
  const values = [...choice.choices, ...MUSIC_RANDOM_CHOICES].map(([value, label]) => ({ value, label }));
  musicSelect = selectControl(`player-${choice.key}`, choice.label, values, () => {
    playerSettings.music = musicSelect.value;
    savePlayerSettings();
    refreshMusicRows();
    refreshMusicPlaylistEditor();
  });
  musicSelect.value = playerSettings.music;
  return settingRow(choice.label, MUSIC_HELP, musicSelect).row;
}

// Random music is offered outside multiworld mode, and not under Disable Custom Music (a race setting).
function randomMusicAllowed() {
  return mode !== MULTIWORLD && !musicLocked;
}

function randomMusicChosen() {
  return RANDOM_MUSIC.includes(playerSettings.music);
}

// The random values disabled where they are not offered (a chosen one falls back to On), and the rows
// that go with them shown only while one is chosen.
function refreshMusicRows() {
  if (!musicSelect) return;
  const allowed = randomMusicAllowed();
  for (const option of musicSelect.options) {
    if (RANDOM_MUSIC.includes(option.value)) option.disabled = !allowed;
  }
  if (!allowed && randomMusicChosen()) {
    playerSettings.music = "on";
    musicSelect.value = "on";
    try { pageStorage.setItem(PLAYER_SETTINGS_KEY, JSON.stringify(playerSettings)); } catch { /* not remembered */ }
  }
  for (const node of document.querySelectorAll(".music-random-only")) node.hidden = !randomMusicChosen();
  for (const node of document.querySelectorAll(".music-local-only")) node.hidden = playerSettings.music !== "random-local";
  showMusicLibrary();
  updateButton();
}

// The local library: a folder (every .json5 file in it) or files, read into memory and kept in this
// browser (IndexedDB) for the next visit; never uploaded.
function musicLibraryRow() {
  const folder = element("input", { type: "file", hidden: true, multiple: true });
  folder.setAttribute("webkitdirectory", "");
  const files = element("input", { type: "file", hidden: true, multiple: true, accept: ".json5" });
  for (const input of [folder, files]) input.addEventListener("change", () => chooseMusicLibrary(input.files));
  const pickFolder = element("button", { type: "button", className: "btn btn-tint btn-small", textContent: "Choose folder…" });
  const pickFiles = element("button", { type: "button", className: "btn btn-tint btn-small", textContent: "Choose files…" });
  pickFolder.addEventListener("click", () => folder.click());
  pickFiles.addEventListener("click", () => files.click());
  const shown = element("span", { id: "music-library-files", className: "panel-note" });
  musicLibraryShown = shown;
  musicLibraryNotes = element("span", { className: "music-library-notes" });
  const control = element("span", { className: "music-library" }, pickFolder, pickFiles, folder, files, shown,
                          musicLibraryNotes);
  const { row } = settingRow("Library", "FtRandoLib library files (.json5), the format of Quantam's standard " +
    "library: FamiTracker modules with each song's title and the areas it fits (Title for the title screen; a " +
    "library with no Title track leaves the game's own title song there). Zelda II Randomizer's libraries " +
    "work too: their towns play on the overworld, palaces, caves and battles in levels 1-8, the great palace and " +
    "bosses in level 9, the credits at the ending. Recorded audio (MP3, WAV) and plain .ftm files cannot be used. " +
    "The files stay in this browser.", control);
  row.classList.add("music-random-only", "music-local-only", "setting--wide");
  restoreMusicLibrary();
  return row;
}

async function chooseMusicLibrary(fileList) {
  const chosen = [...fileList].filter((file) => file.name.toLowerCase().endsWith(".json5"))
    .sort((a, b) => (a.webkitRelativePath || a.name).localeCompare(b.webkitRelativePath || b.name));
  musicLibraryFiles = await Promise.all(chosen.map(async (file) => ({
    name: file.name, bytes: new Uint8Array(await file.arrayBuffer()) })));
  storeMusicLibrary();
  showMusicLibrary();
  refreshMusicPlaylistEditor();
  updateButton();
  checkMusicLibrary();
}

function showMusicLibrary() {
  const shown = musicLibraryShown;
  if (!shown) return;
  shown.textContent = musicLibraryFiles.length
    ? `${musicLibraryFiles.length} file${musicLibraryFiles.length === 1 ? "" : "s"}: ${musicLibraryFiles.map((file) => file.name).join(", ")}`
    : "No library chosen: choose a folder or files to generate.";
  const check = musicLibraryFiles.length ? musicLibraryCheck : null;
  musicLibraryNotes.replaceChildren(
    ...(check && check.problem ? [element("p", { className: "setting-reason music-library-problem",
                                                 textContent: `This library cannot be used: ${check.problem}` })] : []),
    ...(check ? check.warnings : []).map((warning) => element("p", { className: "setting-reason", textContent: warning })));
}

// The chosen files read as a seed would read them, before Generate: a library with nothing to place
// stops Generate with the reason; tracks or uses left out are listed. A check that cannot run (Python
// still loading) blocks nothing: generating reports the same problem.
async function checkMusicLibrary() {
  const check = ++musicLibraryChecks;
  musicLibraryCheck = null;
  if (musicLibraryFiles.length) {
    let result = null;
    try {
      const answer = await ask("musicSongs", { source: "local", musicLibraries: musicLibraryFiles });
      result = answer.error ? { problem: answer.error, warnings: [] } : { problem: null, warnings: answer.warnings || [] };
    } catch { /* not checked */ }
    if (check !== musicLibraryChecks) return;      // a newer choice replaces this one
    musicLibraryCheck = result;
  }
  showMusicLibrary();
  updateButton();
}

// One of this browser's own databases (IndexedDB), on this machine only. Resolves to null where
// storage is unavailable (a private window, storage turned off) or the request fails.
function browserStore(database, mode, work) {
  return new Promise((resolve) => {
    try {
      const request = indexedDB.open(database, 1);
      request.onupgradeneeded = () => request.result.createObjectStore("files");
      request.onerror = () => resolve(null);
      request.onsuccess = () => {
        try {
          const store = request.result.transaction("files", mode).objectStore("files");
          work(store, resolve);
        } catch { resolve(null); }
      };
    } catch { resolve(null); }
  });
}

function musicLibraryStore(mode, work) {
  return browserStore(MUSIC_LIBRARY_DB, mode, work);
}

function storeMusicLibrary() {
  musicLibraryStore("readwrite", (store, done) => {
    const put = store.put(musicLibraryFiles, "library");
    put.onsuccess = put.onerror = () => done(null);
  });
}

async function restoreMusicLibrary() {
  const saved = await musicLibraryStore("readonly", (store, done) => {
    const get = store.get("library");
    get.onsuccess = () => done(get.result || null);
    get.onerror = () => done(null);
  });
  if (Array.isArray(saved) && !musicLibraryFiles.length) {
    musicLibraryFiles = saved.filter((file) => file && typeof file.name === "string" && file.bytes instanceof Uint8Array);
    showMusicLibrary();
    refreshMusicPlaylistEditor();
    updateButton();
    checkMusicLibrary();
  }
}

// The playlist: songs pinned to areas on top of the random draw. Kept in this browser; imported and
// exported as a JSON5 file ({ version: 1, tracks: { area: title or "original" } }).
function loadMusicPlaylist() {
  try {
    const saved = JSON.parse(pageStorage.getItem(MUSIC_PLAYLIST_KEY) || "null");
    if (saved && typeof saved === "object") {
      return Object.fromEntries(Object.entries(saved).filter(([, value]) => typeof value === "string"));
    }
  } catch { /* none */ }
  return {};
}

function loadMusicTaggedOnly() {
  try { return pageStorage.getItem(MUSIC_TAGGED_ONLY_KEY) === "on"; } catch { return false; }
}

function saveMusicTaggedOnly() {
  try { pageStorage.setItem(MUSIC_TAGGED_ONLY_KEY, musicTaggedOnly ? "on" : "off"); } catch { /* not remembered */ }
}

// The songs an area's select lists, each with its notes: every song, or under Only show tagged tracks
// (TheGobOne's request, 2026-10-25) only those tagged for the area, and the pinned one whatever it is,
// so a pin never disappears from its select.
function playlistChoices(area, songs, taggedOnly, pinned) {
  return songs.map((song) => ({ song, tagged: area.uses.some((use) => song.uses.includes(use)) }))
    .filter(({ song, tagged }) => tagged || !taggedOnly || song.title === pinned)
    .map(({ song, tagged }) => ({ song, notes: [tagged ? "" : "not tagged for this area",
                                                song.safe ? "" : "unsafe for streaming"].filter(Boolean) }));
}

function saveMusicPlaylist() {
  try { pageStorage.setItem(MUSIC_PLAYLIST_KEY, JSON.stringify(musicPlaylist)); } catch { /* not remembered */ }
}

function musicPlaylistText() {
  return Object.keys(musicPlaylist).length ? JSON.stringify({ version: 1, tracks: musicPlaylist }, null, 2) : null;
}

function musicPlaylistRow() {
  const summary = element("span", { id: "music-playlist-summary", className: "panel-note" });
  musicPlaylistSummary = summary;
  const edit = element("button", { type: "button", className: "btn btn-tint btn-small", textContent: "Edit playlist…" });
  const importInput = element("input", { type: "file", hidden: true, accept: ".json5,.json" });
  const importButton = element("button", { type: "button", className: "btn btn-tint btn-small", textContent: "Import…" });
  const exportButton = element("button", { type: "button", className: "btn btn-tint btn-small", textContent: "Export" });
  const clear = element("button", { type: "button", className: "btn btn-tint btn-small", textContent: "Clear" });
  const editor = element("div", { id: "music-playlist-editor", className: "music-playlist", hidden: true });
  musicPlaylistEditor = editor;
  edit.addEventListener("click", () => openMusicPlaylistEditor(editor));
  importButton.addEventListener("click", () => importInput.click());
  importInput.addEventListener("change", () => importMusicPlaylist(importInput, editor));
  exportButton.addEventListener("click", exportMusicPlaylist);
  clear.addEventListener("click", () => {
    musicPlaylist = {};
    saveMusicPlaylist();
    showMusicPlaylist(editor);
  });
  const control = element("span", { className: "music-playlist-buttons" }, edit, importButton, importInput, exportButton,
                          clear, summary);
  const { row } = settingRow("Playlist", "Pin a song to any area: the title screen, the overworld, each level or " +
    "the ending. Areas left on Random are drawn from the library as usual; Original puts the game's own song " +
    "there. A song marked unsafe for streaming needs Streaming-safe tracks only off.",
    element("span", { className: "music-playlist-control" }, control, editor));
  row.classList.add("music-random-only", "setting--wide");
  showMusicPlaylist(editor);
  return row;
}

function showMusicPlaylist(editor) {
  showMusicPlaylistSummary();
  if (!editor.hidden) fillMusicPlaylistEditor(editor);
}

function showMusicPlaylistSummary() {
  const pinned = Object.keys(musicPlaylist).length;
  musicPlaylistSummary.textContent = pinned ? `${pinned} area${pinned === 1 ? "" : "s"} pinned` : "No playlist";
}

async function openMusicPlaylistEditor(editor) {
  editor.hidden = !editor.hidden;
  if (!editor.hidden) await fillMusicPlaylistEditor(editor);
}

// An open editor lists the songs of the library Music chooses, and marks them by Streaming-safe tracks
// only, so it is filled again when either changes or the local library's files do.
function refreshMusicPlaylistEditor() {
  if (musicPlaylistEditor && !musicPlaylistEditor.hidden && randomMusicChosen()) fillMusicPlaylistEditor(musicPlaylistEditor);
}

// Only show tagged tracks, then one select per area: Random, Original, then the chosen library's songs
// (playlistChoices: a song unsafe for streaming disabled while Streaming-safe tracks only is on; one
// not tagged for the area marked so, or left out under Only show tagged tracks).
async function fillMusicPlaylistEditor(editor) {
  const source = playerSettings.music === "random-local" ? "local" : "standard";
  const fill = ++musicPlaylistFills;
  editor.replaceChildren(element("p", { className: "panel-note", textContent: "Loading the library's songs…" }));
  let areas, songs;
  try {
    ({ areas } = await ask("musicAreas", {}));
    const answer = await ask("musicSongs", { source, musicLibraries: musicLibraryFiles });
    if (answer.error) throw new Error(answer.error);
    songs = answer.songs;
  } catch (err) {
    if (fill !== musicPlaylistFills) return;
    editor.replaceChildren(element("p", { className: "setting-reason", textContent: `No songs: ${err.message}` }));
    return;
  }
  if (fill !== musicPlaylistFills) return;      // a newer fill (another library or switch) replaces this one
  const safeOnly = playerSettings.musicStreamingSafeOnly !== "off";
  const taggedOnly = element("input", { type: "checkbox", id: "music-tagged-only", checked: musicTaggedOnly });
  taggedOnly.addEventListener("change", () => {
    musicTaggedOnly = taggedOnly.checked;
    saveMusicTaggedOnly();
    fillMusicPlaylistEditor(editor);
  });
  const rows = areas.map((area) => {
    const select = element("select", { className: "select", ariaLabel: `Playlist: ${area.label}` });
    select.append(element("option", { value: "random", textContent: "Random" }),
                  element("option", { value: "original", textContent: "Original" }));
    const pinned = musicPlaylist[area.key];
    for (const { song, notes } of playlistChoices(area, songs, musicTaggedOnly, pinned)) {
      select.append(element("option", { value: song.title, disabled: safeOnly && !song.safe,
                                        textContent: notes.length ? `${song.title} (${notes.join("; ")})` : song.title }));
    }
    // A pin the chosen library does not have stays visible (generating would refuse it), not shown as Random.
    if (pinned && pinned !== "original" && !songs.some((song) => song.title === pinned)) {
      select.append(element("option", { value: pinned, textContent: `${pinned} (not in this library)` }));
    }
    select.value = pinned || "random";
    select.addEventListener("change", () => {
      if (select.value === "random") delete musicPlaylist[area.key];
      else musicPlaylist[area.key] = select.value;
      saveMusicPlaylist();
      showMusicPlaylistSummary();
    });
    return element("label", { className: "music-playlist-area" }, element("span", { textContent: area.label }), select);
  });
  editor.replaceChildren(element("label", { className: "music-tagged-only" }, taggedOnly, " Only show tagged tracks"),
                         ...rows);
}

async function importMusicPlaylist(input, editor) {
  const [file] = input.files;
  input.value = "";
  if (!file) return;
  try {
    // JSON5 as ZORA writes it is JSON; comments, unquoted keys and trailing commas are read too.
    const text = (await file.text()).replace(/^\s*\/\/.*$/gm, "").replace(/([{,]\s*)([A-Za-z_]\w*)(\s*:)/g, '$1"$2"$3')
      .replace(/,(\s*[}\]])/g, "$1");
    const parsed = JSON.parse(text);
    if (!parsed || typeof parsed.tracks !== "object") throw new Error("not a playlist (no tracks)");
    musicPlaylist = Object.fromEntries(Object.entries(parsed.tracks)
      .filter(([, value]) => typeof value === "string" && value !== "random"));
    saveMusicPlaylist();
    showMusicPlaylist(editor);
    status(`Playlist ${file.name} imported.`, "ready");
  } catch (err) {
    status(`Playlist not imported: ${err.message}`, "error");
  }
}

function exportMusicPlaylist() {
  const text = musicPlaylistText() || JSON.stringify({ version: 1, tracks: {} }, null, 2);
  const url = URL.createObjectURL(new Blob([text + "\n"], { type: "application/json5" }));
  const link = element("a", { href: url, download: "zora-playlist.json5" });
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Random (local library) needs a library, one with tracks to place, before a seed can be generated.
function musicReady() {
  if (!(randomMusicChosen() && playerSettings.music === "random-local")) return true;
  return musicLibraryFiles.length > 0 && !(musicLibraryCheck && musicLibraryCheck.problem);
}

// The level label's word (FP-LEVEL-01): a listed word or the player's own. The rule is
// metadata.levelWord, zora/rom/player_settings.py's (tests/test_level_word.py runs this function
// in Node against Python's level_word_problem).
const LEVEL_WORD_HELP = "The word the status bar and the hints show before a level's number in place of LEVEL. " +
                        "Words of up to six characters keep the dash (CASTLE-1); seven-character words drop it to " +
                        "fit (DUNGEON1). Random: one of the listed words, picked by the seed number (the same seed " +
                        "always shows the same word).";

function normalizedLevelWord(text) {
  return text.trim().toUpperCase();
}

function levelWordProblem(word, rule) {
  if (word === rule.random) return null;
  if (!word) return "type a word";
  if (word.length > rule.maxLength) return `at most ${rule.maxLength} characters`;
  const unknown = [...new Set([...word].filter((char) => !rule.characters.includes(char)))].sort();
  if (unknown.length) return `the game's font has no ${unknown.join(" ")}`;
  return null;
}

function levelLabel(word, rule) {
  return `${word}${word.length <= rule.dashMaxLength ? "-" : ""}1`;
}

function levelWordRow() {
  const rule = metadata.levelWord;
  const random = "a listed word, picked by the seed number";
  return wordChoiceRow({
    key: "levelWord", name: "Level name", help: LEVEL_WORD_HELP, maxLength: rule.maxLength,
    defaultWord: rule.default,
    options: [...rule.choices.map((word) => ({ value: word, label: word })), { value: rule.random, label: "Random" }],
    problem: (word) => levelWordProblem(word, rule),
    shows: (word) => (word === rule.random ? `Shows ${random}.` : `Shows as ${levelLabel(word, rule)}` +
                      (word.length > rule.dashMaxLength ? " (seven characters: no room for the dash)." : ".")),
    keeps: (word) => (word === rule.random ? random : levelLabel(word, rule)),
  });
}

// The boss-sound label's word (FP-ROAR-01): " -ROAR-  " in -LIFE-'s place while a dungeon room's
// boss sound plays. ROAR, Random (a listed word chosen by the seed number), a listed word or the
// player's own four characters; the rule is metadata.bossSoundWord (tests/test_boss_sound_word.py
// runs bossSoundWordProblem in Node against Python's).
const BOSS_SOUND_WORD_HELP = "In a dungeon room where you hear a boss, the status bar's -LIFE- label changes to " +
                             "-ROAR-. Choose another four-letter word, your own, or Random: one of the listed " +
                             "words, picked by the seed number (the same seed always shows the same word).";

function bossSoundWordProblem(word, rule) {
  if (word === rule.random) return null;
  if (word.length !== rule.length) return `exactly ${rule.length} characters`;
  const unknown = [...new Set([...word].filter((char) => !rule.characters.includes(char)))].sort();
  if (unknown.length) return `the game's font has no ${unknown.join(" ")}`;
  return null;
}

function bossSoundWordRow() {
  const rule = metadata.bossSoundWord;
  const label = (word) => (word === rule.random ? "a listed word, picked by the seed number" : `-${word}-`);
  return wordChoiceRow({
    key: "bossSoundWord", name: "Boss-sound label", help: BOSS_SOUND_WORD_HELP, maxLength: rule.length,
    defaultWord: rule.default,
    options: [{ value: rule.default, label: rule.default }, { value: rule.random, label: "Random" },
              ...rule.choices.map((word) => ({ value: word, label: word }))],
    problem: (word) => bossSoundWordProblem(word, rule),
    shows: (word) => `Shows ${label(word)}.`,
    keeps: label,
  });
}

// A word setting's row: a list of choices plus "Custom…", whose text box is checked as typed;
// a word that breaks the rule is not used (the setting keeps its last good word).
const CUSTOM_WORD = "custom";

function wordChoiceRow({ key, name, help, maxLength, defaultWord, options, problem, shows, keeps }) {
  if (typeof playerSettings[key] !== "string" || problem(playerSettings[key])) playerSettings[key] = defaultWord;
  const listed = options.some((option) => option.value === playerSettings[key]);
  const select = selectControl(`player-${key}`, name, [...options, { value: CUSTOM_WORD, label: "Custom…" }],
                               () => update());
  select.value = listed ? playerSettings[key] : CUSTOM_WORD;
  const input = element("input", { type: "text", id: `player-${key}-custom`, className: "select level-word-input",
                                   maxLength, spellcheck: false, autocomplete: "off",
                                   ariaLabel: `${name}: your own word`, value: listed ? "" : playerSettings[key] });
  input.addEventListener("input", () => update());
  const control = element("span", { className: "level-word-control" }, select, input);
  const { row, reason } = settingRow(name, help, control);
  function update() {
    const custom = select.value === CUSTOM_WORD;
    input.hidden = !custom;
    const word = custom ? normalizedLevelWord(input.value) : select.value;
    const wrong = problem(word);
    row.classList.toggle("setting--problem", Boolean(wrong));
    input.classList.toggle("level-word-input--error", Boolean(wrong));
    if (wrong) {
      reason.textContent = `Not used: ${wrong}. The game keeps ${keeps(playerSettings[key])}.`;
      return;
    }
    playerSettings[key] = word;
    savePlayerSettings();
    reason.textContent = shows(word);
  }
  update();
  return row;
}

// The Link sprite (FP-LINK-02; zora/rom/link_sprite.py): PRG0's Link, one of ZORA's built-in sets
// (metadata.linkSpriteSet.builtIn), a set the player loads (a JSON file, docs/link-sprite-sets.md), or
// Random: Link, a built-in set or the loaded one, picked by the seed number. The loaded set is kept in
// this browser (not in the settings file, which keeps the choice); Python checks it again when a seed
// is made. Single player only.
const PLAYABLE_CHARACTER = "Playable character";
const LINK_SPRITE_HELP = "Who you play as: Link, one of ZORA's sprite sets, or a sprite set you load (a .json " +
  "sprite-set file with a name, an author and 640 bytes of tile art). Random: Link, one of ZORA's sets or yours, " +
  "picked by the seed number. A set changes only how the character is drawn, in play, on the title story and on " +
  "the file-select screen. A set drawn for its own colors gets them unless you pick your own (Playable " +
  "character's colors, under the sprite): its other two colors, and its tunic colors too when its first color " +
  "draws the character rather than clothing.";

class LinkSpriteSetError extends Error {}

const COLOR_ONE_CLOTHING = "clothing";
const COLOR_ONE_ART = "art";

// A sprite-set file's object, checked as Python checks it (zora/rom/link_sprite.py sprite_set_from_object):
// the format and version, a name and an author, and exactly metadata.linkSpriteSet.size bytes of tiles.
function checkedLinkSpriteSet(data, rule) {
  if (data === null || typeof data !== "object" || Array.isArray(data)) {
    throw new LinkSpriteSetError("a Link sprite set file holds one JSON object");
  }
  if (data.format !== rule.format) {
    throw new LinkSpriteSetError(`not a Link sprite set file (its "format" is not "${rule.format}")`);
  }
  if (data.version !== rule.version) {
    throw new LinkSpriteSetError(`a Link sprite set file of version ${JSON.stringify(data.version)}: this ZORA ` +
                                 `reads version ${rule.version}`);
  }
  for (const field of ["name", "author"]) {
    if (typeof data[field] !== "string" || !data[field].trim()) {
      throw new LinkSpriteSetError(`a Link sprite set needs a ${field}`);
    }
  }
  if (typeof data.tiles !== "string") throw new LinkSpriteSetError('a Link sprite set file needs its tile data ("tiles", base64)');
  let size;
  try { size = atob(data.tiles).length; } catch { throw new LinkSpriteSetError("a Link sprite set's tile data is not base64"); }
  if (size !== rule.size) {
    throw new LinkSpriteSetError(`a Link sprite set holds exactly ${rule.size} bytes of tile data, not ${size}`);
  }
  const colors = data.recommendedColors;
  const color = (value) => Number.isInteger(value) && value >= 0 && value < NES_PALETTE.length && value !== BLACKER_THAN_BLACK;
  const recommended = colors && Array.isArray(colors.tunics) && colors.tunics.length === 3 && Array.isArray(colors.other)
    && colors.other.length === 2 && [...colors.tunics, ...colors.other].every(color)
    ? { tunics: colors.tunics, other: colors.other } : undefined;
  if (recommended && colors.colorOne !== undefined) {
    if (colors.colorOne !== COLOR_ONE_CLOTHING && colors.colorOne !== COLOR_ONE_ART) {
      throw new LinkSpriteSetError(`a Link sprite set's color 1 ("colorOne") is "${COLOR_ONE_CLOTHING}" or ` +
                                   `"${COLOR_ONE_ART}", not ${String(colors.colorOne)}`);
    }
    if (colors.colorOne === COLOR_ONE_ART) recommended.colorOne = COLOR_ONE_ART;
  }
  const fromGame = data.fromGame === undefined ? [] : data.fromGame;
  const tiles = Uint8Array.from(atob(data.tiles), (character) => character.charCodeAt(0));
  if (!Array.isArray(fromGame) || !fromGame.every((pair) => Array.isArray(pair) && pair.length === 2)) {
    throw new LinkSpriteSetError('a Link sprite set\'s "fromGame" is a list of [start, end] pairs');
  }
  let previousEnd = 0;
  for (const [start, end] of fromGame) {
    if (!(Number.isInteger(start) && Number.isInteger(end) && previousEnd <= start && start < end && end <= rule.size)) {
      throw new LinkSpriteSetError(`a Link sprite set's "fromGame" ranges lie in order inside its ${rule.size} bytes, ` +
                                   `apart: not [${start}, ${end}]`);
    }
    if (tiles.subarray(start, end).some((byte) => byte)) {
      throw new LinkSpriteSetError(`a Link sprite set holds zeros where "fromGame" takes the game's bytes (${start} to ${end})`);
    }
    previousEnd = end;
  }
  return { format: data.format, version: data.version, name: data.name, author: data.author,
           provenance: typeof data.provenance === "string" ? data.provenance : "", tiles: data.tiles,
           ...(recommended ? { recommendedColors: recommended } : {}), ...(fromGame.length ? { fromGame } : {}) };
}

function loadLinkSpriteSet() {
  try {
    const saved = JSON.parse(pageStorage.getItem(LINK_SPRITE_SET_KEY) || "null");
    return saved && typeof saved === "object" && typeof saved.tiles === "string" ? saved : null;
  } catch { return null; }
}

// A built-in set by its choice (LINK_SPRITE_BUILT_IN and its id), or null.
function builtInLinkSpriteSet(choice) {
  const id = choice.slice(LINK_SPRITE_BUILT_IN.length);
  return (metadata ? metadata.linkSpriteSet.builtIn : []).find((set) => set.id === id) || null;
}

function linkSpriteRow() {
  const set = loadLinkSpriteSet();
  const options = [{ value: LINK_SPRITE_LINK, label: "Link (original)" },
                   ...metadata.linkSpriteSet.builtIn.map((builtIn) => ({
                     value: LINK_SPRITE_BUILT_IN + builtIn.id, label: builtIn.name }))];
  if (set) options.push({ value: LINK_SPRITE_SET, label: `${set.name} (yours)` });
  options.push({ value: LINK_SPRITE_RANDOM, label: "Random" });
  if (!options.some((option) => option.value === playerSettings.linkSprite)) playerSettings.linkSprite = LINK_SPRITE_LINK;
  const select = selectControl("player-linkSprite", PLAYABLE_CHARACTER, options, () => {
    playerSettings.linkSprite = select.value;
    savePlayerSettings();
    showLinkSpriteInfo();
    refreshLinkSpritePreview();
    refreshLinkSpriteSwap();
  });
  select.value = playerSettings.linkSprite;
  const file = element("input", { type: "file", id: "player-linkSprite-file", hidden: true, accept: ".json,application/json" });
  const load = element("button", { type: "button", id: "player-linkSprite-load", className: "btn btn-tint btn-small",
                                   textContent: "Load a set…" });
  load.addEventListener("click", () => file.click());
  const control = element("span", { className: "link-sprite-control" }, select, load, file);
  const { row, reason } = settingRow(PLAYABLE_CHARACTER, LINK_SPRITE_HELP, control);
  row.classList.add("single-only");
  // Under the row: who drew the sprite and the colors it was drawn for (left), the preview (right).
  row.append(element("div", { className: "link-sprite-details" },
                     element("div", { id: "link-sprite-info", className: "link-sprite-info" }), linkSpritePreview()),
             linkSpriteSwapControl());
  showLinkSpriteInfo(row.querySelector("#link-sprite-info"));
  file.addEventListener("change", async () => {
    const chosen = file.files[0];
    file.value = "";
    if (!chosen) return;
    try {
      let data;
      try { data = JSON.parse(await chosen.text()); } catch {
        throw new LinkSpriteSetError("a Link sprite set file is JSON; this one does not read as JSON");
      }
      const checked = checkedLinkSpriteSet(data, metadata.linkSpriteSet);
      try { pageStorage.setItem(LINK_SPRITE_SET_KEY, JSON.stringify(checked)); } catch {
        throw new LinkSpriteSetError("this browser isn't keeping data for this page, so it can't keep the set");
      }
      playerSettings.linkSprite = LINK_SPRITE_SET;
      savePlayerSettings();
      row.replaceWith(linkSpriteRow());
    } catch (err) {
      if (!(err instanceof LinkSpriteSetError)) throw err;
      row.classList.add("setting--problem");
      reason.textContent = `${chosen.name}: ${err.message}. Not loaded.`;
    }
  });
  return row;
}

// A person set that can also draw the person as Link (its "swap").
function linkSpriteHasSwap(choice) {
  const set = chosenLinkSpriteSet(choice);
  return Boolean(set && Array.isArray(set.swap) && set.swap.length);
}

// Under the sprite: the swap's checkbox, shown only for a person set that has one.
function linkSpriteSwapControl() {
  const box = element("input", { type: "checkbox", id: "player-linkSpriteSwap" });
  const text = element("span");
  const label = element("label", { id: "link-sprite-swap", className: "link-sprite-swap" }, box, text);
  box.addEventListener("change", () => {
    playerSettings.linkSpriteSwap = box.checked ? "on" : "off";
    savePlayerSettings();
  });
  refreshLinkSpriteSwap(label);
  return label;
}

function refreshLinkSpriteSwap(label = $("link-sprite-swap")) {
  if (!label) return;
  const set = chosenLinkSpriteSet(playerSettings.linkSprite);
  label.hidden = !linkSpriteHasSwap(playerSettings.linkSprite);
  label.querySelector("input").checked = !label.hidden && playerSettings.linkSpriteSwap === "on";
  label.querySelector("span").textContent = set ? ` Swap: ${set.name} also looks like Link` : "";
  label.title = "The person you play as also takes Link's place where the game draws them. " +
                "Off by default; Random never swaps.";
}

// The chosen sprite's set (built-in or loaded), or null (Link, Random).
function chosenLinkSpriteSet(choice) {
  if (choice.startsWith(LINK_SPRITE_BUILT_IN)) return builtInLinkSpriteSet(choice);
  return choice === LINK_SPRITE_SET ? loadLinkSpriteSet() : null;
}

// A recommended color's label beside its swatch, text so touch screens show it too (a player who cannot
// tell the swatches apart reads it): its NES palette value and a name, "$06 dark red", "$27 light orange".
// The name is the palette's column (the low digit, the hue) shaded by its row (the high digit, the
// brightness: dark, plain, light, pale); the colors that are not a shade of a plain hue (the grays and
// whites, browns and olives, navy, teal, pink and the like) have their own names, and the blacks none.
const NES_HUE_NAMES = [
  "gray", "blue", "blue", "violet", "purple", "rose", "red", "orange", "yellow", "green", "green", "sea green", "cyan",
  "black", "black", "black",
];
const NES_ROW_SHADES = ["dark ", "", "light ", "pale "];
const NES_NAMED_COLORS = {
  0x00: "dark gray", 0x10: "gray", 0x20: "white", 0x30: "white", 0x2D: "charcoal", 0x3D: "light gray",
  0x01: "navy", 0x22: "periwinkle", 0x32: "lavender", 0x24: "magenta", 0x05: "maroon", 0x25: "pink",
  0x35: "pale pink", 0x07: "dark brown", 0x17: "brown", 0x08: "dark olive", 0x18: "olive", 0x28: "yellow",
  0x1C: "teal",
};
const NES_HUE_MASK = 0x0F;
const NES_ROW_SHIFT = 4;
const NES_FIRST_BLACK_COLUMN = 0x0D;

function nesColorName(color) {
  if (color in NES_NAMED_COLORS) return NES_NAMED_COLORS[color];
  const hue = color & NES_HUE_MASK;
  return hue >= NES_FIRST_BLACK_COLUMN ? NES_HUE_NAMES[hue] : NES_ROW_SHADES[color >> NES_ROW_SHIFT] + NES_HUE_NAMES[hue];
}

function paletteValue(color) {
  return `$${color.toString(16).toUpperCase().padStart(2, "0")}`;
}

function nesColorLabel(color) {
  return `${paletteValue(color)} ${nesColorName(color)}`;
}

function colorSwatch(color) {
  const swatch = element("span", { className: "link-sprite-swatch" });
  swatch.style.background = NES_PALETTE[color];
  return element("span", { className: "link-sprite-color" }, swatch,
                 element("span", { className: "link-sprite-color-label", textContent: nesColorLabel(color) }));
}

// "Use recommended colors": all five of a set's colors (its three tunic colors and its two other colors,
// whether its color 1 is clothing or art) as the player's own, the same as picking each by hand.
function recommendedColorSettings(recommended) {
  const values = [...recommended.tunics, ...recommended.other];
  return { ...Object.fromEntries([...TUNIC_SLOTS, ...LINK_COLOR_SLOTS].map((key, index) => [key, values[index]])),
           characterColors: CHARACTER_COLORS_MINE };
}

function applyRecommendedColors(recommended) {
  Object.assign(playerSettings, recommendedColorSettings(recommended));
  for (const key of [...TUNIC_SLOTS, ...LINK_COLOR_SLOTS]) {
    const show = colorPickers.get(key);
    if (show) show(playerSettings[key]);
  }
  savePlayerSettings();
  const advanced = $("link-colors-advanced");
  if (advanced && LINK_COLOR_SLOTS.some((key, index) => playerSettings[key] !== metadata.linkSpriteSet.fixedColors[index])) {
    advanced.open = true;
  }
  showLinkSpriteInfo();
  showColorChange($("marker-note"));
}

// Who drew the chosen sprite, the colors it was drawn for, labeled, and a button that makes them the player's own.
function showLinkSpriteInfo(info = $("link-sprite-info")) {
  if (!info) return;
  const choice = playerSettings.linkSprite;
  const set = chosenLinkSpriteSet(choice);
  if (!set) {
    info.replaceChildren(element("p", { className: "panel-note", textContent: choice === LINK_SPRITE_RANDOM
      ? "The original Link, one of ZORA's sets or yours, picked by the seed number." : "The original Link." }),
      ...(choice === LINK_SPRITE_RANDOM ? [characterColorsControl(null)] : []));
    return;
  }
  const lines = [element("p", { className: "link-sprite-artist" }, "By ", element("strong", { textContent: set.author }),
                         choice === LINK_SPRITE_SET ? " (your set)" : "")];
  if (choice === LINK_SPRITE_SET && set.provenance) lines.push(element("p", { className: "panel-note", textContent: set.provenance }));
  const recommended = set.recommendedColors;
  if (recommended) {
    lines.push(element("div", { className: "link-sprite-colors" },
      element("span", { className: "panel-note", textContent: "Drawn for: tunics" }),
      ...recommended.tunics.map(colorSwatch),
      element("span", { className: "panel-note", textContent: "other colors" }),
      ...recommended.other.map(colorSwatch)));
    const apply = element("button", { type: "button", id: "link-sprite-use-colors", className: "btn btn-tint btn-small",
                                      textContent: "Use recommended colors" });
    apply.title = "Sets your tunic colors and other colors to all five colors above (My own), as if picked by hand.";
    apply.addEventListener("click", () => applyRecommendedColors(recommended));
    lines.push(element("div", { className: "link-sprite-colors" }, characterColorsControl(recommended), apply));
  }
  info.replaceChildren(...lines);
}

// Playable character's colors: the set's own (the default) or the player's tunic and other colors.
function characterColorsControl(recommended) {
  const label = "Playable character's colors";
  const select = selectControl("player-characterColors", label, [
    { value: CHARACTER_COLORS_SET, label: "The set's own" }, { value: CHARACTER_COLORS_MINE, label: "My own" }], () => {
    playerSettings.characterColors = select.value;
    savePlayerSettings();
    showColorChange($("marker-note"));
  });
  select.value = playerSettings.characterColors;
  select.title = !recommended
    ? "The set's own: the colors the seed's set was drawn for, if it has any. My own: your tunic and other colors."
    : recommended.colorOne === COLOR_ONE_ART
    ? "The set's own: all five colors above, its first color drawing the character, not clothing. My own: your tunic and other colors."
    : "The set's own: its other two colors, with your tunic colors. My own: your tunic and other colors.";
  return element("label", { className: "link-sprite-colors" }, `${label}: `, select);
}

// The tunic colors and other colors the ROM gets (zora/rom/player_settings.py shown_link_colors): the
// player's, or a chosen set's own (its other colors, and its tunics when its color 1 is art).
function shownLinkColors(set) {
  const mine = { tunics: TUNIC_SLOTS.map((key) => playerSettings[key]), other: LINK_COLOR_SLOTS.map((key) => playerSettings[key]) };
  const recommended = set && set.recommendedColors;
  if (playerSettings.characterColors === CHARACTER_COLORS_MINE || !recommended) return mine;
  return { tunics: recommended.colorOne === COLOR_ONE_ART ? recommended.tunics : mine.tunics, other: recommended.other };
}

// A color changed: the map-marker note and the sprite preview.
function showColorChange(markerNote) {
  if (markerNote) showMarkerNote(markerNote);
  refreshLinkSpritePreview();
}

// The Link sprite's preview: the main pose (walking down, with the small shield) in each tunic color, as the
// game draws it: color 1 the tunic, colors 2 and 3 Link's other colors (the game's unless changed).
// The original Link is read from the player's ROM (its Link groups), so it shows once a ROM is chosen.
const PREVIEW_HALVES = [17, 5];         // the set's 8x16 halves: tile $58 (left, the shield) and $0A (right)
const PREVIEW_SCALE = 4;
const TUNIC_NAMES = { greenTunic: "Green tunic", blueRingTunic: "Blue ring", redRingTunic: "Red ring" };

function base64Bytes(text) {
  return Uint8Array.from(atob(text), (character) => character.charCodeAt(0));
}

// The file offsets in metadata count the 16-byte iNES header; a ROM file without one sits 16 bytes earlier.
function headerShift(rom) {
  return rom[0] === 0x4E && rom[1] === 0x45 && rom[2] === 0x53 && rom[3] === 0x1A ? 0 : -16;
}

// A built-in-art set's 640 bytes, assembled from the player's ROM as Python assembles them
// (zora/rom/link_art.py art_tiles): each of Link's halves is a source half's two tiles, mirrored if
// asked, its colors 1-3 becoming the set's colors; color 0 stays transparent.
function artSetTiles(set, rom) {
  const art = metadata.linkSpriteSet.art;
  const header = headerShift(rom);
  const colors = set.colors || [1, 2, 3];
  const tiles = new Uint8Array(art.halves.length * 32);
  art.halves.forEach((name, index) => {
    const half = set.halves[name];
    const [offset, firstTile] = art.blocks[half.block];
    const source = offset + header + (parseInt(half.tile.slice(1), 16) - firstTile) * 16;
    for (let tile = 0; tile < 2; tile++) {
      for (let row = 0; row < 8; row++) {
        const low = rom[source + tile * 16 + row];
        const high = rom[source + tile * 16 + 8 + row];
        for (let column = 0; column < 8; column++) {
          const bit = 7 - column;
          let color = ((low >> bit) & 1) | (((high >> bit) & 1) << 1);
          if (color) color = colors[color - 1];
          const to = half.mirror ? column : bit;
          tiles[index * 32 + tile * 16 + row] |= (color & 1) << to;
          tiles[index * 32 + tile * 16 + 8 + row] |= (color >> 1) << to;
        }
      }
    }
  });
  return tiles;
}

// The 640 bytes the current choice draws Link from, or null (Random, or the original or a built-in-art
// set without a ROM).
function linkSpritePreviewTiles(choice) {
  if (choice.startsWith(LINK_SPRITE_BUILT_IN)) {
    const builtIn = builtInLinkSpriteSet(choice);
    if (builtIn && builtIn.format === metadata.linkSpriteSet.art.format) {
      return baseRom ? artSetTiles(builtIn, baseRom) : null;
    }
    return builtIn ? setTiles(builtIn) : null;
  }
  if (choice === LINK_SPRITE_SET) {
    const set = loadLinkSpriteSet();
    return set ? setTiles(set) : null;
  }
  if (choice === LINK_SPRITE_LINK && baseRom) {
    const header = headerShift(baseRom);
    return Uint8Array.from(metadata.linkSpriteSet.groups.flatMap(([offset, tiles]) =>
      [...baseRom.subarray(offset + header, offset + header + tiles * 16)]));
  }
  return null;
}

// A 640-byte set's tiles, its fromGame ranges read from the player's ROM's own Link (zora/rom/link_art.py
// sprite_set_tiles), or null when it has some and no ROM is chosen.
function setTiles(set) {
  const tiles = base64Bytes(set.tiles);
  if (!set.fromGame || !set.fromGame.length) return tiles;
  if (!baseRom) return null;
  const original = linkSpritePreviewTiles(LINK_SPRITE_LINK);
  for (const [start, end] of set.fromGame) tiles.set(original.subarray(start, end), start);
  return tiles;
}

// One 16x16 frame of a set's tiles as rows of color indexes (0-3).
function previewFrame(tiles) {
  const rows = Array.from({ length: 16 }, () => []);
  for (const half of PREVIEW_HALVES) {
    for (let y = 0; y < 16; y++) {
      const tile = (2 * half + (y >> 3)) * 16;
      const low = tiles[tile + (y & 7)];
      const high = tiles[tile + 8 + (y & 7)];
      for (let x = 0; x < 8; x++) rows[y].push(((low >> (7 - x)) & 1) | (((high >> (7 - x)) & 1) << 1));
    }
  }
  return rows;
}

function drawPreview(canvas, frame, tunic, other) {
  const context = canvas.getContext("2d");
  const colors = [null, NES_PALETTE[tunic], ...other.map((color) => NES_PALETTE[color])];
  context.clearRect(0, 0, canvas.width, canvas.height);
  frame.forEach((row, y) => row.forEach((index, x) => {
    if (!index) return;
    context.fillStyle = colors[index];
    context.fillRect(x * PREVIEW_SCALE, y * PREVIEW_SCALE, PREVIEW_SCALE, PREVIEW_SCALE);
  }));
}

function linkSpritePreview() {
  const figures = TUNIC_SLOTS.map((key) => element("figure", { className: "link-preview-figure" },
    element("canvas", { width: 16 * PREVIEW_SCALE, height: 16 * PREVIEW_SCALE, ariaLabel: TUNIC_NAMES[key] }),
    element("figcaption", { textContent: TUNIC_NAMES[key] })));
  const note = element("p", { className: "panel-note link-preview-note" });
  const preview = element("div", { id: "link-sprite-preview", className: "link-preview" },
                          element("div", { className: "link-preview-figures" }, ...figures), note);
  refreshLinkSpritePreview(preview);
  return preview;
}

// Redraws the preview (the choice, a tunic color or the ROM changed).
function refreshLinkSpritePreview(preview = $("link-sprite-preview")) {
  if (!preview) return;
  const tiles = linkSpritePreviewTiles(playerSettings.linkSprite);
  const figures = preview.querySelector(".link-preview-figures");
  const note = preview.querySelector(".link-preview-note");
  figures.hidden = tiles === null;
  note.textContent = tiles !== null ? ""
    : playerSettings.linkSprite === LINK_SPRITE_RANDOM ? "Random: the seed number picks the sprite, so there is no preview."
    : playerSettings.linkSprite === LINK_SPRITE_LINK ? "Choose your ROM to preview the original Link."
    : "Choose your ROM to preview this sprite: it is drawn from your ROM's own art.";
  if (tiles === null) return;
  const frame = previewFrame(tiles);
  const shown = shownLinkColors(chosenLinkSpriteSet(playerSettings.linkSprite));
  const randomTunic = shown.tunics.some((color) => color === RANDOM_COLOR);
  if (randomTunic) note.textContent = "A Random tunic color shows here in its default color.";
  TUNIC_SLOTS.forEach((key, index) => {
    const color = shown.tunics[index] === RANDOM_COLOR ? COLOR_SLOTS.find((slot) => slot.key === key).default
      : shown.tunics[index];
    drawPreview(figures.children[index].querySelector("canvas"), frame, color, shown.other);
  });
}

// The map marker note (docs/reports/minimap-marker.md): shown while any tunic color is one
// zora/ draws the marker in Link's skin color for (metadata.markerHidingColors, the same set).
const MARKER_NOTE = "Note: Because one of the selected tunic colors is dark, the player's minimap color " +
                    "will be lighter to ensure it stays visible.";
const colorPickers = new Map();         // color slot key -> its picker's show(value) (initColorPicker)

function showMarkerNote(note) {
  note.hidden = !TUNIC_SLOTS.some((key) => metadata.markerHidingColors.includes(playerSettings[key]));
}

// ---------------------------------------------------------------------------
// Presets: the built-in ones (metadata) and the player's own (this browser)
// ---------------------------------------------------------------------------

function presetRow(name, preview, load, extraClass = "") {
  const info = element("div", { className: "preset-info" },
    element("span", { className: "preset-name", textContent: name }),
    element("span", { className: "preset-preview", textContent: preview }));
  const button = element("button", { type: "button", className: "btn btn-tint btn-small", textContent: "Load" });
  button.addEventListener("click", load);
  return { row: element("div", { className: `preset-row ${extraClass}` }, info, button), info, button };
}

function buildPresets() {
  for (const preset of metadata.presets) {
    const { row, info, button } = presetRow(preset.label, preset.flags,
                                            () => loadPreset(preset.label, preset.flags, preset.zoraFlags || ""));
    button.disabled = !preset.available;
    button.title = preset.reasons.map(plainText).join("\n");
    if (!preset.available) info.append(element("span", { className: "preset-reason", textContent: plainText(preset.reason) }));
    row.dataset.label = preset.label;
    $("presets-list").append(row);
  }
  renderCustomPresets();
  $("presets-btn").disabled = false;
}

// The saved slots: CUSTOM_SLOT_COUNT entries, each {name, flags, zoraFlags}
// or null; null for the whole list when this browser keeps nothing.
function readCustomPresets() {
  try {
    const probe = `${CUSTOM_PRESETS_KEY}.probe`;
    pageStorage.setItem(probe, "1");
    pageStorage.removeItem(probe);
    return checkedCustomPresets(JSON.parse(pageStorage.getItem(CUSTOM_PRESETS_KEY) || "[]"));
  } catch {
    return null;
  }
}

// The slots as this page keeps them, from any earlier page's saved list (fewer slots, no ZORA flags).
function checkedCustomPresets(saved) {
  const slots = Array.from({ length: CUSTOM_SLOT_COUNT }, (_, i) => (Array.isArray(saved) ? saved[i] : null));
  return slots.map((slot) => (slot && typeof slot.name === "string" && typeof slot.flags === "string"
    ? { name: slot.name, flags: slot.flags, zoraFlags: typeof slot.zoraFlags === "string" ? slot.zoraFlags : "" }
    : null));
}

function writeCustomPresets(slots) {
  try {
    pageStorage.setItem(CUSTOM_PRESETS_KEY, JSON.stringify(slots));
    return true;
  } catch {
    return false;
  }
}

function renderCustomPresets() {
  const slots = readCustomPresets();
  const list = $("custom-presets");
  list.replaceChildren();
  if (slots === null) {
    $("custom-presets-note").textContent = "Your presets are unavailable: this browser is not keeping data for this page.";
  }
  for (let index = 0; index < CUSTOM_SLOT_COUNT; index++) {
    const slot = slots ? slots[index] : null;
    const number = index + 1;
    const name = element("input", { type: "text", className: "slot-name", value: slot ? slot.name : "",
                                    placeholder: slot ? "Name this preset" : "Empty slot: type a name, then Save",
                                    ariaLabel: `Name for custom preset ${number}`, disabled: slots === null });
    const detail = slot ? `${slot.flags}  ·  ZORA ${slot.zoraFlags || "none"}`
      : slots === null ? "Unavailable" : "Nothing saved yet";
    const load = element("button", { type: "button", className: "btn btn-tint btn-small", textContent: "Load",
                                     disabled: !slot });
    load.addEventListener("click", () => loadPreset(slot.name, slot.flags, slot.zoraFlags));
    const save = element("button", { type: "button", className: "btn btn-solid btn-small",
                                     textContent: slot ? "Overwrite" : "Save here", disabled: slots === null || !form });
    save.addEventListener("click", () => {
      const saved = readCustomPresets();
      if (!saved || !form) return;
      saved[index] = { name: name.value.trim() || `Custom preset ${number}`, flags: form.flags,
                       zoraFlags: form.zora.ok ? form.zora.flags : "" };
      writeCustomPresets(saved);
      renderCustomPresets();
      list.querySelectorAll(".slot-name")[index].focus();
    });
    list.append(element("div", { className: `slot${slot ? " slot--filled" : ""}` },
      element("span", { className: "slot-number", textContent: String(number) }),
      element("div", { className: "slot-info" }, name,
              element("span", { className: "preset-preview", textContent: detail })),
      element("div", { className: "slot-actions" }, load, save)));
  }
}

// ---------------------------------------------------------------------------
// The settings file (owner, 2026-10-17): everything this page remembers, as one YAML file a player
// loads in another browser or after clearing site data. SETTINGS_FORMAT goes up only when a file
// this page writes would be misread by an older page; a page refuses a newer format and keeps
// reading every older one (tests/test_web_settings_file.py pins a format 1 file).
// ---------------------------------------------------------------------------

const SETTINGS_FORMAT_KEY = "zora_page_settings";
const SETTINGS_FORMAT = 1;
const THEMES = ["light", "dark"];
const NOT_A_SETTINGS_FILE = "This isn't a ZORA settings file: it has no zora_page_settings line.";
const YAML_KEY = /^([A-Za-z_][\w-]*)\s*:(?:\s+(.*))?$/;

// The build's full label, the version with its date and commit (scripts/build_site.py version_label), for
// "Copy bug report info" and a saved settings file; the version pill shows the version alone on the regular channel.
function buildLabel() {
  return EMBEDDED_INFO?.build || $("version").textContent;
}

class SettingsFileError extends Error {}

// What the file holds, in its order: the format and the page that saved it, then the settings.
function pageSettings() {
  return {
    [SETTINGS_FORMAT_KEY]: SETTINGS_FORMAT,
    saved_by: `ZORA ${buildLabel()}`,
    mode,
    flags: form.flags,
    zora_flags: form.zora.ok ? form.zora.flags : "",
    player_settings: currentPlayerSettings(false),
    custom_presets: readCustomPresets() || [],
    player_name: savedPlayerName(),
    theme: getSetting(THEME_KEY),
    open_tab: getSetting(TAB_KEY),
  };
}

// A value as the file writes it: text double-quoted with JSON's escapes (which YAML reads the same),
// a number or null bare.
function yamlScalar(value) {
  return typeof value === "string" ? JSON.stringify(value) : String(value);
}

function settingsYaml(settings) {
  const lines = ["# ZORA settings: load this file in ZORA's Presets window (Load a file).",
                 "# It holds your flags, mode, cosmetic settings, presets, player name and theme."];
  const entries = (value) => Object.entries(value);
  for (const [key, value] of entries(settings)) {
    if (Array.isArray(value) && value.length) {
      lines.push(`${key}:`);
      for (const item of value) {
        if (item !== null && typeof item === "object" && entries(item).length) {
          entries(item).forEach(([field, inner], i) => lines.push(`${i ? "    " : "  - "}${field}: ${yamlScalar(inner)}`));
        } else {
          lines.push(`  - ${item !== null && typeof item === "object" ? "{}" : yamlScalar(item)}`);
        }
      }
    } else if (value !== null && typeof value === "object" && entries(value).length) {
      lines.push(`${key}:`);
      for (const [field, inner] of entries(value)) lines.push(`  ${field}: ${yamlScalar(inner)}`);
    } else {
      lines.push(`${key}: ${Array.isArray(value) ? "[]" : value !== null && typeof value === "object" ? "{}" : yamlScalar(value)}`);
    }
  }
  return `${lines.join("\n")}\n`;
}

// Reads the YAML this page writes, and the same edited by hand or saved again by another YAML tool:
// block maps and lists, values double-quoted, single-quoted or plain (a whole number, 0x hex, null,
// true or false, else text), comments, and empty {} and []. Anything else is refused with its line.
// With `problems` (an array; an Archipelago YAML, loadArchipelagoYaml) nothing is refused: each line it
// can't read is named there and left out, with the lines indented under it, and the rest is read
// (null for a file with no settings at all).
function parseSettingsYaml(text, problems = null) {
  const lines = [];
  text.replace(/^﻿/, "").split(/\r?\n/).forEach((raw, index) => {
    if (/^\s*(#|$)/.test(raw)) return;
    if (/^ *\t/.test(raw)) {
      const why = `Line ${index + 1}: YAML can't be indented with tabs.`;
      if (problems) { problems.push(why); return; }
      throw new SettingsFileError(why);
    }
    lines.push({ number: index + 1, indent: raw.search(/\S/), text: raw.trim() });
  });
  if (!lines.length) {
    if (problems) return null;
    throw new SettingsFileError(NOT_A_SETTINGS_FILE);
  }
  let at = 0;
  const fail = (line, why) => { throw new SettingsFileError(`Line ${line.number}: ${why}`); };
  const isItem = (line) => line.text === "-" || line.text.startsWith("- ");
  // Reads one entry (a map's name: value or a list's item) starting at lines[index]. Without `problems`
  // a line it can't read stops the reading; with it, the line is named there and skipped, with the lines
  // indented under it.
  function entry(index, indent, read) {
    try {
      read();
    } catch (err) {
      if (!problems || !(err instanceof SettingsFileError)) throw err;
      problems.push(err.message);
      at = Math.max(at, index + 1);
      while (at < lines.length && lines[at].indent > indent) at++;
    }
  }

  function scalar(written, line) {
    const quoted = /^"(?:[^"\\]|\\.)*"|^'(?:[^']|'')*'/.exec(written);
    if (quoted) {
      if (!/^(\s+#.*)?$/.test(written.slice(quoted[0].length))) fail(line, "text after the closing quote.");
      if (quoted[0][0] === "'") return quoted[0].slice(1, -1).replace(/''/g, "'");
      try { return JSON.parse(quoted[0]); } catch { fail(line, "this quoted text can't be read."); }
    }
    const plain = written.replace(/\s+#.*$/, "");
    if (plain === "{}") return {};
    if (plain === "[]") return [];
    if (/^["'{[]/.test(plain)) fail(line, "this value can't be read.");
    if (plain === "" || plain === "~" || plain === "null") return null;
    if (plain === "true" || plain === "false") return plain === "true";
    if (/^-?\d+$/.test(plain)) return Number(plain);
    if (/^0x[0-9a-f]+$/i.test(plain)) return parseInt(plain, 16);
    return plain;
  }

  // The value under a "name:" line with nothing after it: a deeper block, a list at the same
  // indentation (as other YAML tools write lists), or null.
  function nested(indent) {
    if (at < lines.length && lines[at].indent > indent) return block(lines[at].indent);
    if (at < lines.length && lines[at].indent === indent && isItem(lines[at])) return list(indent);
    return null;
  }

  function map(indent) {
    const out = {};
    while (at < lines.length && lines[at].indent === indent && !isItem(lines[at])) {
      const index = at;
      entry(index, indent, () => {
        const line = lines[index];
        const match = YAML_KEY.exec(line.text);
        if (!match) fail(line, "expected name: value.");
        if (Object.hasOwn(out, match[1])) fail(line, `${match[1]} appears twice.`);
        at++;
        out[match[1]] = match[2] === undefined || match[2] === "" ? nested(indent) : scalar(match[2], line);
      });
    }
    return out;
  }

  function list(indent) {
    const out = [];
    while (at < lines.length && lines[at].indent === indent && isItem(lines[at])) {
      const index = at;
      entry(index, indent, () => {
        const line = lines[index];
        const rest = line.text.slice(1).trimStart();
        if (YAML_KEY.test(rest)) {
          // "- name: value" opens a map whose other names line up under this first one.
          lines[at] = { ...line, indent: line.indent + line.text.length - rest.length, text: rest };
          out.push(map(lines[at].indent));
        } else {
          at++;
          out.push(rest === "" ? nested(indent) : scalar(rest, line));
        }
      });
    }
    return out;
  }

  function block(indent) {
    return isItem(lines[at]) ? list(indent) : map(indent);
  }

  const top = lines[0].indent;
  const settings = block(top);
  if (at < lines.length && !problems) fail(lines[at], "unexpected indentation.");
  // Leniently, a line out of place is named and skipped with the lines under it, and the top level goes on.
  while (at < lines.length) {
    const index = at;
    entry(index, top, () => fail(lines[index], "unexpected indentation."));
    if (at < lines.length && lines[at].indent === top && !isItem(lines[at]) && !Array.isArray(settings)) {
      const more = map(top);
      for (const [name, value] of Object.entries(more)) {
        if (Object.hasOwn(settings, name)) problems.push(`${name} appears twice: the first one is kept.`);
        else settings[name] = value;
      }
    }
  }
  return settings;
}

// The file's settings, checked: its format first, then each part's kind. A part the file leaves
// out keeps this page's own; each value is checked again where the page reads it
// (loadPlayerSettings, readCustomPresets, the flag form as for a shared link).
function checkedPageSettings(settings) {
  const isMap = (value) => value !== null && typeof value === "object" && !Array.isArray(value);
  if (!isMap(settings) || !Object.hasOwn(settings, SETTINGS_FORMAT_KEY)) throw new SettingsFileError(NOT_A_SETTINGS_FILE);
  const format = settings[SETTINGS_FORMAT_KEY];
  if (!Number.isInteger(format) || format < 1) {
    throw new SettingsFileError(`${SETTINGS_FORMAT_KEY} must be a whole number from 1, not ${JSON.stringify(format)}.`);
  }
  if (format > SETTINGS_FORMAT) {
    const by = typeof settings.saved_by === "string" ? ` (${settings.saved_by})` : "";
    throw new SettingsFileError(`This file was saved by a newer ZORA page${by}, in settings format ${format}. ` +
      `This page reads format ${SETTINGS_FORMAT} and older: load the file on the newer page, or use a newer ZORA.`);
  }
  const expect = (key, check, what) => {
    if (settings[key] !== undefined && settings[key] !== null && !check(settings[key])) {
      throw new SettingsFileError(`${key} must be ${what}.`);
    }
  };
  expect("mode", (value) => value === SINGLE || value === MULTIWORLD, `${SINGLE} or ${MULTIWORLD}`);
  for (const key of ["saved_by", "flags", "zora_flags", "player_name", "open_tab"]) {
    expect(key, (value) => typeof value === "string", "text");
  }
  expect("theme", (value) => THEMES.includes(value), THEMES.join(" or "));
  expect("player_settings", isMap, "a list of name: value lines");
  expect("custom_presets", Array.isArray, "a list of presets");
  return settings;
}

// Keeps the file's settings in this browser, as the page itself would, and returns the address that
// opens the page on its flags and mode (linkSearch, as a shared link does).
function applyPageSettings(settings) {
  const kept = [[PLAYER_SETTINGS_KEY, settings.player_settings && JSON.stringify(settings.player_settings)],
                [CUSTOM_PRESETS_KEY, settings.custom_presets && JSON.stringify(settings.custom_presets)],
                [PLAYER_NAME_KEY, settings.player_name], [THEME_KEY, settings.theme], [TAB_KEY, settings.open_tab]];
  try {
    for (const [key, value] of kept) if (typeof value === "string") pageStorage.setItem(key, value);
  } catch {
    throw new SettingsFileError("This browser isn't keeping data for this page, so it can't load settings.");
  }
  const search = linkSearch(location.search, {
    flags: settings.flags ?? form.flags, zoraFlags: settings.zora_flags ?? (form.zora.ok ? form.zora.flags : ""),
    mode: settings.mode ?? mode }, metadata.defaultFlags);
  return `${location.pathname}${search}${location.hash}`;
}

function showSettingsNote(text, kind = "") {
  $("settings-file-note").textContent = text;
  $("settings-file-note").className = `preset-footnote ${kind}`;
}

function saveSettingsFile() {
  if (!form) return;
  const url = URL.createObjectURL(new Blob([settingsYaml(pageSettings())], { type: "text/yaml" }));
  const today = new Date();       // the player's own date, not UTC's
  const date = [today.getFullYear(), today.getMonth() + 1, today.getDate()].map((part) => String(part).padStart(2, "0"));
  const link = element("a", { href: url, download: `zora-settings-${date.join("-")}.yaml` });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  showSettingsNote(`Saved ${link.download}.`);
}

async function loadSettingsFile() {
  const file = $("settings-file").files[0];
  $("settings-file").value = "";
  if (!file || !form) return;
  try {
    const settings = checkedPageSettings(parseSettingsYaml(await file.text()));
    const saved = readCustomPresets();
    if (saved && saved.some(Boolean) && settings.custom_presets
        && !window.confirm("Load the settings in this file? They replace this page's flags, cosmetic settings " +
                           "and your saved presets.")) return;
    location.replace(applyPageSettings(settings));
  } catch (err) {
    if (!(err instanceof SettingsFileError)) throw err;
    showSettingsNote(`${file.name}: ${err.message}`, "preset-footnote--error");
  }
}

// ---------------------------------------------------------------------------
// Load an Archipelago YAML (multiworld mode; zora_web.multiworld.read_yaml): a player's YAML back into the
// page, best effort. The page's reader (parseSettingsYaml, collecting each line it can't read) parses it;
// Python maps its options, name, player settings and DeathLink to the page's, naming whatever it can't
// apply. The page then opens on the result as a settings file does (applyPageSettings), and shows the
// list of problems after the reload (kept for one page load in sessionStorage).
// ---------------------------------------------------------------------------

const YAML_REPORT_KEY = "zora.archipelagoYamlReport";

function showYamlReport(report) {
  const problems = report.problems || [];
  $("yaml-load-note").textContent = !report.loaded ? `${report.file}: nothing was loaded.`
    : problems.length ? `Loaded ${report.file}. Not loaded (${problems.length}):`
    : `Loaded ${report.file}: every setting in it.`;
  $("yaml-load-note").className = `message${problems.length ? " message--error" : ""}`;
  $("yaml-load-problems").replaceChildren(...problems.map((text) => element("li", { textContent: text })));
}

function showKeptYamlReport() {
  let report = null;
  try {
    report = JSON.parse(sessionStorage.getItem(YAML_REPORT_KEY) || "null");
    sessionStorage.removeItem(YAML_REPORT_KEY);
  } catch { report = null; }
  if (report && typeof report.file === "string") showYamlReport(report);
}

async function loadArchipelagoYaml() {
  const file = $("yaml-load-file").files[0];
  $("yaml-load-file").value = "";
  if (!file || !form || !ready) return;
  const problems = [];
  let parsed = null;
  try {
    parsed = parseSettingsYaml(await file.text(), problems);
  } catch (err) {
    if (!(err instanceof SettingsFileError)) throw err;
    problems.push(err.message);
  }
  const answer = await ask("readArchipelagoYaml", { document: parsed });
  const report = { file: file.name, loaded: answer.loaded, problems: [...problems, ...answer.problems] };
  if (!answer.loaded) {
    showYamlReport(report);
    return;
  }
  const settings = { flags: answer.flags, zora_flags: answer.zoraFlags, mode: MULTIWORLD,
                     player_settings: { ...playerSettings, ...answer.playerSettings } };
  if (answer.name !== null) settings.player_name = answer.name;
  try {
    const address = applyPageSettings(settings);
    try { sessionStorage.setItem(YAML_REPORT_KEY, JSON.stringify(report)); } catch { /* shown now instead */ }
    location.replace(address);
  } catch (err) {
    if (!(err instanceof SettingsFileError)) throw err;
    showYamlReport({ ...report, loaded: false, problems: [...report.problems, err.message] });
  }
}

// ---------------------------------------------------------------------------
// Multiworld: "Build your ROM from a .apzora" (zora_web/apzora.py; owner decisions, 2026-11-21). A player who
// gets their .apzora after the host generated builds their ROM here, with the look and feel chosen now: the
// worker reads the recipe (who it is for, its own look-and-feel settings, or why this page can't build it, an
// older ZORA's patch with a link to that version's archived page), and builds the ROM with
// archipelago.rom_from_recipe on a copy of the recipe whose playerSettings are the choices made here. The base
// ROM is the page's own ROM input (baseRom; step 1 in single player).
// ---------------------------------------------------------------------------

let apzora = null;         // {bytes, name, info}: the chosen .apzora and what the worker read from it
let apzoraChoices = {};    // the look-and-feel settings shown, by page key

function apzoraSettingRow(entry) {
  const label = entry.label;
  const onChange = (value) => { apzoraChoices[entry.key] = value; };
  let control;
  if (entry.kind === "color") {
    control = element("span");
    initColorPicker(control, { palette: NES_PALETTE, excluded: EXCLUDED_COLORS, value: entry.value, label,
                               random: entry.colors.includes(RANDOM_COLOR) ? RANDOM_COLOR : null, onChange });
  } else if (entry.kind === "word") {
    const listId = `apzora-${entry.key}-words`;
    control = element("span", {},
      element("input", { id: `apzora-${entry.key}`, className: "seed-input level-word-input", type: "text",
                         value: String(entry.value), spellcheck: false, autocomplete: "off",
                         maxLength: entry.rule ? entry.rule.max : 8 }),
      element("datalist", { id: listId }, ...entry.choices.map(([value]) => element("option", { value }))));
    const input = control.querySelector("input");
    input.setAttribute("list", listId);
    input.addEventListener("input", () => onChange(input.value.trim().toUpperCase()));
  } else {
    control = selectControl(`apzora-${entry.key}`, label,
                            entry.choices.map(([value, text]) => ({ value, label: text })),
                            () => onChange(control.value));
    control.value = String(entry.value);
  }
  apzoraChoices[entry.key] = entry.value;
  return settingRow(label, "", control).row;
}

function showApzoraStep() {
  const info = apzora && apzora.info;
  $("apzora-label").textContent = apzora ? apzora.name + (info && info.ok && info.playerName
    ? ` (player ${info.playerName}, slot ${info.player})` : "") : "No file chosen.";
  $("apzora-rom-label").textContent = baseRom && romIdentity
    ? `${$("rom-label").textContent} (${romIdentity.revision}${romIdentity.modifiedGraphics ? ", modified graphics" : ""})`
    : "No ROM chosen.";
  const error = $("apzora-error");
  error.replaceChildren();
  if (info && !info.ok) {
    error.append(info.reason);
    if (info.archiveUrl) {
      error.append(" ", element("a", { href: info.archiveUrl, target: "_blank", rel: "noopener",
                                       textContent: `ZORA ${info.version}'s page` }));
    }
  }
  $("apzora-build").disabled = !(ready && info && info.ok && baseRom);
}

async function onApzoraChosen() {
  const file = $("apzora-file").files[0];
  $("apzora-file").value = "";
  if (!file || !ready) return;
  const bytes = new Uint8Array(await file.arrayBuffer());
  const info = await ask("readApzora", { bytes, name: file.name });
  apzora = { bytes, name: file.name, info };
  apzoraChoices = {};
  $("apzora-download").replaceChildren();
  $("apzora-settings").replaceChildren(...(info.ok ? info.settings.map(apzoraSettingRow) : []));
  $("apzora-settings").hidden = !info.ok;
  showApzoraStep();
}

async function onApzoraBuild() {
  if (!apzora || !apzora.info.ok || !baseRom) return;
  $("apzora-build").disabled = true;
  $("apzora-download").replaceChildren();
  status("Building your ROM…");
  const answer = await ask("buildApzora", { bytes: apzora.bytes, rom: baseRom, playerSettings: apzoraChoices });
  showApzoraStep();
  if (!answer.ok) {
    $("apzora-error").textContent = `Not built: ${answer.reason}`;
    status(`Not built: ${answer.reason}`, "error");
    return;
  }
  const url = URL.createObjectURL(new Blob([answer.rom], { type: "application/octet-stream" }));
  const name = apzora.info.romFileName;
  $("apzora-download").replaceChildren(element("a", { className: "btn btn-teal", href: url, download: name,
                                                      title: name, textContent: `Download ${name}` }));
  status(`Built ${name}.`, "ready");
}

function openPresets() {
  renderCustomPresets();
  $("settings-save").disabled = !form;
  $("presets").showModal();
}

function closePresets() {
  if ($("presets").open) $("presets").close();
}

// A built-in or custom preset: both strings, then a fresh start for the dots.
function loadPreset(name, flags, zoraFlags) {
  closePresets();
  $("zora-flags").value = zoraFlags;
  loadFlags(flags, { rewrite: true, start: true, name });
}

// ---------------------------------------------------------------------------
// Showing a state from Python
// ---------------------------------------------------------------------------

// Whether a reason names a dependency rule (metadata.dependencyRules).
function breaksRule(reason) {
  return metadata.dependencyRules.some((rule) => reason.includes(rule.rule));
}

// Why a value cannot be picked, or undefined when it can. A value ZORA does
// not produce yet stays pickable (generation then says it is not
// implemented); a dependency rule or a missing module still blocks.
function blockedReason(id, field, value) {
  const why = field.blocked[String(value)];
  if (why === undefined) return undefined;
  const control = controls.get(id);
  const notProduced = control && !control.supported.has(value) && !breaksRule(why);
  return notProduced ? undefined : why;
}

// The label of a field's value, as the page shows it.
function valueLabel(control, value) {
  return labelIn(control.field.values, value);
}

// The field's value and its label, for "Not yet implemented: ...".
function describeValue(control, value) {
  return `${fieldName(control.field)}: ${valueLabel(control, value)}`;
}

// A value the field offers but ZORA does not produce yet. A value the field
// never offers (a pasted "?" on Encode level data) is refused instead, with
// its own reason.
function isNotImplemented(control, value) {
  return control.field.values.some((entry) => entry.value === value) && !control.supported.has(value);
}

// Multiworld mode: why Archipelago does not take this value of a field (a Z1R field's id, a ZORA
// flag's name), or undefined when it does. Always undefined in single-player mode, and for a field the
// Multiworld tab leaves out (hiddenInMultiworld), whose value Archipelago ignores. A beta value
// (metadata.multiworld.beta) is offered: betaReason locks it while the switch is off.
function multiworldReason(id, value) {
  if (mode !== MULTIWORLD) return undefined;
  const fixed = metadata.multiworld.fixed[id];
  if (fixed) return value === fixed.value ? undefined : fixed.reason;
  const offered = metadata.multiworld.offered[id];
  return !offered || offered.includes(value) ? undefined : metadata.multiworld.notOffered;
}

// Multiworld mode: a field off in Archipelago for good (zora/archipelago.py PERMANENTLY_OFF), which the
// metadata neither offers nor holds: its row is not shown, and a value of it in the strings is ignored
// (the note under the button says so).
function hiddenInMultiworld(id) {
  return mode === MULTIWORLD && !(id in metadata.multiworld.offered) && !(id in metadata.multiworld.fixed);
}

// ---------------------------------------------------------------------------
// Beta settings (metadata.beta, from zora/flags/flags.json): a flag (a Z1R field's id, a ZORA flag's
// name) or some of its values still in beta, a Random that can resolve to one included. The switch is the page's alone, never in a flag string: off,
// they cannot be picked; strings loaded with one turn it on, with the warning; turned off while some are
// in use, they show as problems and block Generate and Export until changed. The beta notice at the top
// of the page shows only while the switch is on.
// ---------------------------------------------------------------------------

let betaOn = false;
let betaTurnedOnByFlags = false;     // the warning then says why the switch came on

// A field's beta values: the file's, and in multiworld mode also Archipelago's (zora/archipelago.py HELD_BACK:
// values not through ZORA's logic scan for multiworld), which the same switch unlocks.
function betaValuesOf(id, inMode = mode) {
  const own = (metadata.beta && metadata.beta.values[id]) || [];
  const multiworld = inMode === MULTIWORLD ? multiworldBetaValuesOf(id) : [];
  return multiworld.length ? [...new Set([...own, ...multiworld])] : own;
}

function multiworldBetaValuesOf(id) {
  return (metadata.multiworld && metadata.multiworld.beta && metadata.multiworld.beta[id]) || [];
}

// A field's value in a state from Python (a Z1R field's id, a ZORA flag's name), or undefined.
function stateValue(state, id) {
  if (state.fields && state.fields[id]) return state.fields[id].value;
  return state.zora && state.zora.ok ? state.zora.values[id] : undefined;
}

// The fields whose value in the state is one of Archipelago's beta values (multiworldBetaValuesOf).
function multiworldBetaIn(state) {
  if (!state || !metadata.multiworld || !metadata.multiworld.beta) return [];
  return Object.keys(metadata.multiworld.beta).filter((id) => multiworldBetaValuesOf(id).includes(stateValue(state, id)));
}

function isBetaFlag(id) {
  return Boolean(metadata.beta && metadata.beta.flags.includes(id));
}

function betaLabel(id, value, label) {
  return betaValuesOf(id).includes(value) ? label + BETA_SUFFIX : label;
}

// A value list with each beta value's label tagged, for a select's options.
function betaTagged(id, values) {
  return values.map((entry) => ({ ...entry, label: betaLabel(id, entry.value, entry.label) }));
}

// Why a value cannot be picked while the switch is off, or undefined when it can.
function betaReason(id, value) {
  return !betaOn && betaValuesOf(id).includes(value) ? metadata.beta.locked : undefined;
}

// The beta settings the strings use while the switch is off (each {field, value, text}); in multiworld mode not
// the fields the Multiworld tab leaves out (hiddenInMultiworld: ignored there).
function betaBlocking() {
  const used = !betaOn && form && form.beta ? form.beta : [];
  return mode === MULTIWORLD ? used.filter((entry) => !hiddenInMultiworld(entry.field)) : used;
}

// Multiworld mode: the fields set to one of Archipelago's beta values while the switch is off (each blocks Export).
function multiworldBetaBlocking() {
  return mode === MULTIWORLD && !betaOn ? multiworldBetaIn(form) : [];
}

function showBetaSwitch() {
  const multiworldBeta = mode === MULTIWORLD && metadata.multiworld && Object.keys(metadata.multiworld.beta || {}).length;
  $("beta-bar").hidden = Object.keys(metadata.beta.values).length === 0 && !multiworldBeta;
  $("beta-off").setAttribute("aria-pressed", String(!betaOn));
  $("beta-on").setAttribute("aria-pressed", String(betaOn));
  $("beta-warning").hidden = !betaOn;
  $("beta-banner").hidden = !betaOn;     // the notice at the top of the page, only with beta on
  $("beta-warning").textContent = betaTurnedOnByFlags ? `${metadata.beta.inUse}. ${metadata.beta.warning}`
    : `${metadata.beta.on}. ${metadata.beta.warning}`;
}

function setBeta(on, { byFlags = false } = {}) {
  betaOn = on;
  betaTurnedOnByFlags = on && byFlags;
  showBetaSwitch();
}

function onBetaPicked(on) {
  if (on === betaOn) return;
  setBeta(on);
  if (form) showState(form, { rewrite: false });
}

function initBetaSwitch() {
  $("beta-off").addEventListener("click", () => onBetaPicked(false));
  $("beta-on").addEventListener("click", () => onBetaPicked(true));
  showBetaSwitch();
}

// Why a field offers only its value. In multiworld mode Archipelago's reason comes first (each value's
// own reason lists it first): a field it never offers, or one whose other values it does not take.
function lockedReason(id, field, reasons) {
  if (mode !== MULTIWORLD) return field.reason || reasons[0] || "";
  const fixed = metadata.multiworld.fixed[id];
  return fixed ? fixed.reason : reasons[0] || field.reason || "";
}

function showField(id, control, field) {
  control.value = field.value;
  const reasons = [];      // why the other values cannot be picked
  let pickable = 0;
  const offer = (value) => {
    const why = value === field.value ? undefined
      : multiworldReason(id, value) ?? betaReason(id, value) ?? blockedReason(id, field, value);
    if (why !== undefined) reasons.push(why);
    else if (value !== field.value) pickable++;
    return why;
  };
  if (control.kind === "select") {
    control.input.value = String(field.value);
    if (control.note) control.note.textContent = noteIn(control.field.values, field.value);
    for (const option of control.input.options) {
      const value = Number(option.value);
      option.textContent = betaLabel(id, value, labelIn(control.field.values, value));    // each mode's beta values
      const why = offer(value);
      option.disabled = why !== undefined;
      option.title = why ? plainText(why) : control.supported.has(value) ? "" : NOT_IMPLEMENTED;
    }
    control.input.disabled = pickable === 0;
  } else {
    paintSegments(control.buttons, field.value);
    for (const [value, button] of control.buttons) {
      const why = offer(value);
      button.disabled = why !== undefined;
      button.title = why ? plainText(why) : control.supported.has(value) ? "" : NOT_IMPLEMENTED;
    }
  }
  // Multiworld mode: a value Archipelago does not take needs changing, like a refused one.
  const refusedHere = multiworldReason(id, field.value);
  const betaHere = betaReason(id, field.value);
  const problem = field.problem || refusedHere !== undefined || betaHere !== undefined;
  const locked = pickable === 0 && !problem;
  control.row.classList.toggle("setting--locked", locked);
  control.row.classList.toggle("setting--problem", problem);
  // A hidden field shows itself while its value needs changing (a pasted string).
  control.row.hidden = !control.shown && !problem && !field.notice;
  control.row.classList.toggle("multiworld-left-out", hiddenInMultiworld(id));
  control.reason.textContent = field.problem
    ? (isNotImplemented(control, field.value) ? NOT_IMPLEMENTED : plainText(field.reason))
    : refusedHere !== undefined ? `${refusedHere} Choose another value to export.`
    : betaHere !== undefined ? `${metadata.beta.current}.`
    : locked ? plainText(lockedReason(id, field, reasons))
    : field.notice ? `${plainText(field.notice)}.` : "";     // a pasted postponed value (B06)
  markChanged(control, startState !== null && startState.fields[id] !== field.value);
}

// One line per field whose value ZORA does not produce yet.
function notImplementedLines(state) {
  const lines = [];
  for (const [id, control] of controls) {
    if (isNotImplemented(control, state.fields[id].value)) {
      lines.push(`${NOT_IMPLEMENTED}: ${describeValue(control, state.fields[id].value)}`);
    }
  }
  return lines;
}

function setStart(state, name) {
  startState = { fields: {}, zora: {} };
  for (const id of controls.keys()) startState.fields[id] = state.fields[id].value;
  if (state.zora.ok) Object.assign(startState.zora, state.zora.values);
  // At start-up, the preset the default string is (or "pasted flags").
  const preset = metadata.presets.find((entry) => entry.flags === state.flags);
  startName = name || (preset ? preset.label : PASTED_FLAGS);
  $("start-name").textContent = startName;
}

function showState(state, { rewrite, start = false, name = "" }) {
  if (!state.ok) {
    $("flags-error").textContent = plainText(state.error);
    $("flags").classList.add("flag-bar-input--error");
    showZoraState(state.zora, { rewrite: false });
    updateButton();
    return;
  }
  form = state;
  // Loaded strings (pasted, a preset, a link, a settings file) that use a beta setting turn the switch on.
  const usesBeta = state.beta.length > 0 || (mode === MULTIWORLD && multiworldBetaIn(state).length > 0);
  if ((start || startState === null) && usesBeta && !betaOn) setBeta(true, { byFlags: true });
  if (start || startState === null) setStart(state, name);
  $("flags").classList.remove("flag-bar-input--error");
  $("flags-error").textContent = state.blockedChange ? `Not changed: ${plainText(state.blockedChange)}` : "";
  if (rewrite) $("flags").value = state.flags;
  $("flags-note").textContent = $("flags").value.trim() === state.flags ? "" : `Z1R string, canonical form: ${state.flags}`;
  for (const row of $("presets-list").querySelectorAll(".preset-row")) {
    row.classList.toggle("preset-row--current", row.dataset.label === startName);
  }

  for (const [id, control] of controls) showField(id, control, state.fields[id]);
  $("start-limit-note").hidden = !startItemsAllDropped(startRules, state.fields);
  showZoraState(state.zora, { rewrite });
  showFlagSummary(state);

  showProblems();
  updateLink();
  updateButton();
  refreshMultiworld();
}

// The list under the button: in single-player mode what blocks generation; in multiworld mode what
// blocks the export (multiworldVerdict, from Python).
function showProblems() {
  if (!form) return;
  const notes = [...(form.notices || []).map((text) => `Notice: ${plainText(text)}.`),
                 ...form.refusals.map((text) => `Rule: ${plainText(text)}`), ...form.adjustments.map(plainText)];
  const beta = betaBlocking().map((entry) => `${plainText(entry.text)}. ${metadata.beta.current}.`);
  let lines;
  if (mode === MULTIWORLD) {
    const reasons = multiworldVerdict ? multiworldVerdict.reasons : [];
    const multiworldBeta = multiworldBetaBlocking().map((id) => `${fieldLabelOf(id)}: ${metadata.beta.current}.`);
    lines = [...notes, ...reasons.filter((text) => !form.refusals.some((rule) => text.includes(rule)))
      .map((text) => `Cannot export: ${plainText(text)}`), ...[...beta, ...multiworldBeta].map((text) => `Cannot export: ${text}`)];
  } else {
    const refusals = form.generateRefusals.filter((text) => !form.refusals.includes(text)
                                                        && !text.startsWith(NOT_PRODUCED_REFUSAL));
    lines = [...notImplementedLines(form), ...notes, ...refusals.map((text) => `Cannot generate: ${plainText(text)}`),
             ...beta.map((text) => `Cannot generate: ${text}`)];
  }
  $("problems").replaceChildren(...lines.map((text) => element("li", { textContent: text })));
  showMultiworldNotes();
}

// A field's name as the page shows it, by its id (Z1R) or name (ZORA extras).
function fieldLabelOf(id) {
  const control = controls.get(id);
  if (control) return fieldName(control.field);
  const zora = zoraControls.get(id);
  return zora ? zora.field.label : id;
}

// Multiworld mode: the big warning while Archipelago's beta values are in use (the exported YAML starts with
// the same), and a small note for each value the Multiworld tab leaves out and the YAML ignores (both from
// multiworldVerdict, zora_web.multiworld.check).
function showMultiworldNotes() {
  const verdict = mode === MULTIWORLD ? multiworldVerdict : null;
  const beta = verdict ? verdict.beta || [] : [];
  $("multiworld-beta-warning").hidden = beta.length === 0;
  $("multiworld-beta-title").textContent = metadata.multiworld.betaTitle;
  $("multiworld-beta-list").replaceChildren(...beta.map((text) => element("li", { textContent: text })));
  $("multiworld-beta-text").textContent = metadata.multiworld.betaWarning;
  const ignored = verdict ? verdict.ignored || [] : [];
  $("multiworld-ignored").replaceChildren(...ignored.map((text) => element("li", { textContent: `Note: ${plainText(text)}` })));
}

let flagsRequest = 0;
let flagsPending = false;        // the flag box changed and Python has not answered yet
// start: the loaded strings become what the changed-dots compare with, under
// `name` (a preset's), or "pasted flags".
async function loadFlags(flags, { rewrite, start = false, name = "" }) {
  const request = ++flagsRequest;
  flagsPending = true;
  const { state } = await ask("state", { flags, zoraFlags: currentZoraFlags() });
  if (request !== flagsRequest) return;
  flagsPending = false;
  showState(state, { rewrite, start, name });
}

function controlValues() {
  const values = {};
  for (const [id, control] of controls) {
    values[id] = control.kind === "select" ? control.input.value : String(control.value);
  }
  return values;
}

async function onControlChanged() {
  if (!form) return;
  const { state } = await ask("change", { previous: form.flags, values: controlValues(),
                                          zoraFlags: form.zora.ok ? form.zora.flags : currentZoraFlags() });
  showState(state, { rewrite: true });
}

function onToggled(id, value) {
  if (!form || form.fields[id].value === value) return;
  if (blockedReason(id, form.fields[id], value) !== undefined) return;
  controls.get(id).value = value;
  onControlChanged();
}

// A flag box's aliases (metadata.alphabetAliases: "_" for "!", as the page's file names write it) become the
// alphabet's own character as soon as they are typed or pasted, so flags copied from a file name paste as they
// are and the box always shows "!". Each alias is one character for one, so the cursor stays where it was.
function showAliasesAsDigits(input) {
  const aliases = metadata ? metadata.alphabetAliases : {};
  const text = [...input.value].map((character) => aliases[character] ?? character).join("");
  if (text === input.value) return;
  const { selectionStart, selectionEnd } = input;
  input.value = text;
  input.setSelectionRange(selectionStart, selectionEnd);
}

// Typing or pasting into either box loads the strings as they stand: the
// dots then compare with them ("pasted flags").
let typingTimer = null;
function onFlagsTyped(event) {
  showAliasesAsDigits(event.target);
  clearTimeout(typingTimer);
  flagsPending = true;
  typingTimer = setTimeout(() => loadFlags($("flags").value.trim(), { rewrite: false, start: true, name: PASTED_FLAGS }),
                           FLAGS_TYPING_DELAY_MS);
  updateButton();
}

function onFlagsCommitted() {
  clearTimeout(typingTimer);
  loadFlags($("flags").value.trim(), { rewrite: true, start: true, name: PASTED_FLAGS });
}

// ---------------------------------------------------------------------------
// The shared link: both flag strings, the mode and (single player) the seed, in the page's address
// ---------------------------------------------------------------------------

// A seed as a link may carry it, without leading zeros; null unless it is one ZORA takes.
function validSeed(text) {
  if (!text || !/^\d{1,20}$/.test(text)) return null;
  const seed = BigInt(text);
  return seed < SEED_LIMIT ? seed.toString() : null;
}

// What a link's query asks for: each flag string (null when absent), the mode, and the seed (null
// when absent, not valid, or in multiworld mode, where Archipelago draws the seed).
function linkSettings(search) {
  const params = new URLSearchParams(search);
  const mode = params.get(LINK_MODE) === MULTIWORLD ? MULTIWORLD : SINGLE;
  return { flags: params.get(LINK_FLAGS), zoraFlags: params.get(LINK_ZORA_FLAGS), mode,
           seed: mode === SINGLE ? validSeed(params.get(LINK_SEED)) : null };
}

// The query for these settings, keeping any other parameter (?pyodide=) first: the default flag
// string, an empty ZORA string and no seed are left out ("" when nothing is left). The last
// parameter can never end in "!" (owner, beta 5): chat apps often drop a trailing "!", which would
// silently change a flag string. So once the query names any setting it ends with the seed (single
// player, after a generation) or else the mode, written even when single player. Links are read in
// any order (linkSettings).
function linkSearch(search, { flags, zoraFlags, mode, seed = null }, defaultFlags) {
  const params = new URLSearchParams(search);
  for (const name of [LINK_FLAGS, LINK_ZORA_FLAGS, LINK_MODE, LINK_SEED]) params.delete(name);
  if (flags && flags !== defaultFlags) params.append(LINK_FLAGS, flags);
  if (zoraFlags) params.append(LINK_ZORA_FLAGS, zoraFlags);
  if (mode === SINGLE && seed) params.append(LINK_SEED, seed);
  else if (params.has(LINK_FLAGS) || params.has(LINK_ZORA_FLAGS) || mode === MULTIWORLD) params.append(LINK_MODE, mode);
  const query = params.toString();
  return query ? `?${query}` : "";
}

const sharedLink = linkSettings(location.search);

// The racetime room a link's ?race= names ("zora/" in front is allowed), in lower case; null when
// there is none, it is not a room name, the link names a flag string or a seed itself, or it opens
// multiworld mode.
function raceRoom(search) {
  const params = new URLSearchParams(search);
  if (params.has(LINK_FLAGS) || params.has(LINK_ZORA_FLAGS) || params.has(LINK_SEED)) return null;
  if (params.get(LINK_MODE) === MULTIWORLD) return null;
  const room = (params.get(LINK_RACE) || "").trim().toLowerCase().replace(/^zora\//, "");
  return room.length <= 80 && /^[a-z0-9]+(?:-[a-z0-9]+)+$/.test(room) ? room : null;
}

// The seed and both flag strings in a room's race info, as the race bot writes them: TTPBot's
// "Seed: N - Flags: Z1R - ZORA: Z (or none) - <link>", ZoraBot's "Seed: N - Z1R Flags: Z1R - ZORA
// Flags: Z - <link>", after any title. The last of each counts. Null without a seed and a Z1R string.
function raceSettings(info) {
  const last = (pattern) => [...(info || "").matchAll(pattern)].pop()?.[1] ?? null;
  const seed = validSeed(last(/\bSeed: *(\d+)\b/g));
  const flags = last(/(?<!ZORA )\bFlags: *([0-9A-Za-z!]+)(?![0-9A-Za-z!.])/g);
  const zoraFlags = last(/\bZORA(?: Flags)?: *([1-9][0-9]*\.[0-9A-Za-z!]+|none)(?![0-9A-Za-z!.])/g);
  if (!seed || !flags) return null;
  return { flags, zoraFlags: zoraFlags && zoraFlags !== "none" ? zoraFlags : "", seed };
}

// A racetime room's seed and flag strings ({settings}), or why there are none ({problem}). Only the
// bot's part of the race info (info_bot) is read, never the room host's (info_user). After timeoutMs
// it gives up, cancels its requests and says racetime.gg could not be reached.
async function lookupRace(room, fetchImpl = fetch, timeoutMs = RACE_LOOKUP_TIMEOUT_MS) {
  const unreachable = { problem: `Could not reach racetime.gg to look up zora/${room}.` };
  const controller = new AbortController();
  let timer;
  const timeout = new Promise((resolve) => {
    timer = setTimeout(() => { controller.abort(); resolve(unreachable); }, timeoutMs);
  });
  const get = (url) => fetchImpl(url, { headers: { Accept: "application/json" }, signal: controller.signal });
  try {
    return await Promise.race([askRacetime(room, get, unreachable), timeout]);
  } finally {
    clearTimeout(timer);
  }
}

// lookupRace's requests, without its time limit.
async function askRacetime(room, get, unreachable) {
  const name = `zora/${room}`;
  let response;
  try {
    response = await get(`${RACETIME_CATEGORY}${room}/data`);
  } catch {
    // racetime's 404 page has no CORS header, so a browser sees a missing room as a failed fetch;
    // the category's own data has one, so when it answers, the room is what is missing.
    try {
      if ((await get(`${RACETIME_CATEGORY}data`)).ok) return { problem: `There is no race ${name} on racetime.gg.` };
    } catch { /* racetime is unreachable */ }
    return unreachable;
  }
  if (response.status === 404) return { problem: `There is no race ${name} on racetime.gg.` };
  if (!response.ok) return { problem: `racetime.gg answered ${response.status} for ${name}.` };
  let data;
  try {
    data = await response.json();
  } catch {
    return { problem: `racetime.gg's answer for ${name} could not be read.` };
  }
  if (data?.name !== name) return { problem: `${name} is not a ZORA race.` };
  const settings = raceSettings(typeof data.info_bot === "string" ? data.info_bot : "");
  return settings ? { settings } : { problem: `No seed has been rolled in ${name} yet.` };
}

const sharedRace = raceRoom(location.search);
const raceRequest = sharedRace ? lookupRace(sharedRace) : null;     // started at once, beside Python's start
// The status line's words while the lookup runs (null once it has answered): the ready line says it, and
// so does the line again once the remembered ROM is checked, so the page never looks done before the
// race's flags are in.
let raceWaiting = sharedRace ? `Looking up race zora/${sharedRace}…` : null;

// The race's seed and flag strings, loaded as a shared link's are; the address then names them in
// place of ?race=, so copying it shares the seed even after the room is gone.
function applyRace(race) {
  raceWaiting = null;
  if (!race.settings) {
    status(`${race.problem} Starting with the default flags.`, "error");
    loadFlags(metadata.defaultFlags, { rewrite: true, start: true });
    return;
  }
  const { flags, zoraFlags, seed } = race.settings;
  const params = new URLSearchParams(location.search);
  params.delete(LINK_RACE);
  const query = params.toString();
  try {
    history.replaceState(history.state, "", `${location.pathname}${query ? `?${query}` : ""}${location.hash}`);
  } catch { /* a page opened from disk may refuse */ }
  $("seed").value = seed;
  linkSeed = seed;
  $("zora-flags").value = zoraFlags;
  status(`Loaded seed ${seed} and the flags of race zora/${sharedRace}.` + (baseRom ? "" : " Choose the base ROM."),
         "ready");
  loadFlags(flags, { rewrite: true, start: true, name: `racetime.gg race zora/${sharedRace}` });
}

// The address now names the page's settings, so copying it shares them: with the seed of the last
// generation (or the seed the link brought, until the seed changes), none before.
function updateLink() {
  if (!form || !metadata) return;
  const search = linkSearch(location.search, { flags: form.flags, zoraFlags: form.zora.ok ? form.zora.flags : "", mode,
                                               seed: linkSeed }, metadata.defaultFlags);
  if (search === location.search) return;
  try {
    history.replaceState(history.state, "", `${location.pathname}${search}${location.hash}`);
  } catch { /* a page opened from disk may refuse; the strings still copy */ }
}

// ---------------------------------------------------------------------------
// Single player or multiworld (Archipelago)
// ---------------------------------------------------------------------------

let mode = sharedLink.mode;
let tabWentBehind = false;          // this run of Generate: the tab has been in the background
let linkSeed = sharedLink.seed;     // the seed the address names: the link's, then each generation's
let multiworldVerdict = null;   // zora_web.multiworld.check() for the current settings, in multiworld mode
let multiworldRequest = 0;
let playerNameProblem = "type a player name";

function setMode(next) {
  mode = next;
  const multiworld = mode === MULTIWORLD;
  $("mode-single").setAttribute("aria-pressed", String(!multiworld));
  $("mode-multiworld").setAttribute("aria-pressed", String(multiworld));
  $("step-rom").hidden = multiworld;
  $("step-apworld").hidden = !multiworld;
  $("generate-row").hidden = multiworld;
  $("export-row").hidden = !multiworld;
  $("player-name-error").hidden = !multiworld;
  showMultiworldSettings();
  if (metadata) showBetaSwitch();
  $("step-generate-title").textContent = multiworld ? "Export your Archipelago YAML" : "Generate the game";
  // Each mode keeps its own last result: a generated ROM, an exported YAML.
  $("generate-result").hidden = multiworld || !$("download").hasChildNodes();
  $("batch-result").hidden = multiworld || !$("batch-summary").hasChildNodes();
  $("export-result").hidden = !multiworld || !$("yaml-download").hasChildNodes();
  markStepDone("step-generate-num", 3, !$(multiworld ? "export-result" : "generate-result").hidden);
  multiworldVerdict = null;
  if (ready) {
    status(multiworld ? "Multiworld: choose your settings and player name, then export your YAML."
      : baseRom ? romStepText(romIdentity).status : "Choose the base ROM.");
  }
  if (form) showState(form, { rewrite: false });
  updateLink();
}

// Switching to multiworld mode (a click, never a shared link's mode) sets each ZORA setting whose Archipelago
// default differs from the page's (zora_form "multiworldDefault": Triforce Shuffle and Map & Compass Shuffle,
// Anywhere) to that default, so an exported YAML matches the world's. Switching back leaves them as they are.
// A default that is a beta value is set only while Enable Beta Flags is on (betaReason): off, it would block Export.
function applyMultiworldDefaults() {
  let changed = false;
  for (const [name, control] of zoraControls) {
    const value = control.field.multiworldDefault;
    if (value === undefined || control.kind !== "select" || Number(control.input.value) === value) continue;
    if (betaReason(name, value) !== undefined) continue;
    control.input.value = String(value);
    changed = true;
  }
  if (changed) onZoraControlChanged();
}

// The world's links, or the placeholders until they exist (zora.apworld's once Python has started).
function showWorldLinks() {
  if (PAGE_CHANNEL === TEST_CHANNEL) {
    $("apworld-link").replaceChildren(
      element("a", { href: besideThisPage(TEST_CHANNEL_ASSETS.apworld), textContent: "Download zora.apworld" }),
      " (", element("a", { href: besideThisPage(TEST_CHANNEL_ASSETS.notes), textContent: "release notes" }), ")");
  } else {
    const apworldUrl = metadata && metadata.multiworld.apworldUrl;
    if (apworldUrl) $("apworld-link").replaceChildren(element("a", { href: apworldUrl, textContent: "Download zora.apworld" }));
  }
  $("guide-link").replaceChildren(
    element("a", { href: ARCHIPELAGO_GUIDE_URL, target: "_blank", rel: "noopener", className: "guide-link",
                   textContent: "The Archipelago guide for ZORA" }),
    ": how to install the world, generate, host and play.");
  $("export-guide-link").href = ARCHIPELAGO_GUIDE_URL;
}

// Asks Python whether the current settings and player settings can become a YAML; shows the answer.
async function refreshMultiworld() {
  if (mode !== MULTIWORLD || !form || !ready) return;
  const request = ++multiworldRequest;
  const { verdict } = await ask("multiworldCheck", { flags: form.flags, zoraFlags: form.zora.ok ? form.zora.flags : "",
                                                     playerSettings: currentPlayerSettings() });
  if (request !== multiworldRequest || mode !== MULTIWORLD) return;
  multiworldVerdict = verdict;
  showProblems();
  updateButton();
}

function savedPlayerName() {
  try { return pageStorage.getItem(PLAYER_NAME_KEY) || ""; } catch { return ""; }
}

let nameRequest = 0;
let nameTouched = false;
async function checkPlayerName() {
  if (!ready) return;
  const name = $("player-name").value;
  try { pageStorage.setItem(PLAYER_NAME_KEY, name); } catch { /* not remembered */ }
  const request = ++nameRequest;
  const { problem } = await ask("nameProblem", { name });
  if (request !== nameRequest) return;
  playerNameProblem = problem;
  const shown = problem && (nameTouched || name.trim() !== "");
  $("player-name-error").textContent = shown ? `Player name: ${problem}.` : "";
  $("player-name").classList.toggle("seed-input--error", Boolean(shown));
  updateButton();
}

function canExport() {
  return ready && form && !flagsPending && $("flags-error").textContent === "" && form.zora.ok
    && playerNameProblem === null && multiworldVerdict !== null && multiworldVerdict.ok
    && betaBlocking().length === 0 && multiworldBetaBlocking().length === 0;
}

async function onExport() {
  const button = $("export");
  button.disabled = true;
  $("export-result").hidden = true;
  markStepDone("step-generate-num", 3, false);
  const answer = await ask("exportYaml", { name: $("player-name").value, flags: form.flags,
                                           zoraFlags: form.zora.flags, playerSettings: currentPlayerSettings() });
  if (!answer.ok) {
    status(`Not exported: ${answer.reasons.map(plainText).join("; ")}`, "error");
    updateButton();
    return;
  }
  const url = URL.createObjectURL(new Blob([answer.yaml], { type: "text/yaml" }));
  $("yaml-download").replaceChildren(element("a", { id: "yaml-link", className: "btn btn-teal", href: url,
                                                    download: answer.fileName, title: answer.fileName,
                                                    textContent: "Download YAML" }));
  $("yaml-preview").textContent = answer.yaml;
  $("export-result").hidden = false;
  markStepDone("step-generate-num", 3, true);
  status(`Exported ${answer.fileName}.`, "ready");
  updateButton();
}

// ---------------------------------------------------------------------------
// Seed, ROM, generation
// ---------------------------------------------------------------------------

function randomSeed() {
  const [value] = crypto.getRandomValues(new Uint32Array(1));
  $("seed").value = String(value || 1);
  updateButton();
}

// The player changed the seed: the address names a seed again only after the next generation.
function onSeedChanged() {
  linkSeed = null;
  updateButton();
  updateLink();
}

function canGenerate(batchProblem = null) {
  return ready && baseRom && form && !flagsPending && $("flags-error").textContent === ""
    && form.zora.ok && form.generateRefusals.length === 0 && betaBlocking().length === 0 && musicReady()
    && /^\d+$/.test($("seed").value.trim()) && batchProblem === null && !batch;
}

function updateButton() {
  $("export").disabled = !canExport();
  showApzoraStep();          // the .apzora step's base ROM is the page's (useRom calls this)
  $("generate").disabled = !canGenerate(showBatchOptions().problem);
  $("seed").classList.toggle("seed-input--error", !/^\d*$/.test($("seed").value.trim()));
}

const CHECK_MARK = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
  'stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12l5 5L20 7"></path></svg>';

// A step's number circle, or a check mark once the step is done.
function markStepDone(id, number, done) {
  const circle = $(id);
  circle.classList.toggle("step-num--done", done);
  if (done) circle.innerHTML = CHECK_MARK;
  else circle.textContent = String(number);
}

// What the ROM step shows for identify_rom's answer (zora_web.api, zora/rom/revision.py): an
// unmodified release quietly ("PRG1 ROM recognized"), modified graphics in Python's words ("This is
// a PRG0 ROM with modified graphics"), anything else refused with Python's message.
function romStepText(identity) {
  if (!identity.recognized) return { note: "", error: identity.message, status: "Choose the base ROM." };
  const graphics = identity.modifiedGraphics ? ", modified graphics" : "";
  return { note: identity.modifiedGraphics ? identity.message : `${identity.revision} ROM recognized`,
           error: "", status: `Base ROM verified (${identity.revision}${graphics}).` };
}

// PRG0 or PRG1, with or without modified graphics, is accepted; generation takes its bytes as
// they are (generate_rom identifies the ROM again itself). A refused ROM leaves Generate off.
// `read` gives the ROM's bytes; resolves to them when the ROM is accepted, else null.
async function useRom(name, read) {
  const check = ++romChecks;
  baseRom = null;
  romIdentity = null;
  markStepDone("step-rom-num", 1, false);
  $("rom-identity").textContent = "";
  $("rom-error").textContent = "";
  $("rom-remembered").hidden = true;
  updateButton();
  if (!ready) return null;
  const data = await read();
  const { identity } = await ask("check", { bytes: data });
  if (check !== romChecks) return null;         // another ROM was chosen meanwhile
  const shown = romStepText(identity);
  $("rom-label").textContent = name;
  $("rom-identity").textContent = shown.note;
  $("rom-error").textContent = shown.error;
  if (identity.recognized) {
    baseRom = data;
    romIdentity = identity;
    $("rom-btn").textContent = "Change";
    markStepDone("step-rom-num", 1, true);
    status(shown.status);
  } else {
    status(shown.status, "error");
  }
  updateButton();
  refreshLinkSpritePreview();
  return identity.recognized ? data : null;
}

async function onRomChosen() {
  const file = $("rom").files[0];
  if (!file) return;
  const data = await useRom(file.name, async () => new Uint8Array(await file.arrayBuffer()));
  if (data) showRememberedRom(data, await storeBaseRom(file.name, data), REMEMBERED_NOW);
}

// The base ROM, remembered (player request, 2026-10-24): a browser cannot reopen a file by name, so
// the accepted ROM itself is kept in this browser's own storage (IndexedDB), on this machine only and
// never uploaded, and used on the next visit without asking. Where storage is unavailable (a private
// window) nothing is remembered and the step asks for the file each visit, as before.
function storeBaseRom(name, bytes) {
  return browserStore(BASE_ROM_DB, "readwrite", (store, done) => {
    const put = store.put({ name, bytes }, BASE_ROM_KEY);
    put.onsuccess = () => done(true);
    put.onerror = () => done(false);
  });
}

function forgetBaseRom() {
  return browserStore(BASE_ROM_DB, "readwrite", (store, done) => {
    const removed = store.delete(BASE_ROM_KEY);
    removed.onsuccess = removed.onerror = () => done(null);
  });
}

// The remembered line and its Forget button, for the ROM in use when it was stored.
function showRememberedRom(data, stored, text) {
  if (!stored || baseRom !== data) return;
  $("rom-remembered-text").textContent = text;
  $("rom-remembered").hidden = false;
}

// On load: the remembered ROM, checked again as a chosen file is, unless the player chose one first.
async function restoreBaseRom() {
  const saved = await browserStore(BASE_ROM_DB, "readonly", (store, done) => {
    const get = store.get(BASE_ROM_KEY);
    get.onsuccess = () => done(get.result || null);
    get.onerror = () => done(null);
  });
  if (!saved || typeof saved.name !== "string" || !(saved.bytes instanceof Uint8Array) || romChecks) return;
  const check = romChecks + 1;
  const data = await useRom(saved.name, async () => saved.bytes);
  if (data) showRememberedRom(data, true, REMEMBERED_BEFORE);
  else if (romChecks === check) { await forgetBaseRom(); resetRomStep(); }      // no longer accepted
}

// Forget: the stored ROM removed from this browser, and the step back to asking for a file.
async function onForgetRom() {
  ++romChecks;
  await forgetBaseRom();
  resetRomStep();
  status("Choose the base ROM.");
}

function resetRomStep() {
  baseRom = null;
  refreshLinkSpritePreview();
  romIdentity = null;
  $("rom").value = "";
  $("rom-label").textContent = ROM_LABEL;
  $("rom-identity").textContent = "";
  $("rom-error").textContent = "";
  $("rom-remembered").hidden = true;
  $("rom-btn").textContent = "Choose file";
  markStepDone("step-rom-num", 1, false);
  updateButton();
}

// Generate one seed in the worker; resolves to the finished ROM bytes.
// Also used by the measurement run described in docs/packaging.md.
// limitMs: stop generating after this long (GenerationStopped); none for the measurement run.
async function generateSeed(seed, flags = form.flags, zoraFlags = form.zora.flags, limitMs = null) {
  const settings = currentPlayerSettings();
  const random = RANDOM_MUSIC.includes(settings.music);
  const result = await ask("generate", { bytes: baseRom, seed: String(seed), flags, zoraFlags, playerSettings: settings,
                                         limit: limitMs === null ? null : limitMs / 1000,
                                         musicLibraries: random && settings.music === "random-local" ? musicLibraryFiles : null,
                                         musicPlaylist: random ? musicPlaylistText() : null });
  window.zoraTimings.seeds.push({ seed: String(seed), ms: result.ms });
  return { bytes: result.rom, ms: result.ms, flags: result.flags, zoraFlags: result.zoraFlags, seed: result.seed,
           encoded: result.encoded, spoilerLevel: result.spoilerLevel || 0, code: result.code,
           codeIcons: result.codeIcons, codeEmoji: result.codeEmoji,
           tracks: result.tracks || null, musicWarnings: result.musicWarnings || [],
           musicLibraries: result.musicLibraries || [], reportBytes: result.reportRom || null };
}
window.zoraGenerateSeed = generateSeed;

// ---------------------------------------------------------------------------
// After a seed: "Spoiler log" and "View in visualizer", both with encoding off only;
// "Spoiler log" also only when the seed's Spoiler Log Detail Level resolved to Basic,
// Medium or Full (owner rulings, 2026-11-06; the visualizer is ruled by Encode level
// data alone). Both come from one report the worker builds from the finished ROM
// (zora_web.api.seed_report): the seed document and the spoiler log, which
// therefore cannot disagree. Making it changes nothing in the ROM.
// ---------------------------------------------------------------------------

// The owner's Z1R Visualizer. A test may point the page elsewhere first.
const VISUALIZER_URL = "https://tetraly.github.io/z1r-visualizer/";
const VISUALIZER_PROTOCOL = 1;
// The visualizer says "ready" for up to 30 s; past that, stop listening.
const VISUALIZER_WAIT_MS = 35000;

function seedReport(result) {
  if (!result.report) {
    // With randomized music, the ROM before the music: the report reads a 128 KB ROM.
    result.report = ask("report", { bytes: result.reportBytes || result.bytes, seed: result.seed, flags: result.flags,
                                    zoraFlags: result.zoraFlags }).then(({ report }) => report);
  }
  return result.report;
}

function showAfterSeed(text, kind = "") {
  $("after-seed").textContent = text;
  $("after-seed").className = `after-seed ${kind}`;
}

// The hand-off of docs/seed-format.md section 5, ZORA's side: listen first,
// open the visualizer with an opener (no noopener), post the seed to that
// window on each "ready", then show its answer. The window opens inside the
// click, so pop-up blockers allow it; the seed follows once the worker has it.
function viewInVisualizer(result) {
  let viz = null;
  let json = null;
  let waiting = true;
  const send = () => {
    if (viz && json !== null) viz.postMessage({ type: "z1r-seed", protocol: VISUALIZER_PROTOCOL, json }, "*");
  };
  const stop = () => { waiting = false; window.removeEventListener("message", onMessage); };
  const onMessage = (event) => {
    if (event.source !== viz || !event.data || event.data.protocol !== VISUALIZER_PROTOCOL) return;
    if (event.data.type === "z1r-seed-ready") send();
    if (event.data.type === "z1r-seed-received") {
      stop();
      showAfterSeed(event.data.ok ? "The visualizer is showing this seed."
        : `The visualizer refused the seed: ${String(event.data.error)}`, event.data.ok ? "ready" : "error");
    }
  };
  window.addEventListener("message", onMessage);
  viz = window.open(window.zoraVisualizerUrl || VISUALIZER_URL, "_blank");
  if (!viz) {
    stop();
    showAfterSeed("The browser blocked the visualizer's tab. Allow pop-ups for this page and try again.", "error");
    return;
  }
  showAfterSeed("Opening the visualizer…");
  seedReport(result).then((report) => { json = report.json; send(); })
    .catch((err) => { stop(); showAfterSeed(`No seed document: ${err.message}`, "error"); });
  setTimeout(() => {
    if (waiting) { stop(); showAfterSeed("The visualizer did not answer.", "error"); }
  }, VISUALIZER_WAIT_MS);
}

function saveText(text, name, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = element("a", { href: url, download: name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function downloadSpoiler(result) {
  try {
    const report = await seedReport(result);
    saveText(report.spoiler, spoilerFileName(result), "text/plain");
  } catch (err) {
    showAfterSeed(`No spoiler log: ${err.message}`, "error");
  }
}

// The ZoraTracker save file, at the same level as the log. ZTracker opens it too but drops the items
// numbered 15 and up (ZoraTracker's additions); report.ztrackerNote names what it will miss for this seed
// (tracker_file.ztracker_note), when it misses anything, and always ZTracker's version warning. A seed made
// with Spoiler Log Detail Level None gets the starter file: only what the flags tell a player at the start
// (pinned items and start items: tracker_file.starter_file, the flags spec's tracker hints), for races.

async function downloadTracker(result) {
  try {
    const report = await seedReport(result);
    saveText(report.tracker, trackerFileName(result), "application/json");
    const saved = result.spoilerLevel > 0 ? "Tracker file saved."
      : "Starter tracker file saved: only what the flags tell you at the start.";
    showAfterSeed([saved, report.ztrackerNote].filter(Boolean).join(" "), "ready");
  } catch (err) {
    showAfterSeed(`No tracker file: ${err.message}`, "error");
  }
}

const MAP_ICON = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
  'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
  '<path d="M9 4L3 6v14l6-2 6 2 6-2V4l-6 2-6-2z"></path><path d="M9 4v14M15 6v14"></path></svg>';

// The report buttons: "Spoiler log" when the seed's level is above None (result.spoilerLevel, the level its "?"
// resolved to), encoded or not; "Download tracker file" always (at None the starter file); "View in visualizer"
// only with Encode level data off.
function addSeedReportButtons(result, encoded) {
  if (result.spoilerLevel > 0) {
    const spoiler = element("button", { type: "button", id: "download-spoiler", className: "btn btn-outline",
                                        textContent: "Spoiler log" });
    spoiler.addEventListener("click", () => downloadSpoiler(result));
    $("download").append(spoiler);
  }
  const tracker = element("button", { type: "button", id: "download-tracker", className: "btn btn-outline",
                                      textContent: "Download tracker file" });
  tracker.addEventListener("click", () => downloadTracker(result));
  $("download").append(tracker);
  if (encoded) return;
  const view = element("button", { type: "button", id: "view-visualizer", className: "btn btn-outline" });
  view.innerHTML = MAP_ICON;
  view.append("View in visualizer");
  view.addEventListener("click", () => viewInVisualizer(result));
  $("download").append(view);
}
window.zoraViewInVisualizer = viewInVisualizer;

// The seed code as its items' Discord emoji names (zora.rom.code_patches.SEED_CODE_EMOJI; owner, 2026-11-25),
// comma-separated: what "Copy seed code" copies (for a race room such as racetime.gg; owner, 2026-10-17), the
// bug report's last line and the race info's. `emoji`: the worker's codeEmoji, one per item; without them (the
// four characters the screen shows under Item Sprites) the code is copied as it is shown.
function seedCodeText(code, emoji = []) {
  return (emoji.length === code.length ? emoji : code).join(", ");
}

// The seed code as pictures (owner's backlog, 2026-10-18): each item as the player's own ROM draws it
// on the file-select screen, its tiles and palette (zora.rom.seed_code_icons: custom sprites, the
// Pegasus Boots and the tunic color show as in the game), beside its name, which stays the text that
// screen readers read and copying copies.
const SEED_CODE_ICON_SIZE = 16;

// An icon's 16 rows of NES palette values as a canvas's RGBA pixels.
function iconRgba(pixels) {
  const rgba = new Uint8ClampedArray(SEED_CODE_ICON_SIZE * SEED_CODE_ICON_SIZE * 4);
  pixels.flat().forEach((color, index) => {
    const rgb = NES_PALETTE[color];
    rgba.set([1, 3, 5].map((start) => parseInt(rgb.slice(start, start + 2), 16)).concat(255), index * 4);
  });
  return rgba;
}

// One seed-code item: its icon, when Python drew one, and its name.
function seedCodeItem(name, pixels) {
  const item = element("span", { className: "seed-code-item" });
  if (pixels) {
    const canvas = element("canvas", { className: "seed-code-icon", width: SEED_CODE_ICON_SIZE,
                                       height: SEED_CODE_ICON_SIZE, ariaHidden: "true" });
    canvas.getContext("2d").putImageData(new ImageData(iconRgba(pixels), SEED_CODE_ICON_SIZE), 0, 0);
    item.append(canvas);
  }
  item.append(element("span", { className: "seed-code-name", textContent: name }));
  return item;
}

// "Copy bug report info" (owner's triage, 2026-10-17): one block a player pastes into a bug report,
// enough to make the same game again: the page's version, the seed, both flag strings as asked for
// (the page never shows what Random resolved to), the ROM and the seed code as its item names.
// The beta settings in use come right after the version (owner ruling, 2026-11-06), so a report of a
// less-tested setting says so first.
function bugReportText(info) {
  const graphics = info.identity.modifiedGraphics ? ", modified graphics" : "";
  const beta = info.beta.length ? [`BETA SETTINGS IN USE: ${info.beta.join("; ")}`] : [];
  return [`ZORA ${info.version}`, ...beta, `Seed: ${info.seed}`, `Z1R flags: ${info.flags}`,
          `ZORA flags: ${info.zoraFlags || "(none)"}`, `ROM: ${info.identity.revision}${graphics}`,
          `Seed code: ${info.code.length ? seedCodeText(info.code, info.codeEmoji) : "(none)"}`].join("\n");
}

// "Copy race info" (owner, 2026-10-22): a short block for a race channel such as Discord: the
// version, the seed, the strings as asked for, the seed code (its item names, or the four
// characters the screen shows under Item Sprites), the race status and any notice (a postponed
// setting, B06). The race status is B82, one switch: the original's Race ROM, the spec's tournament
// mode, this page's "Encode level data": on, the level data is encoded and no tool can read it. The
// spoiler log is Spoiler Log Detail Level as asked (owner rulings, 2026-11-06): a seed made at None never
// gets a log afterwards, so a race that wants one after the race picks a level and keeps the log private.
const RACE_ROM_ON = "Race ROM: on (level data encoded)";
const RACE_ROM_OFF = "Race ROM: off";

function raceInfoText(info) {
  const race = info.encoded ? RACE_ROM_ON : RACE_ROM_OFF;
  return [`ZORA ${info.version}`, `Seed: ${info.seed}`, `Flags: ${info.flags}`,
          ...(info.zoraFlags ? [`ZORA flags: ${info.zoraFlags}`] : []),
          ...(info.code.length ? [`Seed code: ${seedCodeText(info.code, info.codeEmoji)}`] : []),
          race, `Spoiler log: ${info.spoilerLevel}`, ...info.notices.map((text) => `Notice: ${text}.`)].join("\n");
}

// The clipboard API, or, where the browser refuses it, a selected text area and the copy command.
async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const area = element("textarea", { value: text, readOnly: true });
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.append(area);
    area.select();
    const copied = document.execCommand("copy");
    area.remove();
    return copied;
  }
}

// A button that copies `text` and says so, or shows the text where the browser will not copy.
function copyButton(id, label, text, copied) {
  const button = element("button", { type: "button", id, className: "btn btn-outline", textContent: label });
  button.addEventListener("click", async () => {
    if (await copyText(text)) showAfterSeed(copied, "ready");
    else showAfterSeed(`The browser would not copy. Select this and copy it yourself:\n${text}`, "error");
  });
  return button;
}

// "Copy bug report info", "Copy race info", then "Copy seed code" when the seed has one.
function addCopyButtons(info) {
  $("download").append(copyButton("copy-bug-report", "Copy bug report info", bugReportText(info),
                                  "Bug report info copied. Paste it into your report."),
                       copyButton("copy-race-info", "Copy race info", raceInfoText(info),
                                  "Race info copied. Paste it into your race channel."));
  if (info.code.length) {
    $("download").append(copyButton("copy-seed-code", "Copy seed code", seedCodeText(info.code, info.codeEmoji),
                                    "Seed code copied."));
  }
}

// The result's Music entry: the library files, then the tracks and the warnings (which can name
// tracks). Under Hide track list (TheGobOne's request for beta 9) the tracks and warnings wait behind
// a button, so a player can be surprised and still look later; the copy buttons never carry them.
function musicResult(result, hidden) {
  const music = element("dd");
  if (result.musicLibraries.length) {
    music.append(element("p", { className: "panel-note", textContent: "Library: " +
      result.musicLibraries.map(([name, id]) => `${name} (${id})`).join(", ") }));
  }
  const tracks = element("div", { className: "music-track-list" },
                         element("ul", { className: "music-tracks" },
                                 ...result.tracks.map(([area, title]) => element("li", { textContent: `${area}: ${title}` }))),
                         ...result.musicWarnings.map((warning) => element("p", { className: "panel-note", textContent: warning })));
  if (!hidden) {
    music.prepend(tracks);
    return music;
  }
  const reveal = element("button", { type: "button", id: "show-music-tracks", className: "btn btn-outline",
                                     textContent: "Show track list" });
  const note = element("p", { className: "panel-note", textContent: "Track list hidden (Hide track list)." });
  reveal.addEventListener("click", () => {
    note.remove();
    reveal.replaceWith(tracks);
  });
  music.prepend(note, reveal);
  return music;
}

async function onGenerate() {
  const seed = $("seed").value.trim();
  // What the player asked for. Owner ruling: the page never shows what a
  // Random field resolved to, so the result shows these and not the resolved
  // flags. Encode level data is on or off, never Random, so `encoded` is the switch.
  const requested = { flags: form.flags, zoraFlags: form.zora.flags, notices: form.notices || [],
                      beta: (form.beta || []).map((entry) => entry.text),
                      encoded: form.fields[metadata.encodeLevelData].value === TOGGLE_ON,
                      spoilerLevel: labelIn(controls.get(metadata.spoilerLevelField).field.values,
                                            form.fields[metadata.spoilerLevelField].value),
                      hideTracks: playerSettings.musicHideTrackList === "on" };
  const button = $("generate");
  button.disabled = true;
  button.replaceChildren(element("span", { className: "spinner", ariaHidden: "true" }), "Generating…");
  $("generate-result").hidden = true;
  $("batch-result").hidden = true;
  $("download").replaceChildren();
  $("result").replaceChildren();
  $("seed-code").replaceChildren();
  $("seed-code-row").hidden = true;
  showAfterSeed("");
  markStepDone("step-generate-num", 3, false);
  status(`Generating seed ${seed}…`);
  try {
    tabWentBehind = document.hidden;
    const result = await generateSeed(seed, form.flags, form.zora.flags, GENERATION_LIMIT_MS);
    result.fileStem = seedFileStem(result.seed, requested.flags, requested.zoraFlags, Boolean(result.tracks));
    const url = URL.createObjectURL(new Blob([result.bytes], { type: "application/octet-stream" }));
    const name = romFileName(result);
    $("download").append(element("a", { id: "download-link", className: "btn btn-teal", href: url,
                                        download: name, title: name, textContent: "Download ROM" }));
    // A seed made with "Encode level data" never goes to the visualizer; its log and tracker file, when it
    // has a log level, come from its ROM before encoding.
    addSeedReportButtons(result, requested.encoded);
    $("result").append(element("dt", { textContent: "Seed" }), element("dd", { textContent: result.seed }),
                       element("dt", { textContent: "Z1R flags" }), element("dd", { textContent: requested.flags }));
    if (requested.zoraFlags) {
      $("result").append(element("dt", { textContent: "ZORA flags" }), element("dd", { textContent: requested.zoraFlags }));
    }
    // What the seed leaves out of what was asked for (a postponed setting: Mirrored Overworld, B06)
    for (const notice of requested.notices) {
      $("result").append(element("dt", { textContent: "Notice" }),
                         element("dd", { className: "result-notice", textContent: `${plainText(notice)}.` }));
    }
    // Under Item Sprites other than normal the screen shows the code as four characters (FP-SPRITE-01)
    const code = typeof result.codeText === "string" ? [result.codeText]
      : Array.isArray(result.code) && result.code.length === SEED_CODE_LENGTH ? result.code : [];
    if (result.tracks) $("result").append(element("dt", { textContent: "Music" }), musicResult(result, requested.hideTracks));
    // The ROM as identified when it was chosen: another chosen later does not change this seed's.
    addCopyButtons({ version: buildLabel(), seed: result.seed, flags: requested.flags,
                     zoraFlags: requested.zoraFlags, identity: romIdentity, code,
                     codeEmoji: Array.isArray(result.codeEmoji) ? result.codeEmoji : [],
                     encoded: requested.encoded, spoilerLevel: requested.spoilerLevel, notices: requested.notices,
                     beta: requested.beta });
    // The seed code (four items, with their icons), once Python reports one.
    if (code.length) {
      const icons = Array.isArray(result.codeIcons) && result.codeIcons.length === code.length ? result.codeIcons : [];   // none for text
      $("seed-code").append(...code.map((name, index) => seedCodeItem(name, icons[index])));
      $("seed-code-row").hidden = false;
    }
    $("gen-time").textContent = `Generated in ${(result.ms / 1000).toFixed(1)} s`;
    $("generate-result").hidden = false;
    markStepDone("step-generate-num", 3, true);
    status(`Seed ${result.seed} generated.`, "ready");
    linkSeed = String(result.seed);
    updateLink();
  } catch (err) {
    status(generationErrorText(err, seed, tabWentBehind), "error");
  }
  button.textContent = "Generate";
  updateButton();
}

// A seed's files are named zora-<version>-<flag string>-<ZORA flag string>-<seed> (tetraly/zora#18): the ROM .nes, its
// spoiler log .spoiler.txt and its tracker file .tracker.json, the same for a single download, a batch's zip and a
// batch's folder; a batch's zip is named for its first and last seeds. Each ends "-music" with randomized music. The
// flag strings are the ones the page shows, with FILE_NAME_STAND_INS in the name only: their characters are 0-9, A-Z,
// a-z and "!" (FL-ENC-01), and "." in a ZORA string. "!" is legal on Windows, macOS and Linux and in a zip, but a shell
// expands it (history) and a URL reserves it, so an upload may rename or escape it: "_" stands in, the alphabet's
// alias for "!" (zora/flags/codec.py ALIASES), so a name's flag parts paste into the boxes as they are. Every name
// is then 0-9, A-Z, a-z, ".", "_" and "-". Neither string holds "-", so the name reads from the right:
// past any "-music", seed, ZORA string (empty when every ZORA flag is at its default), flag string, then the version.
// The flags spec documents these names for outside tools (docs/flags-api.md "Reading a file's name"):
// scripts/flags_api.py reads them from this code, so run it after changing them.
const FILE_NAME_STAND_INS = { "!": "_" };
const FILE_NAME_UNSAFE = /[^0-9A-Za-z._-]/g;

function fileNameSafe(text) {
  return text.replace(FILE_NAME_UNSAFE, (character) => FILE_NAME_STAND_INS[character] ?? "_");
}

// The version as the page shows it (its version pill, without the "v": plain "2.0.1" on the regular channel,
// "2.0.1 (a1b2c3d)" with the build's commit on the test channel; scripts/build_site.py channel_version), parentheses
// dropped and spaces as hyphens, and "-test" on the test channel, as the single files' names have it.
function fileNameVersion(shown = $("version").textContent, channel = PAGE_CHANNEL) {
  const version = shown.trim().replace(/^v/, "").replace(/[()]/g, "").replace(/\s+/g, "-");
  return fileNameSafe(version) + (channel === TEST_CHANNEL ? "-test" : "");
}

// "-music" ends the name of a seed with randomized music (Music: Random, a player setting in neither flag string),
// so the same seed with and without music never shares a name.
function seedFileStem(seed, flags, zoraFlags, music = false, version = fileNameVersion()) {
  const stem = ["zora", version, fileNameSafe(flags), fileNameSafe(zoraFlags || ""), seed].join("-");
  return music ? `${stem}-music` : stem;
}

// A batch's .zip: the first seed's stem, then "-" and the last seed, then any "-music".
function batchZipName(first, last, flags, zoraFlags, music = false) {
  return `${seedFileStem(first, flags, zoraFlags)}-${last}${music ? "-music" : ""}.zip`;
}

function romFileName(result) {
  return `${result.fileStem}.nes`;
}

function spoilerFileName(result) {
  return `${result.fileStem}.spoiler.txt`;
}

function trackerFileName(result) {
  return `${result.fileStem}.tracker.json`;
}

// Why this seed itself was not made, to follow "Seed N" or "Seed N:"; null for any other problem.
function seedProblem(err) {
  if (STOPPED.test(err.message)) {
    return `took longer than ${GENERATION_LIMIT_MS / 1000} seconds to generate, so it was stopped`;
  }
  return GENERATION_FAILED.test(err.message) ? "could not be made with these settings" : null;
}

// A batch's line for a seed that failed, after "Seed N: ". The batch carries on with the next number.
function batchFailureText(err) {
  const problem = seedProblem(err);
  return problem ? `${problem}.` : generationErrorText(err);
}

// The tab has just gone into the background.
function noteTabHidden() {
  if (document.hidden) tabWentBehind = true;
}

// Why a seed was not made, as the status line says it (wasBehind: the tab was in the background meanwhile).
function generationErrorText(err, seed, wasBehind = false) {
  const problem = seedProblem(err);
  if (problem) {
    if (!STOPPED.test(err.message)) {
      return `Seed ${seed} ${problem}. Press New seed for a different seed, or change the settings.`;
    }
    const note = wasBehind ? `${BACKGROUND_TAB_NOTE} ` : "";
    return `Seed ${seed} ${problem}. ${note}Press Generate to try it again, or New seed for a different seed.`;
  }
  const notProduced = err.message.indexOf(NOT_PRODUCED_REFUSAL);
  if (MUSIC_PROBLEM.test(err.message)) return `The music could not be made: ${err.message.replace(MUSIC_PROBLEM, "")}`;
  return notProduced < 0 ? `Generation failed: ${err.message}`
    : `${NOT_IMPLEMENTED}: ${err.message.slice(notProduced + NOT_PRODUCED_REFUSAL.length)}`;
}

// ---------------------------------------------------------------------------
// Several seeds at once (issue #16): Number of seeds counts up from the seed box (123, 124, ...).
// Each seed is made exactly as Generate makes that seed alone (generateSeed, the same time limit, under
// its own number), so its ROM is the same byte for byte. Single player only; the
// count is a page preference (this browser), never in a flag string or a link.
// A .zip (every browser, up to ZIP_SEED_LIMIT seeds) holds each seed's files, built at the end; a folder
// (only where showDirectoryPicker exists: Chrome, Edge; up to FOLDER_SEED_LIMIT) gets each seed's files
// as soon as it is made, so nothing builds up in memory.
// ---------------------------------------------------------------------------

const SEED_COUNT_KEY = "zora-seed-count";
const BATCH_OUTPUT_KEY = "zora-batch-output";
const BATCH_ZIP = "zip";
const BATCH_FOLDER = "folder";
const ZIP_SEED_LIMIT = 100;
const FOLDER_SEED_LIMIT = 1000;
const ZIP_TYPE = "application/zip";
let batch = null;                  // the batch being made: {stopping}

function canSaveToFolder() {
  return typeof window.showDirectoryPicker === "function";
}

function batchOutput() {
  return canSaveToFolder() && getSetting(BATCH_OUTPUT_KEY) === BATCH_FOLDER ? BATCH_FOLDER : BATCH_ZIP;
}

function seedCountLimit(output) {
  return output === BATCH_FOLDER ? FOLDER_SEED_LIMIT : ZIP_SEED_LIMIT;
}

// The count box's number, or null when it holds anything but a whole number from 1 to the limit.
function seedCount(text, limit) {
  if (!/^\d{1,4}$/.test(text)) return null;
  const count = Number(text);
  return count >= 1 && count <= limit ? count : null;
}

// The seeds a batch makes: `count` seeds counting up from `first`, as text; null when the last would
// pass ZORA's largest seed.
function batchSeeds(first, count) {
  const start = BigInt(first);
  if (start + BigInt(count) > SEED_LIMIT) return null;
  return Array.from({ length: count }, (_, index) => (start + BigInt(index)).toString());
}

// "about 3 min left" from the time each seed so far took.
function timeLeftText(ms) {
  const seconds = Math.ceil(ms / 1000);
  if (seconds < 60) return `about ${seconds} s left`;
  const minutes = Math.round(seconds / 60);
  return minutes < 60 ? `about ${minutes} min left` : `about ${Math.floor(minutes / 60)} h ${minutes % 60} min left`;
}

// The batch's line under the boxes, and its problem (null for none), from the boxes as they are.
function batchState() {
  const output = batchOutput();
  const limit = seedCountLimit(output);
  const countText = $("seed-count").value.trim();
  const count = seedCount(countText, limit);
  const seedText = $("seed").value.trim();
  if (count === null) {
    const most = canSaveToFolder() && output === BATCH_ZIP
      ? `${ZIP_SEED_LIMIT} in a .zip, ${FOLDER_SEED_LIMIT} in a folder` : String(limit);
    return { count: null, problem: `Number of seeds: a whole number from 1 to ${most}.` };
  }
  if (count === 1 || !/^\d+$/.test(seedText)) return { count, problem: null, note: "" };
  const seeds = batchSeeds(seedText, count);
  if (seeds === null) {
    return { count, problem: `Seeds would pass ${SEED_LIMIT - 1n}, ZORA's largest: choose a smaller seed.` };
  }
  return { count, problem: null, seeds,
           note: `Seeds ${seeds[0]} to ${seeds[seeds.length - 1]}, counting up from the seed above.` };
}

function showBatchOptions() {
  const state = batchState();
  const several = state.count === null || state.count > 1;
  $("batch-options").hidden = !several || mode !== SINGLE;
  $("batch-output-row").hidden = !canSaveToFolder() || state.count === null && $("seed-count").value.trim() === "";
  const output = batchOutput();
  for (const button of $("batch-output").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button.dataset.choice === output));
  }
  $("batch-note").textContent = state.problem || state.note || "";
  $("batch-note").className = state.problem ? "step-error" : "step-note";
  $("seed-count").classList.toggle("seed-input--error", state.problem !== null);
  if (!batch) $("generate").textContent = state.count > 1 ? `Generate ${state.count} seeds` : "Generate";
  return state;
}

function onSeedCountChanged() {
  setSetting(SEED_COUNT_KEY, $("seed-count").value.trim());
  updateButton();
}

function onBatchOutputPicked(output) {
  setSetting(BATCH_OUTPUT_KEY, output);
  updateButton();
}

// One batch: each seed in turn, made by make(seed) and handed to keep(seed, made). A seed that fails
// goes to failed(seed, err) and the batch carries on; once stopped() says so, it ends after the seed
// being made. progress(done, total, seed, msLeft) before each seed (msLeft null until one is done).
async function runBatch(seeds, { make, keep, failed, progress, stopped }) {
  const started = performance.now();
  let done = 0;
  let made = 0;
  for (const seed of seeds) {
    if (stopped()) break;
    progress(done, seeds.length, seed, done ? (performance.now() - started) / done * (seeds.length - done) : null);
    try {
      await keep(seed, await make(seed));
      made += 1;
    } catch (err) {
      failed(seed, err);
    }
    done += 1;
  }
  return { done, made, ms: performance.now() - started };
}

// A seed's files, by the names a single download gives them: the ROM, then its spoiler log and tracker
// file when its Spoiler Log Detail Level is above None. A report that fails leaves the ROM and says why.
async function seedFiles(result) {
  const files = [{ name: romFileName(result), bytes: result.bytes }];
  if (result.spoilerLevel > 0) {
    const report = await seedReport(result);
    const text = new TextEncoder();
    files.push({ name: spoilerFileName(result), bytes: text.encode(report.spoiler) },
               { name: trackerFileName(result), bytes: text.encode(report.tracker) });
  }
  return files;
}

async function writeToFolder(folder, files) {
  for (const { name, bytes } of files) {
    const file = await folder.getFileHandle(name, { create: true });
    const writable = await file.createWritable();
    await writable.write(bytes);
    await writable.close();
  }
}

// The CRC-32 a .zip records (ISO-HDLC: reflected 0xEDB88320), by table.
const CRC32_TABLE = Array.from({ length: 256 }, (_, byte) => {
  let crc = byte;
  for (let bit = 0; bit < 8; bit += 1) crc = crc & 1 ? 0xEDB88320 ^ (crc >>> 1) : crc >>> 1;
  return crc >>> 0;
});

function crc32(bytes) {
  let crc = 0xFFFFFFFF;
  for (const byte of bytes) crc = CRC32_TABLE[(crc ^ byte) & 0xFF] ^ (crc >>> 8);
  return (crc ^ 0xFFFFFFFF) >>> 0;
}

// A store-only .zip (no compression; APPNOTE 4.3) of [{name, bytes}], each dated `date`, as the parts of
// one file (a Blob takes them as they are). Names are UTF-8 (general purpose bit 11). Far below the
// format's limits without Zip64: at most 65,535 files and 4 GB.
const ZIP_LOCAL_HEADER = 0x04034B50;
const ZIP_CENTRAL_HEADER = 0x02014B50;
const ZIP_END = 0x06054B50;
const ZIP_VERSION = 20;            // 2.0: what reading these entries needs
const ZIP_UTF8_NAMES = 0x0800;
const ZIP_STORED = 0;
const ZIP_MAX_FILES = 0xFFFF;
const ZIP_MAX_BYTES = 0xFFFFFFFF;

function dosDateTime(date) {
  const time = (date.getHours() << 11) | (date.getMinutes() << 5) | (date.getSeconds() >> 1);
  const day = ((Math.max(date.getFullYear(), 1980) - 1980) << 9) | ((date.getMonth() + 1) << 5) | date.getDate();
  return { time, day };
}

function zipStore(files, date = new Date()) {
  if (files.length > ZIP_MAX_FILES) throw new Error(`a .zip holds at most ${ZIP_MAX_FILES} files`);
  const { time, day } = dosDateTime(date);
  const names = new TextEncoder();
  const parts = [];
  const central = [];
  let offset = 0;
  const header = (size, fill) => {
    const bytes = new Uint8Array(size);
    fill(new DataView(bytes.buffer));
    return bytes;
  };
  // The fields a local header and its central directory entry share, from `at`.
  const common = (view, at, crc, size, nameLength) => {
    view.setUint16(at, ZIP_UTF8_NAMES, true);
    view.setUint16(at + 2, ZIP_STORED, true);
    view.setUint16(at + 4, time, true);
    view.setUint16(at + 6, day, true);
    view.setUint32(at + 8, crc, true);
    view.setUint32(at + 12, size, true);
    view.setUint32(at + 16, size, true);
    view.setUint16(at + 20, nameLength, true);
  };
  for (const { name, bytes } of files) {
    const encodedName = names.encode(name);
    const crc = crc32(bytes);
    const local = header(30, (view) => {
      view.setUint32(0, ZIP_LOCAL_HEADER, true);
      view.setUint16(4, ZIP_VERSION, true);
      common(view, 6, crc, bytes.length, encodedName.length);
    });
    const entry = header(46, (view) => {
      view.setUint32(0, ZIP_CENTRAL_HEADER, true);
      view.setUint16(4, ZIP_VERSION, true);
      view.setUint16(6, ZIP_VERSION, true);
      common(view, 8, crc, bytes.length, encodedName.length);
      view.setUint32(42, offset, true);
    });
    parts.push(local, encodedName, bytes);
    central.push(entry, encodedName);
    offset += local.length + encodedName.length + bytes.length;
  }
  const centralSize = central.reduce((sum, part) => sum + part.length, 0);
  if (offset + centralSize > ZIP_MAX_BYTES) throw new Error("a .zip without Zip64 holds at most 4 GB");
  const end = header(22, (view) => {
    view.setUint32(0, ZIP_END, true);
    view.setUint16(8, files.length, true);
    view.setUint16(10, files.length, true);
    view.setUint32(12, centralSize, true);
    view.setUint32(16, offset, true);
  });
  return [...parts, ...central, end];
}

function showBatchProgress(done, total, seed, msLeft) {
  const left = msLeft === null ? "" : ` ${timeLeftText(msLeft)}.`;
  status(`Generating seed ${done + 1} of ${total} (seed ${seed})…${left}`);
}

async function onGenerateBatch(state) {
  const output = batchOutput();
  let folder = null;
  if (output === BATCH_FOLDER) {
    try {
      folder = await window.showDirectoryPicker({ id: "zora-seeds", mode: "readwrite" });
    } catch (err) {
      if (err.name !== "AbortError") status(`No folder chosen: ${err.message}`, "error");
      return;
    }
  }
  const { seeds } = state;
  const flags = form.flags;
  const zoraFlags = form.zora.flags;
  batch = { stopping: false };
  const zipped = [];
  const failures = [];
  let music = false;
  $("generate").disabled = true;
  $("generate").replaceChildren(element("span", { className: "spinner", ariaHidden: "true" }), "Generating…");
  $("batch-stop").hidden = false;
  $("batch-stop").disabled = false;
  $("batch-stop").textContent = "Stop";
  for (const id of ["seed", "seed-count", "new-seed"]) $(id).disabled = true;
  for (const card of ["generate-result", "batch-result"]) $(card).hidden = true;
  $("batch-download").replaceChildren();
  $("batch-summary").replaceChildren();
  $("batch-failures").replaceChildren();
  markStepDone("step-generate-num", 3, false);
  let tally;
  try {
    tally = await runBatch(seeds, {
      make: (seed) => generateSeed(seed, flags, zoraFlags, GENERATION_LIMIT_MS),
      keep: async (seed, result) => {
        result.fileStem = seedFileStem(result.seed, flags, zoraFlags, Boolean(result.tracks));
        music ||= Boolean(result.tracks);
        const files = await seedFiles(result);
        if (folder) await writeToFolder(folder, files);
        else zipped.push(...files);
      },
      failed: (seed, err) => failures.push([seed, batchFailureText(err)]),
      progress: showBatchProgress,
      stopped: () => batch.stopping,
    });
  } finally {
    batch = null;
  }
  showBatchResult({ seeds, tally, failures, folder, zipped, flags, zoraFlags, music });
  $("batch-stop").hidden = true;
  for (const id of ["seed", "seed-count", "new-seed"]) $(id).disabled = false;
  updateButton();
}

function showBatchResult({ seeds, tally, failures, folder, zipped, flags, zoraFlags, music = false }) {
  const { done, made, ms } = tally;
  const stopped = done < seeds.length;
  const last = seeds[Math.max(done - 1, 0)];
  const summary = [["Seeds", done ? `${seeds[0]} to ${last}` : "none"],
                   ["Made", `${made} of ${seeds.length}${stopped ? " (stopped)" : ""}`]];
  if (failures.length) summary.push(["Failed", String(failures.length)]);
  summary.push(["Z1R flags", flags]);
  if (zoraFlags) summary.push(["ZORA flags", zoraFlags]);
  if (folder) summary.push(["Folder", folder.name]);
  $("batch-summary").replaceChildren(...summary.flatMap(([term, text]) =>
    [element("dt", { textContent: term }), element("dd", { textContent: text })]));
  if (!folder && zipped.length) {
    const name = batchZipName(seeds[0], last, flags, zoraFlags, music);
    const url = URL.createObjectURL(new Blob(zipStore(zipped), { type: ZIP_TYPE }));
    $("batch-download").append(element("a", { id: "batch-link", className: "btn btn-teal", href: url, download: name,
                                              title: name, textContent: "Download .zip" }));
  }
  $("batch-failures").replaceChildren(...failures.map(([seed, text]) =>
    element("li", { textContent: `Seed ${seed}: ${text}` })));
  $("batch-title").textContent = made ? (stopped ? "Stopped: your seeds so far" : "Your seeds are ready")
    : "No seeds were made";
  const each = made ? `, ${(ms / made / 1000).toFixed(1)} s a seed` : "";
  $("batch-time").textContent = `${(ms / 1000).toFixed(1)} s in all${each}`;
  $("batch-result").hidden = false;
  markStepDone("step-generate-num", 3, made > 0);
  const where = folder ? ` saved to the folder ${folder.name}` : " made";
  status(`${made} of ${seeds.length} seeds${where}${failures.length ? `, ${failures.length} failed` : ""}` +
         `${stopped ? " (stopped)" : ""}.`, made ? "ready" : "error");
}

function onStopBatch() {
  if (!batch) return;
  batch.stopping = true;
  status(`${$("status").textContent} Stopping after this seed.`);
  $("batch-stop").disabled = true;
  $("batch-stop").textContent = "Stopping…";
}

function onGenerateClicked() {
  const state = batchState();
  if (mode === SINGLE && state.count > 1 && state.seeds) onGenerateBatch(state);
  else onGenerate();
}

initThemeToggle();
$("rom-btn").addEventListener("click", () => $("rom").click());
$("rom").addEventListener("change", onRomChosen);
$("rom-forget").addEventListener("click", onForgetRom);
$("presets-btn").addEventListener("click", openPresets);
$("presets-close").addEventListener("click", closePresets);
$("settings-save").addEventListener("click", saveSettingsFile);
$("settings-load").addEventListener("click", () => $("settings-file").click());
$("settings-file").addEventListener("change", loadSettingsFile);
// A click on the dimmed page around the window closes it.
$("presets").addEventListener("click", (event) => {
  const box = $("presets").getBoundingClientRect();
  const outside = event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom;
  if (event.target === $("presets") && outside) closePresets();
});
$("seed").addEventListener("input", onSeedChanged);
document.addEventListener("visibilitychange", noteTabHidden);
$("new-seed").addEventListener("click", () => { randomSeed(); onSeedChanged(); });
$("flags").addEventListener("input", onFlagsTyped);
$("flags").addEventListener("change", onFlagsCommitted);
$("zora-flags").addEventListener("input", onFlagsTyped);
$("zora-flags").addEventListener("change", onFlagsCommitted);
$("generate").addEventListener("click", onGenerateClicked);
$("batch-stop").addEventListener("click", onStopBatch);
$("seed-count").value = getSetting(SEED_COUNT_KEY) || "1";
$("seed-count").addEventListener("input", onSeedCountChanged);
for (const button of $("batch-output").querySelectorAll("button")) {
  button.addEventListener("click", () => onBatchOutputPicked(button.dataset.choice));
}
$("mode-single").addEventListener("click", () => { if (mode !== SINGLE) setMode(SINGLE); });
$("mode-multiworld").addEventListener("click", () => {
  if (mode === MULTIWORLD) return;
  setMode(MULTIWORLD);
  applyMultiworldDefaults();
});
$("player-name").value = savedPlayerName();
$("player-name").addEventListener("input", checkPlayerName);
$("player-name").addEventListener("blur", () => { nameTouched = true; checkPlayerName(); });
$("export").addEventListener("click", onExport);
$("apzora-btn").addEventListener("click", () => $("apzora-file").click());
$("apzora-file").addEventListener("change", onApzoraChosen);
$("apzora-rom-btn").addEventListener("click", () => $("rom").click());     // the page's own ROM input
$("apzora-build").addEventListener("click", onApzoraBuild);
$("yaml-load").addEventListener("click", () => $("yaml-load-file").click());
$("yaml-load-file").addEventListener("change", loadArchipelagoYaml);
showKeptYamlReport();      // what the last load of an Archipelago YAML could not apply
// The hero graphic comes up out of the water (owner, 2026-10-30): the masthead's waves stretch with the
// window and the hero is centred, so the water's height under the logo changes with the width. Read the front
// wave's surface under the logo from its own shape (isPointInFill, in the waves' viewBox) and move the logo
// so the wave's lowest point under it covers HERO_LOGO_DIP of its height; a transform, so the layout never moves.
const HERO_LOGO_DIP = 0.05;
const HERO_LOGO_SAMPLES = [0.3, 0.5, 0.7];          // across the logo's width, where its foot is

function tuckHeroLogo() {
  const logo = document.querySelector(".hero-logo");
  const waves = document.querySelector(".masthead .waves");
  const front = waves && waves.querySelector(".wave-1");
  if (!logo || !front || !logo.complete || !logo.naturalWidth) return;
  logo.style.transform = "";
  const box = waves.getBoundingClientRect(), logoBox = logo.getBoundingClientRect(), view = waves.viewBox.baseVal;
  const surfaceAt = (fraction) => {
    const x = (logoBox.left + logoBox.width * fraction - box.left) * view.width / box.width;
    let y = 0;
    while (y < view.height && !front.isPointInFill(new DOMPoint(x, y))) y += 0.5;
    return box.top + y * box.height / view.height;
  };
  const lowestSurface = Math.max(...HERO_LOGO_SAMPLES.map(surfaceAt));
  logo.style.transform = `translateY(${lowestSurface + logoBox.height * HERO_LOGO_DIP - logoBox.bottom}px)`;
}

showWorldLinks();
if (mode === MULTIWORLD) setMode(MULTIWORLD);
document.querySelector(".hero-logo")?.addEventListener("load", tuckHeroLogo);
window.addEventListener("resize", tuckHeroLogo);
document.fonts?.ready.then(tuckHeroLogo);
tuckHeroLogo();
randomSeed();
if (linkSeed) {                                      // a shared link's seed (single player)
  $("seed").value = linkSeed;
}
const bootStart = performance.now();
if (EMBEDDED_INFO) {
  worker.postMessage({ type: "init", version: PYODIDE_VERSION, wheelBytes: embeddedWheel(), classic: true });
} else {
  fetch(WHEEL_INFO_URL).then((response) => response.json()).then(({ wheel }) => worker.postMessage(
    { type: "init", version: PYODIDE_VERSION, wheelUrl: new URL(`dist/${wheel}`, location.href).href }))
    .catch((err) => status(`Could not load Python: no wheel listed in dist/wheel.json (${err.message})`, "error"));
}
