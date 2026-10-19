# Review passes

Some content rules cannot be checked by a script. They are the ones tagged
`"kind": "critic"` in `spec/rules.json`, and this file is where they live.
`./slides doctor` prints how many there are; do not restate it here.

These are deliberate passes, not something `build` runs. Run pass one when the
storyline is drafted, passes two and three before the deck ships.

**When a slide survives a review, write down why, in one sentence.**

```bash
./slides examples --slide <deck>/<slide> --why "<what this page does>"
./slides examples --missing            # the ones still without a note
```

`why` is the only column in `private/ours.csv` that helps choose between two
similar pages, and it is the one that tends to stay empty. Use
`./slides examples --missing` for the current count instead of copying a live
inventory number into guidance. Every other column is derived from the deck and
can be regenerated. This one cannot, because it is the judgment the review just
produced, and it is worthless a week later when nobody remembers which of the
three platform pages was the one that landed. Say what the page does that the
next one like it should also do, not what it is about.

**Before pass one, and again before the deck ships, run the `deck-second-pass`
skill.** It covers what this file does not: branding and chrome, whether the copy
addresses the audience or discusses it, length and duplication, and the specific
list of things this repo calls slop. Those four sweeps exist because a deck passed
every rule below and still came back with five findings, the first of which was
that it carried no client branding at all.

---

## Pass 1. Storyline critic

**Input:** `slides storyline <deck>`, or `storyline.md`. Titles only. Do not open
the deck, do not look at a render. If you find yourself wanting to, that is
already the finding: the titles are not carrying the argument.

Covers L03, L04, L15, L17.

1. **Read the titles end to end.** Can you reconstruct the situation, the
   complication, the answer, the proof and the ask from nothing else?
2. **Where is the bridge missing?** Point at the two consecutive titles where the
   reader has to supply a step you did not give them.
3. **What repeats?** Two titles making the same claim in different words is one
   slide, and usually the weaker of the two survives.
4. **Where is the answer?** If the governing claim first appears past the third
   slide, the deck is built bottom-up and needs inverting.
5. **Is there a point of view?** A pitch that only restates the client's
   situation has not earned anything. Name the belief the buyer has to adopt.
6. **How much background before the answer?** For a decision deck, more than one
   slide is usually too much.

Output a numbered list of the titles you would change and why. Do not rewrite the
deck.

---

## Pass 2. Vertical critic

**Input:** each PNG in `<deck>/renders/`, alongside its title. One slide at a
time. This pass needs the render, not the HTML: you are judging what a reader
sees, and the source does not tell you that.

Covers L05, L06, L18, L21, L22, L25.

For each slide, three questions:

1. **Does the body prove the title?** Not "is it related to". If the title claims
   a cause and the exhibit shows a correlation, one of the two is wrong.
2. **Is it doing one job?** If you can name two, it is two slides.
3. **Is the visual load-bearing?** Would the argument survive deleting it? If
   yes, it is decoration and it is costing you the reader's attention.

Then the ones specific to a role:

- `status`: is this variance and intervention, or a diary of activity?
- `roadmap`: is there a dependency, an outcome and an owner, or only dates?
- `case`: baseline, result, timeframe, and enough context to judge comparability?
- `value-bridge`: does the bridge start from a stated baseline?

---

## Pass 3. Rendered QA

**Input:** the PNGs again, this time for what the linter cannot measure. This is
step 6 of the editing loop and it is the one people skip.

Covers L24, L26, plus everything geometric that is legal but wrong.

- **Dead space.** Content stopping 150px above the footer means the slide is
  mis-sized. `check` will never tell you: the geometry is legal. This is the most
  common defect in this repo and it was the defect in the first cut of
  `system/patterns/deck.html`, on all sixteen slides.
- **Does the point land in three seconds?** Look at the render the way an
  executive skims a PDF. Headline, then one thing. If your eye has nowhere to go
  after the headline, the hierarchy is flat.
- **Read-alone test.** Cover the headline. Can you still tell what the page is
  claiming? Every deck here is written read-alone, because the PDF gets forwarded
  whether or not that was the plan.
- **Consistency across the deck.** Same element, same size, every slide. Number
  formats, date formats, units and color meanings identical throughout.
- **Anything left over.** Placeholder text, `[bracket]` tokens, a slide that was
  meant to be deleted, a source line that says TODO.

---

## The score, if you want one

`spec/contract.json` carries the weighted rubric from the research: decision
clarity 18, storyline logic 18, evidence quality 15, audience relevance 12,
actionability 12, slide-job discipline 8, mode fitness 7, writing quality 5,
visual integrity 3, traceability 2.

The research suggests 85 with no unresolved errors as a release bar. It is
useful for arguing about a deck with someone else, and close to useless as a
number you assign yourself. The three passes above are the real instrument.
