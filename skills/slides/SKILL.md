---
name: slides
description: Build, render, and edit the HTML decks in this repo. Use whenever a task involves a deck.html, slide copy, re-rendering slide PNGs, or rebuilding a deck PDF. Covers the ./slides CLI, the deck contract and storyline, slide archetypes, copy craft, and the layout and content linters.
---

# Working on decks in this repo

Every deck is one self-contained `deck.html` on a 1280x720 canvas, rendered to
PNGs and a PDF by headless Chromium. Use the `./slides` CLI at the repo root.
Never hand-roll `LD_LIBRARY_PATH` exports or call the per-deck `render.py`
directly: the CLI resolves Chromium and its missing system libraries itself.

## Select the relevant procedure

Reuse guidance already loaded for this task. Read the required procedure before its
first use; reload only if it changed or is missing from the current context.

- Before planning or restructuring a deck: read [references/workflow-planning.md](references/workflow-planning.md).
- For command syntax beyond the core edit loop; use ./slides help for current arguments: read [references/workflow-commands.md](references/workflow-commands.md).
- Before changing slide structure, layout or visual composition: read [references/workflow-layout.md](references/workflow-layout.md).
- Before writing or revising slide copy: read [references/workflow-copy.md](references/workflow-copy.md).
- Before creating client-facing pages or changing branding: read [references/workflow-branding.md](references/workflow-branding.md).
- Before choosing or generating images: read [references/workflow-imagery.md](references/workflow-imagery.md).
- For a PowerPoint export or font/handoff issue: read [references/workflow-powerpoint.md](references/workflow-powerpoint.md).

## One deck at a time, and never anybody else's

**More than one agent works in this repo at once.** Only ever read, render,
build or reindex the deck you were asked to work on. Another deck being mid-edit
looks exactly like a broken deck, and rendering into it or rebuilding its PDF
destroys work in flight.

```bash
export SLIDES_DECK=01-acme  # first thing, before any other command
```

With `SLIDES_DECK` set, every command in that process refuses to resolve any
other deck. It is an environment variable rather than a file because a file
would be shared between concurrent agents, which is the thing being guarded
against. The shell does not persist between tool calls, so either prefix each
call (`SLIDES_DECK=16 ./slides build 16`) or pass the deck fragment every time,
which does the same job.

Three specific traps:

- **`slides examples --reindex` needs a deck** and rewrites only that deck's rows
  in `private/ours.csv`, carrying every other deck's rows through untouched.
  `--all` rebuilds from every deck.html on disk and is refused while
  `SLIDES_DECK` is set. It once wrote another agent's half-finished deck into the
  shared index.
- **`slides list` prints deck names only.** Pass a fragment to get slide and
  render counts, which reads that deck.
- **`slides doctor`** checks the toolchain and the spec. It does not read decks.

Never run `audit`, `check` or `render` across other decks to "see how they do
it". Use `slides examples --archetype <id>`, which reads the index rather than
the decks.

## The deck contract

Lives under a `contract` key in the deck's `deck.json`, beside `pdf`. Six
required fields: `family`, `mode`, `audience`, `outcome`, `ask`,
`confidentiality`. Write it with `./slides contract --init --family <id>`, which
also prints that family's routing questions, its must-haves and its named failure
mode.

Declaring the family switches on the real length budget and the archetype rules.
Declaring `confidentiality` as `thought-leadership` or `public` switches on the
client-name check. See `evidence.md`.

## Loop when editing a deck

1. Storyline pass on paper: titles only, horizontal logic, length budget.
   See `craft.md`. When the whole shape is changing rather than one page, that
   pass is a storyboard: see the `storyboard` skill.
2. `./slides names <deck>` to locate the slide, or `./slides find "<a line of the
   copy>"` when what you have is the sentence rather than the name. The second is
   how a slide is usually identified, because `data-name` is not on the page.
3. Edit `deck.html`.
4. **Restraint pass. List every element you added that the instruction did not
   name, and delete the ones you cannot defend in a sentence.** This is one line
   of work and it is the step the whole loop was missing. A quarter of every
   instruction given in this repo is a deletion, and they are almost never about
   the thing that was asked for. They are about the supporting furniture that
   arrived with it: a caption under every chip, a band along the bottom, a fifth
   color, another icon. Every piece is defensible on its own and none of it was
   requested. `audit` counts the three commonest shapes at INFO under `furniture`,
   so a number is sitting next to them.
5. `./slides render <deck> <data-name>` for just that slide.
6. **Register pass, with a seatbelt on it.**

   ```bash
   ./slides preserve <deck> --snapshot   # BEFORE the rewrite
   # run the humanizer skill over deck.html in file mode, apply what it returns
   ./slides preserve <deck>              # P0/P1/P2, worst first, non-zero on any P0
   ./slides words <deck>                 # against the budgets in Copy rules
   ./slides humanized <deck>             # stamp it
   ```

   Do this before the linter, because most of what humanizer changes is invisible
   to the linter. The snapshot exists because humanizer is a prose tool that does
   not know HTML: it runs in file mode over `deck.html` and can drop a tag, change
   a number, mangle an asset path or reintroduce an em dash inside an attribute
   while fixing a sentence. Re-running `check` afterward catches a broken layout
   and none of that. `preserve` answers one question deterministically: is
   anything that was not prose different now.

   The stamp is what lets the next `audit` tell "I ran the register pass" from
   "I finished". It forces nothing; it makes the state legible.
7. `./slides check <deck>` and fix whatever it reports. Do not eyeball this;
   the linter catches things a screenshot hides.
8. **Read the PNG** in `<deck>/renders/` for the things a linter cannot judge:
   visual balance, whether the point lands, and whether the point of the page
   lands at all. `check` now reports dead space as INFO `dead`, so the
   mis-sized version is measured; the rest of that judgment is still yours.
9. When the deck declares `improvement.required`, use the artifact loop. Run
   `improve start` before the edit, let the builder choose the change, then
   `improve prepare`. Give the AB and BA packet directories to fresh critics
   who open the PNGs and return `WINNER`, one `DECISIVE_GAP`, `EVIDENCE`, and
   `WHAT_MUST_NOT_REGRESS`. Resolve and promote only an order-invariant winner.
   Do not add a scalar score and do not let the loop auto-edit the deck.
10. `./slides build <deck>` once the deck is right, so PNGs and PDF both land.
11. Before it goes to anybody, `./slides secondpass <deck>`. It prints the five
    review sweeps with this deck's own content already gathered under each one.
