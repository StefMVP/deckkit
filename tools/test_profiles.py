#!/usr/bin/env python3
"""
The profile benchmark. Run: python3 tools/test_profiles.py

`test_lint.py` asks one question of a line: is this bad? Every one of its
fixtures is a defect or a false positive. That is the right question for the
R-series, and it is blind to the failure that actually ships decks nobody can
fault and nobody wanted.

So this file asks a second question: **is this the right standard for this
room?** Each profile gets three cases against a fixed fictional packet.

  positive       Follows the profile. Must produce none of its checks.
  near_miss      Polished, professional, and breaks a named rule. Must fire it.
  wrong_style    Strong writing under a *different* standard, wrong here. Must
                 fire at least one profile-fit finding while firing none of the
                 generic language rules.

The third class is the one that earns this file. A generic evaluator calls all
three good. Only a profile-aware one picks the first.

Where no deterministic check can see the mismatch, the case says so with
`expect_undetected` and the run reports it as a known gap. The count of gaps is
asserted, so a new blind spot cannot appear quietly.
"""
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import contentlint  # noqa: E402
import profiles  # noqa: E402

import paths  # noqa: E402

CASES = paths.KIT / "spec" / "benchmark" / "cases"

# The rules that fire on bad writing regardless of standard. A wrong-style
# positive must trip none of them: that is what makes it a *positive*, and the
# reason a generic linter waves it through.
GENERIC = {"R01", "R02", "R04", "R05", "R08", "R09", "R10", "R11", "R12",
           "R19", "R20", "R21", "R22", "R23", "R26"}

# Every declared blind spot, so the count below is a claim rather than a shrug.
KNOWN_GAPS = 1


class FakeDeck:
    def __init__(self, body_html, profile, tmp):
        self.config = {"contract": {
            "family": "capability-credentials", "mode": "read_alone",
            "audience": "benchmark", "outcome": "benchmark", "ask": "benchmark",
            "confidentiality": "thought-leadership", "writing_profile": profile}}
        self.html = pathlib.Path(tmp.name)
        self.html.write_text("<html><body>" + body_html + "</body></html>")
        self.dir = self.html.parent


def slide(case):
    return (f'<section class="slide" data-name="01-{case["id"]}" data-section="S">'
            f'<h1>{case["headline"]}</h1>{case["body"]}</section>')


def run_case(profile, case):
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as tmp:
        deck = FakeDeck(slide(case), profile, tmp)
        found = contentlint.check(deck)
    ids = {rid for _sev, rid, _msg in found}
    prof = profiles.Profile(profile)
    fit = {rid for rid in ids if rid.startswith("P")}

    problems = []
    for want in case.get("must_fire", []):
        if want not in ids:
            problems.append(f"expected {want}, got {sorted(ids) or 'nothing'}")
    for never in case.get("must_not_fire", []):
        if never in ids:
            problems.append(f"{never} fired and should not have")

    gap = False
    if case["class"] == "wrong_style":
        generic_hits = ids & GENERIC
        if generic_hits:
            problems.append(f"a wrong-style positive must be clean writing, but "
                            f"{sorted(generic_hits)} fired")
        if not fit:
            if case.get("expect_undetected"):
                gap = True
            else:
                problems.append("no profile-fit finding: this profile cannot tell the "
                                "wrong standard from the right one here")
        elif case.get("expect_undetected"):
            problems.append("declared a known gap but the checks caught it. "
                            "Delete expect_undetected.")
    if case["class"] == "positive":
        offenders = [rid for rid in fit if prof.check_severity(rid)]
        if offenders:
            problems.append(f"positive exemplar tripped {sorted(offenders)}")

    return problems, gap, ids


def main():
    files = sorted(CASES.glob("*.json"))
    if not files:
        print("no benchmark cases found")
        return 1
    total = fails = gaps = 0
    gap_notes = []
    for f in files:
        spec = json.loads(f.read_text())
        pid = spec["profile"]
        print(f"\n\033[1m{pid}\033[0m")
        for case in spec["cases"]:
            total += 1
            problems, gap, ids = run_case(pid, case)
            if gap:
                gaps += 1
                gap_notes.append((case["id"], case["note"]))
            if problems:
                fails += 1
                print(f"  \033[31mFAIL\033[0m {case['class']:<12} {case['id']}")
                for p in problems:
                    print(f"         {p}")
            else:
                mark = "\033[33mGAP \033[0m" if gap else "\033[32m ok \033[0m"
                extra = f"  fired {sorted(ids)}" if ids else ""
                print(f"  {mark} {case['class']:<12} {case['id']}{extra}")

    print(f"\n{total} cases, {fails} failing, {gaps} known gaps")
    if gaps != KNOWN_GAPS:
        print(f"\033[31mknown-gap count moved: expected {KNOWN_GAPS}, found {gaps}. "
              "A new blind spot appeared, or one got closed. Update KNOWN_GAPS "
              "deliberately.\033[0m")
        fails += 1
    if gap_notes:
        print("\nknown gaps, which the review passes have to catch by hand:")
        for cid, note in gap_notes:
            print(f"  {cid}: {note}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
