# Deck craft: how the top firms actually write

Read this **before** authoring a storyline or writing slide copy, not after.
Every rule below is checkable, and most of them come from published MBB /
Gartner practice. Sources at the bottom.

The failures that produced this file are named in the last section. They were
all failures of restraint, not of effort.

## Two things this file no longer decides

**Length.** The main-line budget comes from the deck's family, not from here.
A status review runs 5 to 12 slides, a capability deck 6 to 15, a pitch 8 to 18,
a thought-leadership piece 12 to 60. Declare the family in `deck.json` and
`slides audit` holds you to the right number. The 12 to 15 rule this file used to
state as universal was the pitch-deck budget wearing a crown.

**Structure.** The opening, the core moves and the close are family-specific and
live in `families/<id>.md`. A pitch opens with what we heard; a board deck opens
with the recommendation and the ask; a status deck opens with exceptions. Getting
this wrong is the single largest cause of a deck that feels off, and the research
names it as the top failure mode.

Everything else below is universal and still binds.

## Match the delivery mode

Read-alone remains the default. A customer PDF carries its own transitions,
definitions, captions and sources because it may arrive without a presenter.

For conference work, declare `contract.mode: live` and opt into the
`conference` production preset. Use 65 visible words as a density review trigger, not a composition limit. Put
spoken explanation in `data-notes`, which becomes PowerPoint speaker notes.
Keep metric baselines, windows and sample sizes on the slide, even live.
Use a separately authored customer leave-behind when the talk needs one;
do not force the presenter’s entire script onto the screen.

Production budgets live in `spec/production-presets.json`. `production.plan`
in deck.json opts into source hashes, title drift, illustration labels and
mode-specific checks. See `system/production/README.md`.

---

## 1. Structure the argument before you open the file

**Write the ghost deck first.** A ghost deck is the whole presentation as
nothing but action titles, one line per slide, no design. McKinsey calls it a
shell or skeleton; every MBB firm builds one. You write the answer, list the
three to five arguments that support it, and under each write the slide-level
titles that prove it. Then you read the titles end to end and fix the logic
while fixing it is still free.

Do this in a scratch file or in the response. Never start with HTML. When the
deck is being planned or restructured for somebody else to approve, the ghost
deck becomes a storyboard: one local HTML page, current state only, light, with
the titles at the top. The `storyboard` skill holds the format and the linter.

**Lead with the answer.** Barbara Minto's pyramid: you think bottom-up, you
present top-down. The governing thought goes on the cover and on the summary
page, not on slide 22 after the build-up.

**The governing thought is a claim, not a question and not a topic.**

| Weak | Strong |
| --- | --- |
| "Four questions that decide whether AI scales" | "The outcome moved, and the work changed" |
| "Our approach to modernization" | "Two releases a week, on the platform you already own" |
| "Market analysis" | "Target market is $2.4B, growing 18% a year" |

It has to pass the **elevator test**: sayable to a CEO in 30 seconds.

**SCQA frames the opening, in about three slides.** Situation (what they
already agree with), Complication (what changed), Question (implicit), Answer
(your claim). Nothing in the Situation should be new or arguable, or you have
started the fight before you have made the case.

**MECE, and cap it at five.** Supporting arguments must not overlap and must
cover the ground. More than five means you have not synthesized yet.

### The two tests that decide whether a deck works

- **Horizontal logic.** Read only the titles, top to bottom. Do they alone tell
  the whole argument? If a reader needs the exhibits to follow you, the titles
  are topics, not assertions.
- **Vertical logic.** For each slide: does the body answer "why should I
  believe the title?" If the exhibit does not prove the headline, one of the
  two is wrong.

Run both before rendering anything. `./slides names <deck>` plus a grep of the
`<h1>`s is enough to do the horizontal pass in one command.

---

## 2. Length: cut first, then cut again

**The budget is the family's, and `./slides audit` enforces it.** A partner's
rule of thumb is that ten slides get cut for every one that survives; decks have
grown ~35% longer while executive attention has dropped. Length is not
thoroughness, it is un-edited thinking.

**Everything else goes in an appendix, and the appendix can be huge.** Nobody
minds a 40-page appendix. They mind a 40-page main line. Order the appendix so
the most likely drill-downs sit at the front.

