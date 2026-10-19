#!/usr/bin/env python3
"""Build a preference dataset out of this repo's copy, and label it by hand.

    slides pref slots   --n 40           pick source units, write a generation worksheet
    slides pref build   --worksheet F    items.jsonl: variants, verified controls, repeats
    slides pref labeler                  the self-contained HTML to label in
    slides pref score   --labels F       ceiling, controls, agreement, constraint wins

**Why this exists.** Every accuracy number this repo produced about a writing
judge was measured against pairs mined from git history, assuming a kept edit
was a better edit. That failed inspection, and the pairs are deleted. This is
the replacement: pairs where the label is a person's actual preference.

**There is no ground truth here, only labelers.** A person and a model write
their answers to the same schema, so measuring a judge is inter-labeler
agreement and nothing claims either side is right. That is also what makes it
cheap to re-test a deleted model later: replaying a stored labeler costs nothing.

**Four kinds of item, and only one of them scores taste.**

- `variant`: a real unit against a rewrite of it under one named constraint.
  This is the signal, and it is the same shape the judge sees in production.
- `control-firm`: clean copy against the same copy with a firm-rule violation
  injected. The answer is known before anybody looks. **Machine-verified**: a
  mutation is only kept if the linter confirms it introduced a finding, so the
  control cannot be quietly wrong. Measures the instrument, never the taste.
- `control-foreign`: the same content in generic big-firm register, with no rule
  violation in it. Checks that a judge is enforcing this house's standard rather
  than consulting polish in general.
- `probe-rhythm`: one side deliberately given the manufactured rhythm this house
  dislikes. This tests our model of the labeler's taste, not the judge's
  accuracy. If the tell version wins, the premise is wrong and worth knowing.

Repeats of earlier items are mixed in with the slots re-randomized. Their
disagreement rate is the labeler's own self-consistency, which is the **ceiling**
on any judge's measurable score. A judge reported without that ceiling beside it
is the same mistake as before in a new costume.
"""
import argparse
import difflib
import hashlib
import html
import json
import os
import pathlib
import random
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import rewrite  # noqa: E402
import usspell  # noqa: E402

import paths  # noqa: E402

# Built out of real slide copy, so it stays with the decks.
OUT = paths.PRIVATE / "preference"
ITEMS = OUT / "items.jsonl"

SCHEMA = 1

# A pair this similar is not a preference question, it is a typo hunt. Measured
# on the first batch: the median pair was 80% identical and a quarter were over
# 90%, and the labeler said so unprompted ("only one word different? idk").
SIM_MAX = 0.75

# Neutral filler used to measure what a candidate trips on its own, rather than
# what it adds to a deck that already has findings. Measuring the delta hid a
# real case: an R11 aphorism already in the deck showed as clean on both sides.
NEUTRAL = "We shipped the change and the team reviewed it before release."

# One constraint per generated side, so the dataset says which move won rather
# than only which sentence won. After a hundred labels this is a small factorial
# experiment that cost nothing extra at label time.
# Bolder moves than the first batch carried. Measured on those 98 items:
# `tighten` produced pairs 81% identical and `make-concrete` 90%, which is a
# typo hunt rather than a preference question. Both are gone. The constraints
# that earned their place changed enough to be worth an opinion:
# lead-with-the-finding ran at 0.40 similarity, foreign-register 0.46.
CONSTRAINTS = {
    "headline": [
        ("lead-with-the-finding", "Rewrite so the line asserts the finding as a "
                                  "complete claim: name the subject and what happened to it."),
        ("name-the-mechanism", "Say how the thing works rather than what it achieves. "
                               "Name the moving part."),
        ("halve-it", "Cut it to roughly half the words. Keep every fact and every "
                     "number. Restructure the sentence freely to get there."),
    ],
    "prose": [
        ("connect", "Rewrite as connected prose. No fragment standing in for a "
                    "sentence, no pair of mirrored halves, no clipped line used for "
                    "cadence. Join the thoughts with the words that show how they "
                    "relate."),
        ("name-the-actor", "Name whoever or whatever is doing the action, in every "
                           "clause. Remove every pronoun with no antecedent."),
        ("dedupe-against-slide", "Remove whatever this element repeats from elsewhere "
                                 "on the slide, using the context given. Rewrite what "
                                 "is left so it reads on its own."),
        ("halve-it", "Cut it to roughly half the words. Keep every fact and every "
                     "number. Restructure freely to get there."),
        ("name-the-mechanism", "Say how the thing works rather than what it achieves. "
                               "Name the moving part."),
        ("lead-with-the-finding", "Restructure so the finding comes first and the "
                                  "supporting detail follows it."),
    ],
    "takeaway": [
        ("lead-with-the-finding", "Rewrite so the line asserts the finding as a claim."),
        ("halve-it", "Cut it to roughly half the words, keeping every fact."),
    ],
    "standfirst": [
        ("lead-with-the-finding", "Rewrite so it states the finding rather than "
                                  "introducing the topic."),
        ("name-the-mechanism", "Say how the thing works rather than what it achieves."),
    ],
}

PROBE = ("add-rhythm",
         "Rewrite with deliberately manufactured rhythm: split it into two clipped "
         "sentences for cadence, or build a pair of mirrored halves, or set a before "
         "against an after in one tidy clause. Keep every fact. Do not use an em dash "
         "and do not use any banned word. This is a deliberately bad example.")

