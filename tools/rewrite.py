#!/usr/bin/env python3
"""
The revise-and-rerank loop: propose rewrites, reject the unsafe ones, rank what
survives, and abstain unless the winner is clearly better.

Adapted from *AI-Slop to AI-Polish* (arXiv:2504.07532), which generates twenty
candidate edits, drops the ones scoring below the first draft, and takes the
best. Three changes for this repo:

**Generation happens outside.** The paper fine-tunes an editor model. We have no
GPU and the harness driving this repo is already a language model, so `--propose`
writes a work order and the agent fills in the candidates. Generation is the part
that needs a model; rejection, ranking and regression are the parts that have to
be deterministic and reproducible, and those are what live here.

**Rejection comes before ranking.** A candidate that breaks a rule, drops a
number or invents a proper noun is gone before anything ranks it. This is most
of the value and none of the risk: it is string work, it is fast, and it is the
reason the loop is safe to run over a real deck.

**It abstains by default.** A winner is applied only if it clears a rule the
original broke. Nothing else can select: two models were measured on this
repo's own kept edits and both were deleted, so on copy that is already good,
abstaining on every unit is the correct outcome rather than a failure.

    slides rewrite <deck> --propose [names...]   write the work order
    slides rewrite <deck> --score  <order.json>  reject, rank, decide
    slides rewrite <deck> --apply  <order.json>  write accepted edits into deck.html
"""
import copy
import json
import pathlib
import re
import sys
from datetime import datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import contentlint  # noqa: E402
import contract  # noqa: E402
import deckparse  # noqa: E402
import profiles  # noqa: E402
import usspell  # noqa: E402

import paths  # noqa: E402

# Words a reader sees, per page role. From the budget table in the slides skill.
BUDGET = {"cover": 35, "divider": 12, "artifact": 40, "appendix": 160, "default": 110}
CEILING = 180

# Things that must survive a rewrite verbatim. A number, a date, a currency
# figure, an acronym or a proper noun that goes missing is the failure mode that
# makes an automated edit unshippable, so it is checked before anything else.
NUMERIC = re.compile(r"\$?\d[\d,]*(?:\.\d+)?%?")
ACRONYM = re.compile(r"\b[A-Z]{2,}(?:s)?\b")
CAPPED = re.compile(r"\b[A-Z][a-zA-Z0-9&.\-]{2,}\b")

# Sentence-initial capitals and ordinary words that happen to start a sentence
# are not proper nouns. Keeping this list short and obvious beats a tagger.
NOT_PROPER = {
    "The", "This", "That", "These", "Those", "We", "You", "They", "It", "Our",
    "Their", "Your", "And", "But", "For", "With", "From", "When", "Where",
    "What", "Which", "While", "After", "Before", "Every", "Each", "Both",
    "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
    "Ten", "First", "Second", "Third", "Then", "There", "Here", "Now", "Not",
    "No", "Nothing", "Anything", "Something", "Because", "Since", "Once",
    "Most", "More", "Less", "Same", "Only", "Just", "Also", "Still", "Even",
    "How", "Why", "Who", "Whose", "Whom", "Its", "His", "Her", "Him", "She",
    "He", "Them", "Us", "Me", "My", "Mine", "Ours", "Yours", "Theirs",
}


def fact_inventory(text: str) -> dict:
    """Numbers, acronyms and proper nouns a rewrite has to carry forward.

    Sentence-initial capitals are excluded unless the same word also appears
    capitalized mid-sentence. Without that, "Spend keeps rising" made "Spend" a
    protected proper noun and no candidate could reword the opening, which is
    the one thing a rewrite of a standfirst usually wants to do. A real proper
    noun ("Acme", "Map") shows up capitalized somewhere it is not the first
    word, or is in the acronym set.
    """
    acronyms = set(ACRONYM.findall(text))
    initial = set()
    for sent in re.split(r"(?<=[.!?])\s+", text):
        m = CAPPED.match(sent.strip())
        if m:
            initial.add(m.group(0))
    mid = set()
    for sent in re.split(r"(?<=[.!?])\s+", text):
        body = sent.strip()
        m = CAPPED.match(body)
        rest = body[m.end():] if m else body
        mid |= set(CAPPED.findall(rest))
    caps = {c for c in CAPPED.findall(text)
            if c not in NOT_PROPER and (c not in initial or c in mid)}
    return {"numbers": sorted(NUMERIC.findall(text)),
            "acronyms": sorted(acronyms),
            "proper": sorted(caps - acronyms)}


