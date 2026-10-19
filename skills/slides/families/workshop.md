# Workshop / Facilitation Deck

`workshop` &middot; Collaboration

**Exercised once**, on deck 16 for a regional bank in August 2026: a ninety-minute two-topic session. The notes at the bottom are what that build actually taught, and they override the blueprint where they disagree.

**Main line budget:** 5 to 11 slides on a first pass. `slides audit` enforces that for every family in this repo; the research range for this one was 10 to 30. Everything else goes behind the appendix divider, which can be enormous.

---

**Outcome:** Enable a group to produce decisions, options, or artifacts during a structured session.  
**Audience:** Cross-functional participants, leadership team, subject-matter experts  
**Mode:** Projected live; minimal read-alone burden  
**Typical length:** 10-30 facilitation slides plus worksheets  
**Title voice:** Instructional and energetic; every slide should tell participants what to think about or do next.

**Opening sequence**
1. Session title
2. Outcomes and decisions
3. Agenda and working norms
4. Starting hypothesis / context

**Core sequence**
1. Input stimulus
2. Exercise instructions
3. Capture template
4. Synthesis checkpoints
5. Decision criteria

**Close**
1. Decisions
2. Open issues
3. Owners and next steps
4. Feedback

**Must contain:** Outcomes, Timeboxes, Instructions, Capture mechanism, Decision rule.  
**Common failure:** A content-heavy readout presented as a workshop; unclear exercises and no designed decision moment.  
**Routing prompts:** What artifact will participants create? | What decision can be made in the room? | How will input be captured?  
**Research anchors:** [S04] [S03]

---

## The trap this family sets, and the ratio that gets you out

The blueprint's named failure mode is "a content-heavy readout presented as a
workshop", and the first build walked straight into it: 19 main-line pages for
90 minutes, 11 of them ours to talk to. Every page was good. The deck was still
a presentation with two exercises stapled on.

**The number that matters is not the slide count, it is the talk ratio.** Write
the run sheet as a minute-by-minute table with a "who is talking" column before
you defend the length. If our column has more minutes than theirs, cut exhibits
until it does not. The rebuild landed at 13 pages, five of them ours, roughly 25
minutes of us and 55 of them.

Three moves did most of the cutting:

- **Two content slides, then an interaction.** Both halves now run card,
  diagnostic, mechanism, exercise. Anything that did not fit that rhythm was a
  candidate for the appendix rather than for compression.
- **Open with a question the room answers**, not with a framing exhibit. The
  evidence slide that used to open each topic became appendix material and a
  pre-read. Their answer to "how long does a finished change wait, and what is
  it waiting for" is better framing than any chart we could have shown them,
  and the disagreement in the room is the most useful thing in the first half.
- **The appendix is a pull deck with an index.** Twenty-one pages, and a table
  in the run sheet mapping each likely objection to the page that answers it.
  That is what lets the main line stay short: nothing was deleted, it was moved
  behind a question.

**Put the timings and the objection map in a run sheet, not on slides.**
`facilitator-notes.md` beside `deck.html` holds the minute-by-minute, the two
opening questions, what to do when the room is quiet, and the objection index.
Logistics on a slide is the presenter talking to themselves in public.

## What the first build taught

**Name the decisions on slide two, and number them.** The session ran on four
numbered decisions. They appear on the agenda slide, again on each topic card,
again as the payoff line of each exercise, and again as the rows of the closing
table. That repetition is the spine, and it is the thing that stops a working
session drifting into a presentation.

**Merge outcomes, agenda and norms into one slide** when the session is under
two hours. Three separate opening slides is 15% of a ninety-minute deck spent
before anything is said.

**Timebox twice.** The agenda slide carries the block (35 minutes), and inside
each block a three-line breakdown that adds up to it (10 stimulus, 12 exercise,
13 synthesis). The exercise slide then repeats its own split (7 in pairs, 5 read
back). Participants pace themselves when the arithmetic is visible.

**A topic card earns its slide here**, unlike a divider in a pitch deck. It
carries the timebox, the question on the table and the two decisions that half
produces, so it is a working slide rather than a bookmark.

**The capture table goes on the exercise slide itself**, beside the
instructions rather than after them. Columns, one empty example row in italic
gray, and a red strip underneath naming which decisions the table feeds. That
layout is `.woex` / `.woclk` / `.wotb` / `.wodr` in the bank workshop deck, and
it is worth lifting wholesale.

**Exercise instructions are numbered steps with a verb first**, four at most,
each with one line of detail. "Score each layer honestly" then the definition of
partial. Anything longer does not survive being read aloud once.

**Leave the last column empty on purpose.** The evidence slide in that deck
carried our measured numbers in one column and an empty "your number" column in
the next, which is what the exercise then fills. It converts a credentials
exhibit into a worksheet without changing a word of the evidence.

**A workshop deck still has to survive being forwarded.** Ours is read-alone
like every other deck here, so the stimulus slides carry their sources and the
exercise slides carry enough that somebody who missed the session can still run
it. The blueprint's "minimal read-alone burden" is wrong for this repo.
