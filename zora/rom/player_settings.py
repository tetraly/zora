"""Player settings (features-behavior.md FP-SET-01 to FP-SET-04, FP-HOT-01,
FP-RESET-01, FP-BEEP-01, FP-FIX-02, FP-LEVEL-01, FP-LINK-02; flags-behavior.md FL-SUP-05;
FP-STATS-01).

A player setting is not part of the flag string and never changes generation,
the seed, the seed's code (FP-HASH-01) or the level encoding (FP-TOURNEY-01).
apply_player_settings writes them into a FINISHED ROM: after level encoding
and after the seed's code is stamped, outside both. Each setting has one
function, called from apply_player_settings; at the defaults a finished ZORA
ROM is unchanged (the statistics screen, FP-STATS-01, is off by default until
it is better tested; on writes only its own bytes).

Select swap, the death-warp mapping, reduce flashing, music off and the
statistics screen (asm/fp-stats-01/) use the patches assembled by asm/settings/ (docs/player-settings-patches.md);
player_settings_data.py is a verbatim copy of its output, which
tests/test_player_settings_wiring.py keeps equal. Select swap's off choice is
not assembled there: it is PRG0's own code at FP-HOT-01's four sites.

Random choices (FP-SET-01's rule, reviews 77-78): the low-health beep, each tunic slot, the heart
color, the level label's word and the Link sprite may be Random. Each is resolved per seed, on a
stream of its own made from the seed number alone (a hash of it, read from the title screen's seed
row like the boss-sound label's Random), so the same flag string and seed always give the same
result and no draw of generation's moves (resolved_player_settings).
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import Enum
from typing import Any

from .base_rom import Piece, original_bytes, piece_bytes, piece_length
from .code_patch_data import PATCHES, SYMBOLS
from .graphics_theme import GraphicsTheme, theme_after_generation, theme_offsets
from .layout import (
    CONSTERNATION_HINT_SLOTS,
    EXT_BANK1_ROM_START,
    EXT_HINT_CPU_BASE,
    FP_LEVEL_DASH_TILE,
    LEVEL_INFO_ADDRESS,
    LEVEL_INFO_SIZE,
    LEVEL_LABEL_RECORD,
    LEVEL_LABEL_RECORD_SIZE,
    LEVEL_NAME_OFFSET,
    LEVEL_NUMBER_OFFSET,
    LOW_HEALTH_BEEP_OPERAND_ADDRESS,
    NORMAL_REFUSAL_TEXT_ADDRESS,
    NUM_QUOTES,
    QUOTE_DATA_ADDRESS,
    REFUSAL_TEXT_ADDRESS,
    REFUSAL_TEXT_SIZE,
    TITLE_ROW_LENGTH,
    TITLE_SEED_LABEL,
    TITLE_SEED_ROW_ADDRESS,
    hint_text_regions,
)
from .level_9_entrance import chosen_levels, chosen_levels_text
from .link_art import (
    ArtSet,
    LinkSpriteSet,
    has_swap,
    link_sprite_set_from_object,
    offered_sprite_sets,
    sprite_set_tiles,
    swap_target_offsets,
    swap_writes,
)
from .link_sprite import (
    LINK_FIXED_COLORS,
    SpriteSetError,
    link_tile_offsets,
    write_link_tiles,
)
from .parse.text import REFUSAL_SLOT
from .player_settings_data import SETTINGS
from .revision import (
    NES_HEADER_SIZE,
    TUNIC_COLOR_COPIES,
    Revision,
    back_to_revision,
    layout_of,
    moved_to_prg0_layout,
    prg1_offset,
)
from .serialize.features import encoded_refusal_text
from .text_encoding import (
    BYTE_TO_CHAR,
    CHAR_TO_BYTE,
    QUOTE_BLANK,
    QUOTE_CHAR_MASK,
    QUOTE_END_BITS,
    QUOTE_LINE1_BIT,
    QUOTE_LINE2_BIT,
    closed_line,
)

# NES palette values (FP-SET-02): six bits, and $0D ("blacker than black",
# never used by PRG0, can upset a TV's picture sync) is refused.
PALETTE_SIZE = 0x40
BLACKER_THAN_BLACK = 0x0D
# A color slot's Random (FP-SET-02, FP-SET-03): one past the palette's last value, so a slot is a
# number wherever it is kept (the page, a player's YAML, a recipe).
RANDOM_COLOR = PALETTE_SIZE
# The palette values that show the same color (the page's NES_PALETTE): the blacks, $0D among them,
# and the two whites. The game's own black ($0F) and white ($30) stand for them in TUNIC_RANDOM_COLORS.
PALETTE_BLACKS = (0x0D, 0x0E, 0x0F, 0x1D, 0x1E, 0x1F, 0x2E, 0x2F, 0x3E, 0x3F)
PALETTE_WHITES = (0x20, 0x30)
GAME_BLACK, GAME_WHITE = 0x0F, 0x30
# The values Random draws from, uniformly: a tunic slot's, every color the page's picker offers, each
# look once (54; the owner, 2026-10-24, replacing FP-SET-02's eleven, so Random can be any color), of
# which a later Random slot never repeats an earlier slot's value, fixed or drawn; the heart's seven
# (the spec's list).
TUNIC_RANDOM_COLORS = tuple(color for color in range(PALETTE_SIZE)
                            if (color not in PALETTE_BLACKS or color == GAME_BLACK)
                            and (color not in PALETTE_WHITES or color == GAME_WHITE))
HEART_RANDOM_COLORS = (0x29, 0x22, 0x16, 0x0C, 0x1A, 0x03, 0x17)

# FP-SET-02: the tunic color of each ring state, in both copies PRG0 reads:
# the file-select copy (LinkColors) and the pickup copy (LinkColors_CommonCode,
# whose first entry is never read; the slot's value is written there too).
TUNIC_FILE_SELECT_COPY, TUNIC_PICKUP_COPY = (NES_HEADER_SIZE + offset for _label, offset, _length in TUNIC_COLOR_COPIES)
TUNIC_SLOTS = 3                      # no ring, blue ring, red ring
# The map's position marker (docs/reports/minimap-marker.md): sprite tile $3E, whose 3x3 dot is
# color 1 of Link's palette, the tunic color. These tunic colors hide it on a map background
# (black in the levels, gray $00 on the overworld, room blue $12; CIE76 color distance under 25),
# or are too faint on black (under 30). With any of them in any slot, the dot is drawn in color 2, Link's skin ($27;
# $37 in level 3), which no ring or setting changes. The page shows a note from this same set
# (zora.flags.form.metadata).
MARKER_HIDING_COLORS = frozenset({
    0x0E, 0x0F, 0x1D, 0x1E, 0x1F, 0x2E, 0x2F, 0x3E, 0x3F,      # black
    0x00, 0x2D, 0x0C,                                           # on gray $00
    0x12, 0x13,                                                 # on room blue
    0x07, 0x08,                                                 # faint on black
})
# Tile $3E in CommonSpritePatterns (bank 2): its low plane, then its high plane 8 bytes on; the
# dot is the top three rows. Color 2 is low bit clear, high bit set in the dot's three columns.
MARKER_DOT_LOW_PLANE = 0x846F
MARKER_DOT_HIGH_PLANE = MARKER_DOT_LOW_PLANE + 8
MARKER_DOT_ROWS = 3
MARKER_DOT_COLUMNS_BITS = 0xE0
SKIN_DOT_LOW_PLANE = bytes(MARKER_DOT_ROWS)
SKIN_DOT_HIGH_PLANE = bytes([MARKER_DOT_COLUMNS_BITS] * MARKER_DOT_ROWS)
# FP-SET-03: the heart color, byte 8 of each of the ten level informations'
# palette records (the overworld's is k = 0).
HEART_COLOR_OFFSET = 8
# Link's other colors (a page setting, 2026-10-26: for sprite sets drawn in other colors): colors 2 and
# 3 of sprite palette 0, in every palette record the game loads Link's palette from. A record is a PPU
# transfer: a 3-byte header, 16 background colors, then sprite palette 0 (its color 0, then 1 to 3).
LINK_COLOR_2_IN_RECORD = 3 + 16 + 2
STORY_PALETTE_RECORD = 0x955F        # StoryPaletteTransferRecord (the title story; color 2 there is $37)
MENU_PALETTE_RECORD = 0x19CE8        # MenuPalettesTransferBuf (file select): sprite palettes 0-2, one
MENU_SAVE_SLOTS = 3                  # Link per save slot (color 3 there is $07)
SPRITE_PALETTE_SIZE = 4
LEVEL_INFORMATIONS = 10
# FP-STATS-01's StatsLevelNumbers and StatsLevelOrder (asm/fp-stats-01/bank_02.s, bank 2 $B7B0): levels
# 1-9's shown number tiles, then the levels' indexes (0-8) in the order of those numbers.
STATS_LEVEL_NUMBERS = 0x0B7C0
STATS_LEVEL_ORDER = STATS_LEVEL_NUMBERS + 9
STATS_LEVELS = range(1, 10)
DIGIT_TILES = range(10)                  # digits are tiles 0-9
# FP-BEEP-01: the operand ORed into Tune0Request ($40 requests the tone).
BEEP_REMOVED, BEEP_KEPT = 0x00, 0x40
# FP-HOT-01's patch: select swap off restores PRG0 at every site of it that
# runs (its slot in bank 2, the item screen's call and heading pointer, and
# the play mode's Select test). Its bank-5 and bank-7 slots stay, unreachable.
HOT_KEY_PATCH = "fp-hot-01"
SELECT_SWAP_OFF_SITES = (0x0B010, 0x140E5, 0x1A040, 0x1EC46)
# The crop guide (asm/crop-guide/): its patch is a hook in InitMode1_Sub6 and the routine it calls. Off
# puts PRG0's bytes back at the hook, so the routine never runs and the file-select screen's corners stay
# plain; on writes both, so a finished ROM can be turned back on.
CROP_GUIDE_PATCH = "crop-guide"


# FP-LEVEL-01: the level label's word ("LEVEL-1" on a level's status bar, its only place in the
# game). LevelNumberTransferBuf is one 11-byte PPU transfer record in bank 6's data block, which
# power-on copies to RAM $67F0: the address ($2042, row 2 column 2), the tile count, the tiles,
# $FF. InitMode3_Sub7 stores the level's number at its offset 9 (the seventh tile), and the next
# table follows the record, so it holds at most 7 tiles. A shorter label keeps it left-aligned:
# the record gets fewer tiles and the number store's operand moves with them (docs/rom-map.md
# "Other fixed-address writes"). FP-LEVEL-02 (asm/fp-level-02/) gives the label 8 tiles: a word
# of up to 6 characters keeps the dash ("CASTLE-1") and a 7-character word drops it
# ("DUNGEON1"). Its patch is written only for a label text of 7 characters (the word and the
# dash), which the 7-tile record cannot hold; every shorter label keeps PRG0's record and code.
DEFAULT_LEVEL_WORD = "LEVEL"
# FP-LEVEL-01's Random: a word of LEVEL_WORD_CHOICES. Lowercase, so it is never a word the player
# types (a word is kept in capitals: "RANDOM" is the six-letter word).
RANDOM_LEVEL_WORD = "random"
LEVEL_WORD_CHOICES = (
    "LEVEL", "BOARD", "ABODE", "LAIR", "SECTOR", "AREA", "PALACE", "VAULT", "CRYPT", "TOMB", "KEEP",
    "MAZE", "TOWER", "TEMPLE", "SHRINE", "CASTLE", "FORT", "HALL", "DEN", "NEST", "HOLD", "STAGE",
    "WORLD", "ZONE", "FLOOR", "RUIN", "PIT", "CAVE",
)
LEVEL_WORD_MAX_LENGTH = 7
LEVEL_WORD_DASH_MAX_LENGTH = 6
SHORT_LABEL_TEXT_MAX_LENGTH = 6           # PRG0's record: the label text and the number in 7 tiles
# The font's characters (zora/rom/text_encoding.py) apart from "~", the text boxes' padding tile,
# which shows as a blank.
TEXT_PAD_CHARACTER = "~"
LEVEL_WORD_CHARACTERS = "".join(char for char in CHAR_TO_BYTE if char != TEXT_PAD_CHARACTER)
LEVEL_RECORD_HEADER = 3                                   # PPU address high, low, tile count
LEVEL_RECORD = LEVEL_NAME_OFFSET - LEVEL_RECORD_HEADER    # file 0x19D14
LEVEL_RECORD_SIZE = 11
LEVEL_RECORD_PPU_ADDRESS = (0x20, 0x42)
LEVEL_RECORD_RAM = 0x681C                                 # where power-on copies the record
LEVEL_NUMBER_PLACEHOLDER = 0x00                           # PRG0's; InitMode3_Sub7 overwrites it
TRANSFER_END = 0xFF
# The hints name levels the same way ("THE RAFT RESTS IN LEVEL-3.", "LEVEL-3 LIES BY THE COAST."),
# and hint text is written at generation, before the player settings. The setting rewrites each
# hint line holding a label in place: the label replaced, the line centered again on the box's
# width, then padded at its end to its old length (end_padded_hint_line), so every text
# keeps its length and place and the pointers stay. A label is at most one character longer than
# "LEVEL-3" ("CASTLE-3", "DUNGEON3"; FP-LEVEL-02), which takes a centering pad tile. A line
# without one (its text 23 or 24 characters) has its text wrapped again in the text's length, or,
# with no tile to spare there, at its own new length in the regions' free space, its pointer
# moved with it. PRG0's own texts and the community pool never say "LEVEL-".
HINT_LEVEL_LABEL = re.compile(r"(?<![A-Z0-9])LEVEL-([1-9])(?![0-9])")
HINT_LINE_WIDTH = 24                      # hint_text.LINE_WIDTH: hint lines are centered on it
HINT_MAX_LINES = 3                        # hint_text.MAX_LINES: the text box's lines
# A line's last tile carries its line-break or end bits, and the person text drawer skips the
# padding tile before it reads them (Z_01.asm @WriteChar: `AND #$3F / CMP #$25 / BEQ @WriteChar`):
# a line ending on one runs on into the next line's tiles and past the box's right edge. So the
# padding at a line's end closes with a space, which the drawer shows as a blank and whose bits
# it reads.
HINT_LINE_END_CHARACTER = " "
POINTER_BANK_BIT = 0x80                   # a pointer's high byte in bank 1 ($8000-$BFFF)
# InitMode3_Sub7's `STA LevelNumberTransferBuf+9` (8D 25 68 at 0x1703F): its operand's low byte.
LEVEL_NUMBER_STORE_OPERAND = 0x17040


# FP-ROAR-01's boss-sound label, " -ROAR-  " in -LIFE-'s place while a dungeon room's boss sound
# plays: its four letters are a player setting (testers' request). The word, a listed or custom
# one of exactly four of the font's characters, or Random: a listed word drawn from the seed
# number alone, on a stream of its own (a hash of the number), so the same seed shows the same
# word and nothing else moves. Player settings apply to the finished ROM, so Random reads the
# number from the title screen's seed row (FP-TITLE-01).
DEFAULT_BOSS_SOUND_WORD = "ROAR"
RANDOM_BOSS_SOUND_WORD = "RANDOM"
BOSS_SOUND_WORDS = (
    "RAWR", "MEOW", "WOOF", "AWOO", "OINK", "WEEF", "HONK", "AAAA", "GOAL", "OHAI", "WAAH", "HOWL",
    "HISS", "PURR", "BARK", "HOOT", "BAAA", "GRRR", "BONK", "EEEK", "OOPS", "YAAY",
)
BOSS_SOUND_WORD_LENGTH = 4
BOSS_SOUND_WORD_CHARACTERS = LEVEL_WORD_CHARACTERS          # the same font
BOSS_SOUND_WORD_ADDRESS = SYMBOLS["ZORA_B5_BossSoundWord"]  # fp-roar-01's second label record
BOSS_SOUND_WORD_STREAM = b"zora boss-sound word:"


class PlayerSettingError(ValueError):
    """A player setting outside its choices."""


class SelectSwap(Enum):
    """FP-HOT-01."""
    OFF = "off"                  # PRG0: Select pauses
    SWAP_ONLY = "swap_only"
    TOGGLE = "toggle"


class LowHealthBeep(Enum):
    """FP-BEEP-01; half speed is tetraly/zora#3 (asm/settings/half-speed-beep/), quarter speed
    the same routine with a longer wait (asm/settings/quarter-speed-beep/)."""
    REMOVED = "removed"
    KEPT = "kept"                # PRG0
    HALF_SPEED = "half_speed"    # kept, playing half as often
    QUARTER_SPEED = "quarter_speed"  # kept, playing a quarter as often
    RANDOM = "random"            # removed or kept, with equal chance


class LinkSprite(Enum):
    """FP-LINK-02: PRG0's Link, the sprite set (a built-in one or the player's), or Random: one of
    PRG0's Link, the built-in sets and the player's set if there is one, with equal chance."""
    LINK = "link"
    SET = "set"
    RANDOM = "random"


class CharacterColors(Enum):
    """Playable character's colors: a sprite set's own (its recommendedColors: colors 2 and 3, and
    its tunic colors when its color 1 is art), unless the player picks their own. Without a set, or
    with a set that has none, both are the player's."""
    SET = "set"
    MINE = "mine"


