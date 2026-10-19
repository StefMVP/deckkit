---
name: deck-second-pass
description: "Review a finished deck the way it gets reviewed here, before a human has to. Runs the deterministic checks, then the four judgment sweeps that catch what the linter cannot: branding, audience voice, length and slop. Use after a deck renders clean and before showing it to anybody, or when asked to review, tighten, or second-pass a deck."
---

# Second pass on a deck

A deck that renders clean is not a deck that survives review. Every finding in
this file came from a real review of a deck that had already passed `check` with
zero highs.

For an explanatory page in a flagship deck, a picture that displaces the needed
explanation is a required revision, even when it is attractive and fits. Judge
covers, dividers and closing pages against their orientation or emotional job.
Likewise, identical empty layouts are not a successful live adaptation merely
because the copy is shorter. Review the sequence as well as individual pages:
what changes in viewpoint, visual emphasis and understanding? Compare actual
renders with the chosen quality reference. Report the largest communication gap
separately from overlap and export defects. Technical validity is never evidence
of user acceptance or visual preference.

Work on one deck only. `export SLIDES_DECK=<deck>` first.

```bash
SLIDES_DECK=01-acme ./slides audit 01-acme
SLIDES_DECK=01-acme ./slides check 01-acme
SLIDES_DECK=01-acme ./slides storyline 01-acme
SLIDES_DECK=01-acme ./slides spelling 01-acme
```

Fix everything those report before starting. They are the floor, not the review.

During construction, use `./slides secondpass <deck> --mode iterative`: inspect
the actual renders against the deck's compositional quality bars and return only
the largest remaining gap plus evidence and what must not regress. The builder
chooses the fix. For promotion, use `slides improve prepare` and two fresh
critics in swapped A/B order. Keep these cheap iterative passes distinct from
the five-sweep final review below.

---

## Sweep 1. Brand and chrome

Open the first render and look at the top-left corner before reading a word.

- **Is the client's mark there, beside ours?** On a `client-named` deck a header
  in firm chrome alone is the single most-cited miss in this repo's history. The
  convention is `img.clogo` and `img.clogo-w` inside `.brand`. `R16` catches a
  missing one; it cannot catch a wrong or stretched one.
- **Does the palette belong to the client?** Not "is it tasteful". If you swapped
  the logo for a different company's, would anything else have to change? If not,
  the deck is a template with a logo on it.
- **Do the colors mean something, and the same thing on every page?** Write the
  legend out: green is what already works, gold is what is missing, graphite is
  the layer we own, red is a problem. Then check every panel against it.
- **Dark surfaces:** the client's dark, not the house near-black.
- **Assets are real files in this deck's own `img/`.** Never a symlink, never a
  path into another deck.

## Sweep 2. Who is this for, in the copy

Read every line as the person who will be sitting in the room.

- **Third person about the client.** "Their ask", "their plan", "their gap",
  "the PRD", "the prospect". `R13` catches the common shapes on a `client-named`
  deck. Also read `data-section` labels: that is where "Their ask" survived a
  full review.
- **Anything internal.** Conflict checks, staffing worries, what we may say about
  another client, pricing we have not agreed. It does not belong in the appendix,
  it belongs in `internal-notes.md` beside the deck. An appendix gets read.
- **A competitor's name**, anywhere, including the appendix. Industry label only.
- **Us-first openings.** A pitch whose first substantive page is about our firm
  has already lost. Check the first page after the cover.

## Sweep 3. Length and duplication

- **Does the length fit the declared family and delivery mode?** `audit` reports
  the applicable budget. Cut redundant pages or combine related claims when that
  improves the argument; preserve a distinct visual beat when it earns its place.
- **Four versions of one slide, or four slides?** When the job is to show one
  thing, variations of that one page are right and a supporting cast is not. Label
  them Option A to D in the kicker so a reader knows to choose.
- **Any page that only sets up the next page?** Keep it when orientation or pacing
  warrants a separate beat; merge it when it merely delays the point.
- **Does the appendix earn each page?** Every page has to be one somebody pulls up
  in the room. Three tables that could be one table are one table.

## Sweep 4. Slop

The word covers a specific set of things, all of which have been sent back here:

- **Stat rails on the cover.** A cover is a kicker, a claim and a date.
- **Takeaway pills that recite the page.** `R15` catches numbers already on the
  slide and pills that are all figures. It cannot catch a pill that simply says
  nothing, so read them all and delete the ones that would not change a decision.
- **Explanatory prose next to a diagram that already explains itself.** If the
  structure is the argument, the paragraph beside it is noise.
- **A comma-delimited list inside a diagram band.** Four or more items means four
  or more chips. If you slice one band, slice the matching band on every other
  diagram in the deck. `R17`.
- **Things a few pixels apart.** `check` reports these as `crowd` at MED. The
  floor is 8px between unrelated elements, and a legend under a row of cards wants
  16px or it reads as another row.
- **Generated art that is a backdrop.** Mood is worth about one slide in ten. If a
  slide claims how something works, the picture has to carry the mechanism. See
  the slides skill, "Every visual has to do work".
- **Gradients on type, multi-stop gradients on bars and cards, feather-style
  stroke icons as the visual for a concept.** All three have been rejected on
  sight.
- **Hedging and setup sentences.** "It is worth noting", "this slide shows",
  "in order to". Run `humanizer` over any page with a paragraph on it.
- **Counting instead of claiming.** "Our practice covers five capabilities",
  "six external feeds, one shape for everything downstream". `R19` catches the
  three shapes; read the standfirsts end to end anyway, because a deck can pass
  every page and still read as an inventory. Measured numbers are fine and
  belong at the front of the sentence.
- **Scenery and folksy paraphrase.** "The room sees three versions", "talks to
  the outside", "a place you can look around". `R20` and `R21`. Name the actor,
  then use the word the audience uses: integration, connector, pipeline.

## Sweep 5. What the renders show

This is `review.md` Pass 3 and it is the pass people skip. Read the PNGs, not the
HTML.

- **Space and emphasis.** Distinguish deliberate negative space from an unfinished
  composition. Enlarge or reframe the focal element when hierarchy is weak; do
  not fill a quiet page with cards or captions merely to occupy the canvas.
- **Three-second test.** Headline, then one thing. If your eye has nowhere to go,
  the hierarchy is flat.
- **Consistency.** Keep recurring navigation and semantic styles consistent.
  Vary headline and exhibit scale to serve emphasis and pacing. Keep number and
  date formats consistent.
- **Leftovers.** Placeholder text, a TODO source line, a page that was meant to be
  deleted, an option that was meant to be chosen.

---

## Report

Group findings by sweep, most severe first, and for each one give the page, the
quoted line or the element, and the fix in one sentence. Then apply the fixes and
re-run `check`. Do not rewrite the deck's argument in a review pass: if the
argument is wrong, say so in one finding and stop.
