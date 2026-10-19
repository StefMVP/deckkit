# Layout

Command working directories and inline paths follow the skill/project root unless stated otherwise.

## Structure audit

`./slides audit` is static, needs no browser, and runs automatically inside
`check` and `build`. It exists because three real bugs got past the layout
linter, twice each.

| Finding | Severity | What it means |
| --- | --- | --- |
| `unstyled`  | HIGH | Markup uses a class that matches no CSS anywhere. Almost always a slide lifted without the `<style>` block it depended on. Fails the build. |
| `collide`   | WARN | A top-level `.foo{}` rule in a per-slide `<style>` block is used by more than one slide. Prefix it, or move the rule into a `<style data-shared>` block if the sharing is deliberate. |
| `shadow`    | WARN | A slide-local anchor also exists in `slides.css` or a shared block, so it overrides globally. Rename it. |
| `dead-css`  | INFO | Rules defined and used by nobody, usually left behind by a cut. |
| `length`    | WARN | Main line outside the family's budget. Falls back to "over 15" when the deck has no contract. |
| `furniture` | INFO | Captions under chips, a band along the bottom, more than four hues on one page. The three shapes that get deleted by hand. Never fails a build; it exists so a number sits next to them. |
| `legend`    | INFO | The slide draws SVG arrows with markers and has no legend. Color is carrying meaning without saying what the meaning is. Give the legend a class containing `leg` or `key`, or `data-legend`. |
| `pageref`   | WARN | Copy points at a page number no slide prints. Something moved and the reference did not. |
| `humanizer` | mixed | INFO when the register pass has never been stamped on this deck, WARN when it ran and the copy changed after. `./slides humanized <deck>` records it. |
| `contract`  | HIGH | A required contract field is missing. Only fires when a contract exists. |
| `contract`  | INFO | On a deck with no contract: which firm rules ran and which could not. |
| `L*` / `R*` | mixed | Content rules from `spec/rules.json`. Silent without a contract. |

`collide` and `shadow` are hazards rather than certainties, so they warn instead
of failing: the geometry linter is what actually gates on the damage. They drop
to INFO when the rule only sets color or type, since a leaking design rule is a
decision and a leaking `position:absolute` is a bug. Light and dark twins of the
same page (`12-team` / `12-team-dark`) are recognized and never flagged.

Two conventions make a block deck-wide rather than slide-local: the
`data-shared` attribute, or simply sitting **before the first `<section>`**.
Multiple `data-shared` blocks are allowed, and are the right home for any
utility two slides genuinely share.

## Layout linting

`./slides check` renders the deck headless and measures geometry. It is the
fastest way to find the bugs that are invisible in source and easy to miss in a
downscaled screenshot. `build` runs it automatically and exits non-zero on any
HIGH finding.

| Finding | Severity | What it means |
| --- | --- | --- |
| `clip`      | HIGH | A container hides text below its own fold (`scrollHeight > clientHeight`). |
| `spill`     | HIGH | Text escapes a box that paints a background or border, so it reads as cut off. |
| `occlusion` | HIGH | An opaque panel is painted **over** a text run. The text is present and inside the canvas, so nothing else catches it, but nobody can read it. |
| `overlap`   | HIGH | Two unrelated text runs sit on top of each other. |
| `crowd`     | MED  | Two unrelated things a few px apart. Legal geometry that reads as a collision. The floor is 8px; a legend under content wants 16px. |
| `bleed`     | HIGH | A non-background element extends past the 1280x720 canvas. |
| `wrap`      | HIGH | A display headline silently wrapped into the content beneath it. Usually means the title broke the 15-word rule. |
| `collide`   | MED  | Two painted panels overlap. Sometimes deliberate layering, so judge it. |
| `edge`      | MED  | Painted pixels within 8px of the bottom edge. Expected on full-bleed slides. |
| `ink`       | HIGH / MED | Diagram geometry over a label. HIGH when a filled `rect`, `circle`, `ellipse` or `polygon` is painted **after** a label in document order, which in SVG means on top of it. MED when a stroked line, arrow or outline runs through the glyphs. |
| `dead`      | INFO | A band of empty page between the last content and whatever comes below it. The most-named defect in this repo and the first version of it a script can see. Never fails a build: a poster page is deliberately thin. |
| `mark`      | MED  | The client mark renders too small to read: under 34px tall on a content page, under 44px on a cover or divider. `R16` only checks that `img.clogo` is in the markup, and a lockup can satisfy it at 30px and still read as a favicon. |