SINGULAR = {"numbers": "number", "acronyms": "acronym", "proper": "proper noun"}

# A quantity written as a word, attached to a unit somebody could hold us to.
#
# The figure regex only sees digits, so the first accepted rewrite on deck 14
# turned "one pod, one month" into "in four weeks" and nothing objected. Same
# duration, different promise, and a promise is exactly what must not change
# quietly.
#
# Bare counts are deliberately *not* protected. R19 exists to delete "one pod,
# one month", so requiring every number word to survive would make the rule
# impossible to satisfy. Only a quantity bound to a measure is a fact.
# Units are measures only: time, money, proportion. Countable *things* are
# excluded on purpose. "One pod" is the bare rhetorical count R19 exists to
# delete, so protecting it would put the fact check and the style rule in direct
# opposition and nothing would ever pass.
#
# `a` and `an` count as one. "In a month" keeps the promise "one month" makes,
# and rejecting it cost five otherwise-good candidates the first time this ran.
QUANTITY = re.compile(
    r"\b(a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|dozen|half)"
    r"[\s-]+(second|minute|hour|day|week|weekend|fortnight|month|quarter|year|"
    r"dollar|percent|point)s?\b", re.I)

# Roughly equal durations, so a rewrite may say the thing the other way round.
# One month and four weeks are the same promise; one month and six weeks are not.
SAME_QUANTITY = [
    {("one", "month"), ("four", "week")},
    {("one", "year"), ("twelve", "month"), ("four", "quarter")},
    {("one", "week"), ("seven", "day")},
    {("one", "day"), ("twenty", "four", "hour")},
    {("one", "quarter"), ("three", "month")},
    {("half", "year"), ("six", "month"), ("two", "quarter")},
]


def quantities(text: str) -> set:
    out = set()
    for m in QUANTITY.finditer(text):
        n = m.group(1).lower()
        out.add(("one" if n in ("a", "an") else n, m.group(2).lower()))
    return out


def _equivalent(a: tuple, b: tuple) -> bool:
    return any(a in group and b in group for group in SAME_QUANTITY)


def quantity_problems(before: str, after: str) -> list:
    qb, qa = quantities(before), quantities(after)
    lost = [q for q in qb if q not in qa and not any(_equivalent(q, x) for x in qa)]
    gained = [q for q in qa if q not in qb and not any(_equivalent(q, x) for x in qb)]
    out = []
    if gained:
        out.append("states a quantity the original does not: "
                   + ", ".join(f"{n} {u}" for n, u in sorted(gained)))
    elif lost:
        out.append("drops the stated quantity "
                   + ", ".join(f"{n} {u}" for n, u in sorted(lost)))
    return out


