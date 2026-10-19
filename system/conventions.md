# Deck conventions

What the decks in this repo already agree on. **Nothing reads this file at build
time.** It is a reference, so a new deck starts consistent and so markup keeps
porting between decks.

There is deliberately no shared stylesheet. Decks styled for different clients
need to look different, and several do on purpose: one deck runs orange and
steel, two run their client's own brand, and the internal ones run firm indigo. That variation is the point. Each
deck owns its `slides.css` outright.

## What is genuinely universal

Measured across every `slides.css` in the repo, not asserted:

| Thing | Value | Agreement |
| --- | --- | --- |
| Canvas | `1280x720`, `position:relative`, `overflow:hidden`, white | 6/6 |
| Side margin | `52px` left and right, for the rule, the brand and the body | 6/6 |
| Headline face | Poppins, `font-weight:800` | 6/6 |
| Kicker | uppercase, tracked, `var(--muted)` | 6/6 |
| Print | `@page{size:1280px 720px;margin:0}` plus `page-break-after:always` | 6/6 |

Those five are the ones worth holding. A deck that breaks the 52px margin or the
canvas size will not port a single slide cleanly.

## The two lineages

Beyond that, the decks fall into two closely related groups. Neither is wrong.
Copy whichever the deck you are lifting from uses, and do not mix them inside one
file.

| | A: `10`, `12`, `13` | B: `09`, `11`, `15` |
| --- | --- | --- |
| `.rule` top | `36px` | `34px` |
| `.kick` | `12.5px` / `.16em` | `11.5px` / `.17em` |
| `h1` | `46px` / `1.05` | set per slide |
| `.body` | absolute box, `top:104px`, `bottom:52px` | per-slide positioning |

A is the tighter system: one `.body` box every slide lives inside, which makes
vertical rhythm automatic and is the better default for a new deck. B gives each
slide its own positioning, which suits decks with a lot of full-bleed or
diagram-led pages.

`system/starter/` ships lineage A.

## Token names that port

Markup moves between decks cleanly when the palette hooks have the same names,
even though the values differ per client. These are the ones every deck defines:

```css
--ink    --ink2     /* body text, and the darker heading ink */
--card   --bd --bd2 /* panel fill, border, stronger border */
--gray   --muted    /* secondary text, tertiary text */
```

Add the client accent on top with a deck-specific name (`--acc2`, `--steel`) and
keep a `-bg` and `-b` pair for its tinted panel and border. That is why a card
grid lifts from one client deck into the next and only needs new values.

## Structural rules that are not style

These matter more than any of the above and are enforced, in `slides audit`:

- Per-slide CSS lives in inline `<style>` blocks, so a bare `.foo{}` rule with
  layout properties restyles every other element reusing that name. Six real bugs
  came from this. Prefix per-slide classes.
- A block is deck-wide if it carries `data-shared` or sits before the first
  `<section>`. That is the right home for a utility two slides genuinely share.
- Every deck folder owns **real copies** of `fonts.css`, `slides.css` and its
  images. Never symlink. Headless Chromium follows symlinks so renders look fine,
  but a Windows browser opening over `\\wsl.localhost\` does not, and the deck
  loads with no CSS at all.

See `skills/slides/SKILL.md` for the full set.

## What survives the PowerPoint handoff

Decks go out as PDF and as `.pptx`, and the pptx is the one somebody else picks
up and edits. These six keep a deck fully native there. `./slides pptx <deck>
--check` enforces the first four and reports the last two.

- **Set type in HTML, never in SVG.** Diagram labels belong in positioned divs
  over the drawing. SVG text cannot become PowerPoint text, so every character
  of it is a label the recipient cannot change.
- **Every family used has an `@font-face`.** No `monospace`, no `system-ui`, no
  bare fallback doing real work: a generic family resolves differently on every
  machine and cannot be embedded.
- **Ship only the weights you set, and set only the weights you ship.** Asking
  for a weight `fonts.css` does not carry means Chromium synthesizes it and
  PowerPoint substitutes, and the two do it differently.
- **Prefer a face that can be embedded.** OS/2 `fsType` decides whether the deck
  can travel; print-and-preview faces make PowerPoint open the file read-only.
  Where the brand face cannot travel, map it to a stand-in in `system/fonts/`.
- **Rotate text by quarter turns only.** PowerPoint rotates shapes, so 90 and
  270 degrees are exact and arbitrary angles are not.
- **Keep gradients, shadows and photographic treatment on the background rather
  than on the text.** `background-clip:text` in particular forces those characters into
  the raster layer. On the background they cost nothing, because the background
  is a picture either way.