class DeathWarp(Enum):
    """FP-RESET-01: the combination that ends the game from the item screen."""
    CONTROLLER2_UP_A = "controller2_up_a"          # PRG0
    CONTROLLER1_UP_A = "controller1_up_a"
    CONTROLLER1_UP_SELECT = "controller1_up_select"


class Music(Enum):
    """FP-SET-04 (Off, and On, the page's Vanilla), and randomized music (docs/design/music-settings.md
    section 3): songs drawn from Quantam's standard library or the player's own libraries, with lozft
    (zora.rom.music, after the player settings). The ROM's own music patch sees only on or off."""
    ON = "on"
    OFF = "off"
    RANDOM_STANDARD = "random-standard"
    RANDOM_LOCAL = "random-local"


RANDOM_MUSIC = frozenset({Music.RANDOM_STANDARD, Music.RANDOM_LOCAL})


@dataclass(frozen=True)
class PlayerSettings:
    """The seven settings the MVP offers (FL-SUP-05), the level label's word (FP-LEVEL-01) and
    the boss-sound label's word (FP-ROAR-01), and testers' requests, at their defaults. The
    statistics screen (FP-STATS-01) is no longer a setting: every ROM has it (write_player_settings)."""
    select_swap: SelectSwap = SelectSwap.TOGGLE
    low_health_beep: LowHealthBeep = LowHealthBeep.REMOVED
    death_warp: DeathWarp = DeathWarp.CONTROLLER1_UP_A
    reduce_flashing: bool = False
    # green tunic (no ring), blue ring, red ring: PRG0's
    tunic_colors: tuple[int, int, int] = (0x29, 0x32, 0x16)
    heart_color: int = 0x16                        # PRG0's
    music: Music = Music.ON
    level_word: str = DEFAULT_LEVEL_WORD            # FP-LEVEL-01: a word or RANDOM_LEVEL_WORD
    boss_sound_word: str = DEFAULT_BOSS_SOUND_WORD  # FP-ROAR-01's label: a word or RANDOM
    link_sprite: LinkSprite = LinkSprite.LINK       # FP-LINK-02
    # Link's colors 2 and 3 (link_other_colors): the game's by default, which writes nothing
    link_colors: tuple[int, int] = LINK_FIXED_COLORS
    # Whose colors the playable character gets (shown_link_colors): a set's own by default
    character_colors: CharacterColors = CharacterColors.SET
    sprite_set: LinkSpriteSet | None = None         # the set chosen (built-in or the player's); Random adds it
    # A person set's swap (link_art.ArtSet.swaps): the person also drawn as Link. Off by default, and
    # Random never turns it on.
    link_sprite_swap: bool = False
    # With a random Music value (docs/design/music-settings.md section 3; zora.rom.music after the
    # player settings): only songs marked safe for streaming. Not offered to Archipelago (its Music
    # choices are PAGE_CHOICES' on and off).
    music_streaming_safe_only: bool = True
    # Look and feel's Graphics theme (Halloween Mode, owner, 2026-10-29; graphics_theme.py): its tiles go
    # in before generation, so it applies only when a ROM is generated (apply_player_settings refuses it).
    # Never drawn by Random.
    graphics_theme: GraphicsTheme = GraphicsTheme.OFF
    # The crop guide on the file-select screen (asm/crop-guide/): on by default, as every ROM had it before
    # it was a setting (2026-11-17). Last, so the fields' order before it stays.
    crop_guide: bool = True

    @property
    def randomize_music(self) -> bool:
        """Music is a random value: the statistics screen's music build, then lozft and the songs."""
        return self.music in RANDOM_MUSIC

    @property
    def has_random_choice(self) -> bool:
        """A Random choice that resolved_player_settings resolves (the boss-sound label's resolves
        on its own, boss_sound_word)."""
        return (self.low_health_beep is LowHealthBeep.RANDOM or RANDOM_COLOR in self.tunic_colors
                or self.heart_color == RANDOM_COLOR or self.level_word == RANDOM_LEVEL_WORD
                or self.link_sprite is LinkSprite.RANDOM)

    def __post_init__(self) -> None:
        check_level_word(self.level_word)
        check_boss_sound_word(self.boss_sound_word)
        if len(self.tunic_colors) != TUNIC_SLOTS:
            raise PlayerSettingError(f"tunic colors: three values, not {len(self.tunic_colors)}")
        for name, value in (("green tunic", self.tunic_colors[0]), ("blue ring", self.tunic_colors[1]),
                            ("red ring", self.tunic_colors[2]), ("heart color", self.heart_color)):
            check_palette_value(name, value)
        if len(self.link_colors) != len(LINK_FIXED_COLORS):
            raise PlayerSettingError(f"Link's other colors: two values, not {len(self.link_colors)}")
        for number, value in enumerate(self.link_colors, start=2):
            check_palette_value(f"Link's color {number}", value, random_allowed=False)
        if self.sprite_set is not None and not isinstance(self.sprite_set, LinkSpriteSet):
            raise PlayerSettingError("Link sprite: the set offered is not a sprite set")
        if self.link_sprite is LinkSprite.SET and self.sprite_set is None:
            raise PlayerSettingError(f"Link sprite: {self.link_sprite.value} needs a sprite set; none is loaded")
        if self.link_sprite_swap and not (self.link_sprite is LinkSprite.RANDOM or has_swap(self.sprite_set)):
            raise PlayerSettingError("Link sprite: the swap needs a set of a person who can also be drawn as Link")


