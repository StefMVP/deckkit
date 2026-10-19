# tools/

Every module here is reachable from `./slides`. Nothing in this folder is a
leftover: if a file exists, some subcommand runs it. The table maps the two
together so you can tell at a glance what a module is for before opening it.

## The deck loop

This is the path a deck actually travels: scaffold it, plan it, write it,
render it, lint it, print it.

| Module | Subcommand | What it does |
| --- | --- | --- |
| `slides.py` | all of them | the CLI itself: deck resolution, the Chromium toolchain, render and PDF |
| `deckparse.py` | (library) | reads `deck.html` into slides, sections and the main line. Almost everything else imports it |
| `contract.py` | `contract` | the `deck.json` contract: family, mode, audience, outcome, ask, confidentiality |
| `storyline.py` | `storyline` | the deck as titles only, and drift against `storyline.md` |
| `storyboard.py` | `storyboard` | the HTML plan written before any slide exists |
| `check_layout.py` | `check`, `build` | measures rendered geometry: clipped text, bleed, overlap, wrapped headlines |
| `contentlint.py` | `audit`, `build` | the deterministic content rules from `spec/rules.json` |
| `usspell.py` | `spelling` | US spelling, in decks, storyboards and docs |
| `library.py` | `examples` | indexes our own slides by the job they do, into `private/ours.csv` in the deck workspace |

## The writing loop

How copy gets better. A deck declares a profile, the profile decides which
standards apply, and the rewrite loop proposes and scores candidate edits.

| Module | Subcommand | What it does |
| --- | --- | --- |
| `standards.py` | `standards` | the thirteen published writing standards, fetched and distilled into `spec/standards/` |
| `profiles.py` | `profiles` | a named composition of standards that a deck declares |
| `profilelint.py` | (library) | the P-series checks a profile switches on |
| `principles.py` | `principles` | prints only the guidance this deck's profile needs, so a rewrite reads the right rules |
| `rewrite.py` | `rewrite` | propose, reject, rank and apply candidate rewrites |
| `critique.py` | `critique` | the twelve judgment rules, asked one question at a time |
| `mine.py` | `mine` | learns candidate rules from what this repo has actually fixed in git history |
| `textparse.py` | (library) | reads a memo, README or note into the shape a deck has, and decides what is not prose |
| `lint.py` | `lint` | the writing rules pointed at any document, and `--scan` against `spec/budgets.json` |

## Calibrating the judge

**This is the part that is easy to mistake for dead code, so read this first.**

The writing rules above only earn their place if a judge's verdict matches a
person's. Measuring that needs pairs where the label is somebody's actual
preference, not an assumption that a kept edit was a better edit. That earlier
git-history yardstick was retired on 23 August 2026 and its pairs deleted.

These three modules are the replacement, and they are the evidence behind every
rule change the `writing-rules` skill cites.

| Module | Subcommand | What it does |
| --- | --- | --- |
| `preflab.py` | `pref` | builds the dataset: picks source units, writes variants and machine-verified controls, serves the HTML labeler |
| `preference.py` | `pref score` | the scoring math: ceiling, controls, agreement, constraint wins |
| `judge_review.py` | `judge` | a second opinion on a deck's copy, scored against those labels |

Their data lives in `private/preference/` (the hand-labeled set and the labeler
page) and `spec/benchmark/` (the cases a standard is tested against). There is
no ground truth in either, only labelers, so a measurement here is inter-labeler
agreement and nothing claims a side is right.

## Tests

`test_lint.py` and `test_profiles.py` run under `./slides doctor`, which reports
the case count and any failure alongside the toolchain check.