def fact_problems(before: str, after: str) -> list:
    """Everything the original asserted has to still be there, and nothing new
    may appear. Both directions matter: a dropped figure is a lie by omission
    and an invented one is a lie.

    The two directions are asked differently on purpose. **Lost** is checked by
    looking for the original's token anywhere in the candidate's text, not by
    re-deriving the candidate's inventory: the sentence-initial rule in
    `fact_inventory` is position-dependent, so a proper noun that sat
    mid-sentence in the original and opens a sentence in the rewrite would be
    reported as dropped when it is right there. That produced three false
    rejections on the word `Build` the first time this ran. **Gained** does use
    the derived inventory, because there the position rule is what stops every
    reworded opening from looking like an invention.
    """
    a, b = fact_inventory(before), fact_inventory(after)
    out = []
    for kind in ("numbers", "acronyms", "proper"):
        lost = [x for x in a[kind]
                if not re.search(r"(?<![\w$])" + re.escape(x) + r"(?![\w%])", after)]
        gained = [x for x in b[kind] if x not in a[kind]]
        if lost:
            label = SINGULAR[kind] if len(lost) == 1 else kind
            out.append(f"drops {label} {', '.join(map(repr, lost))}")
        if gained:
            out.append(f"invents {', '.join(map(repr, gained))}, which is not in the original")
    return out


# ------------------------------------------------------------------ units ----
H1 = re.compile(r"(<h1[^>]*>)(.*?)(</h1>)", re.S)


def units(deck, only=None) -> list:
    """One editable text run per entry: the headline, the standfirst, the
    takeaway pill, each paragraph.

    Each unit carries the exact HTML it replaces, so `--apply` is a string
    substitution inside one `<section>` rather than a reparse. If that fragment
    is not unique inside its slide, the unit is dropped: a rewrite that could
    land in two places is not worth the risk.
    """
    out = []
    for s in deckparse.slides(deck):
        if only and s.name not in only:
            continue
        frags = []
        m = H1.search(s.raw)
        if m:
            frags.append(("headline", m.group(0), m.group(2)))
        for pm in deckparse.PROSE.finditer(s.raw):
            frag = pm.group(0)
            inner = re.sub(r"^<[^>]+>|</[a-z]+>$", "", frag, flags=re.I)
            kind = "prose"
            if re.search(r'class="[^"]*\bfoot\b', frag):
                kind = "takeaway"
            elif re.search(r'class="[^"]*\bsub\b', frag):
                kind = "standfirst"
            frags.append((kind, frag, inner))
        for i, (kind, frag, inner) in enumerate(frags):
            text = deckparse.clean(inner)
            if not text or len(text.split()) < 4:
                continue
            # A run that starts mid-sentence is half of a sentence whose opening
            # lives in a different element, usually because a big number sits in
            # its own span. There is nothing to judge and nothing safe to
            # rewrite: "of margin over the next few years." was labeled "both
            # bad" twice by a human before this filter existed.
            if re.match(r"^(?:[a-z]|of |and |but |or |to |for |with |that |which |so )",
                        text):
                continue
            if s.raw.count(frag) != 1:
                continue
            out.append({
                "id": f"{s.name}#{i}", "slide": s.name, "kind": kind,
                "role": s.role, "chrome": s.nofoot,
                "html": frag, "inner": inner, "text": text,
                "words": len(text.split()),
                "facts": fact_inventory(text),
                "candidates": [],
            })
    return out


def budget_for(unit) -> int:
    role = (unit.get("role") or "").lower()
    for key in ("cover", "divider", "artifact", "appendix"):
        if key in role:
            return BUDGET[key]
    if unit.get("chrome"):
        return BUDGET["divider"]
    return BUDGET["default"]


# -------------------------------------------------------------- rejection ----
def substituted(html: str, unit: dict, candidate: str) -> str:
    """The whole deck with one unit's inner text replaced. The tag stays, so a
    candidate cannot smuggle in markup or a class name."""
    old_inner = unit["inner"]
    new_frag = unit["html"].replace(old_inner, candidate, 1)
    return html.replace(unit["html"], new_frag, 1)


class Sandbox:
    """A deck object backed by a temp file, so contentlint can lint a candidate
    without touching the real deck.html."""

    def __init__(self, real_deck, html_text, tmpdir):
        self.config = real_deck.config
        self.html = tmpdir / "deck.html"
        self.html.write_text(html_text)
        self.dir = tmpdir


def lint_ids(deck) -> set:
    return {rid for _sev, rid, _msg in contentlint.check(deck)}


