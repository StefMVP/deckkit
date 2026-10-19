# Lint Maintenance

Command working directories and inline paths follow the skill/project root unless stated otherwise.

## Adding a rule

1. **Find it in the unexplained pile.** `./slides mine --candidates`. Groups are
   keyed by what changed: `passive-to-active`, `count-removed`,
   `label-to-claim`, `noun-to-verb`, `joined-sentence`,
   `third-person-removed`. A group with four or more edits behind it is a rule
   worth writing. A group of one is an anecdote.
2. **Decide whether it is universal or a profile's.** Does every deck in this
   repo want it, whatever standard it is written to? If yes it is an R-rule in
   `tools/contentlint.py`. If it belongs to a particular standard, it is a
   P-check in `tools/profilelint.py` and it goes in that profile's `checks`.
   Most new rules are the second kind. Getting this wrong is how a linter starts
   telling a runbook to write like a board deck.
3. **Write the check, closed-list style.** Morphological guessing mislabels
   constantly and one false positive on a good line is how a linter loses the
   room. Prefer an explicit word or phrase list over a clever pattern, and
   measure `slide.prose` rather than the whole slide: flattening a slide turns a
   diagram's chip labels into one 200-word run-on.
4. **Add fixtures both ways.** A case that must fire, in `tools/test_lint.py`
   or `spec/benchmark/cases/`, and at least one that must not. The negative
   fixtures are the valuable half: each is a false positive that would otherwise
   come back.
5. **Register it in the spec.** An entry in `spec/rules.json` with `standards`
   naming which published standard states it, or an empty list if this repo
   invented it. Then attach it to whichever profiles run it.
6. **Regenerate the guidance and run the gates.**

```bash
./slides principles --write-skill        # rebuild the standards skill from spec
python3 tools/test_lint.py               # the fixture suite, count printed at the end
python3 tools/test_profiles.py           # 15 benchmark cases, known-gap count asserted
./slides doctor                          # spec counts, profile validation
./slides mine                            # does the new rule pick up evidence
```

Step 6's last line is the real test. A rule that explains edits already in the
history was worth writing. A rule that explains none of them is a guess, and it
should carry a comment saying so.

## Three tiers of linting, and why there are three

A word ban is the bluntest instrument in the linter and the first thing somebody
switches off. "Pod" is the right word on eight decks here and the wrong one on a
deck for a client who calls them squads. A single global list cannot hold both.

| Tier | Where it lives | Switched off by |
| --- | --- | --- |
| **Firm rules** | `spec/profiles.json`, `firm_rules` | Nothing. Em dashes, client names on the wrong deck, the client in the third person, a client deck with no client mark, British spelling |
| **The standard's rules** | the deck's `writing_profile` | Declaring a different profile |
| **This deck's rules** | the `lint` block in `deck.json` | Itself |

```json
"lint": {
  "allow": [{"word": "bespoke", "why": "quoted verbatim from the client's own RFP"}],
  "ban":   [{"word": "pod",     "why": "they call them squads"}],
  "off":   [{"rule": "P16",     "why": "the seven-item list is deliberate and the exhibit is the next page"}]
}
```

**Every entry needs a reason.** An override with no `why` is indistinguishable
from somebody silencing a warning they did not want to read, and in six months
nobody can tell which it was, so `audit` reports the missing reason as a finding.
A deck cannot switch off a firm rule; the attempt is reported instead of obeyed.

### The word lists carry their own exceptions

GOV.UK bans `deploy` and then says *unless it's military or software*. It bans
`leverage` unless the financial sense, `key` unless it unlocks something,
`impact` unless a collision. Those clauses are in `context_exceptions` in the
standard file and they are honored, because this is a software firm and a rule
that flags every `deploy` will be ignored along with everything around it. A
capitalized use mid-sentence is also skipped: `Transform` is a practice in this
firm and `transform` is a word on the list, and a linter that cannot tell a name
from a verb loses both arguments.

## Are we overlinting? Measure it

```bash
./slides mine --audit                # the deck in hand
./slides mine --audit --all-decks    # every deck, read-only
```

**One deck at a time is the default, here as everywhere.** Linting is about the
deck in front of you, and nothing in this toolchain reaches into another deck
unless asked. `--all-decks` is the exception and it earns it: a fire rate needs
breadth to mean anything, and it writes nothing into any deck.

Evidence and fires are kept apart for the same reason. **Evidence is a property
of a rule**, so it is mined across every deck once into `mined-all.json`.
**Fires are a property of this deck.** Holding both in one file was a real bug:
scoping a run to one deck overwrote the corpus with that deck's handful of edits,
and the audit then judged every rule against almost no evidence.

Evidence answers "did a human ever make this fix". It does not answer "how often
does this rule shout at copy nobody wanted to change", and the second question is
the one that decides whether the linter survives. The audit counts what every
rule fires on across every deck today and sets it against what the history
confirms.

| Verdict | Meaning |
| --- | --- |
| earning it | Confirmed by real edits, and firing at a rate the evidence supports |
| watch | Fires well above what history confirms |
| noisy | Fires often, never once confirmed. Read it |
| unconfirmed | Fires a little, confirms nothing. Usually fine, sometimes a hint |
| dormant | Nothing fires and nothing confirms. Dead weight |
| contested | Edited toward more often than away from |
| not measurable by mining | A page or deck rule. Adding a missing ask is not a prose edit, so no history could ever confirm it. Not a suspect |

The first audit ran at **0.41 findings per slide** and convicted two rules. One
fired twelve times in a single deck and nowhere else: that deck sets 10 and
10.5px type on eight pages, which is a type scale somebody chose rather than
eight separate squeezes, so the rule now treats a size recurring on three or more
pages as a decision and reports it as information. The other was a check of mine
that flagged five appendix pages for having label headlines, when this repo has
always held that an appendix page may be a label, because nobody reads an
appendix front to back. Both fixed, and the rate came down to **0.33 per slide**.

That last one is the pattern to expect: most overlinting is a rule applied at the
wrong scope, not a rule that is wrong.

## The old judge, preference and rewrite wing is a lab

Read the rewrite and reward-model sections as experiment history, not as the
default production path. Their code and negative results stay so the failed
yardstick is not rediscovered from memory. The live judgment path is
artifact-first: `slides improve` captures real renders, makes blind swapped-order
packets, validates the critic response, and retains the best-known artifact.
`critique --brief` remains useful for addressable rule questions, but its named
PNG artifacts must be opened; the text bundle is not visual evidence.
