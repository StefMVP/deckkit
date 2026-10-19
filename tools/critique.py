#!/usr/bin/env python3
"""
The twelve rules a linter cannot check, asked one question at a time.

`spec/rules.json` marks twelve rules `critic`: does the body prove the title, is
this visual decorative, does the storyline cohere, are these bullets parallel.
They have always lived in `review.md` as prose passes, because a regex that
guesses at them produces noise and a noisy linter gets switched off.

The cost of a judgment pass is the reason it gets skipped, so this file attacks
the cost. Two ideas, and the first one had to be rewritten after the first
version got it wrong.

**One reader for the whole deck.** The jobs are structure, not dispatch. The
first version of this file suggested a reader per rule, which is four to seven
readers on a normal deck, and that is a silly amount of machinery for a deck
review. `--brief` prints one bundle: the deck's text, the rules that apply to it,
and what the deterministic linter already found. One reader, one pass, one set of
verdicts. The per-rule jobs exist so the verdicts come back addressable, not so
they can be handed out separately.

**Route by what the question needs.** Every active judgment goes to one reader.
Visual questions include the real PNG path and must be answered from the
artifact, not from the extracted transcript. The retired local critic remains
out of the path because its recorded position bias disqualified it.

    slides critique <deck>            what applies, and what routes where
    slides critique <deck> --brief    the bundle to hand one reader
    slides critique <deck> --report   read the filled order back

**One deck, always.** Everything here reads the deck named and nothing else.
"""
import argparse
import json
import pathlib
import sys
from datetime import datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import contract  # noqa: E402
import deckparse  # noqa: E402
import profiles  # noqa: E402

import paths  # noqa: E402

# How each judgment rule gets asked, and who can answer it.
#
# `reason` means the question needs one reader who can hold the page, its actual
# render, the neighbors, or the whole argument in mind at once. The old `local`
# route is intentionally absent: its judge was disqualified by position bias.
#
# `scope` decides how many jobs the rule produces: one per slide, or one for the
# deck. L03 asking whether the storyline coheres is a single job carrying every
# title, not one job per title, and getting that wrong is how a judgment pass
# becomes forty questions nobody reads the answers to.
JUDGMENTS = {
    "L05": {"scope": "slide", "route": "reason",
            "question": "Does the body of this slide prove, explain or operationalize its "
                        "title? A body that restates the title, or that argues something "
                        "adjacent to it, fails."},
    "L06": {"scope": "slide", "route": "reason",
            "question": "Does this slide do exactly one job? A page that makes a claim and "
                        "also lays out a plan and also shows economics is three pages."},
    "L28": {"scope": "slide", "route": "reason",
            "question": "Are the list items on this slide grammatically parallel, each "
                        "opening the same way and each the same kind of thing?"},
    "L25": {"scope": "slide", "route": "reason",
            "question": "Is the visual on this slide doing work, or is it decoration? A "
                        "diagram that a reader could delete without losing the argument is "
                        "decoration, whatever it cost to make."},
    "R17": {"scope": "slide", "route": "reason",
            "question": "Does any band or layer in a diagram here ship as a comma-delimited "
                        "sentence where it should be sliced into one chip per item?"},
    "L03": {"scope": "deck", "route": "reason",
            "question": "Read the titles alone, in order. Do they form one argument that "
                        "moves premise to evidence to choice to action, or is it a list of "
                        "topics that happen to be adjacent?"},
    "L15": {"scope": "deck", "route": "reason", "families": ["sales-new-opportunity"],
            "question": "Does this pitch carry a distinct point of view, something a "
                        "competitor could not have written, or is it a capability tour?"},
    "L17": {"scope": "deck", "route": "reason", "families": ["board-decision"],
            "question": "How many pages pass before the recommendation appears? Background "
                        "that does not change the decision is background that comes out."},
    "L18": {"scope": "deck", "route": "reason", "families": ["steerco-status"],
            "question": "Do the status pages report outcomes, variance against plan and the "
                        "intervention being asked for, or do they report activity?"},
    "L19": {"scope": "deck", "route": "reason", "families": ["value-creation"],
            "question": "Is value bridged from a stated baseline through named initiatives "
                        "to a date, or does a number appear with no path to it?"},
    "L21": {"scope": "deck", "route": "reason",
            "question": "Is the roadmap carrying dependency and outcome logic, or is it a "
                        "calendar with work drawn on it?"},
    "L22": {"scope": "deck", "route": "reason", "families": ["case-study"],
            "question": "Does the case give a comparable situation, a baseline, a timeframe "
                        "and something substantiating the result?"},
}