def reject(unit, candidate, ctx) -> list:
    """Every reason this candidate cannot be used. Empty means it survives.

    Ordered cheapest first, and it stops at the first failure per category so a
    rejection reason is readable rather than a wall.
    """
    problems = []
    text = deckparse.clean(candidate)

    if not text:
        return ["empty"]
    if text == unit["text"]:
        return ["identical to the original"]
    if re.search(r"<[a-z/!]", candidate, re.I):
        problems.append("contains markup. Candidates are text only.")

    # Firm rules, checked directly so a candidate never even reaches the linter
    # carrying one.
    if "—" in text:
        problems.append("em dash")
    brit = usspell.find(text)
    if brit:
        problems.append("British spelling: "
                        + ", ".join(f"{b} -> {u}" for _o, b, u in brit[:3]))

    # Word budget for the page this unit sits on, measured as a *change* rather
    # than an absolute. A rewrite is not responsible for a page that was already
    # over budget before anybody touched it, and treating it as responsible
    # rejected 45 of 50 candidates on deck 14, whose capability pages run well
    # past 110 words by design. So: a candidate may not push the page further
    # over a line it is already past, and may not cross a line it was under.
    was = ctx["slide_words"][unit["slide"]]
    now = was - unit["words"] + len(text.split())
    cap = budget_for(unit)
    for limit, label in ((CEILING, f"the {CEILING}-word ceiling"), (cap, f"a {cap}-word budget")):
        if now <= limit:
            continue
        if was <= limit:
            problems.append(f"page would go from {was} to {now} words, crossing {label}")
        elif now > was:
            problems.append(f"page is already at {was} words, past {label}, and this "
                            f"takes it to {now}")
        break

    # Facts. The check that makes the loop safe to run unattended.
    problems += fact_problems(unit["text"], text)
    problems += quantity_problems(unit["text"], text)

    # The rules, last, because it costs a lint pass. A candidate may not
    # introduce a finding the original did not have.
    ids = ctx["lint"](unit, candidate)
    introduced = sorted(ids - ctx["baseline"])
    if introduced:
        problems.append("introduces " + ", ".join(introduced))
    unit.setdefault("_lint_cache", {})[candidate] = ids
    return problems


# ---------------------------------------------------------------- ranking ----
def rank(unit, survivors, ctx) -> list:
    """Score each survivor on how many findings it clears that the original had.

    Rules only. Two models were measured against this repo's own kept edits and
    both were deleted: a reward model that sat at chance, and a critic that
    turned out to be picking whichever text came second. spec/rewrite.json holds
    the numbers. Rules are deterministic and in-domain by construction, so
    ranking on them is the whole of it, and a tie stays a tie for a person to
    break.
    """
    baseline = ctx["baseline"]
    scored = []
    for c in survivors:
        ids = unit.get("_lint_cache", {}).get(c) or ctx["lint"](unit, c)
        cleared = sorted(baseline - ids)
        scored.append({"text": c, "rules_cleared": cleared,
                       "rules_score": len(cleared)})

    return sorted(scored, key=lambda s: s["rules_score"], reverse=True)


def decide(unit, ranked, ctx) -> dict:
    """Accept, or abstain and say why. Abstaining is the normal answer."""
    if not ranked:
        return {"action": "abstain", "why": "no candidate survived rejection"}
    best = ranked[0]

    if best["rules_score"] > 0:
        return {"action": "accept", "text": best["text"],
                "why": f"clears {', '.join(best['rules_cleared'])}", "candidate": best}

    # No rule cleared, so there is nothing here that can decide. Both models
    # tried for this job and neither earned it, so this is where the loop stops
    # and a person reads the candidate.
    return {"action": "abstain", "candidate": best,
            "why": ("no rule cleared, and no model is allowed to select here. "
                    "See spec/rewrite.json. A human decides this one.")}


