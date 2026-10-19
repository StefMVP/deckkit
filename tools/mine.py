#!/usr/bin/env python3
"""
Learn the rules from the edits. Read the repo's own history, find every place a
human improved a line, and ask the linter to explain why.

Three outputs, and the second and third are the ones nobody could get any other
way:

**Evidence.** A rule that fires on the old version and not the new one has just
been confirmed by a human, without being asked. Count those and you know which
rules earn their place. A rule with no evidence after several hundred edits is
either a rule nobody breaks or a rule nobody agrees with.

**Counter-evidence.** A rule that fires on the *new* version and not the old one
is a rule a human deliberately edited toward. That is a false positive with a
witness, and it is the single most valuable signal here, because a linter with
false positives gets switched off.

**Unexplained edits.** A human changed a line and no rule can say why. Each one
is a rule we have not written yet. Grouped by what actually changed, these are
the candidates.

This is what the reward model was supposed to do and could not. The same 75
pairs, read deterministically, produce rules instead of a score, and rules are
in-domain by construction, reviewable, and they compound.

    slides mine                  every deck, write the report
    slides mine --deck 14        one deck
    slides mine --show           read the last report back
    slides mine --candidates     just the unexplained groups, most common first
"""
import argparse
import difflib
import json
import pathlib
import re
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import contentlint  # noqa: E402
import deckparse  # noqa: E402
import profilelint  # noqa: E402
import usspell  # noqa: E402

import paths  # noqa: E402

# Mined out of real decks, so the corpus belongs beside them and not in the
# shared tooling.
LEARNED = paths.PRIVATE / "learned"
CORPUS = LEARNED / "mined-all.json"      # every deck: what the rules are worth
REPORT = LEARNED / "mined.json"          # last run, whatever its scope


def report_path(scope: str) -> pathlib.Path:
    """Evidence is a property of a rule, so it is measured across every deck and
    kept in one corpus. Fires are a property of the deck in front of you.

    Keeping them in one file was a mistake: scoping a run to one deck overwrote
    the corpus with that deck's handful of edits, and the audit then judged every
    rule against almost no evidence. Separate files, and the audit reads the
    corpus for evidence while counting fires in scope.
    """
    if scope in (None, "all"):
        return CORPUS
    slug = re.sub(r"[^a-z0-9]+", "-", scope.lower()).strip("-")
    return LEARNED / f"mined-{slug}.json"

MIN_WORDS = 4

# Lint both sides of every pair through one fixed contract, so a finding means
# the same thing across decks and revisions. The real deck's own profile is not
# used on purpose: we are asking what changed in the copy, not auditing a deck.
CONTRACT = {"family": "capability-credentials", "mode": "read_alone",
            "audience": "mining", "outcome": "mining", "ask": "mining",
            "confidentiality": "internal"}

# Rules that measure the page or the deck rather than the text run, and so
# cannot be judged from one paragraph lifted out of its slide.
#
# This list is here because the first run reported L24 with seven
# counter-evidence hits, which read as a false positive with seven witnesses.
# Reading the pairs showed all seven were humans *tightening* a paragraph, and
# L24 fired because a synthetic slide holding only that one tightened paragraph
# really is underweight. The rule was right and the measurement was wrong. Any
# rule whose subject is the whole page belongs here, or the miner manufactures
# exactly the false signal it exists to find.
PAGE_SCOPE = {
    "L14",  # which slide comes first
    "L16",  # the deck's ask
    "L24",  # body word count for the whole page
    "L26",  # type size
    "L29",  # the final slide
    "L30",  # appendix labeling
    "R06",  # main-line length
    "R07",  # data-role membership
    "R10",  # one rhetorical shape across the main line
    "R13",  # third person, deck-wide sweep
    "R14",  # the cover
    "R15",  # the takeaway pill, counted across the main line
    "R16",  # client branding in the chrome
    "P16",  # bullets against an exhibit, needs the real slide markup
}


def git(*args) -> str:
    return subprocess.run(["git", "-C", str(paths.DECKS)] + list(args),
                          capture_output=True, text=True).stdout


def deck_files() -> list:
    return sorted({p for p in git("log", "--all", "--name-only", "--format=",
                                  "--", "*/deck.html").split()
                   if p.endswith("/deck.html")})


# ------------------------------------------------------------------ pairs ----
def units_of(blob: str) -> dict:
    """{slide_name: {"headline": str, "prose": [str]}} for one revision."""
    out = {}
    for m in deckparse.SECTION.finditer(blob):
        s = deckparse.Slide(m.group(0))
        out[s.name] = {"headline": s.headline, "prose": s.prose}
    return out


