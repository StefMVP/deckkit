# Commands

Command working directories and inline paths follow the skill/project root unless stated otherwise.

## Commands

```bash
./slides list [deck]               # deck names; a fragment adds slide and PDF counts
./slides names <deck>              # data-name, page number, section per slide
./slides find <deck> "<a line>"    # which slide says that, with its page and render path
./slides words <deck>              # prose and exhibit words per page, against the budgets
./slides rm <deck> <name>...       # delete a slide and the style block it owns
./slides move <deck> <name> --before|--after <name>
./slides pptx <deck>               # PowerPoint: exact graphics, real editable text
./slides pptx <deck> --check       # how much of it survives as editable PowerPoint
./slides watch <deck>              # one browser, held open, re-rendering on save
./slides variants <deck> [--html]  # the cuts of each page, and which one ships
./slides pick <deck> <stem> <v>    # choose the cut that ships
./slides vary <deck> <slide> --n 3 # clone a slide into three cuts
./slides index                     # one page for every deck
./slides fonts [check|add|fix]     # the faces a deck can embed in a .pptx
./slides pptx-test <deck>          # measure what the export cost, against a floor
./slides renumber <deck>           # data-name and data-page back into document order
./slides new <slug> --family <f>   # scaffold a deck from system/starter
./slides contract <deck>           # show or validate the contract  (--init to write one)
./slides storyline <deck>          # titles only, plus drift against storyline.md
./slides audit <deck>              # structure + content rules, no browser
./slides render <deck> [names...]  # all PNGs, or just the slides you touched
./slides check <deck> [names...]   # audit + lint layout: clipped/occluded text, bleed, overlap, wraps
./slides examples --archetype <id> # our own slides that do that job (reads the index)
./slides examples --exhibit arrow  # our own slides drawn as that shape
./slides examples --missing        # indexed slides with no note in the `why` column
./slides examples --reindex <deck> # re-index just that deck into private/ours.csv
./slides pdf <deck>                # rebuild the PDF
./slides build <deck>              # render + check + pdf, the normal finishing step
./slides secondpass <deck>         # the five review sweeps, this deck's content under each
./slides secondpass <deck> --mode iterative # actual renders and one decisive gap
./slides improve start <deck>      # freeze the current champion before an edit
./slides improve note <deck> --stage approach --message "..." # trace judgment, do not prescribe it
./slides improve prepare <deck>    # capture twice; make blind AB/BA artifact packets
./slides improve resolve <deck>    # resolve two fresh critic responses without position bias
./slides improve promote <deck>    # retain only a deterministic, order-invariant winner
./slides improve edge-update <deck> --reason "font map" # metadata only; renders must match exactly
./slides improve verify <deck>     # final gate for decks with improvement.required
./slides improve reference <deck> <artifact> --id <id> --quality "..." --scope <slide>
./slides improve calibrate labels.jsonl # order invariance and balanced agreement
./slides improve ablate <deck> --without <search-group> --case <representative-case>
./slides preserve <deck>           # --snapshot before a rewrite, then this: did anything but prose move
./slides humanized <deck>          # stamp deck.json after the humanizer pass  (--show to read it)
./slides storyboard <file.html>    # lint a storyboard: ghost deck, drift, changelog, style
./slides spelling [path] [--fix]   # US spelling, any deck, storyboard or skill file
./slides principles <deck>         # only the writing guidance this deck's profile needs
./slides profiles [id]             # the writing profiles, and what each one changes
./slides standards [list|fetch|show <id>]   # the thirteen published standards
./slides mine [--candidates|--rule <id>]    # learn rules from this repo's own edits
./slides mine --prompts [--by-deck] [--complaints]   # the same, from the session transcripts
./slides rewrite <deck> --propose  # candidate rewrites: propose, --score, --apply
./slides doctor                    # toolchain, spec counts, content-rule tests
```

`<deck>` is any fragment of the deck path (`07`, `technology-org`). Omit it when the cwd
is inside a deck.

`render` writes the PNGs; `check` measures without writing them. If a render
looks unchanged after an edit, you ran `check`.
