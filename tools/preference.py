#!/usr/bin/env python3
"""Statistics for comparing two labelers, human or model.

This file used to mine preference pairs out of git history, on the assumption
that the version of a line kept in the next revision was the better written one.
That assumption did not survive inspection: element-level edits get made to fit
space, to match a client's word, or to tighten a diagram label, and several of
them made copy choppier in ways this house explicitly dislikes. Judges were
being scored wrong for disagreeing. The mining is gone and the pairs are
deleted; see `retired_yardstick` in spec/rewrite.json.

What is left is the arithmetic, which was never the problem, plus the one test
that needs no yardstick at all.

**Order-invariance is yardstick-free.** Asking whether a judge names the same
text when the slots swap requires no view on which text is better. It is the
test that disqualified the local critic, which chose the second slot on 89% of
calls, and it is the only thing any judge here has actually demonstrated. Keep
running it whatever the labels say.
"""
import math

# A judge has to beat this lower bound against human labels, on at least this
# many pairs, each judged both ways round, before it may select anything.
GATE_AGREEMENT_FLOOR = 0.55
GATE_MIN_PAIRS = 50
GATE_CONSISTENCY_FLOOR = 0.50


def wilson(k: int, n: int, z: float = 1.96) -> tuple:
    """Wilson score interval. Small n is the normal case here, and the normal
    approximation is badly wrong at small n in exactly the direction that would
    make a useless model look useful."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    center = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, center - half), min(1.0, center + half))


def balanced(ref_second: list, ref_first: list) -> dict:
    """Score a judge that saw every pair both ways round against a reference label.

    `ref_second[i]` is its answer when the referent (the text the reference
    labeler preferred) sat in slot B, and `ref_first[i]` its answer for the same
    pair when the referent sat in slot A. Naming the same text twice is the only
    thing that counts as an opinion, and `consistency` is that rate.

    The reference can be a person or another model. Comparing two labelers is
    the whole measurement; nothing here assumes either one is right.
    """
    n = min(len(ref_second), len(ref_first))
    ks, kf = ref_second[:n], ref_first[:n]

    both_ref = sum(1 for x, y in zip(ks, kf) if x == "B" and y == "A")
    both_other = sum(1 for x, y in zip(ks, kf) if x == "A" and y == "B")
    always_second = sum(1 for x, y in zip(ks, kf) if x == "B" and y == "B")
    always_first = sum(1 for x, y in zip(ks, kf) if x == "A" and y == "A")
    consistent = both_ref + both_other

    calls = 2 * n
    agree = sum(1 for p in ks if p == "B") + sum(1 for p in kf if p == "A")
    slot_b = sum(1 for p in ks if p == "B") + sum(1 for p in kf if p == "B")

    c_lo, c_hi = wilson(consistent, n)
    b_lo, b_hi = wilson(agree, calls)
    o_lo, o_hi = wilson(both_ref, consistent)

    may_gate = (n >= GATE_MIN_PAIRS and c_lo > GATE_CONSISTENCY_FLOOR
                and b_lo > GATE_AGREEMENT_FLOOR)

    if n < GATE_MIN_PAIRS:
        verdict = f"subset of {n} pairs. Not enough to clear anything."
    elif c_lo <= GATE_CONSISTENCY_FLOOR:
        verdict = (f"self-contradictory: names the same text in both orderings "
                   f"on {consistent}/{n} ({consistent / n:.2f}, upper bound "
                   f"{c_hi:.2f}), and picked the second slot on "
                   f"{slot_b / calls:.2f} of calls. No preference to measure.")
    elif b_lo > GATE_AGREEMENT_FLOOR:
        verdict = (f"separates: balanced lower bound {b_lo:.2f} over the "
                   f"{GATE_AGREEMENT_FLOOR} floor, consistent on "
                   f"{consistent / n:.2f}.")
    else:
        verdict = (f"no separation: balanced lower bound {b_lo:.2f}, under the "
                   f"{GATE_AGREEMENT_FLOOR} floor.")

    return {
        "pairs": n, "calls": calls,
        "consistent": consistent, "consistency": consistent / n if n else None,
        "consistency_ci": [c_lo, c_hi],
        "balanced_agree": agree, "balanced": agree / calls if calls else None,
        "balanced_ci": [b_lo, b_hi],
        "slot_b_rate": slot_b / calls if calls else None,
        "breakdown": {"both_orders_chose_reference": both_ref,
                      "both_orders_chose_other": both_other,
                      "always_second_slot": always_second,
                      "always_first_slot": always_first},
        "accuracy_where_consistent": both_ref / consistent if consistent else None,
        "accuracy_where_consistent_ci": [o_lo, o_hi],
        "may_gate": may_gate, "verdict": verdict,
    }