Escape hatches for deliberate choices: `<br>` or `data-wrap-ok` on a heading
suppresses `wrap`; `data-overlap-ok` on any container, **including the `<svg>`
itself**, suppresses `overlap`, `occlusion` and `ink` inside it, for intentional
tight layering; `edge` stays MED so full-bleed backgrounds don't fail the build;
`data-nofoot` on a section opts it out of `dead`. `data-mark-ok`, on the
mark or on the section, opts out of `mark`, for a client whose mark is a small
square glyph rather than a wordmark.

### Why `ink` exists, and why the checks used to skip diagrams

Every check above once opened with `if (e.closest('svg')) return`. The reason was
real: an SVG `<path>` reports a bounding box, not its ink, so one diagonal arrow
across a diagram claims a box covering every label in it, and letting SVG into
the comparison produced a flood. Excluding it was the cheap fix, and it left the
linter silent on the one slide type this repo insists on.

The answer is to test the ink rather than the box. A `path` gets sampled along
its real geometry with `getPointAtLength`; `line`, `polyline`, `polygon`, `rect`,
`circle` and `ellipse` get their outlines traced; `<text>` joins the ordinary
text checks, because SVG text measures the same way HTML text does. Three things
keep it quiet on correct drawings, and each was a false positive it produced
against a real deck:

- **A label on a solid plate cannot be struck through.** A numbered badge riding
  on a ring, or a label centered in a filled node, has an opaque shape painted
  over the line between the line and the glyphs. The energy demo deck's `03-cycle` and
  the bank deck's `94-closedloop` are both that shape.
- **Glyphs, not line boxes.** A centered label in a 92px box has a line rect two
  pixels wider than the badge it sits in, which was enough to defeat the plate
  test. Range rects are the actual text extent.
- **A filled `path` never takes part in the fill test.** Its bounding box can be
  an L, a chevron or a funnel, mostly empty. Only the boxy shapes are trusted
  there; the outline test still covers the rest.

`tools/test_layout.py` holds one fixture per case, and every false positive this
check produces should join them. That is the discipline that keeps a rule like
this switched on.

`--hints` additionally lists slide-local classes reused across slides. That is
informational only, never a gate: light/dark twin slides and decks that keep
their design system inline legitimately reuse names, so the geometry findings
above are the real detector.

**Two measurement traps worth knowing, because both produced false positives.**
A `Range` rect and a line box are built from font ascent/descent metrics, not
visible glyph ink, and the gap grows with font size. So `spill` tolerates ink
*above* a box up to 0.35x the largest font in it while flagging ink *below* at
2px, and `overlap`/`occlusion` inset every text rect toward its ink before
comparing. Without the inset, a 168px display number reports a 36px overlap
with the label above it that is not visible on the slide.

## Class names are the main hazard in this repo

Per-slide CSS lives in inline `<style>` blocks, so **a bare `.foo{}` rule with
layout properties silently restyles every other element that reuses the name.**
This has caused six real bugs, none of them visible in the source:

- `.tl` (timeline rail, `height:3px`) collided with a `.foot.tl` color
  modifier. With the global `border-box` the footer pill collapsed to
  padding-only and its text rendered *below* the pill on thirteen slides.
- `.mk` (a Take/Shape/Make grid) collided with a `.dlc.mk` modifier and
  absolutely positioned a card across the whole slide.
- `.pt` (a portability grid) collided with a panel-title class and moved a
  heading on an unrelated slide.
- `.two` was used as a slide-local group label. It is a **global utility in
  `slides.css`** (`position:absolute;top:208px`), so the label jumped to the
  bottom of the slide. Check `slides.css` before naming anything.
- `.g3` was used as a score-band modifier on grid cells. It is also a **global
  utility in `slides.css`** (`position:absolute;left:0;right:0;display:grid`),
  so two cells left the grid, stretched the full width and painted over the two
  rows above them. `audit` said nothing, because the slide-local rules were all
  descendant-scoped and only the properties they did not set leaked in. `.g1`
  and `.g2` in the same set were fine, which is what made it look like a
  layout bug rather than a name collision.