**One idea per slide.** If the action title needs an "and", it is two slides,
or it is one slide and you have not decided what the point is.

**One minute per slide.** If you cannot walk it in 60 seconds, it is too dense.

**Section dividers cost a slide each.** In a 14-slide deck, four dividers are
30% of the deck. Use them above ~20 slides; below that, let a map slide and a
per-slide section eyebrow carry the navigation.

**Merging beats deleting.** Two thin slides on one subject usually make one
good slide. Check for a merge before you cut content the client asked for.

**The page budget is words, not slides, and it is the one this repo keeps
missing.** A deck can sit inside its family's slide count and still be
unreadable. The numbers and the counting script are in `SKILL.md` under
`Copy rules`: 70 to 130 words on a normal argument page, 60 when a visual is
carrying the point, 180 anywhere as a hard ceiling. Two decks shipped at a
median of 250 with every per-slide rule green. Check the count before you render,
not after somebody reads it.

---

## 3. Action titles

Every slide carries a headline that states the takeaway, and it is the biggest
text on the page.

- **Assertion, never a topic.** "Q3 sales" is a label. "Q3 sales beat target by
  12% on enterprise deals" is a title.
- **Maximum 18 words, never more than two lines.** Line length tops out around
  72–84 characters before comprehension drops. `./slides check` flags a wrapped
  headline as HIGH for exactly this reason, so past about fourteen words the
  extra room has to be paid for: either break the line yourself with a `<br>`,
  or bring that deck's display size down.
- **Active voice, present or past, real verb.** "Revenue grew", not "revenue
  was grown", and never "revenue: an analysis".
- **Specific and quantified where you have a number**, and sourced. Never show
  a quantitative claim without a source line.
- **State a conclusion, not a process.** "We interviewed 40 clinicians" is a
  method. "Clinicians abandon the workflow at the third click" is a finding.

### Two shapes that sound like writing and are not

Both of these pass every other rule on this page. Both are caught now, `R09`
per slide and `R10` across the deck, because a deck shipped with eight of
eighteen headlines running them.

**The counted list.** "Ninety minutes, two questions, four decisions." Three
nouns with a number in front of each and a full stop on the end. It has rhythm,
so it feels finished, and it asserts nothing. Say it out loud to the person
chairing the meeting and you will hear it: nobody talks like that. They say "we
have ninety minutes and I want four decisions out of it."

**Stop counting things. This is the tic this repo reaches for hardest.** `R09`
only ever looked at headlines, so the same move went on living one line lower,
in standfirsts, chips and panel headings, until a reviewer read deck 21 and
counted eight pages of it. Their words, on the worst line: *"Six external feeds,
one shape for everything downstream. PERFECT example SIX ONE LOL!!! so bad."*
`R19` now covers all copy on the page and flags three shapes.

| Shape | Shipped | Write |
| --- | --- | --- |
| Inventory | "Our practice covers five capabilities." | "Modern development is what we do for clients." |
| N of these, one of those | "Six external feeds, one shape for everything downstream." | "Every source arrives in its own format and leaves in ours." |
| Counted opener | "Eight recent engagements, and most of them drew on more than one." | "These are recent engagements, and most drew on more than one part of the practice." |
| Counted opener | "Six engagements, and what came out of each." | "What came out of each engagement." |
| Counted list | "One day, four moves." | "From ask to build." |

The number is almost never the point. It is what gets typed when the point has
not been decided yet, and the exhibit under the line is already showing the
count, so the sentence spends itself telling the reader something they can see.

**A measured number is the opposite, and it earns the front of a sentence.**
"Seventy-six market programs, and none of them is code" stays, and so does
"2,184 runs" and "forty-five days". Those are findings. Five, six and four
things that we happen to have arranged in a row are an inventory. The rule the
linter implements: small round counts of our own parts are out, measurements are
in.

**The two-beat antithesis.** "Building got fast. Proving it did not." One of
these in a deck is a good headline and worth keeping. Six is a tic. The reader
stops hearing an argument and starts hearing a jingle, and the deck reads as
machine-written even when every individual line is true and well made.

