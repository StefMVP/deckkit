#!/usr/bin/env python3
"""
lint - the writing rules, pointed at any document.

Most of what this repo enforces was never about slides. The fifteen standards in
spec/standards are about prose. The eighteen P-series checks are passive voice,
hidden verbs, sentence length, heading case, noun clusters, tense and person.
The banned-word, desk-talk, aphorism and belittling detectors are register.
`usspell` already ran on any path, and its own docstring makes the argument:
those were where the British spellings were living, and no deck rule was ever
going to reach them.

The deck-only rules -- roles, archetypes, length budgets, covers, footers,
confidentiality -- are not reachable here and are not meant to be.

    lint notes.md                          the findings, for a person
    lint notes.md --profile plain-regulated
    lint notes.md --json                   for an agent to act on
    lint notes.md --review                 what a linter cannot say
    lint notes.md --fix                    spelling only, in place
    lint --profiles                        what you can declare
    lint --scan                            this repo's own docs, against their ceilings

**A document with no declared profile gets spelling and the firm rules and
nothing else.** That is the same bargain the deck contract makes, and it is what
stops a general linter from becoming something people route around.
"""
import argparse
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import contentlint  # noqa: E402
import paths  # noqa: E402
import profilelint  # noqa: E402
import profiles  # noqa: E402
import textparse  # noqa: E402
import usspell  # noqa: E402

SEV_ORDER = {"HIGH": 0, "WARN": 1, "INFO": 2}


def run(items, profile_id: str | None) -> tuple:
    """(findings, profile). Findings are (severity, rule, message)."""
    out = []
    contentlint._language(items, out)
    contentlint._acronyms(items, out)
    prof = None
    if profile_id:
        prof = profiles.Profile(profile_id)
        out += profilelint.run(items, prof, main=items)
    out.sort(key=lambda f: (SEV_ORDER.get(f[0], 3), f[1]))
    return out, prof


def spelling(path: pathlib.Path, fix: bool, quiet: bool = False) -> int:
    """usspell prints its own report. In --json that would sit in front of the
    JSON and break every consumer, so it is captured there and only there."""
    if not quiet:
        return usspell.main((["--fix"] if fix else []) + [str(path)])
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        return usspell.main((["--fix"] if fix else []) + [str(path)])


def locate(message: str, items) -> tuple:
    """(block name, source line) from a message that starts with the block name.

    Every rule already prefixes its message with the item it fired on, so the
    locator comes for free and no rule had to change to gain one.
    """
    m = re.match(r"^(L\d+):", message)
    if not m:
        return "", 0
    name = m.group(1)
    line = next((b.line for b in items if b.name == name), 0)
    return name, line