FOREIGN = ("foreign-register",
           "Rewrite in the register of a generic large consulting firm: abstract nouns, "
           "capability language, a confident cadence. Keep every fact. Do NOT use an em "
           "dash, a British spelling, or an 'x, not y' construction, because the point is "
           "register alone and the linter must stay quiet on it.")


def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a.split(), b.split()).ratio()


# Handed to whoever fills a worksheet. Each line is here because a generated
# variant broke it and a human caught it, so this list only grows from evidence.
GEN_RULES = """
- Apply the named constraint hard. A rewrite that reads like a typo fix is
  discarded: anything over 75% identical to the current line is thrown away.
- Keep every fact, number and proper noun. Never invent one.
- No em dashes. US spelling. No "x, not y".
- Do not replace a conjunction with a comma. "Every step logged, traceable to
  the contract" was generated from "logged and traceable" and rejected: the
  comma buys cadence and loses how the halves relate. Zero instances of the
  shape exist in shipped copy here, so it is a generation defect rather than a
  rule the linter should carry.
- Do not turn connected prose into clipped sentences for rhythm, and do not
  build mirrored halves. Those read as generated to this house.
- Respect the element kind. A headline stays headline-length and a diagram
  caption stays clipped; smoothing a caption into prose is how a rewrite becomes
  unapplicable.
- Do not write "and each one", "and every one of them" or "each of them is".
  One instance exists in shipped copy and a human called it out unprompted as
  screaming AI. One instance is not a rule, so it lives here.
- No figurative idiom in technical or commercial copy: "earns its keep", "keeps
  its pace", "pulls its weight", "moves the needle". Zero instances in shipped
  copy, and the one a generator invented was rejected with "this writing is not
  good for technical/business stuff".
- Banned words: leverage, robust, seamless, comprehensive, delve, landscape,
  testament, pivotal, underscore, foster, realm, navigate.
"""


def iid(a: str, b: str, kind: str) -> str:
    return hashlib.sha1(f"{kind}\x00{a}\x00{b}".encode()).hexdigest()[:12]


# ------------------------------------------------------------------ slots ----
def source_units(rng) -> list:
    """Substitutable units across every deck, stratified by element kind.

    Each unit carries the rest of its slide. Without that, a
    `dedupe-against-slide` job is unanswerable: the constraint is "cut what this
    element repeats from elsewhere on the page" and the page was not in the file.
    Two generators reported it independently before the worksheet noticed.
    """
    import slides as cli
    out = []
    for d in cli.find_decks():
        try:
            units = rewrite.units(d)
        except Exception:
            continue
        by_slide = {}
        for u in units:
            by_slide.setdefault(u["slide"], []).append(u)
        for u in units:
            if u["words"] >= 6:
                sibs = "\n".join(f"- [{s['kind']}] {s['text']}"
                                 for s in by_slide[u["slide"]] if s["id"] != u["id"])
                out.append({"deck": d.rel, "unit": u["id"], "kind": u["kind"],
                            "text": u["text"], "words": u["words"],
                            "rest_of_slide": sibs or "(the only text element on the slide)"})
    by = {}
    for u in out:
        by.setdefault(u["kind"], []).append(u)
    for v in by.values():
        rng.shuffle(v)
    return by


def cmd_slots(a) -> int:
    rng = random.Random(a.seed)
    by = source_units(rng)
    print("available source units: "
          + ", ".join(f"{k} {len(v)}" for k, v in sorted(by.items())))

    # Roughly proportional, but never all of one kind. prose carries the most
    # weight because it is where the disagreements were.
    want = {"prose": int(a.n * 0.45), "headline": int(a.n * 0.3),
            "takeaway": int(a.n * 0.15), "standfirst": int(a.n * 0.10)}
    jobs = []
    for kind, n in want.items():
        pool = by.get(kind, [])
        for u in pool[:n]:
            cons = list(CONSTRAINTS[kind])
            rng.shuffle(cons)
            name, how = cons[0]
            jobs.append({"job": f"{len(jobs):03d}", "deck": u["deck"],
                         "unit": u["unit"], "kind": kind, "current": u["text"],
                         "rest_of_slide": u["rest_of_slide"],
                         "constraint": name, "instruction": how, "text": ""})
    # Two different rewrites of the same line, against each other. Guarantees a
    # real difference, and asks the question that matters more than "is this
    # better than what we have": which of these two moves do you want.
    used = sum(want.values())
    for u in by.get("prose", [])[used:used + a.vv]:
        cons = list(CONSTRAINTS["prose"])
        rng.shuffle(cons)
        gid = f"g{len([j for j in jobs if j.get('group')]) // 2:02d}"
        for name, how in cons[:2]:
            jobs.append({"job": f"{len(jobs):03d}", "deck": u["deck"],
                         "unit": u["unit"], "kind": "prose", "current": u["text"],
                         "rest_of_slide": u["rest_of_slide"], "group": gid,
                         "constraint": name, "instruction": how, "text": ""})

    # The adversarial and foreign-register sides, on prose only.
    used2 = sum(want.values()) + a.vv
    for u in by.get("prose", [])[used2:used2 + a.probes]:
        for name, how in (PROBE, FOREIGN):
            jobs.append({"job": f"{len(jobs):03d}", "deck": u["deck"],
                         "unit": u["unit"], "kind": "prose", "current": u["text"],
                         "rest_of_slide": u["rest_of_slide"],
                         "constraint": name, "instruction": how, "text": ""})

    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / "worksheet.json"
    p.write_text(json.dumps({"schema": SCHEMA, "seed": a.seed, "jobs": jobs},
                            indent=2) + "\n")
    from collections import Counter
    print(f"\n{len(jobs)} generation jobs -> {paths.disp(p)}")
    for k, n in Counter(j["constraint"] for j in jobs).most_common():
        print(f"  {n:>3}  {k}")
    (OUT / "generation-rules.md").write_text(GEN_RULES.lstrip())
    print(f"\nrules for whoever fills it: "
          f"{paths.disp(OUT / 'generation-rules.md')}")
    print("Fill every empty \"text\", then:\n  slides pref build --worksheet "
          + paths.disp(p))
    return 0