def jobs_for(deck) -> dict:
    c = contract.get(deck)
    prof = profiles.for_contract(c)
    fam = c.get("family", "")
    items = deckparse.slides(deck)
    main = deckparse.main_line(items)
    main_names = {s.name for s in main}

    jobs = []
    for rid, spec in JUDGMENTS.items():
        fams = spec.get("families")
        if fams and fam not in fams:
            continue
        if spec["scope"] == "deck":
            payload = [{"slide": s.name, "title": s.headline} for s in main]
            jobs.append({"id": f"{rid}", "rule": rid, "route": spec["route"],
                         "scope": "deck", "question": spec["question"],
                         "titles": payload,
                         "artifacts": [str(deck.renders / f"{s.name}.png") for s in main],
                         "verdict": None})
        else:
            for s in main:
                if s.name not in main_names or s.nofoot:
                    continue
                if prof.exempt(s.role):
                    continue
                render = deck.renders / f"{s.name}.png"
                jobs.append({"id": f"{rid}:{s.name}", "rule": rid, "route": spec["route"],
                             "scope": "slide", "slide": s.name,
                             "question": spec["question"],
                             "title": s.headline,
                             "body": " ".join(s.prose)[:1200],
                             "artifact": str(render),
                             "artifact_sha256": ("sha256:" + __import__("hashlib").sha256(
                                 render.read_bytes()).hexdigest()) if render.exists() else None,
                             "has_visual": bool(deckparse.re.search(
                                 r"<svg|<img|<table", s.raw, deckparse.re.I)),
                             "verdict": None})

    return {
        "deck": deck.rel, "family": fam, "profile": prof.id,
        "created": datetime.now().isoformat(timespec="seconds"),
        "criteria": [{"standard": sid, "card": card} for sid, card in prof.voice_cards],
        "how_to_answer": [
            "One reader, one pass, the whole deck. `--brief` prints the bundle.",
            "Open the named PNG artifacts. Text and HTML are context, never visual evidence.",
            "Answer each job id with {\"verdict\": \"pass\"|\"fail\", \"why\": \"one sentence\"}.",
            "Fail only on what the question asks. Anything else belongs to another rule.",
            "Say pass when it passes. A pass list that is empty means the pass was "
            "performed badly, not that the deck is bad.",
        ],
        "jobs": jobs,
    }