The fix for both is the same, and it is not "write longer". It is **one finite
verb, one idea, and let the exhibit carry the second clause**. "Only one step in
the release got faster" beats "Output went up. The path did not widen" because
the slide underneath is already showing the second half.

**Vary the opening word.** Read the titles down the page and look at the first
word of each. If four of them open with a number, or every other one opens with
"The", the deck has a cadence problem even when no single line does.

### Clear beats short, and short is not the same as clear

Shorter is the house preference and it is still second to being understood. The
review that produced this section said it exactly: *"i do prefer titles shorter
than your default but you could be simplifying/shortening too much. CLEAR and
speak like a human."* Three titles had been cut until they named nothing.

| Cut too far | Clear |
| --- | --- |
| "We generated the playground in a day." | "We generated the CRM playground and toolkit in a day." |
| "Product prototypes in real code with engineering." | "Engineering starts from a screen the business already approved." |
| "We built this platform with AI at every stage." | "Agents built this platform, layer by layer, in forty-five days." |
| "A green job with no data still pages somebody." | "Our alerting knows what each flow should produce." |

The test is not word count, it is whether the line names **the subject and what
happened to it**. "We generated the playground" leaves out what the playground
is for. "Product prototypes in real code with engineering" is a job description
with no outcome in it. Both passed every other rule on this page.

Practically: **8 to 17 words**, and under about seven the line has usually
dropped either the subject or the mechanism. The ceiling went up a fifth in
August 2026 because titles were being cut back until they named nothing, and the
words are there to be spent on the subject and the mechanism rather than on
qualifiers. Read it as a sentence somebody
would say standing up, to the person who has to act on it.

**If clarity needs two more words, buy the room rather than cutting the
meaning.** A wrapped headline is a real defect, but the fix is often type size,
not vocabulary: deck 21 moved `h1.sm` from 40px to 36px deck-wide and every
title got the space it needed. Change the size once, for the whole deck, so
headlines stay one system.

---

## 4. Voice: how these firms actually talk

This is where decks go wrong most often, and it is not about vocabulary. It is
about **saying the thing once**.

- **Sentences average 18 words. Nothing over 30.** Short declaratives read as
  confidence. Long ones read as hedging.
- **Say it once.** Setup sentence, then the claim, then a restatement of the
  claim is three sentences doing one sentence's work. Cut the setup and the
  restatement. If the headline already says it, the body must not say it again
  in longer words.
- **Plain words.** No jargon the audience would not use out loud. If a term is
  genuinely necessary, define it the first time.
- **Write it the way you would say it standing up.** Read the line aloud. If
  you would not say it to the person's face in a meeting, rewrite it.
- **Concrete beats abstract.** "A denominator agreed before the build" beats
  "a measurement framework aligned to strategic objectives."
- **Name the actor. No analogies, no scene-setting.** `R20`. Somebody did
  something, so say who and say what. "The room sees three versions the same
  day" and "Their CRM became a place you can look around" were both pulled off
  deck 21 with the instruction *"STOP talking about a room, speak cleanly and
  straightforward, NO ANALOGIES."* An abstraction cannot see, hear, walk or
  want. A reader asked to picture a place has been given a mood instead of a
  fact.

  | Shipped | Write |
  | --- | --- |
  | "The room sees three versions the same day." | "Product prototypes in real code with engineering." |
  | "Their CRM became a place you can look around." | "We built a read-only window into the live CRM." |
  | "The integration guide writes itself." | "The integration guide comes off the system." |
- **Say the industry term.** `R21`. "Every engine that talks to the outside has
  a twin" came back as *"outside is weird, its like integrations right? thats
  the kind of language that makes us look stupid."* The audience is engineers
  and the people who run them. They have a word for the thing, so use it:
  integration, connector, endpoint, deployment, pipeline. **If you do not know
  the term, ask. Do not invent a friendly stand-in.** Real jargon is not the
  problem and stays: happy path, green build, blast radius, a job that reported
  success. The problem is the paraphrase that is vaguer than the word it avoids.

  | Shipped | Write |
  | --- | --- |
  | "Every engine that talks to the outside has a twin." | "Every integration has a twin we run ourselves." |
  | "What it talks to" as a column head | "What it integrates with" |
  | "A green job with no data still pages somebody." | "Our alerting knows what each flow should produce." |