def check_palette_value(name: str, value: int, random_allowed: bool = True) -> None:
    """FP-SET-02 and FP-SET-03: $00-$3F, except $0D, or (random_allowed) RANDOM_COLOR."""
    if random_allowed and value == RANDOM_COLOR and isinstance(value, int):
        return
    if not isinstance(value, int) or not 0 <= value < PALETTE_SIZE:
        raise PlayerSettingError(f"{name}: {value!r} is not an NES palette value ($00-$3F)")
    if value == BLACKER_THAN_BLACK:
        raise PlayerSettingError(f"{name}: $0D is not allowed (blacker than black)")


def normalized_level_word(text: str) -> str:
    """The word as the player typed it, in the label's form: capitals, no outer spaces."""
    return text.strip().upper()


def level_word_problem(word: str) -> str | None:
    """Why `word` (normalized) cannot be the level label's word, or None. The page applies the
    same rule (web/zora-web.js levelWordProblem, from metadata.levelWord). RANDOM_LEVEL_WORD is
    the Random choice."""
    if word == RANDOM_LEVEL_WORD:
        return None
    if not word:
        return "type a word"
    if len(word) > LEVEL_WORD_MAX_LENGTH:
        return f"at most {LEVEL_WORD_MAX_LENGTH} characters"
    unknown = sorted({char for char in word if char not in LEVEL_WORD_CHARACTERS})
    if unknown:
        return f"the game's font has no {' '.join(unknown)}"
    return None


def check_level_word(word: object) -> None:
    if not isinstance(word, str) or (word != normalized_level_word(word) and word != RANDOM_LEVEL_WORD):
        raise PlayerSettingError(f"level word: {word!r} is not in capitals without outer spaces")
    if (problem := level_word_problem(word)) is not None:
        raise PlayerSettingError(f"level word {word!r}: {problem}")


def boss_sound_word_problem(word: str) -> str | None:
    """Why `word` (normalized) cannot be the boss-sound label's word, or None. RANDOM is the
    Random choice. The page applies the same rule (web/zora-web.js bossSoundWordProblem)."""
    if word == RANDOM_BOSS_SOUND_WORD:
        return None
    if len(word) != BOSS_SOUND_WORD_LENGTH:
        return f"exactly {BOSS_SOUND_WORD_LENGTH} characters"
    unknown = sorted({char for char in word if char not in BOSS_SOUND_WORD_CHARACTERS})
    if unknown:
        return f"the game's font has no {' '.join(unknown)}"
    return None


def normalized_boss_sound_word(text: str) -> str:
    """The word as the player typed it: capitals, no outer spaces (a space inside counts)."""
    return text.strip().upper()


def check_boss_sound_word(word: object) -> None:
    if not isinstance(word, str) or word != normalized_boss_sound_word(word):
        raise PlayerSettingError(f"boss-sound word: {word!r} is not in capitals without outer spaces")
    if (problem := boss_sound_word_problem(word)) is not None:
        raise PlayerSettingError(f"boss-sound word {word!r}: {problem}")


def random_boss_sound_word(seed: int) -> str:
    """Random's word for a seed number: a listed word, by a hash of the number alone."""
    digest = hashlib.sha256(BOSS_SOUND_WORD_STREAM + str(seed).encode()).digest()
    return BOSS_SOUND_WORDS[int.from_bytes(digest[:8], "big") % len(BOSS_SOUND_WORDS)]


