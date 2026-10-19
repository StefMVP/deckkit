# Branding

Command working directories and inline paths follow the skill/project root unless stated otherwise.

## Brand: use the workspace identity

Read the relevant client/brand guide selected by the workspace's `REUSE.md`.
Use its actual identity, approved colors, mark variants and relationship language.
Keep those values and brand assets in the deck workspace, not in shared toolkit guidance.

Generic constraints: preserve mark aspect ratios, keep light/dark variants in the deck's
own assets, and verify the lockup remains legible at the intended output size. A named
client deck carries the client's mark; use the existing client-mark classes so R16 checks it.

## A client deck wears the client's brand. Do this first, not last.

**The single biggest miss recorded against this skill:** a whole client deck
built, reviewed and rendered in firm chrome with no client branding anywhere.
Nobody had to be told twice. `R16` now fails a `client-named` deck with no client
mark in it, but the rule is only a backstop. Set the brand up before writing any
copy, because the palette decides every panel, chip and legend color you are
about to write.

The first four things you do on a new client deck:

1. **Get the logo.** Search for it, download the real file, do not draw a
   substitute. Wikipedia's article infobox is the most reliable source
   (`upload.wikimedia.org/wikipedia/en/thumb/.../NNNpx-Name_logo.svg.png`),
   then the brand's own press or newsroom page. `curl -A "Mozilla/5.0" -L`.
   Trim to the alpha bounding box, and make a white version by forcing RGB to
   white and keeping alpha. Both files go in the deck's own `img/`. Never a
   symlink.
2. **Build the joint lockup in `.brand`:** firm mark, a 1px hairline, the client
   mark. `img.clogo` for light pages and `img.clogo-w` for dark, flipped in CSS
   under `.slide.dark`, both about 24px tall. `R16` looks for the `clogo` class,
   so use that name.
3. **Look up the brand colors** and rename the accent trio to them, keeping the
   token names (`--acc`, `--acc-d`, `--acc-bg`, `--acc-b`) so markup ports. Add
   the secondary as its own trio. Then decide what each color *means* before you
   use it: on the restaurant deck hunter green is the client and what already works,
   gold is attention and what is missing, graphite is the orchestration layer, red
   is a problem. A palette with no semantics reads as decoration.
4. **Set the dark surface to the brand's dark**, not the house near-black. A deep
   hunter green cover with a gold line drawing looks like the client. A near-black
   one looks like a template.

Use the relationship language approved by the workspace brand guide. On a client-named deck the
client's mark is the second half of the lockup; on an internal or
thought-leadership deck the workspace launch lockup stands alone.

## The cover is a claim and a date

About **30 words, total**. A kicker, one headline claim, a date. That is the
whole page. `R14` fails it over budget and fails it again if it finds a stat rail.

**No stat rails on covers.** Four big numbers with four captions under them turns
the one page whose entire job is to make somebody want the next page into a
dashboard, and every number on it is a number you have not earned yet. The
numbers belong on the pages that argue them.

Full-bleed generated art behind it is right, and it wants the same restraint:
one subject, flat line work, brand colors, and two thirds of the frame left
empty for the type. See "Every visual has to do work" for the prompt shape.

## The closing bar is not automatic

This covers the takeaway pill (`.foot`) and every full-width band along the
bottom of a page: the dark strip, the purpose bar, the "why we are here" panel,
the summary rail. **None of them is part of the page template.** Build the page,
then decide whether one line at the bottom is carrying something the page cannot
say on its own. Most of the time it is not, and the page is better with the space.

`.foot` is for the one thing you want the reader to do or believe. `R15` fires
when a pill repeats a number already on the slide, when a pill is two or more
figures with nothing to decide, and when more than half the main line carries one.

The line that got this rule written, quoted verbatim as the thing to never do
again: *"Operating cost falls from about $360K to about $90K on their own
numbers, and the pilot date is 11 December 2026."* Both facts were already on the
slide. Recite the page and the pill is padding.

It kept happening after that rule existed, because a bottom band drawn by hand
is not a `.foot` and the linter never sees it. Two decks in two days:
the energy growth deck carried bars restating the claims row directly above
them, and the health system's opening page ended in a dark **why we are here today** bar
saying what the headline and the cards had already said. Remove redundant
bottom bands; add one only when it contributes something the page needs.

So: a band at the bottom is a decision you can defend for that one page. Three
questions, and it goes if any answer is no.

| Ask | Kill it when |
| --- | --- |
| Does it say something no other element on the page says? | It summarizes the page. |
| Would the page be weaker without it? | It is filling space under short content. |
| Is it on a minority of the main line? | Three pages in a row already have one. |

The intent of a meeting belongs in the headline and the subhead, where the reader
starts. Restated in a bar at the bottom, it reads as a slide that did not trust
its own title.