- **Kill the throat-clearing.** "It is worth noting that", "in order to",
  "leverage", "robust", "seamless", "holistic", "empower", "unlock". These
  signal AI or filler, usually both.

Repo-specific rules that stack on top of this, and are non-negotiable:

- **No em dashes. Ever.**
- **US spelling. Always, everywhere, no exceptions.** Slide copy, storyboards,
  notes, these files, and anything said back to the user. `artifact`, `program`,
  `color`, `recolor`, `gray`, `labeled`, `organize`, `center`, `judgment`. The
  word list is `SWAPS` in `tools/usspell.py`, `R18` fails the build on it, and
  `./slides spelling --fix <path>` rewrites any file in place.
- **No "X, not Y" constructions.** Rewrite as "X rather than Y" or split it.
- **Plain active "we" voice.**
- **Never write a word to satisfy the linter.** If `L24` says a page is thin,
  either the page is missing a real point or it is a cover and the rule is
  wrong. Say the missing thing, or fix the rule. Padding a slide is how the
  register below gets on the page.
- **No sales-desk register.** `R08` is a HIGH and gates the build.

### The register that gets a line deleted on sight

These are not AI tells. They are worse: nobody in the room talks like this, and
a consulting leader reading them hears a vendor. The full list is `DESK_TALK` in
`tools/contentlint.py`. The shape of it:

| Do not write | Write |
| --- | --- |
| "nothing to re-procure halfway through" | what the client actually has to do again, or nothing |
| "a single pane of glass" | what they can finally see |
| "one throat to choke", "land and expand", "wallet share" | never, this is internal sales talk |
| "our value proposition" | just state the value |
| "trusted advisor", "end-to-end excellence" | show it rather than claiming it |
| "low-hanging fruit", "boil the ocean" | name the fix, name what is out of scope |
| "mission critical", "future-proof", "strategic imperative" | say what breaks without it, say what it survives |

The test: read the line aloud to the most senior person who will see the deck.
If you would not say it to their face in those words, it does not go on a slide.

**Where this came from.** August 2026, the cover of a
credentials deck read "The client buys one engagement and one
number, so there is nothing to re-procure halfway through." Nobody asked for
that claim. It was invented to clear an `L24` body-length warning that was
firing only because the slide had not declared `data-role="cover"` yet. Two
rules changed as a result: `L24` now skips any `data-nofoot` page, and `R08`
fails the build on the register itself.

### The register a CEO or a CFO actually reads, `R22`

August 2026, on the energy growth deck. Every per-slide rule was green and the
reviewer's note was that the language did not sound like it came from inside the
business. None of these phrases is an AI tell and none of them is wrong. They are
what a deck reaches for when it wants to sound important, and an executive has
heard every one of them from a vendor that week.

| Do not write | Write |
| --- | --- |
| "moving the needle" | the number that moves, and by how much |
| "table stakes" | what the market now requires of us |
| "unlock value" | what gets earned, and by whom |
| "best in class", "world class" | the benchmark, and where we sit against it |
| "next generation", "cutting edge" | what is new about it |
| "game changer", "paradigm" | what changed |
| "synergies" | the cost or the revenue that moves |
| "deep dive", "double click" | what you will actually look at |
| "north star" | the target, and the year |
| "secret sauce" | the capability, by name |

The list is `EXEC_FILLER` in `tools/contentlint.py`. The test is the same as
`R08`: read the line to the most senior person in the room. A CFO does not
mind a number they dislike. They mind a sentence with no number in it.

### Say it the way the sector says it, `R23` and `R24`

Two rules for a deck sold into a specific industry. They were written for energy
and DER work, and the shape generalizes: **use the precise term the audience uses
every day, and expand an acronym once.**

`R23` flags the loose word where the sector has a precise one. `SECTOR` in
`tools/contentlint.py` holds the map.

| Loose | Precise |
| --- | --- |
| "energy market" | wholesale market, or retail market |
| "power prices" | capacity, energy or ancillary prices |
| "power company" | utility, and say IOU, municipal or co-op |
| "turn on the assets" | dispatch |
| "green energy" | clean energy, or name the program |
| "energy usage" | load, or consumption |

