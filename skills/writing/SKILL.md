---
name: writing
description: Lint, review, tighten, rewrite or give feedback on prose against this repo's writing standards, on any document rather than only a deck. Use when writing or editing a memo, README, PR description, proposal, client email, note or post, when asked to rewrite, polish, edit, tighten, critique or second-guess copy, when the text is pasted straight into the chat with no file, or when a document needs to hold to a published standard like plain English or BLUF. For a rendered deck use `deck-second-pass`; to strip AI tells from text that has no standard to hold it to, use `humanizer`.
---

# Writing outside a deck

The rules this repo enforces on slides were mostly never about slides. Fifteen
published standards, eighteen deterministic prose checks, a banned-word list and
a US spelling sweep all read plain text. `lint` points them at a document.

```bash
lint notes.md                              # findings, for a person
lint notes.md --profile plain-regulated    # turn on the rest
lint notes.md --json                       # for an agent to act on
lint notes.md --review                     # what a linter cannot judge
lint notes.md --fix                        # spelling only, rewritten in place
lint --profiles                            # what you can declare
lint --scan                                # this repo's own docs, against their ceilings
```

`lint` is on PATH globally and resolves its own symlink, so it runs from any
directory rather than only this repo.

## Pasted text has no path, so give it one

Most requests arrive as text in the chat rather than as a file. `lint` takes a path and
only a path. Write the paste out and lint that:

```bash
cat > /tmp/paste.md <<'TXT'
<the text, verbatim, no reflowing>
TXT
lint /tmp/paste.md --review
```

Then lint the rewrite against the same profile and show both runs. The rewrite
is the deliverable and the temp file is scaffolding, but the two runs are what
turns "I tightened it" into a number that moved.

## What is not prose

Fenced code, inline code, tables and block quotes are dropped before any rule
reads the document. That decision lives in `textparse` alone, so every rule
inherits it without knowing it exists. A quote is somebody else's writing and
the author cannot fix it. A document that explains a rule has to quote the shape
the rule bans. A linter that fires on the example teaches the reader to ignore
it.

The exemption does not reach unquoted self-reference, and that residue stays in
the count on purpose. `lint --scan` holds every document this repo ships to a
ceiling in `spec/budgets.json`, which is a measured value plus headroom rather
than a quality claim, and which only moves down.

## The bargain

**A document with no `--profile` gets the firm rules and spelling and nothing
else.** That is deliberate and it is the same trade the deck contract makes: an
opt-in linter gets adopted, and one that fires on everything gets switched off.
Declare a profile when the document has a job that a standard describes.

| Profile | For |
| --- | --- |
| `house` | The default voice. Assertion-evidence, Minto, BLUF. |
| `plain-regulated` | Anything procurement, legal or compliance signs off. |
| `task-guidance` | Runbooks, enablement, how-to. |
| `controlled` | Reference tables, field definitions, glossaries, interface contracts. |
| `house-creative` | The one page in ten that has to make somebody want the next one. |

## Two outputs, because there are two readers

`--json` is for an agent. One record per finding with `severity`, `rule`,
`block`, `line` and `message`, plus a `measured` block and a `worst` severity.
Ordering is deterministic, so diffing two runs is meaningful. The exit code is
non-zero on a HIGH, so it drops into a hook unchanged. No prose: the agent
decides, the linter does not argue.

```bash
lint notes.md --profile plain-regulated --json | jq '.findings[] | select(.severity=="HIGH")'
```

`--review` is for a person. It reports the countable shape of the prose first
(sentence-length median and p90, how many run over 25 words, paragraph length,
how many headings carry a verb), then the profile's voice cards, then the five
questions no linter can answer, with the document laid out underneath so they
can be answered against it. It is labeled judgment, so it is never mistaken for
a check that passed.

## `humanizer` is a different job

`humanizer` strips AI tells: the vocabulary, the cadence, the chatbot artifacts.
It reads text rather than files and it answers *does this sound machine-written*.
This skill holds prose to a declared standard and answers *does this hold up*.
The two overlap on vocabulary and almost nowhere else.

Route on what was asked rather than on what the text looks like:

| Ask | Skill |
| --- | --- |
| "make this sound less like ChatGPT", "de-slop this" | `humanizer` |
| "tighten this memo", "review this PR description", "is this plain English" | this one |
| "give feedback on it", where *it* is a rendered deck | `deck-second-pass` |

A paste that is plainly AI-flavored and carries no standard is `humanizer`
first, then `lint --profile` on the result. Running them the other way round
wastes the profile: the tells go, and the standard was never applied.

## What it will not do

Roles, archetypes, length budgets, covers, footers and confidentiality are deck
rules and are unreachable from here on purpose. If a rule only makes sense on a
page with a headline and an exhibit, it belongs in `slides audit`.

**Do not add a rule here that is not already earning its place on a deck.** The
general half is a strict subset. That constraint is the only thing stopping this
from becoming a second product with its own backlog.

## Adding a rule

Same route as any deck rule: the `writing-rules` skill. A rule needs evidence
from real edits before it is written, and a rule that needs judgment stays a
critic pass rather than becoming a noisy check.
