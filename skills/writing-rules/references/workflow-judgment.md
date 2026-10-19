# Judgment

Command working directories and inline paths follow the skill/project root unless stated otherwise.

## The rules a linter cannot check

```bash
./slides critique <deck>            # the work order
./slides critique <deck> --brief    # one reader bundle with actual PNG paths
./slides critique <deck> --report
./slides improve start <deck>       # production artifact loop
```

The rules in `spec/rules.json` marked `critic` are the ones here: does the body prove the
title, is the visual decorative, does the storyline cohere, are the bullets
parallel. They cannot be regexed and they have always been prose passes in
`review.md`, which means they get skipped, because a judgment pass over a whole
deck is expensive and vague at the same time.

**One reader for the whole deck. One.** `--brief` prints a single bundle: the
criteria from the deck's profile, what the deterministic linter already found,
the deck's titles and prose, and the open questions. Hand that to one reader and
get one set of verdicts back.

The first version of this suggested a reader per rule, which is four to seven
readers for a deck review, and that is a ridiculous amount of machinery for the
job. The per-rule jobs exist so verdicts come back addressable by rule and slide.
They are structure, not dispatch.

**Route by what the question needs.** Every active judgment goes to one reader.
Visual questions name the actual PNG artifact and must be answered from the
render. The retired local critic does not return to the path: its recorded
position bias is a disqualifying result, not a tuning prompt.

**Put the linter's output in the bundle.** It stops the reader spending attention
on em dashes and counted lists, which are already handled, and it is the
difference between a second opinion and a duplicate of the first.


## Judging a rewrite

`./slides rewrite` proposes, rejects and ranks candidate rewrites. Ranking is on
rules, and there is a reason it is not on a model.

A reward model was tried and measured: a ModernBERT-large reward model,
scored against 75 preference pairs mined from this repo's history. Pairwise
agreement 0.61 with a confidence lower bound of 0.500, and its absolute head at
0.52. The further-trained checkpoint was identical, and restricting the test to
text inside the model's own 150-to-400-word training range made it **worse**, at
0.52. It learned what a literary editor improves; we need to know whether a
title asserts something. It is off, the numbers are in `spec/rewrite.json`, and
that file is there so the question does not get reopened from memory.

What that leaves is the right architecture anyway:

1. **Rejection first, and it is deterministic.** A candidate that drops a
   number, invents a proper noun, breaks a firm rule, blows the page word budget
   or introduces a finding the original did not have never gets ranked at all.
2. **Rank on rules cleared.** In-domain by construction, perfectly precise on
   what it covers.
3. **Abstain by default.** A run that abstains on most units is working. Copy
   that is already good has no better version, and the loop saying so is the
   correct answer rather than a failure.

For the cases the rules cannot separate, compare candidates **against this
profile's hard rules one at a time** rather than asking which reads better.
Grounding a comparison in named principles is measurably more reliable than a
holistic verdict, and the principles are already sitting in the profile.
