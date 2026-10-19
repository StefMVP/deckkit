---
name: storyboard
description: Write the HTML storyboard that plans a deck before any slide exists. Use when asked for a rebuild plan, a deck plan, a storyboard, a page-by-page, or a ghost deck as a document, or when a deck is about to be restructured and somebody has to approve the shape first. Covers the file, the three sections, the skeleton frames, the copy, per-page tabbed options, and the linter.
---

# Storyboarding a deck

A storyboard is the deck before it exists: the titles, then every page as a
skeleton with the real copy beside it, in one HTML file that lives in the deck
folder, read once by one person who then says build it or changes it. It exists
because redirecting eleven titles costs a minute and redirecting eleven built
pages costs an afternoon.

## Select the relevant procedure

Reuse guidance already loaded for this task. Read the required procedure before its
first use; reload only if it changed or is missing from the current context.

- When evaluating taste or alternative storylines: read [references/workflow-options.md](references/workflow-options.md).
- Before creating or restructuring the storyboard document: read [references/workflow-format.md](references/workflow-format.md).

## It lives in the deck folder, like everything else

```bash
./slides storyboard 21 --new       # writes 21-.../storyboard.html from the template
./slides storyboard 21             # lint: ghost deck, drift, changelog, style, titles
./slides storyboard 21 --shot      # a PNG per page block, then lint
./slides storyboard 21 --open      # the file:// URL, for the Windows browser
./slides spelling 01-acme/storyboard.html
```

One deck, one `storyboard.html`, beside `deck.html`. A plan at the repo root with
its own invented name is a file nobody finds again, and the linter says so. It is
a single self-contained page: the style and the script are inline, so it opens
over `\\wsl.localhost` with everything working. Never publish it anywhere.

`--shot` writes one PNG per page block into `<deck>/renders/storyboard/`. Look at
them. The linter cannot see a panel sitting on top of a label, or a skeleton whose
content leaves two thirds of the canvas empty.

## Current state only. This is the rule people break.

**A storyboard says what the deck is. It never says what the plan used to be.**

No "what changed since the first draft". No was-and-now table. No origin column
tagging each row `new` or `reworked` or `from 91`. No paragraph explaining that
the earlier titles were badly written. Every one of those doubles the length of
the document and none of it helps the person deciding whether to build it. Git
holds the history, and the previous storyboard is in the previous commit.

The tell is any sentence with two tenses in it. "The tracker used our vocabulary,
so it now uses theirs" is a changelog. "The tracker uses the standard test
lifecycle, so the room reads it once and never translates" is the plan.

Where a page is being lifted from an existing slide, that is a build instruction
rather than a history, so it goes on one `Built from` line in that page's copy
block. That earns its place because whoever builds it needs to know where to look.

## Copy rules are the deck's copy rules

The storyboard is read by the same person who reads the deck, so it is held to the
same register. From `slides/craft.md` and `slides/SKILL.md`:

- **US spelling, always.** `artifact`, `program`, `color`, `recolor`, `gray`,
  `labeled`, `organize`. This is the rule that keeps slipping on storyboards
  specifically, because they get written fast.
- No em dashes.
- No "X, not Y". Use "rather than", or split the sentence.
- Sentences average 15 words. Plain, active, "we" and "you".
- No maxims, no counted-list titles, no two-beat antitheses stacked up.
- **Stop counting things.** No "our practice covers five capabilities", no "six
  external feeds, one shape for everything downstream", nothing opening on a
  bare count. A measured number is fine and belongs at the front: seventy-six
  rule sets, forty-five days. Small round tallies of our own parts are the
  defect, and the storyboard is where they get invented. `R19`.
- **Name the actor. No analogies, no scene-setting.** A room cannot see and a
  system is not a place. Say who does what. `R20`.
- **Say the industry term.** Integration, connector, endpoint, pipeline. Not
  "talks to the outside". If you do not know the word, ask in the message rather
  than inventing one on the page. `R21`.
- **Clear beats short.** Titles run 8 to 14 words. Shorter is the preference and
  it never wins against being understood: a title names the subject and what
  happened to it. "We generated the playground in a day" says nothing about what
  the playground is for.
- No slang or internal shorthand on the page. It gets forwarded.

## Lint it before handing it over

```bash
./slides storyboard <deck>          # ghost deck, drift, changelog, style, titles
./slides spelling <deck>/storyboard.html    # --fix rewrites in place
```

| Finding | Severity | What it means |
| --- | --- | --- |
| `changelog` | HIGH | The document is narrating its own revisions. Say what the plan is. |
| `scope` | HIGH | A section for the build order, the open calls or what has to be drawn. The storyboard is the slides. |
| `standfirst` | HIGH | A summary paragraph above the ghost deck. Open on the titles. |
| `wireframe` | HIGH | ASCII box drawing in a `<pre>`. Draw a `.sk` skeleton. |
| `style` | HIGH | Dark mode, a gradient, a shadow, or motion. Take it out. |
| `assets` | HIGH | Something loaded over http. One self-contained file. |
| `emdash` | HIGH | An em dash in the copy. |
| `spelling` | HIGH | British spelling. `R18` in the deck linter, same word list. |
| `ghost` | HIGH | No ghost deck, or a row with no action title. Nothing to approve. |
| `length` | HIGH over budget | Main line outside 5 to 11 pages. Covers and dividers do not count. |
| `home` | WARN | Not `<deck>/storyboard.html`, or not beside a deck. |
| `decks` | WARN | One deck option in the wrapper. Two storylines, or none. |
| `dsum` | WARN | A deck option with no one-line summary, or a summary that runs to prose. |
| `skeleton` | WARN | A page with no `.sk` frame and no capture. |
| `copy` | WARN | A page with no copy marked `said`. |
| `drift` | WARN | A slide in the ghost deck with no page block, or a page block that is neither in the ghost deck nor marked `data-candidate`. |
| `title` | WARN | A topic label, a counted list, a bare count, a maxim, or over 15 words. |
| `cadence` | WARN | Three or more titles opening on the same word. |
| `options` | WARN | A tab set with one option, or an option with nothing to compare. |
| `naming` | WARN | A slide name that is not `NN-slug`. |

The title checks run the deck linter's own functions, so a title that clears the
storyboard clears `R09`, `R10`, `R11` and `R19` when it reaches `deck.html`.

## Then it is a build, not a document

Once the storyboard is approved, the titles go straight into `storyline.md`
unchanged. If they change on the way in, the approval was for something else, so
update the storyboard in place and say what moved in the message rather than in
the file.
