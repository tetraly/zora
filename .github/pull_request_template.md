<!--
Thanks for contributing! Please fill in every section; CONTRIBUTING.md explains each one.
One agreed step per PR: up to about 1,000 changed lines when at least half are tests, or about 500
otherwise, based on main (not on another open PR).
-->

Issue: #

## What changed

<!-- What this PR does and why, in a few lines. Name any flag or setting as the page shows it. -->

## How it was tested

<!-- Paste the output, don't summarize it. Always include the last lines of `sh scripts/verify.sh`
(its verdict), plus any other test runs from CONTRIBUTING.md section 4 that apply. -->

```
```

## Not tested

<!-- Required. What you did not check, and why: a platform, a flag combination, Rev 1 ROMs, the
emulator, Archipelago, music on, ... "Nothing" is rarely true. -->

## Screenshots (web page changes)

<!-- Before and after, for any change to the page. Delete this section if the page didn't change. -->

## Emulator checks (ROM changes)

<!-- For any change to ROM bytes: which emulator, which flags and seed, what you did in the game and
what you saw. Try Music: On, Off and Random where your change shares a bank with music. Delete this
section if no ROM byte changed. -->

Basic play, on PRG0 and on Rev 1 (PRG1), with your change in the ROM:

| | PRG0 | PRG1 |
|---|---|---|
| Move in each direction | | |
| A: swing the sword (and the A item, if one is chosen) | | |
| B: use an item | | |
| The item screen: open, choose, close | | |

## Changelog line

<!-- One line for docs/CHANGELOG.md, for a change to what the game or the page does. The project adds it
at the next release. Write "None" for a tests- or docs-only change. -->

## Checklist

- [ ] The issue agreed this step, and any ROM or RAM space it uses
- [ ] `sh scripts/verify.sh` passes, and its verdict is pasted above
- [ ] No ROM, and no code or bytes copied from another randomizer or ROM hack without a license or
  the author's permission (named above)