# ------------------------------------------------------------------ shapes --
def measure(items) -> dict:
    """The things about prose that are countable, so --review says something
    specific before it says anything subjective."""
    sents, words, paras = [], 0, []
    for b in items:
        for p in b.prose:
            paras.append(len(p.split()))
            for s in re.split(r"(?<=[.!?])\s+", p):
                s = s.strip()
                if s:
                    n = len(s.split())
                    sents.append(n)
                    words += n
    sents.sort()
    n = len(sents) or 1
    # Rhythm. Uniform sentence length is the one signal in this space with
    # published separating power, so it is measured here even though no rule
    # fires on it. See R28 in spec/rules.json for why it is not a check.
    real = [x for x in sents if x >= 3]
    mean = sum(real) / len(real) if real else 0
    var = sum((x - mean) ** 2 for x in real) / len(real) if real else 0
    cv = (var ** 0.5 / mean) if mean else 0
    long_ = [s for s in sents if s > 25]
    heads = [b.headline for b in items if b.headline]
    verby = sum(1 for h in heads if profilelint.sentences(h) and
                re.search(r"\b(is|are|was|were|has|have|does|do|will|can|must|should"
                          r"|[a-z]+(?:s|ed|es))\b", h.lower()))
    return {
        "blocks": len(items), "headings": len(heads), "words": words,
        "sentences": len(sents),
        "median_sentence": sents[n // 2] if sents else 0,
        "p90_sentence": sents[int(n * 0.9)] if sents else 0,
        "longest_sentence": sents[-1] if sents else 0,
        "over_25_words": len(long_),
        "over_25_share": round(len(long_) / n * 100, 1),
        "median_paragraph": sorted(paras)[len(paras) // 2] if paras else 0,
        "headings_with_a_verb": verby,
        "rhythm_sentences": len(real),
        "variation": round(cv, 2),
        "band_15_25": round(sum(1 for x in real if 15 <= x <= 25) / len(real) * 100, 1)
        if real else 0.0,
    }


# Measured 29 August 2026 over the 28 documents in this workspace with at least
# twenty countable sentences: the repo's own prose, the skills, the standards
# guidance and the deck storylines. Printed beside the document's own number so
# the reader has something to compare it against rather than a bare ratio.
RHYTHM_FLOOR, RHYTHM_MEDIAN = 0.52, 0.71
RHYTHM_MIN_SENTENCES = 20


REVIEW_QUESTIONS = [
    ("Does the first paragraph state the answer",
     "BLUF and Minto both put the conclusion first. If the opening sets up rather "
     "than states, the reader is doing your work."),
    ("Can every claim be checked",
     "A sentence nobody can verify reads as filler however well it scans. Name the "
     "number, the source, or the mechanism."),
    ("Is anything said twice",
     "Cut whatever sets up or restates its neighbor. This is the single biggest "
     "source of length in this repo's own drafts."),
    ("Would the author say this out loud",
     "Register is what the linter cannot see and what reviewers actually complain "
     "about. Read the longest paragraph aloud."),
    ("Does the ending ask for something",
     "A document that stops rather than closes leaves the reader with no next move."),
]


def review(path, items, findings, prof):
    m = measure(items)
    print(f"\033[1m{path}\033[0m  review")
    print(f"  {m['words']} words, {m['sentences']} sentences, {m['blocks']} block(s), "
          f"{m['headings']} heading(s)")
    print(f"\n\033[1mmeasured\033[0m")
    target = 18
    print(f"  sentence length   median {m['median_sentence']}, "
          f"p90 {m['p90_sentence']}, longest {m['longest_sentence']}"
          f"   \033[2m(craft.md asks for an average near {target})\033[0m")
    print(f"  long sentences    {m['over_25_words']} over 25 words "
          f"({m['over_25_share']}% of them)")
    print(f"  paragraphs        median {m['median_paragraph']} words")
    if m["rhythm_sentences"] >= RHYTHM_MIN_SENTENCES:
        flat = m["variation"] < RHYTHM_FLOOR
        print(f"  rhythm            sentence length varies {m['variation']}, "
              f"{m['band_15_25']}% of sentences in the 15-25 band"
              f"   \033[2m(this repo runs {RHYTHM_FLOOR} to 0.86, median "
              f"{RHYTHM_MEDIAN})\033[0m"
              + ("  \033[33mflatter than anything here\033[0m" if flat else ""))
    else:
        print(f"  rhythm            {m['rhythm_sentences']} sentences is too few to read "
              f"({RHYTHM_MIN_SENTENCES} needed)")
    print(f"  headings          {m['headings_with_a_verb']} of {m['headings']} "
          "carry a verb, so they make a claim rather than name a topic")
    counts = {}
    for sev, _, _ in findings:
        counts[sev] = counts.get(sev, 0) + 1
    print(f"  rules             "
          + (", ".join(f"{v} {k}" for k, v in sorted(counts.items(),
                                                     key=lambda kv: SEV_ORDER[kv[0]]))
             or "nothing fired"))

    if prof:
        print(f"\n\033[1mvoice\033[0m  {prof.name} [{prof.id}]")
        for sid, card in prof.voice_cards:
            print(f"  \033[2m{sid}\033[0m {card}")

    print(f"\n\033[1mwhat the linter cannot see\033[0m")
    print("  \033[2mThese are judgment, not checks. Answer them against the text "
          "below.\033[0m")
    for i, (q, why) in enumerate(REVIEW_QUESTIONS, 1):
        print(f"  {i}. {q}?\n     \033[2m{why}\033[0m")

    print(f"\n\033[1mthe document, as the rules read it\033[0m")
    for b in items:
        if b.headline:
            print(f"\n  \033[1m{b.name}\033[0m  {b.headline}")
        for p in b.prose:
            print(f"    {p[:150]}{'...' if len(p) > 150 else ''}")
    return 0


# -------------------------------------------------------------------- scan --
BUDGETS = paths.KIT / "spec" / "budgets.json"


def scan() -> int:
    """Every document this repo ships, against its ceiling in spec/budgets.json.

    A linter whose own guidance does not pass it is a linter people stop
    believing. This is the check that says so out loud, and it is deliberately
    the firm rules only: the documents here declare no profile, so scanning them
    under one would measure a standard they never claimed.
    """
    cfg = json.loads(BUDGETS.read_text())
    rows, over, missing = [], [], []
    for rel, budget in sorted(cfg["budgets"].items()):
        path = paths.KIT / rel
        if not path.exists():
            missing.append(rel)
            continue
        items, _ = textparse.read(path)
        findings, _ = run(items, None)
        n = sum(1 for f in findings if f[0] in ("HIGH", "WARN"))
        rows.append((rel, n, budget))
        if n > budget:
            over.append(rel)

    width = max((len(r[0]) for r in rows), default=10)
    print(f"\033[1m{'document':<{width}}  {'found':>5}  {'budget':>6}  headroom\033[0m")
    for rel, n, budget in rows:
        slack = budget - n
        mark = "\033[31mover\033[0m" if slack < 0 else ("\033[33m0\033[0m" if slack == 0
                                                     else f"{slack}")
        print(f"{rel:<{width}}  {n:5d}  {budget:6d}  {mark}")
    for rel in missing:
        print(f"{rel:<{width}}  {'-':>5}  {'-':>6}  \033[2mno such file\033[0m")

    total = sum(r[1] for r in rows)
    print(f"\n  {len(rows)} document(s), {total} finding(s), "
          f"{len(over)} over budget.")
    if over:
        print("  \033[31m" + ", ".join(over) + "\033[0m")
        print("  \033[2mFix the writing, or move the ceiling in spec/budgets.json and "
              "say why in the pull request.\033[0m")
    return 1 if over or missing else 0


# -------------------------------------------------------------------- main --
def main(argv=None):
    ap = argparse.ArgumentParser(prog="lint", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", nargs="?", help="a markdown, text or html file")
    ap.add_argument("--profile", help="a writing profile (see --profiles)")
    ap.add_argument("--json", action="store_true", dest="as_json",
                    help="structured findings, for an agent to act on")
    ap.add_argument("--review", action="store_true",
                    help="the measured shape of the prose, plus what a linter cannot judge")
    ap.add_argument("--fix", action="store_true", help="rewrite spelling in place")
    ap.add_argument("--profiles", action="store_true", help="list the profiles")
    ap.add_argument("--scan", action="store_true",
                    help="every document this repo ships, against spec/budgets.json")
    ap.add_argument("--quiet", action="store_true", help="findings only, no summary")
    a = ap.parse_args(argv)

    if a.scan:
        return scan()
    if a.profiles:
        default = profiles.spec()["default"]
        for pid in profiles.names():
            p = profiles.Profile(pid)
            print(f"{pid:<18}{' *' if pid == default else '  '} {p.for_}")
        print("\n  * default for decks. A document with no --profile gets the firm "
              "rules and spelling only.")
        return 0
    if not a.path:
        ap.error("a path is required")

    path = pathlib.Path(a.path)
    if not path.exists():
        print(f"no such file: {path}", file=sys.stderr)
        return 2

    items, kind = textparse.read(path)
    findings, prof = run(items, a.profile)
    sp = spelling(path, a.fix, quiet=a.as_json)

    if a.as_json:
        rows = []
        for sev, rule, msg in findings:
            name, line = locate(msg, items)
            rows.append({"severity": sev, "rule": rule, "block": name, "line": line,
                         "message": re.sub(r"^L\d+:\s*", "", msg)})
        counts = {}
        for r in rows:
            counts[r["severity"]] = counts.get(r["severity"], 0) + 1
        print(json.dumps({
            "file": str(path), "kind": kind,
            "profile": a.profile or None,
            "blocks": len(items),
            "worst": min((r["severity"] for r in rows),
                         key=lambda s: SEV_ORDER[s]) if rows else None,
            "counts": counts,
            "spelling_ok": sp == 0,
            "measured": measure(items),
            "findings": rows,
        }, indent=2))
        return 1 if any(r["severity"] == "HIGH" for r in rows) else 0

    if a.review:
        return review(path, items, findings, prof)

    if not a.quiet:
        print(f"\033[1m{path}\033[0m  {len(items)} block(s)"
              + (f", profile {prof.id}" if prof else ", firm rules and spelling only"))
    color = {"HIGH": "\033[31m", "WARN": "\033[33m", "INFO": "\033[2m"}
    for sev, rule, msg in findings:
        print(f"  {color[sev]}{sev:4}\033[0m {rule:5} {msg}")
    if not findings and not a.quiet:
        print("  nothing fired")
    if not a.quiet and not a.profile:
        print("\n  \033[2m--profile turns on the rest. `lint --profiles` lists them.\033[0m")
    return 1 if any(f[0] == "HIGH" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