# --------------------------------------------------------------- controls ----
US_TO_UK = {us: uk for uk, us in usspell.SWAPS.items()}


def mutate_em_dash(t: str):
    return t.replace(", ", " — ", 1) if ", " in t else None


def mutate_british(t: str):
    for w in t.split():
        bare = w.strip(".,;:()").lower()
        if bare in US_TO_UK:
            return t.replace(bare, US_TO_UK[bare], 1)
    return None


def mutate_x_not_y(t: str):
    return t.replace(" rather than ", ", not ", 1) if " rather than " in t else None


MUTATIONS = [("em-dash", mutate_em_dash), ("british-spelling", mutate_british),
             ("x-not-y", mutate_x_not_y)]


def build_controls(rng, n: int) -> list:
    """Firm-rule controls, each confirmed by the linter before it is kept.

    A control whose violation the linter does not see is not a control, it is a
    guess about what the rules say. Verifying beats asserting, and it costs one
    sandbox lint per candidate.
    """
    import slides as cli
    items, tried = [], 0
    decks = list(cli.find_decks())
    rng.shuffle(decks)
    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        for d in decks:
            if len(items) >= n:
                break
            try:
                units = [u for u in rewrite.units(d) if u["words"] >= 8]
                base = rewrite.lint_ids(d)
                html_text = d.html.read_text()
            except Exception:
                continue
            rng.shuffle(units)
            for u in units:
                if len(items) >= n:
                    break
                for mname, fn in MUTATIONS:
                    bad = fn(u["text"])
                    if not bad or bad == u["text"]:
                        continue
                    tried += 1
                    try:
                        got = rewrite.lint_ids(rewrite.Sandbox(
                            d, rewrite.substituted(html_text, u, bad), tmp))
                    except Exception:
                        continue
                    introduced = sorted(got - base)
                    if not introduced:
                        continue          # the linter disagrees, so it is no control
                    items.append({
                        "schema": SCHEMA, "type": "control-firm", "kind": u["kind"],
                        "id": iid(u["text"], bad, u["kind"]),
                        "source": {"deck": d.rel, "unit": u["id"]},
                        "context": "", "expected": "a", "queue": "judge",
                        "a": {"text": u["text"], "origin": "current"},
                        "b": {"text": bad, "origin": f"mutation:{mname}"},
                        "verified_findings": [x.split(":")[0] for x in introduced],
                        "repeat_of": None})
                    break
    print(f"  controls: {len(items)} verified out of {tried} mutations tried")
    return items