- `.hdr` was used as a header row inside one card on one slide. A
  **`data-shared` block in the same deck** already defined
  `.hdr{position:absolute;top:104px;left:52px;right:52px}`, so the card's
  header jumped to the top of the slide and scattered its three children across
  the page. Same lesson as `.g3`, and the same tell: a descendant-scoped rule
  that sets `display` but not `position` inherits the global `position`.

**Two collisions in one session, both from three-letter names, so grep before
you name.** `grep -n "\.foo" slides.css deck.html` costs nothing and both of
these would have shown up instantly.
- `.pr`, `.dn` and `.st3` collided when slides from two decks were merged into
  one file, absolutely positioning panels across unrelated pages.
- `.bkl` and `.hx` vanished when their slides were lifted, because in the
  source deck one `<style>` block served two adjacent `<section>`s and only the
  first one carried it.

So: prefix per-slide classes (`.ontoc`, `.trattr`, `.porta`), never reuse a
two-letter name, check `slides.css` for the name first, and put genuinely
shared utilities in a `data-shared` block. `./slides audit` reports the rest.

### Porting or merging slides between decks

1. Lift the `<section>` **and** its `<style>` block. Confirm the block is
   actually its own: if the previous element in the source file is another
   `<section>`, this slide shares a block with its neighbor and you need to
   find the real one.
2. Run `./slides audit` immediately, before rendering. It will name every
   collision and every dropped block.
3. If a ported slide and a slide already in the file both want the same class
   name, rename the **incoming** one, in its style block and its markup
   together.
4. Renumber `data-name` and `data-section` in the same pass.

### Deleting, moving and renumbering slides

Use the verbs. Do not write the regex.

```bash
./slides rm <deck> 04-platform-d            # --dry-run first if you want to see the cut
./slides move <deck> 08-paths-c --before 06-paths-a
./slides renumber <deck>                    # after either of the above
```

They exist because the regex has a specific way of going wrong. **An optional
`<style>` group in front of the `<section>` match under `re.DOTALL` starts the
match at a `<style>` block many slides earlier and eats everything between.**
That pattern removed a deck's head stylesheet and forty-six slides in one call in
August 2026, and the fix at the time was this paragraph of advice, which changed
nothing: the next 1,183 inline scripts were written the same way. `tools/edit.py`
anchors on `data-name`, ends at the first `</section>`, and only steps back for
the style block when no `</section>` sits in the way. A verb cannot make the
mistake.

`git commit` before bulk structural edits anyway. The renders survive a mangled
`deck.html` and cannot rebuild it.

After `rm` or `move`, run `renumber`, then `audit`. A full `./slides render`
prunes the PNGs for names that no longer exist; a targeted render does not.

## Two reference libraries, and they answer different questions

`system/patterns/deck.html` is one deck with two halves.

**The main line: one layout per slide job.** Nineteen pages, each matching an id
in `spec/archetypes.json`. This is the half to read when the question is *what
should this page do*: `options` for real alternatives, `evaluation` for the
criteria-scored comparison that makes a choice defensible, `scenario-cases` for
base, downside and upside instead of one over-precise forecast, `quadrant` when
two axes decide a call, `s-curve` for where on the adoption curve we are.

**The appendix: eight structural motifs.** The question there is *what shape is
this drawn as*. Across the decks in this repo there are over a thousand
slide-local class names, about five invented fresh per slide, and underneath them
the same eight geometries keep reappearing: a row of equal cards, a left rail
beside its content, a big stat with its reading, an SVG arrow with a real marker,
a dashed failure path, chips, a legend row, a funnel. Lift the section with its
style block. Then rename the wrapper class, because a bare `.foo{}` in a
per-slide block restyles every other slide that reuses the name.

```bash
./slides examples --exhibit arrow      # our real slides drawn that way
./slides examples --archetype options  # our real slides doing that job
```

`exhibit` is derived from the markup at reindex time, so it is complete rather
than aspirational. Two hard limits, and both are load-bearing:

- **No shared stylesheet, ever.** Each deck owns its client's identity, and
  symlinking assets between decks has already shipped a deck that loaded with no
  CSS at all in the browser. The motifs use the tokens every deck redefines, so
  structure ports and color does not.
- **It stays at eight.** The other thousand class names are one-offs and should
  stay one-offs. A library that holds everything becomes a thing to read instead
  of a thing to lift.

## Slide anatomy

```html
<section class="slide" data-name="03-builders" data-page="3" data-section="Modern Development">
```

