# Copy

Command working directories and inline paths follow the skill/project root unless stated otherwise.

## Content rules

`./slides audit` runs every deterministic rule in `spec/rules.json` once a deck
has a contract. Do not restate the count here: it moves, and a file that is
visibly stale in the countable places gets trusted less in the uncountable ones.
`./slides doctor` prints the live number. The rules cover topic titles, headline length, a missing ask, a pitch that opens
with the seller, em dashes, "X, not Y", British spelling (`R18`), AI-tell
vocabulary, sentence length, client names, archetype membership, counted-list
headlines, maxims in place of claims, copy that knocks the format, one rhetorical
shape dominating the main line, copy that counts its own parts instead of
claiming something (`R19`), scene-setting and analogies in place of a named
actor (`R20`), folksy paraphrase where the industry term exists (`R21`), "we
build the X that does Y" (`R26`), and the
four review findings that produced `R13` to `R16`: the
client discussed in the third person, an overloaded cover, a takeaway pill that
recites the page, and a client deck with no client branding. `R16` is static and only
asks whether the mark is in the markup; whether it is big enough to read is the
geometry linter's `mark` finding. `build` gates on
HIGH.

The rules that need judgment are not in the linter, on purpose. They are tagged
`"kind": "critic"` in `spec/rules.json` and they live in `review.md` as three
named passes. A linter that guesses at "does the body
prove the title" produces noise, and a noisy linter gets switched off.

`python3 tools/test_lint.py` runs the fixtures. The negative ones are the
valuable half: each is a false positive this linter produced against a real deck.

### Which standard is this deck written to

A deck's contract may declare a `writing_profile`. Absent means `house`,
which is a name for what this file already required: Assertion-Evidence titles,
a Minto argument, a BLUF ask. Four other profiles exist for the decks that are a
different job, and each switches on its own checks and relaxes the rules its
standard genuinely disagrees with.

```bash
./slides principles <deck>       # only the guidance that applies here
./slides profiles                # all five, and what each changes
```

**Do not read all five.** `standards.md` holds them because it is generated from
the spec, and reading the lot is how a board deck ends up written like a runbook.

Five rules no profile can switch off: em dashes, client names on a deck that is
not client-named, the client in the third person, a client deck with no client
mark, British spelling. See the `writing-rules` skill for how a rule gets added,
changed, or retired, and for why the answer is never "it sounded right".

## Copy rules

**Start every copy edit with two commands, not with a sentence.** Run
`./slides principles <deck>` for the 50-odd lines this deck is actually written
to, and `./slides check <deck>` for what is already wrong with it. Writing first
and checking after is how a sentence the linter had already flagged got promoted
to a slide's lead: R19 was firing on it the whole time, in output nobody read.