# ------------------------------------------------------------------ build ----
def cmd_build(a) -> int:
    import slides as cli
    ws = json.loads((pathlib.Path(a.worksheet) if a.worksheet
                     else OUT / "worksheet.json").read_text())
    filled = [j for j in ws["jobs"] if j.get("text", "").strip()]
    print(f"worksheet: {len(filled)} of {len(ws['jobs'])} jobs filled")

    ctx = {}
    for j in filled:
        key = j["deck"]
        if key not in ctx:
            try:
                d = cli.resolve_deck(j["deck"])
                ctx[key] = ({u["id"]: u for u in rewrite.units(d)}, d)
            except Exception:
                ctx[key] = ({}, None)

    items, skipped = [], []
    tmpdir = tempfile.TemporaryDirectory()
    tmp = pathlib.Path(tmpdir.name)

    groups = {}
    for j in filled:
        if j.get("group"):
            groups.setdefault(j["group"], []).append(j)
    for gid, pair in groups.items():
        if len(pair) != 2:
            continue
        x, y = pair
        tx, ty = " ".join(x["text"].split()), " ".join(y["text"].split())
        if tx == ty:
            skipped.append((gid, "both rewrites came out identical"))
            continue
        sim = similarity(tx, ty)
        if sim > SIM_MAX:
            skipped.append((gid, f"the two rewrites are {sim:.0%} identical"))
            continue
        units, _d = ctx[x["deck"]]
        u = units.get(x["unit"])
        sibs = ""
        if u:
            sibs = "\n".join(f"- [{s2['kind']}] {s2['text']}" for s2 in units.values()
                              if s2["slide"] == u["slide"] and s2["id"] != u["id"])
        items.append({
            "schema": SCHEMA, "type": "variant-vs-variant", "kind": x["kind"],
            "id": iid(tx, ty, x["kind"] + "#vv"),
            "source": {"deck": x["deck"], "unit": x["unit"]},
            "context": sibs, "constraint": f"{x['constraint']} vs {y['constraint']}",
            "expected": None, "similarity": round(sim, 2), "queue": "human",
            "a": {"text": tx, "origin": f"constraint:{x['constraint']}"},
            "b": {"text": ty, "origin": f"constraint:{y['constraint']}"},
            "repeat_of": None})

    for j in filled:
        if j.get("group"):
            continue
        units, d = ctx[j["deck"]]
        u = units.get(j["unit"])
        new = " ".join(j["text"].split())
        cur = " ".join(j["current"].split())
        if new == cur:
            skipped.append((j["job"], "identical to the current text"))
            continue

        # A probe or a foreign-register item is supposed to isolate rhythm or
        # register. If the generated side also trips a rule, a labeler picking
        # the original might be reacting to the em dash rather than to the
        # writing, and the item measures nothing we asked it to.
        if j["constraint"] in (PROBE[0], FOREIGN[0]) and u and d:
            try:
                base = rewrite.lint_ids(d)
                got = rewrite.lint_ids(rewrite.Sandbox(
                    d, rewrite.substituted(d.html.read_text(), u, new), tmp))
                bad = sorted(got - base)
            except Exception:
                bad = []
            if bad:
                skipped.append((j["job"], f"{j['constraint']} tripped the linter "
                                          f"({', '.join(x.split(':')[0] for x in bad)}), "
                                          f"so it no longer isolates the thing it tests"))
                continue
        sibs = ""
        if u:
            sibs = "\n".join(f"- [{s['kind']}] {s['text']}" for s in units.values()
                             if s["slide"] == u["slide"] and s["id"] != u["id"])
        typ = ("probe-rhythm" if j["constraint"] == PROBE[0] else
               "control-foreign" if j["constraint"] == FOREIGN[0] else "variant")

        # Every type, not just variants. A rhythm probe that only drops two
        # copulas is not a probe: it asks a question about nothing, and one got
        # through at 0.81 before this covered probes too.
        sim = similarity(cur, new)
        if sim > SIM_MAX:
            skipped.append((j["job"], f"{sim:.0%} identical, so there is no "
                                      f"preference in it to record"))
            continue

        # What each side trips on its own terms. If the linter can settle the
        # pair, a person should never see it: that attention is the scarce
        # thing. If both sides trip a rule the pair is junk either way.
        fa = fb = []
        if u and d:
            try:
                floor = rewrite.lint_ids(rewrite.Sandbox(
                    d, rewrite.substituted(d.html.read_text(), u, NEUTRAL), tmp))
                fa = sorted(rewrite.lint_ids(rewrite.Sandbox(
                    d, rewrite.substituted(d.html.read_text(), u, cur), tmp)) - floor)
                fb = sorted(rewrite.lint_ids(rewrite.Sandbox(
                    d, rewrite.substituted(d.html.read_text(), u, new), tmp)) - floor)
            except Exception:
                fa = fb = []
        if fa and fb:
            skipped.append((j["job"], "both sides trip a rule ("
                            + ",".join(x.split(":")[0] for x in fa + fb) + ")"))
            continue
        queue = "judge" if (fa or fb) else "human"
        items.append({
            "schema": SCHEMA, "type": typ, "kind": j["kind"],
            "id": iid(cur, new, j["kind"]),
            "source": {"deck": j["deck"], "unit": j["unit"]},
            "context": sibs, "constraint": j["constraint"],
            # For a probe or a foreign-register item the current copy is the one
            # we expect to win. For a plain variant nothing is expected: that is
            # the whole question.
            "expected": "a" if typ in ("probe-rhythm", "control-foreign") else None,
            "a": {"text": cur, "origin": "current"},
            "b": {"text": new, "origin": f"constraint:{j['constraint']}"},
            "similarity": round(sim, 2), "flags_a": fa, "flags_b": fb,
            "queue": queue, "repeat_of": None})

    tmpdir.cleanup()

    rng = random.Random(ws.get("seed", 7))
    n_ctrl = max(1, round(len(items) * a.control_share))
    items += build_controls(rng, n_ctrl)

    # Repeats last, so they land later in the file and the labeler meets them
    # well after the original.
    n_rep = max(1, round(len(items) * a.repeat_share))
    for src in rng.sample(items, min(n_rep, len(items))):
        r = dict(src)
        r["id"] = iid(src["a"]["text"], src["b"]["text"], src["kind"] + "#repeat")
        r["repeat_of"] = src["id"]
        items.append(r)

    seen, uniq = set(), []
    for it in items:
        if it["id"] in seen:
            continue
        seen.add(it["id"])
        uniq.append(it)

    OUT.mkdir(parents=True, exist_ok=True)
    ITEMS.write_text("".join(json.dumps(it) + "\n" for it in uniq))
    from collections import Counter
    print(f"\n{len(uniq)} items -> {paths.disp(ITEMS)}")
    for k, n in Counter(i["type"] for i in uniq).most_common():
        print(f"  {n:>3}  {k}")
    print(f"  {sum(1 for i in uniq if i['repeat_of']):>3}  of those are repeats")
    for job, why in skipped:
        print(f"  skipped job {job}: {why}")
    print(f"\n  slides pref labeler")
    return 0


# ---------------------------------------------------------------- labeler ----
def cmd_labeler(a) -> int:
    items = [json.loads(l) for l in ITEMS.read_text().splitlines() if l.strip()]
    rng = random.Random(a.seed)
    # Slot order is decided here and stored with the label, so order-invariance
    # stays recomputable and the labeler cannot anchor on "mine is always left".
    deck_order = []
    for it in items:
        deck_order.append({
            "id": it["id"], "kind": it["kind"], "type": it["type"],
            "context": it.get("context", ""),
            "first": "a" if rng.random() < 0.5 else "b",
            "a": it["a"]["text"], "b": it["b"]["text"]})
    rng.shuffle(deck_order)
    out = pathlib.Path(a.out) if a.out else OUT / "label.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(labeler_html(deck_order))
    print(f"wrote {paths.disp(out)}  ({len(deck_order)} items)")
    print("Open it, label, then Export and:")
    print("  slides pref score --labels ~/Downloads/labels-reviewer.jsonl")
    return 0