Real terms of art stay and should be used freely: behind the meter, load shed,
baseline, settlement, curtailment, nomination, ancillary services, capacity
obligation, state of charge, telemetry.

`R24` is a deck-level check. If `VPP`, `DER`, `DERMS`, `BESS`, `ISO`, `IOU`,
`ELCC`, `MILP`, `AMI`, `MDM` or `PPA` appears anywhere in the copy and is never
spelled out anywhere in the deck, it fails. One expansion, on the first page
that uses it, is enough. The reader inside the product org loses nothing and the
reader outside it stops guessing. `ACRONYMS` holds the map, so a deck in another
sector swaps the dictionary rather than the rule.

### Two more shapes that read as amateur, `R11` and `R12`

Both were added August 2026 after a deck shipped with three of one and two of
the other. Neither is an AI tell. They are the difference between a page that
reads like McKinsey, Bain or Deloitte wrote it and a page that reads like a
startup landing page, which is the register this repo keeps drifting into.

**The maxim.** "The proof is the estimate." "The factory is the asset."
"Governance is the product." Definite article, copula, definite article, full
stop. It scans, so it feels finished, and it leaves the reader nothing to agree
or disagree with. A partner reading it cannot act on it, cannot argue with it
and cannot repeat it to their client without sounding like a poster.

The fix is always the same: **say what the mechanism is.**

| Maxim | The claim underneath it |
| --- | --- |
| "The proof is the estimate." | "A month of real delivery is what we price the rest of the build against." |
| "The factory is the asset." | "The platform keeps earning after the hours stop." |
| "Governance is the product." | "Their rules run as checks in the pipeline rather than sitting in a document." |

The metaphor variant is the same tic wearing a coat: "the language of trust",
"the currency of attention", "the architecture of change". Same fix.

**Knocking the format.** "A working web app rather than another slide." "A demo
beats a deck." "Not a PowerPoint, real software." Every one of these is being
read, in a deck, by somebody who makes their living writing decks. It insults
the reader to buy a point that would have landed on its own. Name what was
delivered and stop:

> We put a pod on it for a month, and their own people have used what came out.

That line used to read "One pod, one month, and working software their own
people have used", which `R19` now flags: it opens on a tally and the two counts
are on the exhibit anyway.

The same instinct produces "instead of a report and a second sale". The second
sale is a real commercial point and it survives; the swipe at the report does
not. Write "on the same engagement, with no second sale".

### Trimming, worked

> Two things have to be true. The outcome moved. The work actually changed.
> Almost every AI program can build now. Far fewer can prove the first, and
> almost none can prove the second. A point of view on how we would prove both,
> and make them repeat.

Forty-eight words to make one point. The first sentence is a label for the two
that follow it, so it goes. The last sentence restates the first two. What
survives:

> **The outcome moved. The work changed.**
> Two things worth proving. Most AI programs prove neither. Here is how we
> would.

---

## 5. Client-specific vs. thought leadership

A deck that reads a client's own document back at them is a hard close, and it
reads as one. Their gate names, their org bodies, their seat counts, their use
case list, their internal team names: each instance is a small claim that you
have already been hired.