# Each Random choice's stream: a hash of its own label and the seed number alone (FP-SET-01's rule
# for Random choices: fixed by the seed, never one of generation's draws)
BEEP_STREAM = b"zora low-health beep:"
TUNIC_STREAM = b"zora tunic color %d:"          # the slot (0-2)
HEART_STREAM = b"zora heart color:"
LEVEL_WORD_STREAM = b"zora level word:"
LINK_SPRITE_STREAM = b"zora link sprite:"


def random_index(stream: bytes, seed: int, count: int) -> int:
    """One draw of 0 to count - 1 for a seed number on a stream: the first 8 bytes of a SHA-256 of
    the stream's label and the number, modulo the count."""
    digest = hashlib.sha256(stream + str(seed).encode()).digest()
    return int.from_bytes(digest[:8], "big") % count


def random_tunic_colors(colors: tuple[int, int, int], seed: int) -> tuple[int, int, int]:
    """FP-SET-02's Random: in slot order, each Random slot one of TUNIC_RANDOM_COLORS but the values
    of the slots before it, fixed or drawn."""
    chosen: list[int] = []
    for slot, color in enumerate(colors):
        allowed = [value for value in TUNIC_RANDOM_COLORS if value not in chosen]
        chosen.append(allowed[random_index(TUNIC_STREAM % slot, seed, len(allowed))] if color == RANDOM_COLOR
                      else color)
    return chosen[0], chosen[1], chosen[2]


def resolved_player_settings(settings: PlayerSettings, seed: int) -> PlayerSettings:
    """The settings with each Random choice resolved for a seed number (the boss-sound label's
    Random excepted: boss_sound_word resolves it, as before these)."""
    beep = settings.low_health_beep
    if beep is LowHealthBeep.RANDOM:
        beep = (LowHealthBeep.REMOVED, LowHealthBeep.KEPT)[random_index(BEEP_STREAM, seed, 2)]
    heart = settings.heart_color
    if heart == RANDOM_COLOR:
        heart = HEART_RANDOM_COLORS[random_index(HEART_STREAM, seed, len(HEART_RANDOM_COLORS))]
    word = settings.level_word
    if word == RANDOM_LEVEL_WORD:
        word = LEVEL_WORD_CHOICES[random_index(LEVEL_WORD_STREAM, seed, len(LEVEL_WORD_CHOICES))]
    sprite, sprite_set = settings.link_sprite, settings.sprite_set
    if sprite is LinkSprite.RANDOM:
        sprite_set = random_sprite_set(sprite_set, seed)
        sprite = LinkSprite.LINK if sprite_set is None else LinkSprite.SET
        swap = False                                   # Random never swaps
    else:
        swap = settings.link_sprite_swap
    return replace(settings, low_health_beep=beep, tunic_colors=random_tunic_colors(settings.tunic_colors, seed),
                   heart_color=heart, level_word=word, link_sprite=sprite, sprite_set=sprite_set,
                   link_sprite_swap=swap)


def random_sprite_set(players_set: LinkSpriteSet | None, seed: int) -> LinkSpriteSet | None:
    """FP-LINK-02's Random: PRG0's Link (None), each built-in set (the 640-byte sets, then the
    built-in-art ones, link_art.offered_sprite_sets), then the player's set if one is loaded (and not
    a built-in one), with equal chance."""
    sets = list(offered_sprite_sets().values())
    if players_set is not None and players_set not in sets:
        sets.append(players_set)
    choices: list[LinkSpriteSet | None] = [None, *sets]
    return choices[random_index(LINK_SPRITE_STREAM, seed, len(choices))]


def title_seed_number(rom: bytes | bytearray) -> int:
    """The seed number the title screen shows (FP-TITLE-01: SEED, then the number right-aligned).
    The row is 24 tiles and shows at most 19 digits, a 20-digit seed's first 19 (since 2026-10-17;
    before, its 20 digits touched the label: SEED14089154938208861744, which this still reads). So
    Random's word for a seed of 10^19 or more is the shown number's. Read in PRG0's layout (a ROM
    made from PRG1 has the row 139 bytes on; revision.layout_of)."""
    seed_row = TITLE_SEED_ROW_ADDRESS
    if layout_of(bytes(rom[:TITLE_SEED_ROW_ADDRESS + TITLE_ROW_LENGTH + 0x100])) is Revision.PRG1:
        seed_row = prg1_offset(TITLE_SEED_ROW_ADDRESS)
    row = "".join(BYTE_TO_CHAR.get(tile, "?") for tile in rom[seed_row:
                                                                 seed_row + TITLE_ROW_LENGTH])
    label, number = row[:len(TITLE_SEED_LABEL)], row[len(TITLE_SEED_LABEL):].strip()
    if label != TITLE_SEED_LABEL or not number.isdigit():
        raise PlayerSettingError("a Random player setting: this ROM's title screen shows no seed number")
    return int(number)


def level_label(word: str) -> str:
    """How the status bar shows level 1's label with this word."""
    return f"{word}{'-' if len(word) <= LEVEL_WORD_DASH_MAX_LENGTH else ''}1"


def level_label_is_long(word: str) -> bool:
    """FP-LEVEL-02: does the label text (the word, and the dash for a word of up to 6
    characters) take 7 tiles, so the number makes 8 and PRG0's record cannot hold it?"""
    return len(level_label(word)) - 1 > SHORT_LABEL_TEXT_MAX_LENGTH


# The spec's defaults: what a finished ROM gets when the player chooses nothing.
DEFAULT_PLAYER_SETTINGS = PlayerSettings()


def apply_player_settings(rom: bytes, settings: PlayerSettings, coop: bool = False) -> bytes:
    """A finished ROM with the player settings written; nothing else changes. A ROM made from
    PRG1 is written in PRG0's layout and moved back (revision.layout_of). coop: as in
    write_player_settings. A graphics theme is refused: its tiles go in before generation
    (graphics_theme.themed_player_rom), so it applies only when a ROM is generated with it."""
    if settings.graphics_theme is not GraphicsTheme.OFF:
        raise PlayerSettingError(f"Graphics theme {settings.graphics_theme.value}: it applies only when the ROM "
                                 "is generated with it, not to a finished ROM")
    if layout_of(rom) is Revision.PRG1:
        image = moved_to_prg0_layout(rom)
        return back_to_revision(rom, Revision.PRG1, image, write_player_settings(image, settings, coop))
    return write_player_settings(rom, settings, coop)


def write_player_settings(rom: bytes, settings: PlayerSettings, coop: bool = False) -> bytes:
    """apply_player_settings on an image in PRG0's layout (the final steps' image), with the
    statistics screen, which every ROM has (owner, 2026-10-17; it was a setting, off by default,
    up to 2.0 beta 6).

    coop: the hook for the future co-op mode, which nothing sets yet. z1rr-coop's patch uses the
    statistics screen's SRAM page ($7F00-$7FFF; docs/rom-map.md "Reserved for z1rr-coop"), so a
    co-op ROM leaves the screen out (statistics_screen with on=False: the ROM without it)."""
    out = bytearray(rom)
    if settings.has_random_choice:
        settings = resolved_player_settings(settings, title_seed_number(out))
    select_swap(out, settings.select_swap)
    low_health_beep(out, settings.low_health_beep)
    death_warp(out, settings.death_warp)
    reduce_flashing(out, settings.reduce_flashing)
    crop_guide(out, settings.crop_guide)
    tunics, others = shown_link_colors(settings)
    tunic_colors(out, tunics)
    link_other_colors(out, others)
    heart_color(out, settings.heart_color)
    music(out, settings.music)
    level_word(out, settings.level_word)
    boss_sound_word(out, settings.boss_sound_word)
    link_sprite(out, settings.link_sprite, settings.sprite_set)
    link_sprite_swap(out, settings.sprite_set, settings.link_sprite_swap)
    statistics_screen(out, on=not coop, for_music=settings.randomize_music)
    theme_after_generation(out, settings.graphics_theme)
    return bytes(out)


def _write(rom: bytearray, runs: tuple[tuple[int, Piece], ...]) -> None:
    for offset, piece in runs:
        run = piece_bytes(piece)
        rom[offset:offset + len(run)] = run


def _hot_key_extent(site: int) -> int:
    """How many bytes FP-HOT-01 writes from `site` on, without a gap."""
    lengths = {offset: piece_length(piece) for offset, piece in PATCHES[HOT_KEY_PATCH]}
    end = site
    while end in lengths:
        end += lengths[end]
    return end - site


def select_swap_off_runs() -> tuple[tuple[int, bytes], ...]:
    """PRG0's bytes at FP-HOT-01's running sites, read from the player's ROM."""
    return tuple((site, original_bytes(site, _hot_key_extent(site))) for site in SELECT_SWAP_OFF_SITES)