- `data-name` names the PNG and sets **PDF page order** (slides are sorted by it
  at print time). Slides can sit in any order inside the file.
- `data-page` is the number printed on the slide.
- `data-section` prints top-right and is the reader's only orientation cue in a
  deck without dividers. Keep it in sync with the storyline.
- `data-nofoot` suppresses footer and page number, for covers and dividers.

When adding or deleting a slide, renumber `data-name` and `data-page` across the
whole deck. A full `./slides render` prunes PNGs for slides that no longer
exist; a targeted render does not.

Appendix convention: the appendix divider is `<n>-div-appendix`, and `audit`
counts everything before it as the main line. Keep main-line numbering
contiguous from `00`, and start the appendix at a round number (`40`) so slides
can be demoted without renumbering the whole file.

**The appendix divider says `Appendix` and nothing else.** No kicker, no
subtitle, no clever line about what is inside. It is a tab, not a slide, and
rewriting it every session is how it drifts. Change it only when the user asks
for something else by name.

## Every visual has to do work

Choose the medium for the communication job. A photograph can establish
context; a labeled 3D scene can explain a physical event; a diagram can show a
relationship; a chart can substantiate a comparison. Generated imagery can be
explanatory when its relevant objects, actions and annotations are accurate and
legible. Label illustrations and keep measurements in verified native exhibits.

For an explanatory slide, ask what the viewer learns from the visual that the
headline alone does not show. Revise a decorative image that occupies the space
needed for that explanation. Covers, dividers and closing pages can instead use
atmosphere or brand character when that is their stated job.

Use composition conventions where they help: row labels for layered systems,
arrowheads for direction, and a legend when color needs decoding. Do not require
boxes, a failure path, a legend or a fixed palette on every graphic. Keep labels
readable and give adjacent slides purposeful changes in scale and viewpoint.
Templates are optional starting points. Author custom HTML/CSS/SVG or scene
artwork whenever the template obscures the idea.

### Count the hues on the page, and make each one earn its place

Color by kind is the rule above, and the way it fails here is not that a page has
no system. It is that a page picks up a new hue every time something new gets
added, and nobody ever counts. On one internal presentation a single slide ended up
carrying violet, green, blue, amber and gray at once, and the only thing the
three module colors distinguished was which card came first. Collapsed to
violet for the frame and blue for
everything built, the page read better in one pass.

So before rendering, list the hues actually on the page and say out loud what
class of thing each one marks.

| Hues | What it means |
| --- | --- |
| One or two | The normal case. Reach for this first. |
| Three | A decision you can defend. Three genuinely different kinds of thing are on the page. |
| Four or more | Review whether the information needs that many categories; merge only redundant distinctions. |

The test is deletion: **recolor two things the same and see whether the page
loses information.** If nothing is lost, they were never different kinds, and the
second hue was there because the card needed to look distinct from its neighbor.
Distinctness is what shape, weight, fill against outline, and position are for.
Spend those before you spend a color.

Do not overtune this in the other direction. A page that really does hold four
kinds of thing gets four hues, and a monochrome page that hides a real
distinction is the worse mistake. The rule is that every hue answers "what kind
of thing is this", not that hues are expensive.

Two things that go with a color when you cut it: the legend row that justified
it, and any per-card modifier class left behind styling nothing. And a hue that
only ever appears once on a page is usually a fifth kind nobody needed, or the
most important thing on the page. Decide which before you keep it.

### Decide per box whether it needs a description. Do not default to yes.

The old rule here said every box gets a bold name and one line of detail, and
the effect was a caption under every chip on every diagram whether or not it
earned one. On the health-system deck the context band read `Ontology / the entities
your service lines use`, `Existing code / we read the code and the flow first`,
`Wikis and docs / the pages your team already keeps`. Both bands were cut to
bare labels and the
page got better immediately.

So ask it per box, and be willing to answer no:

| Ask | Give it a description when |
| --- | --- |
| Would a smart reader outside the team guess wrong? | The label is a term of art, an internal name, or a word this client uses differently. `Silver to gold gate`, `Digital twins`, `MCP server over the warehouse`. |
| Is the box making a claim the label cannot carry? | `Playwright, driven by the agent` needs the line, because the surprising part is that the agent runs it against code it just wrote. |
| Is this the row where the argument lives? | The gold layer, the validation gate, the thing the page is actually about. |