def brief(deck, order: dict) -> str:
    """One bundle for one reader: the text, the rules, and what the linter found.

    Deliberately shaped as three tagged blocks rather than prose. The reader
    needs to know which of the three it is looking at at any moment, and a
    heading does that more reliably than a sentence explaining it.

    The linter's own output goes in on purpose. It stops the reader spending its
    attention on em dashes and counted lists, which are already handled, and it
    is the difference between a second opinion and a duplicate of the first.
    """
    import contentlint

    todo = [j for j in order["jobs"] if j["route"] == "reason" and j["verdict"] is None]
    items = deckparse.slides(deck)
    main = deckparse.main_line(items)

    out = []
    out.append(f"Judge one deck against the rules a linter cannot check. "
               f"Profile: {order['profile']}. Family: {order['family'] or 'none'}.")
    out.append("You must inspect the named PNGs. Do not judge layout or visual hierarchy from this transcript.")
    out.append("")
    out.append("<criteria>")
    for c in order["criteria"]:
        out.append(f"- {c['standard']}: {c['card']}")
    out.append("</criteria>")
    out.append("")
    out.append("<already_checked>")
    out.append("The deterministic linter has run. Do not repeat these, and do not "
               "look for more of the same: em dashes, banned vocabulary, counted "
               "headlines, maxims, sentence length, spelling, client names.")
    found = [f"{rid}  {msg}" for _sev, rid, msg in contentlint.check(deck)]
    out += ["  " + f for f in found] or ["  (nothing)"]
    out.append("</already_checked>")
    out.append("")
    out.append("<deck>")
    for s in main:
        prose = " ".join(s.prose)
        vis = []
        if deckparse.re.search(r"<svg", s.raw, deckparse.re.I):
            vis.append("svg diagram")
        if deckparse.re.search(r"<img", s.raw, deckparse.re.I):
            vis.append("image")
        if deckparse.re.search(r"<table", s.raw, deckparse.re.I):
            vis.append("table")
        out.append(f"[{s.name}] {s.headline}")
        render = deck.renders / f"{s.name}.png"
        out.append(f"  [render: {render if render.exists() else '(missing)'}]")
        if prose:
            out.append(f"  {prose[:600]}")
        if vis:
            out.append(f"  (visual: {', '.join(vis)})")
    out.append("</deck>")
    out.append("")
    out.append("<questions>")
    for j in todo:
        where = j.get("slide", "the whole deck")
        out.append(f"{j['id']}  [{where}]  {j['question']}")
    out.append("</questions>")
    out.append("")
    out.append("Answer every question id. JSON only:")
    out.append('{"verdicts": [{"id": "...", "verdict": "pass"|"fail", '
               '"why": "one sentence"}]}')
    out.append("Fail only on what the question asks. Say pass when it passes.")
    return "\n".join(out)


def report(order: dict):
    jobs = order["jobs"]
    by_route = {}
    for j in jobs:
        by_route.setdefault(j["route"], []).append(j)
    print(f"\n\033[1m{order['deck']}\033[0m  family {order['family'] or '-'}, "
          f"profile {order['profile']}")
    print(f"  {len(jobs)} judgment jobs: "
          + ", ".join(f"{len(v)} {k}" for k, v in sorted(by_route.items())))
    fails = [j for j in jobs if j["verdict"] == "fail"]
    unanswered = [j for j in jobs if j["verdict"] is None]
    for j in fails:
        where = j.get("slide", "deck")
        extra = f"  score {j['score']}" if j.get("score") is not None else ""
        print(f"  \033[31mFAIL\033[0m {j['rule']:<5} {where:<24}{extra}  "
              f"{j.get('why', '')[:70]}")
    if not fails:
        print("  no failures recorded yet" if unanswered else "  everything answered passes")
    if unanswered:
        print(f"\n  {len(unanswered)} unanswered:")
        for rid in sorted({j['rule'] for j in unanswered}):
            n = sum(1 for j in unanswered if j["rule"] == rid)
            route = next(j["route"] for j in unanswered if j["rule"] == rid)
            print(f"    {rid:<5} {n:>2} job(s), {route}")
        reason = sum(1 for j in unanswered if j["route"] == "reason")
        print(f"\n  All {reason} go to \033[1mone\033[0m reader: `--brief` prints "
              "the bundle. There is no local model to hand them to; the one that "
              "used to answer these was judging by position, not by writing.")


def main(argv):
    ap = argparse.ArgumentParser(prog="slides critique", description=__doc__.split("\n")[1])
    ap.add_argument("deck", nargs="?")
    ap.add_argument("--brief", action="store_true",
                    help="print the single bundle to hand one reader")
    ap.add_argument("--report", action="store_true", help="read the filled order back")
    ap.add_argument("--order", help="an existing order file")
    a = ap.parse_args(argv)

    import slides as cli
    d = cli.resolve_deck(a.deck)
    if not contract.has(d):
        print(f"{d} has no contract, so there is nothing to judge it against.")
        return 1

    out_dir = d.dir / "critique"
    out_dir.mkdir(exist_ok=True)
    path = pathlib.Path(a.order) if a.order else None

    if path and path.exists():
        order = json.loads(path.read_text())
    else:
        order = jobs_for(d)
        path = out_dir / "order.json"

    if a.brief:
        path.write_text(json.dumps(order, indent=2) + "\n")
        print(brief(d, order))
        return 0

    path.write_text(json.dumps(order, indent=2) + "\n")
    report(order)
    print(f"\n  {paths.disp(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