def select_swap(rom: bytearray, choice: SelectSwap) -> None:
    """FP-HOT-01: off (PRG0), swap-only or toggle."""
    if choice is SelectSwap.OFF:
        _write(rom, select_swap_off_runs())
    else:
        _write(rom, SETTINGS["select_swap"][choice.value])


def low_health_beep(rom: bytearray, choice: LowHealthBeep) -> None:
    """FP-BEEP-01: the tone request's operand, and half or quarter speed's gate in the sound engine
    (PRG0's bytes for removed and kept). Hidden Health (FP-HIDE-01), written later, clears the operand
    alone: with nothing requesting the beep, the gate never runs."""
    rom[LOW_HEALTH_BEEP_OPERAND_ADDRESS] = BEEP_REMOVED if choice is LowHealthBeep.REMOVED else BEEP_KEPT
    _write(rom, SETTINGS["low_health_beep"][choice.value])


def death_warp(rom: bytearray, choice: DeathWarp) -> None:
    """FP-RESET-01: the death-warp combination."""
    _write(rom, SETTINGS["death_warp"][choice.value])


def reduce_flashing(rom: bytearray, on: bool) -> None:
    """FP-FIX-02's reduce-flashing setting: the four flashes."""
    _write(rom, SETTINGS["reduce_flashing"]["on" if on else "off"])


def shown_link_colors(settings: PlayerSettings) -> tuple[tuple[int, int, int], tuple[int, int]]:
    """The tunic colors and Link's colors 2 and 3 the ROM gets (Random resolved): the player's, or
    under The set's own (CharacterColors.SET) a chosen set's recommended colors: colors 2 and 3, and
    the tunic colors too when the set's color 1 is art rather than clothing (all three ring states,
    as the set gives them)."""
    chosen = settings.sprite_set if settings.link_sprite is LinkSprite.SET else None
    recommended = chosen.recommended if chosen is not None else None
    if settings.character_colors is CharacterColors.MINE or recommended is None:
        return settings.tunic_colors, settings.link_colors
    return (recommended.tunics if recommended.color_one_is_art else settings.tunic_colors), recommended.other


def own_colors_picked(tunics: object, others: object) -> bool:
    """Whether a player's Link colors differ from the defaults: settings that name no CharacterColors
    (a page saved before it, a command line without it) then mean My own."""
    defaults = PlayerSettings()
    return tunics != defaults.tunic_colors or others != defaults.link_colors


def tunic_colors(rom: bytearray, colors: tuple[int, int, int]) -> None:
    """FP-SET-02: each slot's value in both copies; with a color that hides the map marker in
    any slot, the marker in Link's skin color (owner ruling, docs/reports/minimap-marker.md)."""
    for copy in (TUNIC_FILE_SELECT_COPY, TUNIC_PICKUP_COPY):
        rom[copy:copy + len(colors)] = bytes(colors)
    if hides_the_map_marker(colors):
        rom[MARKER_DOT_LOW_PLANE:MARKER_DOT_LOW_PLANE + MARKER_DOT_ROWS] = SKIN_DOT_LOW_PLANE
        rom[MARKER_DOT_HIGH_PLANE:MARKER_DOT_HIGH_PLANE + MARKER_DOT_ROWS] = SKIN_DOT_HIGH_PLANE


def link_palette_color_offsets(number: int) -> list[int]:
    """Every byte the game loads Link's color 2 or 3 (number) from: the ten level palettes, the title
    story's, and the file-select screen's, once per save slot."""
    in_record = LINK_COLOR_2_IN_RECORD + number - 2
    records = [LEVEL_INFO_ADDRESS + level_information * LEVEL_INFO_SIZE
               for level_information in range(LEVEL_INFORMATIONS)]
    return ([record + in_record for record in [*records, STORY_PALETTE_RECORD]]
            + [MENU_PALETTE_RECORD + in_record + slot * SPRITE_PALETTE_SIZE for slot in range(MENU_SAVE_SLOTS)])


def link_other_colors(rom: bytearray, colors: tuple[int, int]) -> None:
    """Link's colors 2 and 3: each one changed from the game's written everywhere the game loads it
    (link_palette_color_offsets), level 3's lighter skin and the file select's darker color 3
    included; one left at the game's writes nothing, so those keep their own."""
    for number, (color, game) in enumerate(zip(colors, LINK_FIXED_COLORS, strict=True), start=2):
        if color != game:
            for offset in link_palette_color_offsets(number):
                rom[offset] = color


def hides_the_map_marker(colors: tuple[int, int, int]) -> bool:
    """Whether any ring state's tunic color would hide the marker drawn in it."""
    return any(color in MARKER_HIDING_COLORS for color in colors)


def heart_color(rom: bytearray, color: int) -> None:
    """FP-SET-03: all ten level informations' heart color."""
    for level_information in range(LEVEL_INFORMATIONS):
        rom[LEVEL_INFO_ADDRESS + level_information * LEVEL_INFO_SIZE + HEART_COLOR_OFFSET] = color


def music(rom: bytearray, choice: Music) -> None:
    """FP-SET-04: on, or the three area songs never start (a random value is on: lozft and its songs
    come after the player settings)."""
    _write(rom, SETTINGS["music"][Music.OFF.value if choice is Music.OFF else Music.ON.value])


def check_music_allowed(settings: PlayerSettings, disable_custom_music: bool) -> None:
    """Disable Custom Music (the ZORA flag; docs/design/music-settings.md section 7): Music Off or
    Vanilla only."""
    if disable_custom_music and settings.randomize_music:
        raise PlayerSettingError("Disable Custom Music is on (a race setting): Music can be Off or Vanilla only")


def level_word(rom: bytearray, word: str) -> None:
    """FP-LEVEL-01: the label's word. FP-LEVEL-02's choice comes first: the 8-tile patch for a
    long label, else PRG0's code and free space (what ZORA's output holds; it restores the number
    store's operand, so the short record's operand is written after it). The default then writes
    nothing more (PRG0's word, and the dash generation wrote); another word rewrites the hints'
    level labels and its record: FP-LEVEL-02's, or PRG0's record and the number store's operand."""
    long = level_label_is_long(word)
    _write(rom, SETTINGS["level_label"]["long" if long else "short"])
    if word == DEFAULT_LEVEL_WORD:
        return
    level_word_in_hints(rom, word)
    level_word_in_refusal_text(rom, word)
    tiles = [CHAR_TO_BYTE[char] for char in word]
    if len(word) <= LEVEL_WORD_DASH_MAX_LENGTH:
        tiles.append(FP_LEVEL_DASH_TILE)
    tiles.append(LEVEL_NUMBER_PLACEHOLDER)
    record = bytes([*LEVEL_RECORD_PPU_ADDRESS, len(tiles), *tiles, TRANSFER_END])
    if long:
        # The patch's routine stores the number itself; 0x17040 is now its JMP's operand.
        rom[LEVEL_LABEL_RECORD:LEVEL_LABEL_RECORD + LEVEL_LABEL_RECORD_SIZE] = record.ljust(
            LEVEL_LABEL_RECORD_SIZE, bytes([TRANSFER_END]))
        return
    rom[LEVEL_RECORD:LEVEL_RECORD + LEVEL_RECORD_SIZE] = record.ljust(LEVEL_RECORD_SIZE, bytes([TRANSFER_END]))
    number_offset = LEVEL_RECORD_HEADER + len(tiles) - 1
    rom[LEVEL_NUMBER_STORE_OPERAND] = (LEVEL_RECORD_RAM + number_offset) & 0xFF


def boss_sound_word(rom: bytearray, word: str) -> None:
    """FP-ROAR-01's label word: ROAR, fp-roar-01's own, writes nothing; Random draws a listed word
    for the title screen's seed number."""
    if word == RANDOM_BOSS_SOUND_WORD:
        word = random_boss_sound_word(title_seed_number(rom))
    if word == DEFAULT_BOSS_SOUND_WORD:
        return
    rom[BOSS_SOUND_WORD_ADDRESS:BOSS_SOUND_WORD_ADDRESS + BOSS_SOUND_WORD_LENGTH] = bytes(
        CHAR_TO_BYTE[char] for char in word)


def link_sprite(rom: bytearray, choice: LinkSprite, sprite_set: LinkSpriteSet | None) -> None:
    """FP-LINK-02: PRG0's Link writes nothing; the set writes its 640 bytes over Link's six groups
    (a built-in-art set's assembled from the player's ROM, link_art.art_tiles). Random is resolved
    before (resolved_player_settings)."""
    assert choice is not LinkSprite.RANDOM, "resolve Random first"
    if choice is LinkSprite.SET:
        assert sprite_set is not None
        write_link_tiles(rom, sprite_set_tiles(sprite_set))