- **Thought-leadership deck:** main line is generic and second person ("your
  review panel", "the platforms you run"). The hard-fit detail proves you did
  the reading, so keep it, in the appendix, where a drill-down question lands
  on it.
- **Proposal or SOW:** the reverse. Name everything.

When the brief is "share our perspective, do not sell", grep the main line for
their proper nouns before you ship. If a slide only works with their names in
it, it belongs in the appendix.

---

## 6. Exhibits

**Pick the chart from the message, not from the data.** Zelazny's five
comparisons, with the words in your headline that signal each:

| Comparison | Trigger words in the message | Usual form |
| --- | --- | --- |
| Component | share, percentage of total | pie, stacked bar |
| Item | larger than, ranked, smaller than | bar |
| Time series | grew, fell, trend, since | line, column |
| Frequency distribution | spread, range, concentration | histogram |
| Correlation | varies with, drives, relates to | scatter |

The wrong chart type is an analytical error, not a cosmetic one.

**Other rules that hold across all three firms:**

- The title interprets, the exhibit proves. Do not repeat the exhibit's label
  in the title.
- Three to four colors maximum. Accent color highlights the point being made,
  it is not decoration. Red means bad, never "the third series".
- Two fonts maximum, and never vary size for the same element type.
- Source line on every quantitative claim. Illustrative numbers must say so.
- White space is a choice. Dead space at the bottom of a slide is not: it means
  the content is mis-sized. The linter cannot see it, so read the PNG.

Firm signatures, if you need a register to aim at: McKinsey is minimal and
asymmetric, exhibit about two thirds of the page, title carrying the
interpretation. BCG is denser, two-column, parallel reading of exhibit and
text. Bain is white space, selective red, and explicit connective logic
between consecutive slides.

---

## 7. What went wrong on the health-system deck, so it does not repeat

Concrete failures from a real build, August 2026:

1. **Built 53 slides, then 27 in the main line, then had to halve it to 14.**
   No ghost deck, no length budget agreed up front. Cost two full rebuilds.
   → Fix: write the titles first, agree the number before building.
2. **Framed the deck as "four questions that decide it."** That is an
   abstraction, and the client said so bluntly. The actual promise was "ensure
   the outcome and ensure the activation."
   → Fix: the governing thought is a claim. If it is a question, you have not
   found it yet.
3. **Cover ran 48 words to make one point.**
   → Fix: read it aloud. Cut every sentence that sets up or restates another.
4. **Main line read their blueprint back at them** on a deck explicitly briefed
   as perspective rather than sell.
   → Fix: grep for their proper nouns before shipping.
5. **Four CSS collisions and two dropped style blocks** when merging decks.
   → Fix: `./slides audit` now catches all six classes of that bug. Run it, and
   note that `build` gates on it.
6. **Kept dividers at 14 slides**, which would have been 30% of the deck.

## 8. What went wrong on the bank workshop deck

August 2026, and worth its own entry because every per-slide rule passed.

7. **Eight of eighteen headlines ran the same two rhetorical shapes**: the
   counted list and the two-beat antithesis. Read one at a time each was
   defensible. Read end to end the deck sounded like advertising rather than
   like a consultant, which is exactly what the reader noticed first.
   → Fix: `R09` and `R10` now catch it, and section 3 above names both shapes.
   The linter could not have caught this per slide, because the defect only
   exists at deck scale. Read the titles end to end before rendering, out loud.
8. **`is_claim` waved the worst offender through.** A verbless headline of six
   or more words ending in a full stop was treated as a claim, an escape hatch
   built for "Two segments, eighty percent of growth." The counted list walks
   straight through it.
   → Fix: `counting_list()` runs alongside `is_claim` rather than inside it, so
   the escape hatch keeps working for the headlines it was written for.

## 9. What went wrong on the restaurant deck, so it does not repeat

Four findings from one review, all now enforced by `R13` to `R16`.

**The deck had no client branding.** Twelve pages, three rebuilds, a full layout
pass, and the header still read firm only. The reviewer's words: *"you didnt
brand this deck [client] at all weirdly enoug."* Brand the deck before writing
copy, not after: get the real logo, build the joint lockup, take the palette from
the client's colors, and set the dark surface to the client's dark. It also
makes the copy better, because a palette with meanings assigned decides what each
panel is for.

**The cover carried a stat rail.** Four numbers, four captions, a three-line
standfirst. Called out by quoting it back verbatim. A cover is a kicker, a claim
and a date, about thirty words, and generated art with two thirds of the frame
empty. Numbers go on the pages that argue them.

**The copy talked about the client in the third person.** "Their ask" as a
section label, "their gap" as a status chip, "the PRD" in a kicker, "on their own
numbers" in a footer. It came from writing the deck as an internal read and then
promoting it. When the audience changes, sweep the pronouns on purpose, including
`data-section`, and pull anything genuinely internal out of the file rather than
into the appendix.

**Footers restated the page.** *"Operating cost falls from about $360K to about
$90K on their own numbers, and the pilot date is 11 December 2026."* Both facts
were already on the slide. The takeaway pill is for the one thing you want the
reader to do or believe, and it belongs on a minority of pages. The same goes for
any hand-built band along the bottom of a page, which the linter cannot see: see
"The closing bar is not automatic" in `SKILL.md` before you draw one.

The fifth finding was length, and it is in `SKILL.md`: nineteen pages became
twelve became fourteen, and the fix was four versions of one slide instead of
four slides. First pass is 5 to 11.

## 10. Run humanizer, every deck, before rendering

The `humanizer` skill is a required step in the edit loop in `SKILL.md`, not a
thing to reach for when a deck "has a lot of prose". The rules on this page and
in the linter are the slide-specific subset. They gate the build, and they still
miss most of what makes a page read as machine-written.

What the linter cannot see and humanizer can: rule-of-three padding, negative
parallelisms, tailing negations bolted onto a clause, `-ing` phrases added to
fake depth, aphorism formulas, elegant variation, false ranges, filler and
hedging, and manufactured punchlines where every sentence lands like a closer.
Every one of those has shipped on a deck here.

Run it in file mode over `deck.html`, apply what it returns, then re-run
`./slides check`. Humanizer does not know the repo rules and will sometimes
reintroduce an em dash.

## 11. What went wrong on the bank proof deck, deck 21

August 2026. Seventeen pages, every rule green, and the review was two messages
of shouting. Both findings are about the same thing: reaching for a shape
instead of deciding what the sentence says.

9. **Eight pages counted things.** Five capabilities, eight engagements, six
   feeds, seven markets, twelve flows, four failures, four decisions, three test
   surfaces. Read one at a time each was true. Read together the deck was an
   inventory with a rhythm, and the reviewer quoted "Six external feeds, one
   shape for everything downstream" back as the perfect example of it.
   → Fix: `R19`, across all copy rather than headlines only, plus the table in
   section 3. Measured numbers are exempt, because those are findings.
10. **Two headlines were scenery.** "The room sees three versions the same day"
    and "Their CRM became a place you can look around." The instruction was to
    speak cleanly and straightforwardly, with no analogies, and to say what the
    people actually do: product prototypes in real code with engineering.
    → Fix: `R20`, and the actor rule in section 4.

Neither could have been caught by reading one line. Both were obvious reading
the titles end to end, which is the pass this repo keeps skipping.

---

## Sources

- [Pyramid Principle, Minto](https://thinkinsights.net/insights/minto-pyramid-principle) and [how consultants structure arguments](https://deckary.com/blog/pyramid-principle-consulting) — governing thought, MECE, five-argument cap, horizontal and vertical logic, elevator test
- [Consulting slide standards](https://deckary.com/blog/consulting-slide-standards) — 15-word titles, two-line max, one insight per slide, the "and" test, 60-second rule, 3–4 colors, two fonts, mandatory source lines
- [McKinsey / BCG / Bain visual style](https://poesius.com/blog/consulting-slide-design-mckinsey-bcg-bain-guide) — per-firm density, color and title conventions
- [Action titles](https://highbridgeacademy.com/slides-mastery-how-action-titles-transform-business-presentations/) and [MBB slide structure](https://deckary.com/blog/pillar-consulting-presentations-guide) — assertion over topic, title-only readability
- [Ghost decks](https://a1slides.com/ghost-deck-presentation-structure/) and [McKinsey shell decks](http://workingwithmckinsey.blogspot.com/2013/07/McKinsey-presentations-ghost-decks.html) — storyboard before design, decks lengthening while attention shrinks
- [SCQA in MBB storytelling](https://www.theanalystacademy.com/powerpoint-storytelling/) and [SCQA framework](https://managementconsulted.com/scqa-framework/) — the opening three slides, nothing arguable in the Situation
- [Zelazny, Say It With Charts](https://www.informit.com/articles/article.aspx?p=170392&seqNum=30) — five comparison types and their trigger words
- [Plain English guidance](https://www.editorgroup.com/writing/how-to-use-plain-english-to-improve-your-writing/) and [plain language for expert readers, NN/g](https://www.nngroup.com/articles/plain-language-experts/) — 15-word average sentence, 30-word ceiling, jargon rules
