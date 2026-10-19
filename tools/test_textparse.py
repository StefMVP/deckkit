#!/usr/bin/env python3
"""
Fixtures for what the document parser refuses to read. Run:
python3 tools/test_textparse.py

Every exemption here is a false positive `lint` produced against this repo's own
documents. A skill that documents the rule against knocking the format has to
quote the shape it bans, and before these cases existed the linter read the
quote as the author's own prose and fired on it. The positive case at the end is
what stops an exemption from swallowing the rule it was carved out of.
"""
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import lint as L  # noqa: E402
import textparse  # noqa: E402

BANNED_TRIO = "leverage robust synergy"

# (name, document, rule ids that must fire, rule ids that must not)
CASES = [
    ("fenced code is not prose",
     f"# H\n\nClean line here.\n\n```\n{BANNED_TRIO}\n```\n", [], ["R04"]),

    ("a table row is not a sentence",
     f"# H\n\n| a | b |\n| --- | --- |\n| {BANNED_TRIO} | x |\n", [], ["R04"]),

    # The rule this repo documents in prose beside the words it bans.
    ("inline code is a name, not a claim",
     f"# H\n\nThe `{BANNED_TRIO}` entries are what R04 catches.\n", [], ["R04"]),

    ("a block quote is somebody else's prose",
     f"# H\n\nWhat the reviewer wrote:\n\n> We should {BANNED_TRIO}.\n", [], ["R04"]),

    ("a quote does not swallow the prose after it",
     f"# H\n\n> Quoted line.\n\nWe {BANNED_TRIO} here.\n", ["R04"], []),

    ("the rule still fires on the author's own words",
     f"# H\n\nWe {BANNED_TRIO} across the platform.\n", ["R04"], []),
]


def findings(doc):
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
        fh.write(doc)
    items, _ = textparse.read(fh.name)
    return {rule for _, rule, _ in L.run(items, None)[0]}


def measured(doc):
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
        fh.write(doc)
    items, _ = textparse.read(fh.name)
    return L.measure(items)


def main():
    fails = []
    for name, doc, must, never in CASES:
        got = findings(doc)
        for r in must:
            if r not in got:
                fails.append(f"{name}: expected {r}, got {sorted(got) or 'nothing'}")
        for r in never:
            if r in got:
                fails.append(f"{name}: {r} fired and should not have")

    # Inline code keeps the sentence a sentence rather than deleting its subject.
    m = measured("# H\n\nThe `--json` flag prints one record per finding.\n")
    if m["sentences"] != 1:
        fails.append(f"inline code: expected 1 sentence, got {m['sentences']}")

    # R28. Reported, never fired. The floor is what `--review` prints beside it.
    flat = "# H\n\n" + " ".join(
        ["The system records each event and returns a value the caller reads later."] * 24)
    m = measured(flat)
    if m["rhythm_sentences"] < L.RHYTHM_MIN_SENTENCES:
        fails.append("rhythm: the flat fixture is too short to measure")
    elif m["variation"] >= L.RHYTHM_FLOOR:
        fails.append(f"rhythm: metronomic text measured {m['variation']}, "
                     f"expected below {L.RHYTHM_FLOOR}")
    if any(r == "R28" for _, r, _ in L.run(textparse.blocks(flat), None)[0]):
        fails.append("rhythm: R28 fired, and it is registered as not-implemented")

    # Every budgeted path exists, so --scan cannot pass by skipping a document.
    import json
    cfg = json.loads(L.BUDGETS.read_text())
    import paths
    for rel in cfg["budgets"]:
        if not (paths.KIT / rel).exists():
            fails.append(f"budgets: no such document: {rel}")

    print(f"{len(CASES) + 3} cases")
    if fails:
        for f in fails:
            print(f"  FAIL  {f}")
        return 1
    print("  all pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