def link_sprite_swap(rom: bytearray, sprite_set: LinkSpriteSet | None, swap: bool) -> None:
    """The swap: a person set also redraws the person as the original Link (link_art.swap_writes), in
    the person's own halves only (link_art.SWAP_TARGETS). PlayerSettings refuses it without a set that
    has one, and Random never swaps."""
    if swap:
        assert isinstance(sprite_set, ArtSet)
        for offset, data in swap_writes(sprite_set):
            rom[offset:offset + len(data)] = data


def statistics_screen(rom: bytearray, on: bool, for_music: bool = False) -> None:
    """FP-STATS-01: the end-of-game statistics screen (asm/fp-stats-01/). Off writes the bytes the
    ROM has without it (free space and the game's own instructions). for_music: StatsTick at bank 0
    $B000, clear of lozft's song table, for randomized music (asm/fp-stats-01-music/)."""
    _write(rom, SETTINGS["statistics_screen"]["off" if not on else "music" if for_music else "on"])
    if on:
        numbers = shown_level_numbers(rom)
        rom[STATS_LEVEL_NUMBERS:STATS_LEVEL_NUMBERS + len(numbers)] = numbers
        order = levels_in_shown_order(numbers)
        rom[STATS_LEVEL_ORDER:STATS_LEVEL_ORDER + len(order)] = order


def shown_level_numbers(rom: bytes | bytearray) -> bytes:
    """Levels 1-9's number tiles as the status bar shows them (LevelInfo_LevelNumber): a second-quest
    or mixed seed's level information in slot 4 may show 5, and Hide dungeon numbers shows "?"."""
    return bytes(rom[LEVEL_INFO_ADDRESS + level * LEVEL_INFO_SIZE + LEVEL_NUMBER_OFFSET] for level in STATS_LEVELS)


def levels_in_shown_order(numbers: bytes) -> bytes:
    """The levels' indexes (0-8) by their shown numbers; a level whose number is hidden keeps its
    own place (its index + 1), so with every number hidden the order is the levels' own."""
    def place(index: int) -> int:
        return numbers[index] if numbers[index] in DIGIT_TILES else index + 1
    order: list[int] = sorted(range(len(numbers)), key=place)
    return bytes(order)


