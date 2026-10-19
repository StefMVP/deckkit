---
name: writing-rules
description: >-
  Learn linting rules from what this repo has actually fixed. Use when asked to
  add, change or justify a content rule, when the linter feels wrong or noisy,
  when a review keeps catching something the linter misses, or when picking which
  writing standard a deck should be written to. Covers the rule miner, the
  evidence test a rule has to pass, the profile system, and how the guidance
  loads per deck.
---

# Rules come from the edits, not from taste

This repo has 42 content rules and 18 profile checks. Every one of them exists
because somebody fixed the same thing twice. The mistake to avoid is adding the
43rd because it sounded right in a conversation, and the second mistake is
leaving a rule in place after people have quietly started editing around it.

So there is a measurement. `./slides mine` reads every prose edit in the
history of every deck, lints both sides of each one, and asks the linter to
explain the change.

```bash
./slides mine                    # every deck, writes private/learned/mined.json
./slides mine --deck 14          # one deck
./slides mine --show             # read the last report back, no re-mining
./slides mine --candidates       # only the edits no rule explains
./slides mine --rule R19         # the actual pairs behind one rule, both ways
```

Three numbers come out, and the second one is the reason to run it.

| Output | What it means |
| --- | --- |
| **Evidence** | A rule fired on the old line and not the new one. A human made exactly the fix this rule asks for, without being asked. |
| **Counter-evidence** | A rule fires on the *new* line and not the old one. A human edited **toward** what the rule flags. That is a false positive with a witness. |
| **Unexplained** | The line changed and no rule can say why. Each one is a rule nobody has written yet. |

As of 22 August 2026: **170 edits, 11 rules with evidence, none with net
counter-evidence, and 133 edits no rule explains.** The linter is not wrong. It
is just quiet about most of what we actually fix.

## Select the relevant procedure

Reuse guidance already loaded for this task. Read the required procedure before its
first use; reload only if it changed or is missing from the current context.

- When adding or evaluating a lint rule: read [references/workflow-lint-maintenance.md](references/workflow-lint-maintenance.md).
- When judging a rewrite or a rule that cannot be linted: read [references/workflow-judgment.md](references/workflow-judgment.md).

## A count is a reason to look. It is never permission to act.

**Always read the pairs before touching a rule.** `./slides mine --rule <id>`
prints them. Two real cases from the first run, both of which would have caused
damage if the number had been trusted on its own:

- **L24 came back with seven counter-evidence hits against one confirmation.**
  It read as a rule seven people had edited around. Reading the pairs showed all
  seven were humans *tightening* a paragraph, and L24 fired because the miner
  lints one paragraph in a synthetic slide, and a slide holding only that one
  tightened paragraph really is underweight. The rule was right and the
  measurement was wrong. The fix went into `PAGE_SCOPE` in `tools/mine.py`,
  which now excludes every rule whose subject is the page or the deck rather
  than the text run.
- **R02 came back 2 against, 1 for.** One of the two was a human rewriting
  `Quality is not a phase — it is continuous.` into `Quality is continuous, not
  a separate phase.` They took R02's warning in order to clear R01's error on
  the em dash. That is somebody correctly preferring a firm rule to a style
  rule, not evidence against R02.

If the counter-evidence pairs show a human clearly wanting what the rule
forbids, the rule is wrong or too broad. If they show the human doing something
else and the rule catching them in passing, **narrow the pattern, do not delete
the rule.**

## Picking the standard a deck is written to

Thirteen published standards are distilled in `spec/standards/`, each fetched
from source with its license recorded. Five profiles compose them. A deck
declares one as `writing_profile` in its contract; absent means the default.

```bash
./slides principles <deck>       # only the guidance that applies to this deck
./slides profiles                # every profile and what it changes
./slides profiles controlled     # one, in full
./slides standards show <id>     # one published standard and its rule table
./slides standards fetch         # refresh the sources
```

**Read one profile's section and stop.** That is the whole point of the system:
`skills/slides/standards.md` holds all five, and reading all five is how
a board deck ends up written like a runbook. `./slides principles <deck>` prints
exactly the one that applies.

The default, `house`, is Assertion-Evidence plus Minto plus BLUF. It is not
a new position: it is a name for what `craft.md` already required, which is why
no existing deck changed behavior when profiles arrived.

**Five rules no profile can switch off:** em dashes, client names on a deck that
is not client-named, the client in the third person, a client deck with no
client mark, and British spelling. Those are rules of this firm rather than
preferences of a standard. `./slides doctor` fails a spec that tries.