def align(before: list, after: list) -> list:
    """[(old, new)] for paragraphs that were replaced rather than added or cut.

    difflib rather than index matching: a paragraph inserted at the top shifts
    every index below it, and index matching then reports every paragraph on the
    slide as edited. Only `replace` blocks are real edits.
    """
    sm = difflib.SequenceMatcher(None, before, after, autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "replace":
            continue
        for old, new in zip(before[i1:i2], after[j1:j2]):
            out.append((old, new))
    return out


def pairs_for(rel: str, limit: int) -> list:
    """[{kind, slide, sha, before, after}] across consecutive revisions."""
    revs = [h for h in git("log", "--format=%H", "--", rel).split() if h][:limit]
    out, seen = [], set()
    for newer, older in zip(revs, revs[1:]):
        a, b = units_of(git("show", f"{older}:{rel}")), units_of(git("show", f"{newer}:{rel}"))
        for name in set(a) & set(b):
            cand = [("headline", a[name]["headline"], b[name]["headline"])]
            cand += [("prose", o, n) for o, n in align(a[name]["prose"], b[name]["prose"])]
            for kind, old, new in cand:
                if not old or not new or old == new:
                    continue
                if len(old.split()) < MIN_WORDS or len(new.split()) < MIN_WORDS:
                    continue
                # Guard against a wholesale replacement being read as an edit.
                wa, wb = set(old.lower().split()), set(new.lower().split())
                if len(wa & wb) / max(1, min(len(wa), len(wb))) < 0.25:
                    continue
                key = (old[:90], new[:90])
                if key in seen:
                    continue
                seen.add(key)
                out.append({"kind": kind, "slide": name, "deck": rel.split("/")[0],
                            "sha": newer[:8], "before": old, "after": new})
    return out


# ----------------------------------------------------------------- linting ----
def lint(text: str, kind: str, tmpdir: pathlib.Path) -> set:
    """Every rule id that fires on one unit, lifted into a minimal slide.

    A headline goes in the h1 and prose goes in a p, because half the rules only
    look at one or the other, and putting prose in an h1 would report a wrapped
    headline on every paragraph in the repo.
    """
    if kind == "headline":
        body = f'<h1>{text}</h1><p>Placeholder body copy that exists so the page is not empty.</p>'
    else:
        body = f'<h1>The page states its finding here</h1><p>{text}</p>'
    html = (f'<html><body><section class="slide" data-name="01-mine" '
            f'data-section="S">{body}</section></body></html>')
    p = tmpdir / "deck.html"
    p.write_text(html)

    class D:
        config = {"contract": CONTRACT}
        html = p
        dir = tmpdir
    return {rid for _sev, rid, _msg in contentlint.check(D()) if rid not in PAGE_SCOPE}


# ---------------------------------------------------------- transformations ----
# What changed, in terms cheap enough to compute and specific enough to turn
# into a rule. Each returns a tag or None. The tags are the grouping key for
# unexplained edits, so they have to describe the *shape* of the fix rather than
# the words in it.
NUMWORD = re.compile(r"\b(one|two|three|four|five|six|seven|eight|nine|ten|"
                     r"eleven|twelve|dozen)\b", re.I)


def words(s):
    return [w for w in re.split(r"[\s ]+", s) if w]


def signatures(before: str, after: str, kind: str) -> list:
    b, a = words(before), words(after)
    lb, la = before.lower(), after.lower()
    tags = []

    # Length. The most common edit in this repo by a wide margin, and worth
    # knowing separately from everything else it co-occurs with.
    if len(a) <= len(b) * 0.75:
        tags.append("cut-hard")
    elif len(a) < len(b):
        tags.append("cut")
    elif len(a) > len(b) * 1.25:
        tags.append("grew-hard")
    elif len(a) > len(b):
        tags.append("grew")

    bs, as_ = profilelint.sentences(before), profilelint.sentences(after)
    if len(as_) > len(bs):
        tags.append("split-sentence")
    elif len(as_) < len(bs):
        tags.append("joined-sentence")

    # Voice and verb shape.
    if profilelint.PASSIVE.search(before) and not profilelint.PASSIVE.search(after):
        tags.append("passive-to-active")
    if profilelint.HIDDEN.search(before) or profilelint.HIDDEN_OF.search(before):
        if not (profilelint.HIDDEN.search(after) or profilelint.HIDDEN_OF.search(after)):
            tags.append("noun-to-verb")

    # Claim shape, headlines especially.
    cb, ca = contentlint.is_claim(before), contentlint.is_claim(after)
    if ca and not cb:
        tags.append("label-to-claim")
    if cb and not ca:
        tags.append("claim-to-label")

    # Counting. Number words removed is a distinct, very common fix here.
    nb, na = len(NUMWORD.findall(before)), len(NUMWORD.findall(after))
    if nb > na:
        tags.append("count-removed")
    elif na > nb:
        tags.append("count-added")

    # Did a figure change. A rewrite that alters a number is a content change
    # rather than a craft edit, and mixing the two would poison the groups.
    fig = re.compile(r"\$?\d[\d,]*(?:\.\d+)?%?")
    if sorted(fig.findall(before)) != sorted(fig.findall(after)):
        tags.append("figure-changed")

    if usspell.find(before) and not usspell.find(after):
        tags.append("spelling-fixed")
    if "—" in before and "—" not in after:
        tags.append("em-dash-removed")

    # Second person appearing is the register shift that happens when an
    # internal read becomes client-facing.
    yb = len(re.findall(r"\byou(?:r|rs)?\b", lb))
    ya = len(re.findall(r"\byou(?:r|rs)?\b", la))
    if ya > yb:
        tags.append("second-person-added")
    tb = len(re.findall(r"\bthey|their|the client|the user\b", lb))
    ta = len(re.findall(r"\bthey|their|the client|the user\b", la))
    if tb > ta:
        tags.append("third-person-removed")

    # The words that came and went, for the report. Content words only.
    stop = profilelint.FUNCTION | {"a", "an", "is", "are", "was", "were", "be"}
    gone = [w for w in {re.sub(r'[^\w-]', '', x).lower() for x in b}
            - {re.sub(r'[^\w-]', '', x).lower() for x in a} if w and w not in stop]
    came = [w for w in {re.sub(r'[^\w-]', '', x).lower() for x in a}
            - {re.sub(r'[^\w-]', '', x).lower() for x in b} if w and w not in stop]
    return tags, sorted(gone)[:8], sorted(came)[:8]


# ------------------------------------------------------------------- mine ----
def mine(rels: list, limit: int) -> dict:
    pairs = []
    for rel in rels:
        pairs += pairs_for(rel, limit)

    evidence = Counter()
    counter = Counter()
    unexplained = defaultdict(list)
    tag_counts = Counter()
    gone_words = Counter()
    came_words = Counter()
    explained_n = 0

    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        for p in pairs:
            ib = lint(p["before"], p["kind"], tmp)
            ia = lint(p["after"], p["kind"], tmp)
            fixed = sorted(ib - ia)
            introduced = sorted(ia - ib)
            for rid in fixed:
                evidence[rid] += 1
            for rid in introduced:
                counter[rid] += 1
            p["fixed"], p["introduced"] = fixed, introduced

            tags, gone, came = signatures(p["before"], p["after"], p["kind"])
            p["tags"] = tags
            for t in tags:
                tag_counts[t] += 1
            gone_words.update(gone)
            came_words.update(came)

            if fixed:
                explained_n += 1
            else:
                # Group by the craft-relevant tags only. Length alone is not a
                # rule and a changed figure is not a craft edit.
                key = tuple(t for t in tags if t not in
                            {"cut", "grew", "cut-hard", "grew-hard", "figure-changed"})
                unexplained[key or ("length-only",)].append(p)

    groups = sorted(unexplained.items(), key=lambda kv: -len(kv[1]))
    return {
        "pairs": len(pairs),
        "decks": len(rels),
        "explained": explained_n,
        "unexplained": len(pairs) - explained_n,
        "evidence": dict(evidence.most_common()),
        "counter_evidence": dict(counter.most_common()),
        "transformations": dict(tag_counts.most_common()),
        "words_removed": dict(gone_words.most_common(30)),
        "words_added": dict(came_words.most_common(30)),
        # Keep the actual pairs behind every evidence and counter-evidence count.
        # A count on its own is not grounds to change a rule: somebody has to
        # read the edits and agree. This is what `--rule` prints.
        "by_rule": {
            rid: {
                "evidence": [{"deck": p["deck"], "slide": p["slide"], "sha": p["sha"],
                              "kind": p["kind"], "before": p["before"], "after": p["after"]}
                             for p in pairs if rid in p["fixed"]][:8],
                "counter": [{"deck": p["deck"], "slide": p["slide"], "sha": p["sha"],
                             "kind": p["kind"], "before": p["before"], "after": p["after"]}
                            for p in pairs if rid in p["introduced"]][:8],
            }
            for rid in set(evidence) | set(counter)
        },
        "candidate_groups": [
            {"signature": list(k), "n": len(v),
             "examples": [{"deck": p["deck"], "slide": p["slide"], "sha": p["sha"],
                           "kind": p["kind"],
                           "before": p["before"][:220], "after": p["after"][:220]}
                          for p in v[:4]]}
            for k, v in groups if len(v) >= 2],
        "singletons": sum(1 for _k, v in groups if len(v) < 2),
    }


# ------------------------------------------------------------------- cli ----
def show(rep: dict, candidates_only=False):
    if not candidates_only:
        print(f"\n\033[1m{rep['pairs']} edits\033[0m across {rep['decks']} decks. "
              f"{rep['explained']} explained by a rule, {rep['unexplained']} not.\n")

        print("\033[1mevidence\033[0m   a human made exactly the fix this rule asks for")
        for rid, n in list(rep["evidence"].items())[:18]:
            print(f"  {n:>4}  {rid}")
        if not rep["evidence"]:
            print("   none")

        print("\n\033[1mcounter-evidence\033[0m   a human edited toward what this rule flags."
              "\n                   High counts here are false positives with a witness.")
        for rid, n in list(rep["counter_evidence"].items())[:12]:
            print(f"  {n:>4}  {rid}")
        if not rep["counter_evidence"]:
            print("   none")

        print("\n\033[1mwhat the edits did\033[0m")
        for tag, n in list(rep["transformations"].items())[:16]:
            print(f"  {n:>4}  {tag}")

        print("\n\033[1mwords most often deleted\033[0m")
        print("  " + ", ".join(f"{w} ({n})" for w, n in
                               list(rep["words_removed"].items())[:14]))
        print("\n\033[1mwords most often added\033[0m")
        print("  " + ", ".join(f"{w} ({n})" for w, n in
                               list(rep["words_added"].items())[:14]))

    print(f"\n\033[1mcandidate rules\033[0m   edits no rule explains, grouped by what changed"
          f"\n                  {rep['singletons']} one-off groups not shown\n")
    for g in rep["candidate_groups"][:12]:
        sig = ", ".join(g["signature"])
        print(f"  \033[33m{g['n']:>3}\033[0m  {sig}")
        for ex in g["examples"][:2]:
            print(f"         \033[2m{ex['deck']}/{ex['slide']} {ex['kind']}\033[0m")
            print(f"         was: {ex['before'][:96]}")
            print(f"         now: {ex['after'][:96]}")
        print()


def show_rule(rep: dict, rid: str) -> int:
    """The edits behind one rule, both directions.

    A count is a prompt to look, never a license to act. Read the pairs: if the
    counter-evidence edits are cases where a human clearly wanted what the rule
    forbids, the rule is wrong or too broad. If they are cases where the human
    was doing something else and the rule was collateral, narrow the pattern
    instead of deleting it.
    """
    entry = rep.get("by_rule", {}).get(rid)
    if not entry:
        print(f"{rid} produced no evidence either way across {rep['pairs']} edits.\n"
              "That is not the same as being wrong. It may be a rule nobody breaks, "
              "or one whose defects predate the history.")
        return 0
    ev, ct = entry["evidence"], entry["counter"]
    print(f"\n\033[1m{rid}\033[0m   {rep['evidence'].get(rid, 0)} confirming, "
          f"{rep['counter_evidence'].get(rid, 0)} against\n")
    for label, rows, color in (("CONFIRMED  a human made this fix", ev, "32"),
                               ("AGAINST    a human edited toward what it flags", ct, "33")):
        if not rows:
            continue
        print(f"\033[{color}m{label}\033[0m")
        for r in rows:
            print(f"  \033[2m{r['deck']}/{r['slide']} {r['kind']} @{r['sha']}\033[0m")
            print(f"    was: {r['before'][:150]}")
            print(f"    now: {r['after'][:150]}")
        print()
    return 0


def audit(rep: dict, only=None) -> dict:
    """Is any rule overlinting?

    The evidence count answers "did a human ever make this fix". It does not
    answer "how often does this rule shout at copy nobody wanted to change",
    and that second question is the one that decides whether a linter gets
    switched off. So: count what every rule fires on across every deck as it
    stands today, and set it against what the history confirms.

    A rule that fires forty times and was never once confirmed by an edit is
    either wrong or describing something we do not actually mind. A rule that
    fires nowhere and confirms nothing is dead weight. Neither verdict is
    automatic; both are prompts to read.

    Scoped to one deck by default, like everything else here. Linting is always
    about the deck in hand. `--all-decks` widens it, which is the only way to get
    a fire rate worth reading, and it is read-only: it writes nothing into any
    deck. Use it when the question is "is this rule any good", not when the
    question is "is this deck any good".
    """
    import contract as contract_mod
    import slides as slides_cli

    fires = Counter()
    deck_hits = defaultdict(set)
    slides_seen = 0
    decks_linted = 0

    decks = slides_cli.find_decks()
    if only:
        decks = [x for x in decks if only.lower() in x.rel.lower()]
    for d in decks:
        if not contract_mod.has(d):
            continue
        decks_linted += 1
        try:
            slides_seen += len(deckparse.slides(d))
            for _sev, rid, _msg in contentlint.check(d):
                fires[rid] += 1
                deck_hits[rid].add(d.rel)
        except Exception as e:
            print(f"  skipped {d.rel}: {e}")

    ev, ct = rep.get("evidence", {}), rep.get("counter_evidence", {})
    all_rules = set(fires) | set(ev) | set(ct)
    rows = []
    for rid in sorted(all_rules):
        f, e, c = fires.get(rid, 0), ev.get(rid, 0), ct.get(rid, 0)
        nd = len(deck_hits.get(rid, ()))
        if rid in PAGE_SCOPE:
            # These are excluded from mining on purpose, so their evidence count
            # is zero by construction. Calling that "unconfirmed" would put a
            # structural rule in the suspect list for a reason that has nothing
            # to do with the rule: adding a missing ask slide is not a prose
            # edit, so no amount of history could ever confirm it.
            verdict = "not measurable by mining"
        elif c > e and c >= 2:
            verdict = "contested: read the pairs"
        elif f == 0 and e == 0:
            verdict = "dormant: nothing fires, nothing confirms"
        elif e == 0 and f >= 8:
            verdict = "noisy: fires often, never confirmed"
        elif e == 0 and f > 0:
            verdict = "unconfirmed"
        elif e and f <= e * 4:
            verdict = "earning it"
        else:
            verdict = "watch: fires well above what history confirms"
        rows.append({"rule": rid, "fires": f, "decks": nd, "evidence": e,
                     "counter": c, "verdict": verdict})

    return {"decks_linted": decks_linted, "slides": slides_seen,
            "total_findings": sum(fires.values()), "rows": rows}


def show_audit(a: dict):
    print(f"\n\033[1m{a['total_findings']} findings\033[0m across {a['slides']} slides "
          f"in {a['decks_linted']} decks with a contract."
          f"  {a['total_findings'] / max(1, a['slides']):.2f} per slide.\n")
    print(f"  {'rule':<6} {'fires':>5} {'decks':>5} {'confirm':>7} {'against':>7}  verdict")
    order = {"contested: read the pairs": 0, "noisy: fires often, never confirmed": 1,
             "watch: fires well above what history confirms": 2, "unconfirmed": 3,
             "dormant: nothing fires, nothing confirms": 4, "earning it": 5,
             "not measurable by mining": 6}
    for r in sorted(a["rows"], key=lambda r: (order.get(r["verdict"], 9), -r["fires"])):
        color = {0: "31", 1: "31", 2: "33", 3: "33", 4: "2", 5: "32", 6: "2"}[
            order.get(r["verdict"], 9)]
        print(f"  {r['rule']:<6} {r['fires']:>5} {r['decks']:>5} {r['evidence']:>7} "
              f"{r['counter']:>7}  \033[{color}m{r['verdict']}\033[0m")
    print("\n  A count is a prompt to read, never permission to act. "
          "`./slides mine --rule <id>` prints the pairs.")


def prompt_report(a) -> int:
    """Rows 16, 17 and 18: read the corpus nobody reads.

    Every finding in the workflow analysis that was not already visible in the
    code came out of the transcripts. Nothing had ever read them.
    """
    import prompts

    if not prompts.SESSIONS.exists():
        print(f"no session transcripts at {prompts.SESSIONS}")
        return 1
    rows = prompts.turns()
    directive = [r for r in rows if r["categories"]]
    print(f"\n\033[1m{len(rows)} short turns\033[0m across "
          f"{len({r['session'] for r in rows})} sessions. "
          f"{len(directive)} give direction or send something back.")

    if a.complaints:
        added, total = prompts.write_complaints(rows)
        print(f"\n  {total} turn(s) came back angry. {added} new, appended to "
              f"{paths.disp(prompts.COMPLAINTS)}")
        print("  They name the offending line verbatim, which is what a diff cannot do.")
        if not (a.prompts or a.by_deck):
            return 0

    if a.by_deck:
        print("\n\033[1mCorrective turns per deck\033[0m  "
              "(the number that says whether a skill change worked)")
        for deck, n, dels, share in prompts.by_deck(rows):
            bar = "#" * min(40, n)
            print(f"  {n:4d}  {share*100:3.0f}% deletions  {deck:34s} {bar}")

    if a.prompts:
        print("\n\033[1mWhat the corrections are about\033[0m")
        for cat, n, examples in prompts.cluster(rows):
            print(f"\n  \033[1m{n:4d}\033[0m  {cat}")
            for e in examples:
                print(f"          \033[2m{e}\033[0m")
        print("\n  A category is a shape, not a topic. A turn can be in more than one.")
        print("  Over-production is the one to watch: a quarter of every instruction "
              "being a deletion\n  means the system is adding what nobody asked for.")
    return 0


def main(argv):
    ap = argparse.ArgumentParser(prog="slides mine", description=__doc__.split("\n")[1])
    ap.add_argument("--deck", help="one deck fragment, default every deck")
    ap.add_argument("--revs", type=int, default=80, help="revisions per deck")
    ap.add_argument("--show", action="store_true", help="read the last report back")
    ap.add_argument("--candidates", action="store_true", help="just the candidate groups")
    ap.add_argument("--rule", help="read the edits behind one rule's evidence and "
                                   "counter-evidence, before you change it")
    ap.add_argument("--audit", action="store_true",
                    help="is any rule overlinting: what fires today against what "
                         "the history confirms")
    ap.add_argument("--all-decks", action="store_true",
                    help="widen past the deck in hand. Read-only, and the only way "
                         "to get a fire rate worth reading")
    ap.add_argument("--prompts", action="store_true",
                    help="mine the session transcripts instead of the diffs: what the "
                         "corrections are about, clustered")
    ap.add_argument("--by-deck", action="store_true",
                    help="with --prompts: corrective turns per deck and the share of "
                         "them that are deletions")
    ap.add_argument("--complaints", action="store_true",
                    help="with --prompts: append the angry turns to private/complaints.md")
    a = ap.parse_args(argv)

    if a.prompts or a.by_deck or a.complaints:
        return prompt_report(a)

    if a.audit:
        if not CORPUS.exists():
            print("no corpus yet. Run `slides mine --all-decks` once: evidence is "
                  "a property of a rule, so it has to be measured across decks.")
            return 1
        rep = json.loads(CORPUS.read_text())
        only = None
        if not a.all_decks:
            import slides as slides_cli
            only = a.deck or slides_cli.resolve_deck(a.deck).rel
        res = audit(rep, only)
        print(f"\n  scope: {only or 'every deck (--all-decks)'}")
        show_audit(res)
        out = REPORT.parent / "lint-audit.json"
        out.write_text(json.dumps(res, indent=2) + "\n")
        print(f"  wrote {paths.disp(out)}")
        return 0

    if a.show or a.candidates or a.rule:
        src = report_path("all" if a.all_decks else (a.deck or None))
        if not src.exists():
            src = CORPUS
        if not src.exists():
            print("no report yet. Run `slides mine --all-decks` first.")
            return 1
        rep = json.loads(src.read_text())
        if a.rule:
            return show_rule(rep, a.rule.upper())
        show(rep, candidates_only=a.candidates)
        return 0

    rels = deck_files()
    if not a.all_decks:
        # One deck at a time, always. Reading every history is how you learn a
        # rule; reading this one is how you work. The default is work.
        import slides as slides_cli
        frag = a.deck or slides_cli.resolve_deck(a.deck).rel
        rels = [r for r in rels if frag.lower() in r.lower()]
        if not rels:
            print(f"no deck history matches {frag!r}. `--all-decks` widens it.")
            return 1
    print(f"mining {len(rels)} deck histor"
          f"{'y' if len(rels) == 1 else 'ies'}, up to {a.revs} revisions each ...")
    rep = mine(rels, a.revs)
    rep["scope"] = "all decks" if a.all_decks else (a.deck or "deck in hand")
    out = report_path("all" if a.all_decks else (a.deck or "deck"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, indent=2) + "\n")
    show(rep)
    print(f"wrote {paths.disp(out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