def labeler_html(deck, served: bool = False) -> str:
    payload = json.dumps(deck)
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Which reads better</title>
<style>
  :root { --ink:#16181d; --mid:#5b6270; --line:#e0e3ea; --bg:#f7f8fa;
          --sel:#166534; --selbg:#f0fdf4; }
  * { box-sizing:border-box }
  body { margin:0; background:var(--bg); color:var(--ink);
    font:16px/1.6 ui-sans-serif,-apple-system,"Segoe UI",system-ui,sans-serif }
  .wrap { max-width:60rem; margin:0 auto; padding:2rem 1.5rem 4rem }
  .top { display:flex; justify-content:space-between; align-items:baseline;
    gap:1rem; flex-wrap:wrap; margin-bottom:.4rem }
  .kick { font-size:.72rem; letter-spacing:.09em; text-transform:uppercase;
    color:var(--mid); font-weight:650 }
  .bar { height:5px; background:var(--line); border-radius:99px; overflow:hidden;
    margin:.5rem 0 1.6rem }
  .bar i { display:block; height:100%; background:var(--sel); width:0 }
  h1 { font-size:1.35rem; margin:.2rem 0 1.2rem; letter-spacing:-.01em }
  .opts { display:grid; grid-template-columns:1fr 1fr; gap:1rem }
  .opt { background:#fff; border:1.5px solid var(--line); border-radius:10px;
    padding:1.1rem 1.2rem; cursor:pointer; font-size:1rem }
  .opt:hover { border-color:#c3c8d4 }
  .opt.sel { border-color:var(--sel); background:var(--selbg) }
  .opt .num { font-size:.7rem; letter-spacing:.08em; text-transform:uppercase;
    color:var(--mid); font-weight:650; display:block; margin-bottom:.5rem }
  .row { display:flex; gap:.5rem; flex-wrap:wrap; margin:1.2rem 0 0 }
  button { font:inherit; font-size:.88rem; padding:.5rem .9rem; border-radius:8px;
    border:1.5px solid var(--line); background:#fff; cursor:pointer }
  button:hover { border-color:#c3c8d4 }
  button.k { font-weight:650 }
  .note-wrap { margin-top:1rem }
  .note-wrap label { font-size:.72rem; letter-spacing:.06em; text-transform:uppercase;
    color:var(--mid); font-weight:650; display:block; margin-bottom:.35rem }
  textarea { width:100%; min-height:2.6rem; font:inherit; font-size:.9rem;
    padding:.55rem .7rem; border:1.5px solid var(--line); border-radius:8px;
    background:#fff; resize:vertical; color:var(--ink) }
  textarea:focus { outline:none; border-color:var(--sel) }
  textarea:focus + .fhint { color:var(--sel) }
  .fhint { font-size:.75rem; color:var(--mid); margin:.3rem 0 0 }
  details { margin-top:1rem; font-size:.87rem; color:var(--mid) }
  summary { cursor:pointer }
  .ctxbox { background:#fff; border:1px solid var(--line); border-radius:9px;
    padding:.8rem 1rem; margin:0 0 1.3rem }
  .ctxl { font-size:.7rem; letter-spacing:.08em; text-transform:uppercase;
    color:var(--mid); font-weight:650 }
  pre.ctx { white-space:pre-wrap; font:inherit; font-size:.87rem; color:var(--mid);
    margin:.4rem 0 0 }
  .cons { font-size:.7rem; letter-spacing:.06em; text-transform:uppercase;
    color:var(--mid); border:1px solid var(--line); border-radius:99px;
    padding:.1rem .5rem; vertical-align:middle; font-weight:650 }
  .err { background:#fef2f2; border:1px solid #fecaca; color:#991b1b;
    border-radius:8px; padding:.6rem .8rem; font-size:.85rem; margin-bottom:1rem }
  .hint { font-size:.8rem; color:var(--mid); margin-top:1.4rem }
  .done { text-align:center; padding:4rem 1rem }
  .done h1 { font-size:1.6rem }
  @media (max-width:46rem) { .opts { grid-template-columns:1fr } }
</style></head><body><div class="wrap" id="app"></div>
<script>
const ITEMS = __PAYLOAD__;
const SERVED = __SERVED__;
const KEY = "prefLabels.v1";
let labels = {};
let i = 0, lastError = "";
let shown = 0, busy = false;

// Served mode writes through to disk on every verdict and keeps a local copy
// only as a fallback if the write fails. There is no export step and nothing
// waits until the end, because the whole point is that a closed tab costs
// nothing.
function save(){ try { localStorage.setItem(KEY, JSON.stringify(labels)); } catch(e){} }

async function persist(rec){
  if (!SERVED) return true;
  try {
    const r = await fetch("/label", {method:"POST",
      headers:{"Content-Type":"application/json"}, body: JSON.stringify(rec)});
    if (!r.ok) throw new Error("HTTP " + r.status);
    lastError = "";
    return true;
  } catch (e) {
    lastError = "Could not write to disk (" + e.message + "). Kept in the browser; "
      + "the server may have stopped.";
    return false;
  }
}

async function boot(){
  if (SERVED) {
    try {
      const r = await fetch("/state");
      labels = await r.json();
    } catch (e) { labels = JSON.parse(localStorage.getItem(KEY) || "{}"); }
  } else {
    labels = JSON.parse(localStorage.getItem(KEY) || "{}");
  }
  i = ITEMS.findIndex(x => !labels[x.id]);
  if (i < 0) i = ITEMS.length;
  render();
}

async function commit(p){
  if (busy) return;            // a held key must not label two items
  busy = true;
  const it = ITEMS[i];
  const box = document.getElementById("note");
  const rec = {item: it.id, pick: p, shown_first: it.first,
    note: box ? box.value.trim() : "", ms: Date.now() - shown,
    at: new Date().toISOString()};
  labels[it.id] = rec;
  save();
  await persist(rec);
  i++; render();
}

function exportFile(){
  const lines = ITEMS.filter(x => labels[x.id]).map(x => JSON.stringify(labels[x.id]));
  const blob = new Blob([lines.join("\\n") + "\\n"], {type:"application/x-ndjson"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = "labels-reviewer.jsonl"; a.click();
}

function render(){
  const app = document.getElementById("app");
  const n = Object.keys(labels).length;
  if (i >= ITEMS.length){
    app.innerHTML = `<div class="done"><h1>${n} labeled. That is the set.</h1>
      <p>${SERVED ? "All of it is already on disk. Nothing to export."
                  : "Export the file and hand it back."}</p>
      <div class="row" style="justify-content:center">
        ${SERVED ? "" : `<button class="k" onclick="exportFile()">Export labels.jsonl</button>`}
        <button onclick="if(confirm('Clear every label?')){localStorage.removeItem(KEY);location.reload()}">Start over</button>
      </div></div>`;
    return;
  }
  const it = ITEMS[i];
  const errHtml = lastError ? `<div class="err">${esc(lastError)}</div>` : "";
  const left  = it.first === "a" ? it.a : it.b;
  const right = it.first === "a" ? it.b : it.a;
  const leftIs  = it.first === "a" ? "a" : "b";
  const rightIs = it.first === "a" ? "b" : "a";
  shown = Date.now(); busy = false;
  app.innerHTML = `${errHtml}
    <div class="top"><span class="kick">${it.kind} &middot; ${i+1} of ${ITEMS.length}</span>
      <span class="kick">${n} labeled</span></div>
    <div class="bar"><i style="width:${100*n/ITEMS.length}%"></i></div>
    ${it.context ? `<div class="ctxbox"><span class="ctxl">rest of the slide</span>
      <pre class="ctx">${esc(it.context)}</pre></div>` : ""}
    <h1>Which of these reads better?${it.constraint ? ` <span class="cons">${esc(it.constraint)}</span>` : ""}</h1>
    <div class="opts">
      <div class="opt" id="L" onclick="commit('${leftIs}')"><span class="num">1</span>${esc(left)}</div>
      <div class="opt" id="R" onclick="commit('${rightIs}')"><span class="num">2</span>${esc(right)}</div>
    </div>
    <div class="note-wrap">
      <label for="note">note (optional)</label>
      <textarea id="note" placeholder="What made the difference, or what is wrong with both."></textarea>
      <p class="fhint">c to type here, Esc to get out. Keys are off while you type.</p>
    </div>
    <div class="row">
      <button onclick="commit('tie')">Too close (space)</button>
      <button onclick="commit('both_bad')">Both bad (b)</button>
      <button onclick="back()">&larr; Back</button>
      ${SERVED ? "" : `<button onclick="exportFile()">Export</button>`}
    </div>
    <p class="hint">1 or 2 picks and moves on. Space if it is a coin flip, b if
      neither is worth having, Backspace to undo the last one. Nothing tells you
      which one is on the deck.</p>`;
}
function esc(s){ const d=document.createElement("div"); d.textContent=s; return d.innerHTML; }
function back(){ if(i>0){ busy=false; i--; delete labels[ITEMS[i].id]; save(); render(); } }
document.addEventListener("keydown", e => {
  if (i >= ITEMS.length) return;
  // A single keypress labels an item, so every shortcut has to be inert while
  // the note box has focus or typing "b" would file a verdict mid-sentence.
  if (document.activeElement && document.activeElement.id === "note") {
    if (e.key === "Escape") document.getElementById("note").blur();
    return;
  }
  if (e.key === "c") { e.preventDefault(); document.getElementById("note").focus(); return; }
  const it = ITEMS[i];
  const leftIs = it.first === "a" ? "a" : "b";
  const rightIs = it.first === "a" ? "b" : "a";
  if (e.repeat) return;
  if (e.key === "1") commit(leftIs);
  else if (e.key === "2") commit(rightIs);
  else if (e.key === " ") { e.preventDefault(); commit("tie"); }
  else if (e.key === "b") commit("both_bad");
  else if (e.key === "Backspace") { e.preventDefault(); back(); }
});
boot();
</script></body></html>
""".replace("__PAYLOAD__", payload).replace("__SERVED__", "true" if served else "false")


# ------------------------------------------------------------------ serve ----
def labels_path(who: str) -> pathlib.Path:
    return OUT / f"labels-{who}.jsonl"


def load_state(who: str) -> dict:
    """The last verdict per item, from an append-only log.

    Append-only matters: a re-label is a new line rather than an overwrite, so
    changing your mind is recorded instead of erasing what you thought before.
    The scorer and the resume both read the last line per item.
    """
    p = labels_path(who)
    if not p.exists():
        return {}
    out = {}
    for line in p.read_text().splitlines():
        if line.strip():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            out[d["item"]] = d
    return out


def cmd_serve(a) -> int:
    import http.server
    import socketserver
    import urllib.parse

    items = [json.loads(l) for l in ITEMS.read_text().splitlines() if l.strip()]
    items = [it for it in items if it.get("queue", "human") == "human"]
    rng = random.Random(a.seed)
    deck = []
    for it in items:
        deck.append({"id": it["id"], "kind": it["kind"], "type": it["type"],
                     "constraint": it.get("constraint", ""),
                     "context": it.get("context", ""),
                     "first": "a" if rng.random() < 0.5 else "b",
                     "a": it["a"]["text"], "b": it["b"]["text"]})
    rng.shuffle(deck)
    by_id = {it["id"]: it for it in items}
    page_html = labeler_html(deck, served=True)
    who = a.labeler
    OUT.mkdir(parents=True, exist_ok=True)

    class H(http.server.BaseHTTPRequestHandler):
        def _send(self, code, body, ctype="application/json"):
            b = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            path = urllib.parse.urlparse(self.path).path
            if path in ("/", "/index.html"):
                return self._send(200, page_html, "text/html; charset=utf-8")
            if path == "/state":
                return self._send(200, json.dumps(load_state(who)))
            self._send(404, "{}")

        def do_POST(self):
            if urllib.parse.urlparse(self.path).path != "/label":
                return self._send(404, "{}")
            n = int(self.headers.get("Content-Length") or 0)
            try:
                rec = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self._send(400, '{"error":"bad json"}')
            it = by_id.get(rec.get("item"))
            if not it:
                return self._send(400, '{"error":"unknown item"}')
            # Denormalized on purpose. The label has to stand on its own after
            # the item set is regenerated, or the history stops being readable
            # the first time the queue changes.
            row = {"item": rec["item"], "pick": rec.get("pick"),
                   "shown_first": rec.get("shown_first"),
                   "note": (rec.get("note") or "").strip(),
                   "ms": rec.get("ms"), "at": rec.get("at"),
                   "labeler": who, "schema": SCHEMA,
                   "item_type": it["type"], "item_kind": it["kind"],
                   "constraint": it.get("constraint", ""),
                   "a": it["a"]["text"], "b": it["b"]["text"],
                   "source": it.get("source", {})}
            with open(labels_path(who), "a") as fh:
                fh.write(json.dumps(row) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            self._send(200, json.dumps({"ok": True, "count": len(load_state(who))}))

        def log_message(self, *args):
            pass

    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", a.port), H) as srv:
        print(f"labeling {len(deck)} items as {who!r}")
        print(f"  writing every verdict straight to {paths.disp(labels_path(who))}")
        print(f"  no export, no localStorage, append-only so nothing is overwritten")
        print(f"\n  http://127.0.0.1:{a.port}/\n")
        print("Ctrl-C when you are done.")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print(f"\nstopped. {len(load_state(who))} labels on disk.")
    return 0


# ------------------------------------------------------------------ score ----
def read_labels(path) -> dict:
    out = {}
    for line in pathlib.Path(path).read_text().splitlines():
        if line.strip():
            d = json.loads(line)
            out[d["item"]] = d
    return out


def cmd_score(a) -> int:
    """Read the labels, not the queue.

    Every row carries its own copy of the pair, the type and the constraint,
    because the queue gets regenerated and a label written against an item that
    no longer exists is still a real preference. Looking the text up in the
    current items.jsonl printed blanks for exactly the rows that mattered most.
    """
    import preference
    items = {}
    if ITEMS.exists():
        for line in ITEMS.read_text().splitlines():
            if line.strip():
                it = json.loads(line)
                items[it["id"]] = it

    lab = read_labels(a.labels)

    def field(i, l, key, default=""):
        if l.get(key):
            return l[key]
        it = items.get(i, {})
        if key in ("a", "b"):
            return it.get(key, {}).get("text", default)
        return it.get({"item_type": "type", "item_kind": "kind"}.get(key, key), default)

    rows = []
    for i, l in lab.items():
        rows.append({"id": i, "l": l,
                     "type": field(i, l, "item_type", "?"),
                     "kind": field(i, l, "item_kind", "?"),
                     "constraint": field(i, l, "constraint"),
                     "a": field(i, l, "a"), "b": field(i, l, "b"),
                     "pick": l["pick"], "note": (l.get("note") or "").strip(),
                     "repeat_of": items.get(i, {}).get("repeat_of")})
    print(f"{len(rows)} labels\n")

    def of(t):
        return [r for r in rows if r["type"] == t]

    firm = of("control-firm")
    if firm:
        ok = sum(1 for r in firm if r["pick"] == "a")
        lo, hi = preference.wilson(ok, len(firm))
        print(f"controls, firm rules        {ok}/{len(firm)} = {ok/len(firm):.2f}"
              f"   CI {lo:.2f}-{hi:.2f}")

    reps = [r for r in rows if r["repeat_of"] and r["repeat_of"] in lab]
    if reps:
        same = sum(1 for r in reps if r["pick"] == lab[r["repeat_of"]]["pick"])
        lo, hi = preference.wilson(same, len(reps))
        print(f"self-consistency (CEILING)  {same}/{len(reps)} = {same/len(reps):.2f}"
              f"   CI {lo:.2f}-{hi:.2f}")

    sided = [r for r in rows if r["pick"] in ("a", "b") and r["l"].get("shown_first")]
    if sided:
        first = sum(1 for r in sided if r["pick"] == r["l"]["shown_first"])
        print(f"picked the left-hand slot   {first}/{len(sided)} = "
              f"{first/len(sided):.2f}   0.50 is neutral")

    ties = sum(1 for r in rows if r["pick"] == "tie")
    bad = [r for r in rows if r["pick"] == "both_bad"]
    ms = sorted(r["l"]["ms"] for r in rows if r["l"].get("ms"))
    print(f"too close to call           {ties}/{len(rows)}")
    print(f"both bad                    {len(bad)}/{len(rows)} = {len(bad)/len(rows):.2f}"
          f"   <- every one is a generation failure, not a preference")
    if ms:
        print(f"median time per item        {ms[len(ms)//2]/1000:.1f}s")

    probe = of("probe-rhythm")
    if probe:
        won = sum(1 for r in probe if r["pick"] == "a")
        print(f"\nrejected manufactured rhythm {won}/{len(probe)}")
    foreign = of("control-foreign")
    if foreign:
        won = sum(1 for r in foreign if r["pick"] == "a")
        print(f"rejected big-firm register   {won}/{len(foreign)}")
        for r in foreign:
            if r["pick"] != "a":
                print(f"    took the consultancy register: {r['b'][:78]}")

    # Which move beats the copy on the deck.
    var = of("variant")
    if var:
        by = {}
        for r in var:
            by.setdefault(r["constraint"], []).append(r["pick"])
        print(f"\n{'constraint vs the deck':<26} {'n':>3} {'won':>7} {'both bad':>9}")
        for c, picks in sorted(by.items(), key=lambda kv: -len(kv[1])):
            dec = [p for p in picks if p in ("a", "b")]
            w = f"{sum(1 for p in dec if p == 'b')}/{len(dec)}" if dec else "-"
            print(f"{c:<26} {len(picks):>3} {w:>7} "
                  f"{sum(1 for p in picks if p == 'both_bad'):>9}")

    # Which move beats which other move, head to head. This is the comparison
    # the deck's own copy cannot answer, and it is why the pairs exist.
    vv = of("variant-vs-variant")
    if vv:
        score = {}
        print(f"\n{'head to head':<44} {'n':>3}  winner")
        for r in vv:
            parts = [x.strip() for x in r["constraint"].split(" vs ")]
            if len(parts) != 2:
                continue
            left, right = parts
            if r["pick"] == "a":
                score.setdefault(left, [0, 0])[0] += 1
                score.setdefault(right, [0, 0])[1] += 1
            elif r["pick"] == "b":
                score.setdefault(right, [0, 0])[0] += 1
                score.setdefault(left, [0, 0])[1] += 1
            won = left if r["pick"] == "a" else right if r["pick"] == "b" else r["pick"]
            print(f"  {r['constraint']:<42} {1:>3}  {won}")
        if score:
            print(f"\n{'move':<26} {'won':>4} {'lost':>5}")
            for c, (w, l) in sorted(score.items(), key=lambda kv: -kv[1][0]):
                print(f"{c:<26} {w:>4} {l:>5}")

    noted = [r for r in rows if r["note"]]
    if noted:
        print(f"\n{len(noted)} notes")
        for r in noted:
            what = ("too close" if r["pick"] == "tie" else
                    "both bad" if r["pick"] == "both_bad" else
                    "kept a" if r["pick"] == "a" else "took b")
            print(f"\n  [{r['type']}/{r['kind']}] {what}  {r['constraint']}")
            print(f"    \u201c{r['note']}\u201d")
            print(f"    a: {r['a'][:96]}")
            print(f"    b: {r['b'][:96]}")

    if bad:
        print(f"\n=== the {len(bad)} both-bad pairs, which are generation failures:")
        for r in bad:
            print(f"  [{r['constraint']}] a: {r['a'][:82]}")
            print(f"  {' ' * (len(r['constraint']) + 4)}b: {r['b'][:82]}")

    if a.judge:
        j = read_labels(a.judge)
        both = [r for r in var if r["id"] in j and r["pick"] in ("a", "b")
                and j[r["id"]]["pick"] in ("a", "b")]
        if both:
            agree = sum(1 for r in both if j[r["id"]]["pick"] == r["pick"])
            lo, hi = preference.wilson(agree, len(both))
            print(f"\njudge vs this labeler        {agree}/{len(both)} = "
                  f"{agree/len(both):.2f}   CI {lo:.2f}-{hi:.2f}")
    print()
    return 0


def main(argv):
    ap = argparse.ArgumentParser(prog="slides pref", description=__doc__.split("\n")[1])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("slots")
    p.add_argument("--n", type=int, default=60)
    p.add_argument("--probes", type=int, default=8)
    p.add_argument("--vv", type=int, default=14,
                   help="units to rewrite twice, the two rewrites paired against each other")
    p.add_argument("--seed", type=int, default=7)
    p.set_defaults(fn=cmd_slots)
    p = sub.add_parser("build")
    p.add_argument("--worksheet", help="default: private/worksheet.json in the deck workspace")
    p.add_argument("--control-share", type=float, default=0.18)
    p.add_argument("--repeat-share", type=float, default=0.22,
                   help="the ceiling needs volume: 2 labeled repeats gave a CI of 0.34-1.00")
    p.set_defaults(fn=cmd_build)
    p = sub.add_parser("labeler")
    p.add_argument("--out", help="default: private/preference/label.html in the deck workspace")
    p.add_argument("--seed", type=int, default=11)
    p.set_defaults(fn=cmd_labeler)
    p = sub.add_parser("serve")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--labeler", default="reviewer")
    p.add_argument("--seed", type=int, default=11)
    p.set_defaults(fn=cmd_serve)
    p = sub.add_parser("score")
    p.add_argument("--labels", required=True, help="a labeler's jsonl")
    p.add_argument("--judge", help="a second labeler to compare against the first")
    p.set_defaults(fn=cmd_score)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
