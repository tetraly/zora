# ZORA changelog

What changed in each release of ZORA. The same version, flags and seed always make the same game,
apart from the Cosmetic settings.

## 2.0.4 (2026-12-17)

ZORA 2.0.4 is a one-fix release: the stray object and garbled Link after the 9th heart container from a take-any cave. Against 2.0.3, every ROM differs in three places only: that fix's one byte, the title screen's version and the seed code, which changes with the version. Apart from this fix, every seed plays as it did on 2.0.3, with the same items in the same places.

### Fixes

- **The 9th heart container from a take-any cave no longer brings a stray object or garbles Link.** Taking a heart container in a take-any cave with 8 heart containers, however many of them were full, sent the game into code it should never run. What that broke varied: an object (drawn as a boomerang) could fly in from the top-left corner and follow Link, and Link's sprite could stay wrong until he left the cave. It happened on every seed, with any flags, on PRG0 and PRG1. The cause was in the code every cave take runs (ZORA's, added in 2.0 beta 9 so a bought fairy refills every heart): it jumped two bytes short, and only the 9th container's take went on from there. Before 2.0.3 that led into unused bytes and nothing showed; 2.0.3's free-ware code now sits there. Every ROM changes by that one byte, besides the version and the seed code.