# ------------------------------------------------------------------- runs ----
def build_ctx(deck, all_units, tmpdir):
    html = deck.html.read_text()
    slide_words = {s.name: len(s.text.split()) for s in deckparse.slides(deck)}
    baseline = lint_ids(deck)

    def lint(unit, candidate):
        return lint_ids(Sandbox(deck, substituted(html, unit, candidate), tmpdir))

    cfg = json.loads((paths.KIT / "spec" / "rewrite.json").read_text())

    return {"html": html, "slide_words": slide_words, "baseline": baseline,
            "lint": lint, "models_off": {k: cfg.get(k, {}).get("why_off")
                                         for k in ("reward_model", "critic")}}


def cmd_propose(deck, only, out_path):
    us = units(deck, only)
    c = contract.get(deck)
    prof = profiles.for_contract(c)
    order = {
        "deck": deck.rel, "created": datetime.now().isoformat(timespec="seconds"),
        "profile": prof.id,
        "voice_cards": [{"standard": sid, "card": card} for sid, card in prof.voice_cards],
        "instructions": [
            "Write 5 to 20 rewrites per unit into its `candidates` array, as plain strings.",
            "Text only. No markup, no new classes. The tag around the unit is kept.",
            "Every number, acronym and proper noun in `facts` must survive verbatim, and "
            "you may not introduce one that is not already there.",
            "Stay inside `budget_words` for the page the unit sits on.",
            "No em dashes. US spelling. Do not introduce a finding the original does not have.",
            "Then run `slides rewrite <deck> --score <this file>`.",
        ],
        "hard_rules": [r["rule"] for s in prof.standards for r in s.get("hard_rules", [])],
        "params": prof.params,
        "avoid_words": sorted(prof.avoid_words),
        "baseline_findings": sorted(lint_ids(deck)),
        "units": us,
    }
    for u in order["units"]:
        u["budget_words"] = budget_for(u)
        u.pop("_lint_cache", None)
    out_path.write_text(json.dumps(order, indent=2) + "\n")
    return order


def cmd_score(deck, order_path, tmpdir):
    order = json.loads(order_path.read_text())
    ctx = build_ctx(deck, order["units"], tmpdir)
    results = []
    for unit in order["units"]:
        cands = unit.get("candidates") or []
        rejected, survivors = [], []
        for c in cands:
            why = reject(unit, c, ctx)
            (rejected if why else survivors).append({"text": c, "why": why} if why else c)
        ranked = rank(unit, survivors, ctx)
        d = decide(unit, ranked, ctx)
        results.append({"unit": unit["id"], "slide": unit["slide"], "kind": unit["kind"],
                        "original": unit["text"], "n_candidates": len(cands),
                        "n_rejected": len(rejected), "rejected": rejected,
                        "ranked": ranked, "decision": d})
    order["results"] = results
    order["scored"] = datetime.now().isoformat(timespec="seconds")
    order["models_off"] = ctx["models_off"]
    # The per-candidate lint cache holds sets, which do not serialize and are
    # not worth keeping. The log records the findings that mattered instead.
    for u in order["units"]:
        u.pop("_lint_cache", None)
    order_path.write_text(json.dumps(order, indent=2) + "\n")
    return order


def cmd_apply(deck, order_path):
    order = json.loads(order_path.read_text())
    if "results" not in order:
        return None, "this order has not been scored yet. Run --score first."
    html = deck.html.read_text()
    by_id = {u["id"]: u for u in order["units"]}
    applied = []
    for r in order["results"]:
        if r["decision"]["action"] != "accept":
            continue
        u = by_id[r["unit"]]
        if html.count(u["html"]) != 1:
            return None, (f"{u['id']}: the fragment is no longer unique in deck.html. "
                          "The deck changed since --propose. Re-propose.")
        html = substituted(html, u, r["decision"]["text"])
        applied.append(r)
    if applied:
        deck.html.write_text(html)
    return applied, None
