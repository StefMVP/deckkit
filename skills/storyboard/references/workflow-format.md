# Format

Command working directories and inline paths follow the skill/project root unless stated otherwise.

## Three sections, and that is the file

| # | Section | What it holds |
| --- | --- | --- |
| Head | One line | The deck name, then the meta strip: room, session, length, ask. |
| 01 | **Ghost deck** | One row per slide: name, action title. Then the titles pasted end to end as one paragraph. |
| | | Where the story itself is undecided, sections 01 to 03 repeat inside each deck option. |
| 02 | **The slides** | One block per page: skeleton, copy, and options where the page has a real choice. |
| 03 | Appendix | The appendix pages in a table, and one note carrying anything about the contract that changes. |

**No standfirst.** No headline claim about the deck, no two-sentence summary of
its shape, no paragraph explaining the thinking. The deck's argument is the ghost
deck, twelve lines below it, and saying it twice in different words is the same
padding this repo cuts from slides. Keep the storyboard focused on the slides.

**The ghost deck is the half that gets approved**, so it comes first. One row per
slide, in order, nothing but the name and the title. Then the same titles as one
paragraph, because that read is what finds the logic gap. Rows are clickable: the
script wires each one to its page block.

## A page is a skeleton, and the copy beside it

Two things per page, side by side in a `.grid`: the skeleton on the left so the
layout reads in a second, the copy on the right so it can be approved and pasted.

```html
<section class="page" data-slide="04-environment">
  <div class="top"><span class="nm">04-environment</span>
    <h3>The action title, as it will read.</h3>
    <span class="stage">stage 2</span></div>
  <div class="grid">
    <div>
      <div class="sk"> ... </div>
      <p class="skcap">what the drawing is, in six words</p>
    </div>
    <dl class="copy">
      <dt>Kicker</dt><dd class="said">Stage 2 &middot; Environment</dd>
      <dt>Headline</dt><dd class="said">The action title, as it will read.</dd>
      <dt>Built from</dt><dd><code>02-isolate</code> for the facts.</dd>
    </dl>
  </div>
</section>
```

**Copy that goes on the slide is `class="said"`**, which draws an accent bar
beside it. Everything without one is a note about the page. Labels are the page's
regions: `Kicker`, `Headline`, `Left`, `Right`, `Body`, `Foot`, `Close`, plus
`Built from`, `Careful` and `Say out loud` as notes. Write the real sentences,
held to the deck's copy rules, because these get pasted into `deck.html`
unchanged. A page with no `said` line has nothing to approve, and the linter says
so.

**The skeleton is a `.sk` frame:** a 16:9 box, hairline panels, mono micro-labels,
chips for anything sliced, bars where a block of copy goes. Panels stretch to fill
the canvas the way they do on the slide, so a skeleton that ends up two thirds
empty is telling you the page is thin.

```html
<div class="sk">
  <div class="hd"><div><div class="k">stage 2 &middot; environment</div>
    <div class="t">The action title, as it will read.</div></div><div class="lb">04</div></div>
  <div class="srail"><span class="past">acceptance</span><span class="on">environment</span>...</div>
  <div class="bd">
    <div class="col">
      <div class="lb">what it really is</div>
      <div class="row"><div class="chips v"><span class="chip">ERCOT</span>...</div>
        <div class="b ctr mid"><div class="kpi">15 services</div>
          <div class="lb">the platform</div></div></div>
      <div class="lb">the caption that lands this half</div>
    </div>
    <div class="rule"></div>
    <div class="col">...</div>
  </div>
  <div class="ft">The takeaway line, if the page has one.</div>
</div>
```

The whole vocabulary, and add nothing to it:

| Piece | What it draws |
| --- | --- |
| `hd` with `k`, `t` | The header: kicker, then the action title. `lb` on the right is the page number. |
| `bd`, `col`, `row` | The body, and the columns and rows that divide it. `g2` and `g3` weight one. |
| `b` | A panel. `fill` for the lit one, `ghost` for dashed, `plain` for no box, `mid` to center, `ctr` to center the text. |
| `lb` | A mono micro-label, above a panel or under one as a caption. |
| `kpi` | The one number or phrase the panel exists for. |
| `chips` / `chip` | A list of small things. `v` stacks them, `on` lights one, `ghost` dims it, `who` marks a person. |
| `srail` | The stage tracker across the top. `on` for now, `past` for done. |
| `flow` with `arw` | Left to right with connectors, for a sequence or a loop. |
| `tiles` with `n2` `n3` `n4` | An even grid of panels. |
| `tbl` with `tr`, `cell` | A table on the slide: a run report, a matrix. `head` for the header row, `lit` for the row that matters, `cell num` for a narrow right-aligned column. |
| `chart` with `i` | Bars, where the slide carries a chart. `on` lights one. |
| `ph` | A screenshot. `todo` when it still has to be captured. |
| `q` | A quote. |
| `bar` | A line of copy or a row of a table nobody needs to read. |
| `rule`, `ft` | A divider, and the footer line. |

**No ASCII wireframes.** Box drawing characters in a `<pre>` look like a diagram
to whoever typed them and read as noise to whoever opens the file. The linter
fails on them.

## Light, quiet, and one screen of CSS

The storyboard is a working document. The template's stylesheet is the whole
budget: copy it and add nothing. Styling past a hairline and one accent color is
time spent not writing the plan, and it makes the plan look like a deliverable,
which invites the wrong kind of review.

What the template holds to, and the linter checks:

- **Light only. No dark mode, no theme toggle, no `prefers-color-scheme`.**
- No gradients, no shadows, no motion, no glass.
- One accent, used for the kicker, the lit panel, the accent bar on said copy and
  the current page in the rail. Never for decoration.
- Sections separated by a hairline and a mono number. No cards, and never a card
  inside a card.
- Tables are hairlines, no fills, no zebra.
- One monospace face for slide names, labels and code. One sans for everything
  else.
- Nothing loaded from anywhere: no CDN, no external stylesheet, no image files.
