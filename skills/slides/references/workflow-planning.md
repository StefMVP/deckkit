# Planning

Command working directories and inline paths follow the skill/project root unless stated otherwise.

## Discover workspace-specific capabilities

Before planning a new or recurring presentation, read `REUSE.md` in the resolved
deck workspace when present (`SLIDES_DECKS`, otherwise the sibling `decks/`
directory). Follow the relevant local client/domain guide for reusable scripts,
assets and source references. Keep subject-specific builders and client guidance
in that workspace; only domain-independent tooling belongs in Deckkit. Reuse a
capability when it fits the current brief, not an old page list by default.

## Classify before you write

The one thing that decides whether a deck works is settled before any HTML
exists: **what kind of communication job is this?** A board decision, a pitch, a
status review and a workshop are different products with different openings,
evidence burdens, lengths and closes. Mixing them is the largest single cause of
a deck that feels wrong in a way nobody can name.

So the order is:

```
classify -> contract -> storyline -> archetypes -> slides -> render -> review
```

**A deck with no contract is fine.** It renders, audits and builds exactly as it
always did, and all the content rules stay silent. That is deliberate: fifteen
decks predate this system and none of them needed converting. Add a contract when
you next work in a deck, not before.

## The page list comes from the audience, never from another deck

Before the first page exists, write down what this audience asked for, in their
words, one line each. That list is the page list. If a page cannot be traced back
to a line on it, the page does not go in. This is the same discipline as the
contract, applied one level down, and it is the check that was missing when the
two worst rebuilds in this repo happened.

**Copy the craft, never the page list.** When somebody points at a deck and says
that one is good, what they are pointing at is craft: one real throughline,
hand-built diagrams, real artifacts, crisp chrome, no invented numbers, a word
budget that holds. Port all of that. The pages themselves were chosen for a
different room. In August 2026 the health-system deck got rebuilt by lifting five
pages of platform mechanics out of the regional-bank deck and recoloring them.
They rendered beautifully and answered nothing anybody had asked for: the bank
wanted the mechanics of agent-written code, the health system wanted to know how
you prove an AI program worked in a hospital. Same craft, different deck.

**Read the client's own documents first, and extend their argument.** A blueprint,
a strategy memo, a workshop deck. Quoting their thesis back and taking it one step
further is the difference between perspective and a pitch, and it means nothing on
the page can be dismissed as a framework we brought with us. Use their role names,
their routing framework, their vocabulary. On the health-system deck this changed four
pages out of eleven and was the single largest improvement in the rebuild.

## Where to read next

| You are | Read |
| --- | --- |
| Writing any copy at all | **`craft.md`**, before the first edit |
| About to write copy on a specific deck | run **`./slides principles <deck>`** and read only what it prints |
| Planning or restructuring a deck before it exists | the **`storyboard`** skill |
| Starting or restructuring a deck | `families/<id>.md` for its family |
| Deciding what a slide is for | `archetypes.md` |
| About to draw a shape you have drawn before | `system/patterns/deck.html`, and `./slides examples --exhibit <motif>` |
| Putting a number or a client name on a slide | `evidence.md` |
| Finishing a deck | `review.md` |
| Adding or arguing about a lint rule | the **`writing-rules`** skill |
| Wondering why decks look the way they do | `../../../system/conventions.md` |

`craft.md` holds four rules regardless of family:

1. **Ghost deck first.** Every action title as one line, read end to end, fix the
   logic. No HTML until the titles alone tell the argument.
2. **The governing thought is a claim**, not a question and not a topic.
3. **Say it once.** Sentences average 18 words. Cut anything that sets up or
   restates its neighbor.
4. **The main line is short and the appendix can be enormous.**

**First pass is 5 to 11 main-line pages, whatever the family.** That is the
budget `audit` enforces, and it is a repo override on the longer research ranges,
which are kept in `spec/families.json` under `length_slides_research`. It exists
because first drafts here reliably came back at nineteen pages and got cut to
twelve in review, twice. Build the short version, then earn extra pages by
showing the argument needs them.

Corollaries, all of them things that were cut by hand before this was written:

- **Four versions of one slide beats four slides.** When the ask is "show the
  platform", build the same page several ways, number them Option A to D in the
  kicker, and let one be chosen. Do not build a page each for coverage,
  economics, the risk view and the plan around it.
- **A page that only sets up the next page is not a page.** Merge it.
- **An appendix is not a parking lot.** Every appendix page still has to be a
  page somebody would pull up in the room. Three pages of requirement tables
  became one two-column table and lost nothing.

## The storyline

`storyline.md` beside `deck.html` is the ghost deck as a file: one line per
slide, `name | role | title`. Write it before the HTML. `./slides storyline`
prints the deck as titles only, which is the horizontal-logic read, and diffs the
file against the built deck in both directions. `--write` backfills one from a
deck that already exists.