And leave it bare when:

- **The label is a plain noun the room already owns.** `Ontology`, `Existing
  code`, `Your APIs`, `Prompts`, `The command line`. A caption here restates.
- **The row label already said it.** If the left rail says `CONTEXT`, no chip
  inside it needs to explain that it is context.
- **Every other box in the band is bare.** Mixed treatment inside one band reads
  as unfinished. Bare and captioned bands can sit above each other; bare and
  captioned chips inside the same band cannot.
- **The description would only be the label reworded.** `Wikis and docs / the
  wikis and docs your team keeps` is the tell.

A band of five bare labels is a legitimate, finished-looking exhibit. It is
often the better one, because it lets the reader take the whole layer in at a
glance instead of reading five captions to learn nothing.

The same test governs the standfirst under a headline, the label above a card,
and the note under a chart. Write it if it carries something; delete it if it
sets up what the reader can already see.

A comparison is a diagram too, and the hard case is two things at wildly
different scales. **Do not reach for a magnifier callout, a scale break, or two
bars each normalized to its own total.** Both were tried on the same slide and
both were called confusing. What worked: put a single real frame behind the
comparison (a twelve-month calendar grid), draw both runs on it at true scale
with **the same color per phase in both rows**, and let the empty two thirds of
the second row carry the message in words. The color match does the "where the
time went" comparison for free, and the emptiness does the "how long" one.

### Generating a diagram, rather than a backdrop

Gemini can draw a real diagram, and the rule is not "never generate". The rule
is: **if HTML could have drawn it, HTML should have drawn it.**

A generated boxes-and-arrows chart adds nothing a `<div>` could not do, and it
loses editability, so it gets rejected. Generate only when the subject needs
illustration a browser cannot produce: a machine, a cutaway, an exploded
assembly, a physical metaphor with working parts. Then the picture is carrying
the mechanism rather than sitting behind it.

Three modes that are proven on a credentials deck:

1. **Annotated technical drawing, labels inside the image.** The winner. Ask for
   "a clean technical patent-style assembly drawing on a warm off-white
   background, thin dark navy line art with one accent color", describe the
   machine part by part left to right, and spell out each label with the words
   you want and a leader line ending in a dot. Gemini renders long uppercase
   labels legibly and correctly spelled. It sometimes duplicates a label; fix it
   with mode 2 rather than regenerating from scratch.
2. **Self-reference for a corrective pass.** Pass the previous output back with
   `--reference` and ask for one change only ("same drawing, same style, delete
   the duplicate INTENT label", or "identical layout, recolor to this
   palette"). Layout survives, the fix lands. This is how a diagram gets onto
   the deck's palette without redrawing it.
3. **Generated art plus HTML type.** Only when the art is itself a diagram. Art
   that is a *scene* with numbered pins laid over it reads as a background with
   homework attached, and was rejected on sight.

Pass real reference images with `--reference` when you have them; a client's own
good diagram is the fastest way to a matching one.

### Slice the band, never comma-delimit it

A layer in a diagram is made of parts, so draw the parts. A band whose payload is
`menu, cart, checkout, location, favorites, order history, recommendations,
observability` set as one bold line is a list pretending to be a picture: the
reader has to parse punctuation to count it. Eight chips inside the same band,
flexed to equal width, read at a glance and make the layer look like a system.

So when a diagram row carries four or more items, each item is its own chip. Keep
one caption line under the chips for the rule that governs them, and keep the
band's background so the layer still reads as one thing. Two or three words inside
a small provider box (`Maps, geocoders`) can stay a phrase; a full-width band
cannot. When you slice one band, slice the matching band on every other diagram in
the deck, or the pages stop looking like one system. `R17`.

### Give unrelated things 8px, and a legend 16px

`check` now reports `crowd` at MED: two unrelated text runs on the same line less
than 8px apart, or naked text pressed within 8px of a panel it does not belong to.
Nothing overlaps in either case, which is why it went unnoticed until somebody
said *"its technically not touching but needs reasonable padding."*

8px is the floor, not the target. A legend sitting under a row of cards wants 16px
or more, or it reads as a fifth row of the grid. Text inside its own painted box is
exempt: there the question is box-to-box spacing, which is what `collide` measures.

**Light by default.** A dark slide is for pacing, one in a set at most. Several
dark slides in a row read as a different deck.