def relabel_hint_line(line: str, word: str, dash: bool = True) -> str | None:
    """One hint line (its characters, centering pad included) with each level label in `word`'s
    form (dash False: without the dash), centered again and padded at its end to the line's old
    length; None when it no longer fits that length."""
    original = line.lstrip(TEXT_PAD_CHARACTER)
    text = HINT_LEVEL_LABEL.sub(lambda label: hint_label(word, label.group(1), dash), original)
    if text == original:
        return line
    if len(text) > len(line):
        return None
    pad = min((HINT_LINE_WIDTH - len(text)) // 2, len(line) - len(text))
    return end_padded_hint_line(TEXT_PAD_CHARACTER * pad + text, len(line))


def end_padded_hint_line(line: str, length: int) -> str:
    """A hint line padded at its end to `length`: padding tiles, the last one a space, so the
    line's last tile is never one the drawer skips with its bits (HINT_LINE_END_CHARACTER)."""
    if len(line) >= length:
        return line
    return line.ljust(length - 1, TEXT_PAD_CHARACTER) + HINT_LINE_END_CHARACTER


def hint_label(word: str, number: str, dash: bool = True) -> str:
    """A level's label in a hint: as the status bar shows it, or (dash False) without the dash."""
    return f"{word}{'-' if dash and len(word) <= LEVEL_WORD_DASH_MAX_LENGTH else ''}{number}"


def rewrapped_hint_lines(lines: list[str], word: str, length: int | None) -> list[str] | None:
    """A hint whose relabeled line no longer fits its own length (an 8-character label in a line
    of 23 or 24 characters, FP-LEVEL-02): its words with the word's labels wrapped again on the
    box's width. With `length`, into at most as many lines, each centered as far as that length
    allows and the spare length padding the lines' ends, the lines adding up to `length`; None when
    the words need more lines or more room. Without it, into at most the box's lines, centered."""
    words = [HINT_LEVEL_LABEL.sub(lambda label: hint_label(word, label.group(1)), text_word)
             for text_word in " ".join(line.strip(TEXT_PAD_CHARACTER) for line in lines).split(" ")]
    texts = [""]
    for text_word in words:                 # a label is one word, even when `word` holds a space
        joined = f"{texts[-1]} {text_word}" if texts[-1] else text_word
        if len(joined) <= HINT_LINE_WIDTH:
            texts[-1] = joined
        else:
            texts.append(text_word)
    most_lines = len(lines) if length is not None else HINT_MAX_LINES
    if len(texts) > most_lines or any(len(text) > HINT_LINE_WIDTH for text in texts):
        return None
    if length is None:
        return [TEXT_PAD_CHARACTER * ((HINT_LINE_WIDTH - len(text)) // 2) + text for text in texts]
    spare = length - sum(len(text) for text in texts)
    if spare < 0:
        return None
    rewrapped = []
    for text in texts:
        pad = min((HINT_LINE_WIDTH - len(text)) // 2, spare)
        spare -= pad
        rewrapped.append(TEXT_PAD_CHARACTER * pad + text)
    for index, line in enumerate(rewrapped):
        extra = min(HINT_LINE_WIDTH - len(line), spare)
        spare -= extra
        rewrapped[index] = end_padded_hint_line(line, len(line) + extra)
    return rewrapped if spare == 0 else None


def relabel_hint_text(body: bytes, word: str) -> bytes:
    """An encoded hint text (lines whose last byte carries the line or end bits) with its level
    labels in `word`'s form. Each line is relabeled in place, keeping its bits on its last byte.
    When a line has no room for a longer label (FP-LEVEL-02's 8 characters), the whole text is
    wrapped again in its own length (rewrapped_hint_lines); failing that (about 1 template in 20
    has no spare tile), at the length its centered lines take, longer than `body`: the caller
    moves it (level_word_in_hints)."""
    spans: list[tuple[int, int]] = []
    start = 0
    for end, byte in enumerate(body):
        if not byte & QUOTE_END_BITS:
            continue
        spans.append((start, end + 1))
        if byte & QUOTE_END_BITS == QUOTE_END_BITS:
            break
        start = end + 1
    lines = ["".join(BYTE_TO_CHAR.get(tile & QUOTE_CHAR_MASK, "?") for tile in body[first:last])
             for first, last in spans]
    relabeled = [relabel_hint_line(line, word) for line in lines]
    if None in relabeled:
        rewrapped = rewrapped_hint_lines(lines, word, len(body)) or rewrapped_hint_lines(lines, word, None)
        assert rewrapped is not None, (lines, word)
        return encoded_hint_lines(rewrapped)
    out = bytearray(body)
    for (first, last), line, new in zip(spans, lines, relabeled, strict=True):
        if new is not None and new != line:
            out[first:last] = bytes(closed_line([CHAR_TO_BYTE[char] for char in new]))
            out[last - 1] |= body[last - 1] & QUOTE_END_BITS
    return bytes(out)


def encoded_hint_lines(lines: list[str]) -> bytes:
    """Lines as an encoded hint text (hint_text.encode_text's bits: line 1's end, line 2's end,
    the text's end)."""
    out = bytearray()
    for index, line in enumerate(lines):
        out += bytes(closed_line([CHAR_TO_BYTE[char] for char in line]))
        last = index == len(lines) - 1
        out[-1] |= QUOTE_END_BITS if last else QUOTE_LINE1_BIT if index == 0 else QUOTE_LINE2_BIT
    return bytes(out)


def hint_pointer_count(rom: bytes | bytearray) -> int:
    """45 pointers with Consternation's hint text (their high bytes all in bank 1), else PRG0's 38."""
    extra = range(NUM_QUOTES, CONSTERNATION_HINT_SLOTS)
    return CONSTERNATION_HINT_SLOTS if all(rom[QUOTE_DATA_ADDRESS + 2 * slot + 1] & POINTER_BANK_BIT
                                           for slot in extra) else NUM_QUOTES


def hint_text_offset(rom: bytes | bytearray, slot: int) -> int:
    pointer = rom[QUOTE_DATA_ADDRESS + 2 * slot] | rom[QUOTE_DATA_ADDRESS + 2 * slot + 1] << 8
    return EXT_BANK1_ROM_START + pointer - EXT_HINT_CPU_BASE


def hint_text_offsets(rom: bytes | bytearray) -> list[int]:
    """The file offsets of the person and hint texts the pointer table addresses inside the hint
    text regions (hint_pointer_count's pointers)."""
    count = hint_pointer_count(rom)
    regions = hint_text_regions(count)
    return sorted({offset for slot in range(count) if any(start <= (offset := hint_text_offset(rom, slot)) < end
                                                          for start, end in regions)})


def text_body(rom: bytes | bytearray, offset: int) -> bytes:
    """The encoded text at `offset`, through its end byte (or the blank sentinel)."""
    end = offset
    while rom[end] != QUOTE_BLANK and rom[end] & QUOTE_END_BITS != QUOTE_END_BITS:
        end += 1
    return bytes(rom[offset:end + 1])


def level_word_in_hints(rom: bytearray, word: str) -> None:
    """The hints' level labels in `word`'s form, each text rewritten in place; a text that grew
    (relabel_hint_text) goes to the hint text regions' free space after every text, and each
    pointer to it follows (the regions hold about 3,000 bytes, the texts under 2,000)."""
    count = hint_pointer_count(rom)
    offsets = hint_text_offsets(rom)
    bodies = {offset: text_body(rom, offset) for offset in offsets}
    free = [(max([start, *(offset + len(bodies[offset]) for offset in offsets if start <= offset < end)]), end)
            for start, end in hint_text_regions(count)]
    moved: dict[int, int] = {}
    for offset, body in bodies.items():
        relabeled = relabel_hint_text(body, word)
        if len(relabeled) == len(body):
            rom[offset:offset + len(body)] = relabeled
            continue
        region = next(index for index, (start, end) in enumerate(free) if start + len(relabeled) <= end)
        start, end = free[region]
        rom[start:start + len(relabeled)] = relabeled
        moved[offset] = start
        free[region] = (start + len(relabeled), end)
    for slot in range(count):
        if (new := moved.get(hint_text_offset(rom, slot))) is not None:
            pointer = new - EXT_BANK1_ROM_START + EXT_HINT_CPU_BASE
            rom[QUOTE_DATA_ADDRESS + 2 * slot:QUOTE_DATA_ADDRESS + 2 * slot + 2] = pointer.to_bytes(2, "little")


def level_word_in_refusal_text(rom: bytearray, word: str) -> None:
    """Level 9 Entry = Specific Triforces (FP-TRIF-05): the entrance person names the chosen
    levels with the level word (level_9_entrance.chosen_levels_text), in the refusal text's own
    72 bytes, wherever slot 34 points (the normal-hints place under C03 = 0). Only ZORA's own
    text is rewritten: the ROM's mask test gives the levels, and the text there must be that text
    with PRG0's word."""
    levels = chosen_levels(rom)
    if not levels:
        return
    # where slot 34 points: 0x04546, or under normal hints 0x07790 (HT-HINT-05)
    address = hint_text_offset(rom, REFUSAL_SLOT)
    written = encoded_refusal_text(chosen_levels_text(levels))
    if bytes(rom[address:address + len(written)]) != written:
        return
    relabeled = encoded_refusal_text(chosen_levels_text(levels, word))
    rom[address:address + len(relabeled)] = relabeled


def written_offsets(settings_field: str) -> set[int]:
    """Every file offset a setting's function may write, whatever its choice."""
    if settings_field == "select_swap":
        runs = [*select_swap_off_runs(), *(run for runs in SETTINGS["select_swap"].values() for run in runs)]
    elif settings_field == "low_health_beep":
        runs = [run for runs in SETTINGS["low_health_beep"].values() for run in runs]
        return {LOW_HEALTH_BEEP_OPERAND_ADDRESS,
                *(offset + i for offset, run in runs for i in range(piece_length(run)))}
    elif settings_field == "tunic_colors":
        return ({copy + slot for copy in (TUNIC_FILE_SELECT_COPY, TUNIC_PICKUP_COPY) for slot in range(TUNIC_SLOTS)}
                | {plane + row for plane in (MARKER_DOT_LOW_PLANE, MARKER_DOT_HIGH_PLANE)
                   for row in range(MARKER_DOT_ROWS)})
    elif settings_field == "boss_sound_word":
        return set(range(BOSS_SOUND_WORD_ADDRESS, BOSS_SOUND_WORD_ADDRESS + BOSS_SOUND_WORD_LENGTH))
    elif settings_field == "level_word":
        hint_regions = {offset for count in (NUM_QUOTES, CONSTERNATION_HINT_SLOTS)
                        for start, end in hint_text_regions(count) for offset in range(start, end)}
        label_runs = [run for runs in SETTINGS["level_label"].values() for run in runs]
        pointers = range(QUOTE_DATA_ADDRESS, QUOTE_DATA_ADDRESS + 2 * CONSTERNATION_HINT_SLOTS)
        refusal = (*range(REFUSAL_TEXT_ADDRESS, REFUSAL_TEXT_ADDRESS + REFUSAL_TEXT_SIZE),
                   *range(NORMAL_REFUSAL_TEXT_ADDRESS, NORMAL_REFUSAL_TEXT_ADDRESS + REFUSAL_TEXT_SIZE))
        return {*range(LEVEL_RECORD, LEVEL_RECORD + LEVEL_RECORD_SIZE), LEVEL_NUMBER_STORE_OPERAND, *hint_regions,
                *pointers, *refusal,
                *range(LEVEL_LABEL_RECORD, LEVEL_LABEL_RECORD + LEVEL_LABEL_RECORD_SIZE),
                *(offset + i for offset, run in label_runs for i in range(piece_length(run)))}
    elif settings_field == "heart_color":
        return {LEVEL_INFO_ADDRESS + k * LEVEL_INFO_SIZE + HEART_COLOR_OFFSET for k in range(LEVEL_INFORMATIONS)}
    elif settings_field == "link_sprite":
        return link_tile_offsets()
    elif settings_field == "link_sprite_swap":
        return swap_target_offsets()
    elif settings_field == "graphics_theme":
        return {offset for theme in GraphicsTheme for offset in theme_offsets(theme)}
    elif settings_field == "link_colors":
        return {*link_palette_color_offsets(2), *link_palette_color_offsets(3)}
    elif settings_field == "crop_guide":
        runs = list(PATCHES[CROP_GUIDE_PATCH])
    else:
        runs = [run for runs in SETTINGS[settings_field].values() for run in runs]
    return {offset + i for offset, run in runs for i in range(piece_length(run))}


SETTING_CHOICES: dict[str, type[Enum]] = {"select_swap": SelectSwap, "low_health_beep": LowHealthBeep,
                                          "death_warp": DeathWarp, "music": Music, "link_sprite": LinkSprite,
                                          "character_colors": CharacterColors, "graphics_theme": GraphicsTheme}
RANDOM_WORD = "random"                  # a color's or the level word's Random on the command line
def crop_guide(rom: bytearray, on: bool) -> None:
    """The crop guide's squares on the file-select screen: on writes its patch (hook and routine), off puts
    PRG0's bytes back at the hook (CROP_GUIDE_PATCH)."""
    pieces = PATCHES[CROP_GUIDE_PATCH]
    if on:
        _write(rom, pieces)
    else:
        hook_offset, hook = pieces[0]
        _write(rom, ((hook_offset, original_bytes(hook_offset, piece_length(hook))),))


SWITCH_WORDS = {"off": False, "on": True}
# Settings that are gone, by their command-line, YAML and page names: still accepted, with any value,
# and ignored, so what named them before still reads (the statistics screen, always on since
# 2026-10-17; Archipelago's "Other players' items look like", retired by docs/design/archipelago-items.md
# piece 5: another player's item always shows the logo, colored by its class).
RETIRED_SETTINGS = frozenset({"statistics_screen", "foreign_item_look"})
RETIRED_PAGE_SETTINGS = frozenset({"statisticsScreen", "foreignItemLook"})


def parse_player_settings(pairs: list[str]) -> PlayerSettings:
    """Command-line settings, each `name=value` with PlayerSettings' field names: a choice by
    its value (music=off, music=random-standard, low_health_beep=random), reduce_flashing=on, crop_guide=off,
    music_streaming_safe_only=off, heart_color=0x21 or heart_color=random,
    tunic_colors=0x29,random,0x16, link_colors=0x36,0x0F (Link's colors 2 and 3), character_colors=set or
    mine (without it, tunic or Link colors other than the defaults mean mine), level_word=PALACE (any
    case) or level_word=random (Random; the word RANDOM is the page's), boss_sound_word=MEOW or
    boss_sound_word=random. A sprite set is not read here (link_sprite=set or random needs one: the
    caller adds it). A retired setting (RETIRED_SETTINGS) is ignored, whatever its value."""
    chosen: dict[str, object] = {}
    for pair in pairs:
        name, _, text = pair.partition("=")
        try:
            if name in RETIRED_SETTINGS:
                continue
            if name in SETTING_CHOICES:
                chosen[name] = SETTING_CHOICES[name](text)
            elif name in ("reduce_flashing", "crop_guide", *MUSIC_SWITCHES.values()):
                chosen[name] = SWITCH_WORDS[text]
            elif name == "heart_color":
                chosen[name] = _color_word(text)
            elif name == "tunic_colors":
                chosen[name] = tuple(_color_word(value) for value in text.split(","))
            elif name == "link_colors":
                chosen[name] = tuple(int(value, 0) for value in text.split(","))
            elif name == "level_word":
                chosen[name] = RANDOM_LEVEL_WORD if text.strip().lower() == RANDOM_WORD else normalized_level_word(text)
            elif name == "boss_sound_word":
                chosen[name] = normalized_boss_sound_word(text)
            else:
                raise PlayerSettingError(f"unknown player setting {name!r}")
        except (KeyError, ValueError) as exc:
            if isinstance(exc, PlayerSettingError):
                raise
            raise PlayerSettingError(f"{pair!r}: not a choice of {name}") from exc
    defaults = PlayerSettings()
    if "character_colors" not in chosen and own_colors_picked(chosen.get("tunic_colors", defaults.tunic_colors),
                                                              chosen.get("link_colors", defaults.link_colors)):
        chosen["character_colors"] = CharacterColors.MINE
    return PlayerSettings(**chosen)  # type: ignore[arg-type]


def _color_word(text: str) -> int:
    return RANDOM_COLOR if text.strip().lower() == RANDOM_WORD else int(text, 0)


# The page's Cosmetic tab (web/zora-web.js PLAYER_CHOICES and PLAYER_COLORS): its keys and
# choice values, as PlayerSettings fields. The page's names are also Archipelago's (a recipe's
# playerSettings, zora/archipelago.py).
PAGE_CHOICES: dict[str, tuple[str, dict[str, Any]]] = {
    "selectButton": ("select_swap", {"off": SelectSwap.OFF, "swap": SelectSwap.SWAP_ONLY,
                                     "toggle": SelectSwap.TOGGLE}),
    "lowHealthBeep": ("low_health_beep", {"removed": LowHealthBeep.REMOVED, "kept": LowHealthBeep.KEPT,
                                          "half-speed": LowHealthBeep.HALF_SPEED,
                                          "quarter-speed": LowHealthBeep.QUARTER_SPEED,
                                          "random": LowHealthBeep.RANDOM}),
    "deathWarp": ("death_warp", {"p2-up-a": DeathWarp.CONTROLLER2_UP_A, "p1-up-a": DeathWarp.CONTROLLER1_UP_A,
                                 "p1-up-select": DeathWarp.CONTROLLER1_UP_SELECT}),
    "reduceFlashing": ("reduce_flashing", {"off": False, "on": True}),
    "cropGuide": ("crop_guide", {"on": True, "off": False}),
    "music": ("music", {"on": Music.ON, "off": Music.OFF}),
    # Look and feel's Graphics theme: the page's and Archipelago's (read at the world's build, P3)
    "graphicsTheme": ("graphics_theme", {"off": GraphicsTheme.OFF, "halloween": GraphicsTheme.HALLOWEEN,
                                         "festive": GraphicsTheme.FESTIVE}),
}
PAGE_TUNIC_SLOTS = ("greenTunic", "blueRingTunic", "redRingTunic")
PAGE_HEART_SLOT = "heart"
PAGE_LEVEL_WORD = "levelWord"
PAGE_BOSS_SOUND_WORD = "bossSoundWord"
# FP-LINK-02 (web/zora-web.js linkSpriteRow): the choice, and the set the player loaded as its file's
# JSON object. Not in PAGE_CHOICES: Archipelago's player settings do not offer it (a set is a file).
PAGE_LINK_SPRITE = "linkSprite"
PAGE_LINK_SPRITE_SET = "linkSpriteSet"
PAGE_LINK_SPRITE_SWAP = "linkSpriteSwap"           # "on" or "off" (SWITCH_WORDS)
PAGE_LINK_SPRITES = {sprite.value: sprite for sprite in LinkSprite}
# Link's other colors (link_other_colors): the page's two keys, color 2 then color 3. Not in
# PAGE_CHOICES: Archipelago's player settings do not offer them.
PAGE_LINK_COLORS = ("linkColor2", "linkColor3")
# Playable character's colors (CharacterColors): "set" or "mine"; a page saved before it has none, and
# then its own Link colors, if any, mean mine (own_colors_picked). Not in PAGE_CHOICES either.
PAGE_CHARACTER_COLORS = "characterColors"
# Randomized music (web/zora-web.js MUSIC_CHOICES; docs/design/music-settings.md section 3): the page's
# music key also takes the random values, and its switches. Not in PAGE_CHOICES, so Archipelago's
# player settings (archipelago.player_setting_fields) never list them.
PAGE_RANDOM_MUSIC = {Music.RANDOM_STANDARD.value: Music.RANDOM_STANDARD, Music.RANDOM_LOCAL.value: Music.RANDOM_LOCAL}
MUSIC_SWITCHES = {"musicStreamingSafeOnly": "music_streaming_safe_only"}


def player_settings_from_page(values: Mapping[str, Any]) -> PlayerSettings:
    """The page's playerSettings object as PlayerSettings. A key it leaves out
    takes the default; an unknown choice or a color that is not an NES palette
    value (or is $0D) is refused with PlayerSettingError, never replaced. Other keys,
    RETIRED_PAGE_SETTINGS among them, are not read."""
    defaults = PlayerSettings()
    chosen: dict[str, Any] = {}
    for key, (field, page_choices) in PAGE_CHOICES.items():
        choices = {**page_choices, **PAGE_RANDOM_MUSIC} if key == "music" else page_choices
        if key in values:
            if not isinstance(values[key], str) or values[key] not in choices:
                raise PlayerSettingError(f"{key}: unknown choice {values[key]!r}")
            chosen[field] = choices[values[key]]
    tunics = tuple(values.get(slot, default)
                   for slot, default in zip(PAGE_TUNIC_SLOTS, defaults.tunic_colors, strict=True))
    if PAGE_LEVEL_WORD in values:
        if not isinstance(values[PAGE_LEVEL_WORD], str):
            raise PlayerSettingError(f"{PAGE_LEVEL_WORD}: {values[PAGE_LEVEL_WORD]!r} is not text")
        word = values[PAGE_LEVEL_WORD]
        chosen["level_word"] = word if word == RANDOM_LEVEL_WORD else normalized_level_word(word)
    if PAGE_LINK_SPRITE in values:
        if values[PAGE_LINK_SPRITE] not in PAGE_LINK_SPRITES:
            raise PlayerSettingError(f"{PAGE_LINK_SPRITE}: unknown choice {values[PAGE_LINK_SPRITE]!r}")
        chosen["link_sprite"] = PAGE_LINK_SPRITES[values[PAGE_LINK_SPRITE]]
    if any(key in values for key in PAGE_LINK_COLORS):
        chosen["link_colors"] = tuple(values.get(key, game) for key, game in zip(PAGE_LINK_COLORS, LINK_FIXED_COLORS,
                                                                                 strict=True))
    if PAGE_CHARACTER_COLORS in values:
        if values[PAGE_CHARACTER_COLORS] not in {choice.value for choice in CharacterColors}:
            raise PlayerSettingError(f"{PAGE_CHARACTER_COLORS}: unknown choice {values[PAGE_CHARACTER_COLORS]!r}")
        chosen["character_colors"] = CharacterColors(values[PAGE_CHARACTER_COLORS])
    elif own_colors_picked(tunics, chosen.get("link_colors", defaults.link_colors)):
        chosen["character_colors"] = CharacterColors.MINE
    if values.get(PAGE_LINK_SPRITE_SET) is not None:
        try:
            chosen["sprite_set"] = link_sprite_set_from_object(values[PAGE_LINK_SPRITE_SET])
        except SpriteSetError as exc:
            raise PlayerSettingError(f"Link sprite: {exc}") from exc
    if PAGE_BOSS_SOUND_WORD in values:
        if not isinstance(values[PAGE_BOSS_SOUND_WORD], str):
            raise PlayerSettingError(f"{PAGE_BOSS_SOUND_WORD}: {values[PAGE_BOSS_SOUND_WORD]!r} is not text")
        chosen["boss_sound_word"] = normalized_boss_sound_word(values[PAGE_BOSS_SOUND_WORD])
    if PAGE_LINK_SPRITE_SWAP in values:
        if values[PAGE_LINK_SPRITE_SWAP] not in SWITCH_WORDS:
            raise PlayerSettingError(f"{PAGE_LINK_SPRITE_SWAP}: unknown choice {values[PAGE_LINK_SPRITE_SWAP]!r}")
        chosen["link_sprite_swap"] = SWITCH_WORDS[values[PAGE_LINK_SPRITE_SWAP]]
    for key, field in MUSIC_SWITCHES.items():
        if key in values:
            if values[key] not in SWITCH_WORDS:
                raise PlayerSettingError(f"{key}: unknown choice {values[key]!r}")
            chosen[field] = SWITCH_WORDS[values[key]]
    return PlayerSettings(tunic_colors=tunics, heart_color=values.get(PAGE_HEART_SLOT, defaults.heart_color),
                          **chosen)