**Rewrite the element, never the slide.** A slide is several separate text
elements and a diagram's step captions are three of them. `./slides judge units
<deck>` lists what can actually be substituted. Joining a slide's prose into one
paragraph and improving that produces copy that cannot be applied, and smoothing
the rhythm of captions that were clipped on purpose is what makes copy read as
generated.

The full treatment is in `craft.md`. The hard constraints:

- No em dashes. Ever.
- **US spelling, always, everywhere. There is no exception and it is not a
  preference.** This is a US firm selling to US clients, so a British spelling
  reads as somebody else's document. It applies to slide copy, storyboards,
  storyline files, notes, commit messages, these skill files, and anything you
  say back to the user. The whole list is `SWAPS` in `tools/usspell.py`, and
  `R18` fails the build on any of it. The ones that keep slipping through here:

  <!-- spelling-ok:start, because this table has to print the words it bans -->

  | Never | Always |
  | --- | --- |
  | artefact | **artifact** |
  | programme | **program** |
  | colour, recolour, coloured | **color, recolor, colored** |
  | grey, greyed | **gray, grayed** |
  | labelled, modelling, travelled | **labeled, modeling, traveled** |
  | organise, prioritise, recognise, optimise, normalise, and every other -ise | **-ize** |
  | organisation, modernisation, and every other -isation | **-ization** |
  | centre, licence, defence, judgement | **center, license, defense, judgment** |
  | analyse, synthesise, emphasise | **analyze, synthesize, emphasize** |
  | neighbour, behaviour, favour, labour | **neighbor, behavior, favor, labor** |
  | whilst, amongst, learnt | **while, among, learned** |

  <!-- spelling-ok:end -->

  Sweep any file or folder, and fix in place:

  ```bash
  ./slides spelling <deck>            # a deck, or any path: a storyboard, a skill file
  ./slides spelling --fix <path>      # rewrite in place, keeping capitalization
  ```

  Two escape hatches, for the two cases that are real. `lockup-colour.png` is a
  filename on disk and is allowed by name. `data-spelling-ok` on an element, or
  the token `spelling-ok` anywhere on a line, skips it, which is for a proper
  noun that genuinely spells itself that way.
- No "X, not Y" constructions. Use "X rather than Y", or split the sentence.
- **Do not chop a sentence on a comma to make it shorter.** `R27`. This is the
  single most frequent defect in copy generated here, and it is invisible one
  line at a time: "Rebuilt in Excel every season, per program", "Pairing on the
  same ticket, in your repository", "What done says, written in week one and
  cleared at handoff". Each one is a sentence whose verb was traded for a comma
  to hit a word count. Commas are fine. Comma-glued fragments are the tell, and
  `R27` measures them on the fragments only, where prose keeps its punctuation.
  The fix is nearly always **more** words: let it be a sentence.
- Plain, active "we" voice. No AI-tell vocabulary (leverage, robust, seamless,
  holistic, empower, unlock, delve).
- **No maxims.** "The proof is the estimate", "The factory is the asset",
  "Governance is the product". Definite article, copula, definite article, full
  stop. It scans and asserts nothing. Say what the mechanism is. `R11`.
- **Never knock the format.** "rather than another slide", "beats a deck", "not
  a PowerPoint". The audience is consultants reading a deck. Name what the
  client gets and let the contrast land on its own. `R12`.
- **Stop counting things.** `R19`, and it is the tic this repo reaches for
  hardest. No inventory ("our practice covers five capabilities"), no "N of
  these, one of those" ("six external feeds, one shape for everything
  downstream"), and nothing opening on a bare count ("eight recent engagements,
  and most of them..."). The exhibit already shows the count, so the sentence
  has to say something the reader cannot see. A **measured** number is the
  opposite and belongs at the front: seventy-six rule sets, 2,184 runs,
  forty-five days. Small round tallies of our own parts are the defect.
- **Name the actor. No analogies, no scene-setting.** `R20`. "The room sees
  three versions the same day", "their CRM became a place you can look around".
  A room cannot see and a system is not a place. Say who did what: "product
  prototypes in real code with engineering".
- **Never write "we build the X that does Y."** `R26`. The noun is a placeholder
  and the clause behind it is doing its job: "we build the tracker that reads
  adoption per use case", "we build the system that writes it". Nobody says this
  out loud. Either the noun is specific enough to stand alone, or the sentence
  takes a verb: "we read adoption per use case, from the product". A relative
  clause after a *specific* noun is good English and stays legal, so "the use
  case that exposes the gap" is fine.
- **Say the industry term.** `R21`. "Every engine that talks to the outside has
  a twin" is the word integration being avoided, and it reads as though we do
  not do the work. Real jargon stays: happy path, green build, a job that
  reported success. **If you do not know the term, ask rather than inventing a
  friendly stand-in.**
- **Action titles: an assertion, 8 to 17 words, at most two lines.** Shorter is
  preferred and clarity outranks it. A title has to name the subject and what
  happened to it: "we generated the playground in a day" and "product
  prototypes in real code with engineering" were both cut back until they named
  nothing. Under about seven words, a title has usually dropped the subject or
  the mechanism. If two more words are what makes it clear, buy the room in type
  size for the whole deck rather than cutting the meaning. `craft.md` section 3.
- Sentences average 18 words. Nothing over 30. Do not hit the average by
  splitting a sentence on a comma: see `R27`.
- Match the existing kicker / headline / sub structure of neighboring slides.

### Word budget per page, and it binds

Two decks for the same bank shipped in August 2026 carrying **250 words on the median slide**,
worst pages at 390. Every per-slide rule passed. Nobody reads a page that long,
so they read nothing and wait for the speaker, which makes the deck worse than
no deck. Budgets, counting everything the reader sees except code and captured
artifacts:

| Page | Words | Notes |
| --- | --- | --- |
| Cover | 35 | Kicker, claim, date. Numbers belong on the pages that argue them. |
| Divider | 12 | |
| Argument page | 70 to 130 | The normal case. |
| Artifact-led page | 60 | A capture, chart or diagram is carrying the point. Do not narrate it. |
| Evidence or appendix page | 180 | The only place density is earned. |
| Anywhere | **200 hard ceiling** | Over this, the page is two pages or a paragraph you should say out loud. |

**These numbers went up in August 2026, and the reason is the thing to remember.**
The old budget was 60 to 110 with a 40-word artifact page, and the effect was not
shorter writing. It was chopped writing: a sentence cut into comma-glued
fragments so the count would come down. "The entities and the names your service
lines use, held in your version control." "Rebuilt in Excel every season, per
program." "Set in week one, moved only by the owner, in writing." Every one of
those is a sentence that lost its verb to save four words, and `R27` now flags
them. Preserve complete sentences when tightening copy.

So the budget and `R27` move together. **When a chunk trips `R27`, the fix is
almost always to give it two or three more words and let it be a sentence, not to
cut it further.** The ceiling still exists because a 390-word page is real and
nobody reads it. It is just no longer tight enough to make chopping the cheapest
way out.

**The budget is prose, and a diagram's labels are not prose.** This was the other
half of the same mistake. The old counter flattened a whole slide, so a governed
data-layer page with forty labeled chips reported 388 words and looked like a wall
of text, when the prose on it is one headline and one line of standfirst. A page
scored that way can only be brought inside the budget by making the diagram worse,
which is the opposite of what this repo wants. So count the two separately:

| What | Counts as | Budget |
| --- | --- | --- |
| Headline, standfirst, body paragraphs, footer, sentences inside a card | **prose** | the table above |
| Chip labels, table cells, legend items, axis and row labels, captions | **the exhibit** | 200, and it is a smell rather than a gate |

The practical test is reading the page out loud. What you would say is prose and
counts. What you would point at is the exhibit. Median prose across the main line
stays under 130. Count before you render:

```bash
./slides words <deck>
```

More words is almost never the fix. If a page feels thin, the point is missing,
not the prose. See `craft.md` section 4.

### Run `humanizer` over the body copy before you render

Not optional, and not only when the deck "has a lot of prose". Draft the copy,
then run the `humanizer` skill in file mode over `deck.html` and apply what it
returns. The linter catches em dashes, maxims and counted lists; humanizer
catches the register problems underneath them, which is where these decks
actually fail: rule-of-three padding, negative parallelisms, tailing negations,
`-ing` clauses bolted on for depth, aphorism formulas, and manufactured
punchlines. Then re-run `./slides check`, because humanizer does not know the
repo rules and can reintroduce an em dash.

### Professional is the default register

These decks are read by managing directors and client executives. Write the way
a partner talks in a meeting: plain, declarative, specific, unhurried. What that
rules out, on every deck, without being asked:

- Staccato drama. "Hold it on screen and shut up." "Then stop talking." One
  short sentence for emphasis is fine. A run of them is a pitch video.
- Slang and internal shorthand on the page. "the money slide", "the killer
  chart", "wtf". Those belong in the conversation, never in the file.
- Second-person instruction to the reader about how to feel. State the fact.
- Exclamation, italics for emphasis, or bold used to make a flat line land.

## Never talk about the client in the third person

A deck the client reads says **we** and **you**, and names things plainly. It
never says "their ask", "their plan", "their own numbers", "their gap", "the
PRD", "the prospect". `R13` fails all of those on a `client-named` deck.

This happens for one specific reason: an internal read gets promoted to a client
deck and nobody sweeps the pronouns. So sweep them deliberately when the
audience changes, and check `data-section` labels too, which is where "Their ask"
survived a full review.

Two more things go with the pronouns when a deck turns client-facing:

- **Anything internal comes out of the deck entirely.** Conflict checks, crew
  availability, what we may say about another client: that is a note beside the
  deck (`internal-notes.md`), not an appendix page. An appendix gets read.
- **A competitor's name never appears**, even in the appendix, and "the
  comparable build" gets an industry label. See `evidence.md`.
