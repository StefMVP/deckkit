#!/usr/bin/env python3
"""A second opinion on a deck's copy, on the unit that can actually be applied.

    slides judge units   <deck>                       what is substitutable
    slides judge prepare <deck> --candidates <json>   lint, gate, write the sheets
    slides judge report  <deck>                       score them, write the page

**The unit is the element, never the slide's joined prose.** The first version of
this tool joined every prose element on a slide into one paragraph and asked for
a rewrite of that. On `06-etl` of a client deck it produced a rewrite that read
well, that two independent judges endorsed, and that could not be applied to
anything: the slide is five separate elements, three of them numbered step
captions in a process diagram, and the "rewrite" concatenated them. The short
declarative sentences it then smoothed out were short because they were captions
in separate boxes. An AI-writing detector caught the result, correctly.

So a candidate now targets one `slide#index` unit, the same unit `rewrite.py`
substitutes and `contentlint` lints.

**Nothing reaches a judge until the linter has passed it.** A candidate that
introduces a finding is dropped here and never shown to anybody. That machinery
already existed in `rewrite.py` and this tool used to bypass it, which is how a
sentence the linter had already flagged as R19 got promoted to a slide's lead.

**Every surviving pair is judged twice, in opposite orders, by different agents.**
A judge that picks the rewrite when the rewrite is second and picks the original
when the original is second has no opinion. Recommending only what both readings
name is the whole guard, and it is the one thing here that has been demonstrated.

**The judge's accuracy is unmeasured.** It was scored against pairs mined from
this repo's git history, and that yardstick is retired: see `retired_yardstick`
in spec/rewrite.json. Order-invariance survives because it needs no view on
which version is better. Accuracy does not. Until human labels exist in
spec/preference/, this tool proposes and a person decides.
"""
import argparse
import html
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import preference  # noqa: E402
import principles  # noqa: E402
import rewrite  # noqa: E402

import paths  # noqa: E402

# Judge sheets are written next to the deck they judge.
ROOT = paths.DECKS

BRIEF = """# What you are judging

Two versions of **one text element** from a consulting slide: a headline, a
standfirst, a paragraph, or a caption. Decide which is better written. The better
one is not reliably in either position: both slots are used equally often, so
position carries no information.

You are shown the rest of the slide as CONTEXT. Do not judge the context. Judge
only the two versions of the one element, and use the context to tell whether
that element does its job on that page.

**Short is not automatically wrong.** If the element is a step caption in a
diagram, a clipped line is correct and connected prose would be worse. Read the
context to work out which kind of element this is before you judge its rhythm.

# The standard this house writes to

Titles are assertions: a claim with a subject and what happened to it, not a
topic label. The body proves, explains or operationalizes the title, and nothing
else. One slide does one job.

Four criteria, in priority order:

1. ASSERTION. The opening states a finding as a complete claim. It names the
   subject and what happened to it, rather than labeling a topic.
2. SUPPORT. Every material claim is backed by something concrete. No cause is
   asserted that the evidence does not establish. Vague attribution ("they",
   "the team") with no antecedent is a defect.
3. ECONOMY. Nothing restates its neighbor. Removing any sentence would lose
   information. Check this against the CONTEXT: an element that repeats what
   another element on the same slide already said is the defect, and an element
   that repeats the slide's headline in prose is the worst of them.
4. REGISTER. Plain, declarative, specific. The way a partner talks in a meeting.
   No drama, no slogans, no words chosen to sound important.

# Hard rules this house enforces

- No em dashes, ever.
- US spelling, never British.
- Active, human "we" voice. No third person about ourselves.
- No "x, not y" constructions.
- No counting phrases ("five capabilities", "three parts"), and nothing opening
  on a bare round number.
- No explanatory notes telling the reader how to read the page.
- No AI-tell vocabulary: leverage, robust, seamless, comprehensive, delve,
  landscape, testament, pivotal, underscore, foster, realm, navigate.

# Manufactured rhythm, in connected prose only

These are judgment calls, not rules, and they apply to paragraphs rather than
captions. In a paragraph, prefer connected sentences over any of these:

- Two clipped sentences run together for cadence rather than for meaning.
- A pair of fragments built to mirror each other ("one payload in, the mapping
  out").
- A before set against an after inside one tidy clause ("what took weeks takes
  an afternoon").
- A comma standing in for a conjunction between two short clauses ("every step
  logged, traceable to the contract" where "logged and traceable" is meant). The
  comma buys cadence and loses the relationship between the two halves.

Each of these is rare enough in this repo that it is not worth a linter rule, and
each one is a reliable tell that a sentence was polished rather than written. In
a diagram caption the same shape is often right. Use the context.

# How to answer

Judge the writing, not the length. If the two are genuinely close, still pick
one, and say they are close in the reason. Judge each pair on its own.
"""


def load_units(deck):
    return {u["id"]: u for u in rewrite.units(deck)}


def slide_context(deck, units: dict, unit) -> str:
    """The other elements on this unit's slide, so a caption is readable as one."""
    sibs = [u for u in units.values()
            if u["slide"] == unit["slide"] and u["id"] != unit["id"]]
    if not sibs:
        return "(this is the only text element on the slide)"
    return "\n".join(f"- [{u['kind']}] {u['text']}" for u in sibs)


def cmd_units(a) -> int:
    import slides as cli
    deck = cli.resolve_deck(a.deck)
    units = load_units(deck)
    cur = None
    for u in units.values():
        if u["slide"] != cur:
            cur = u["slide"]
            print(f"\n{cur}")
        print(f"  {u['id']:<22} {u['kind']:<11} {u['words']:>3}w  {u['text'][:72]}")
    print(f"\n{len(units)} substitutable units. Key a candidates file by these ids.")
    return 0


def cmd_prepare(a) -> int:
    import slides as cli
    deck = cli.resolve_deck(a.deck)
    units = load_units(deck)
    cands = json.loads(pathlib.Path(a.candidates).read_text())["candidates"]

    html_text = deck.html.read_text()
    base = rewrite.lint_ids(deck)
    passed, dropped = [], []

    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        for uid, c in cands.items():
            u = units.get(uid)
            if u is None:
                dropped.append((uid, "no such unit. Run `slides judge units`."))
                continue
            text = c["text"]
            if " ".join(text.split()) == " ".join(u["text"].split()):
                # Both judges spotted this before the gate did: a candidate
                # identical to the current text makes the verdict a coin toss on
                # nothing. It usually means the real edit was deleting a
                # neighboring element, which is not a substitution.
                dropped.append((uid, "identical to the current text"))
                continue
            # The lint gate. Substitute into a sandbox deck and compare findings.
            got = rewrite.lint_ids(
                rewrite.Sandbox(deck, rewrite.substituted(html_text, u, text), tmp))
            introduced = sorted(got - base)
            fixed = sorted(base - got)
            if introduced:
                dropped.append((uid, "introduces " + "; ".join(introduced)[:180]))
                continue
            passed.append({"id": uid, "slide": u["slide"], "kind": u["kind"],
                           "current": u["text"], "proposed": text,
                           "aim": c.get("aim", ""),
                           "context": slide_context(deck, units, u),
                           "fixes": fixed,
                           "words": min(u["words"], len(text.split()))})

    print(f"{len(cands)} candidates: {len(passed)} passed the linter, "
          f"{len(dropped)} dropped.")
    for uid, why in dropped:
        print(f"  DROPPED {uid}: {why}")
    if not passed:
        print("\nnothing survived the gate, so there is nothing to judge.")
        return 1

    w = ROOT / a.deck / "judge"
    w.mkdir(parents=True, exist_ok=True)
    (w / "brief.md").write_text(BRIEF)
    # The guidance this deck is written to, next to the sheets, generated from
    # the spec so it cannot drift from what the linter enforces.
    (w / "principles.md").write_text(principles.bundle(
        __import__("profiles").for_contract(__import__("contract").get(deck)).id))

    key = {}
    for mirror, sheet in ((False, "sheet-a"), (True, "sheet-b")):
        rows = []
        for i, it in enumerate(passed):
            second = (i % 2 == 0) != mirror
            A, B = ((it["current"], it["proposed"]) if second
                    else (it["proposed"], it["current"]))
            rows.append({"id": it["id"], "element": it["kind"],
                         "context": it["context"], "A": A, "B": B})
            key[f"{sheet}|{it['id']}"] = "B" if second else "A"
        (w / f"{sheet}.json").write_text(json.dumps({"pairs": rows}, indent=2) + "\n")

    (w / "state.json").write_text(json.dumps(
        {"deck": a.deck, "items": passed, "dropped": dropped,
         "proposed_slot": key}, indent=2) + "\n")

    print(f"\n{len(passed)} units, judged twice each: {2 * len(passed)} judgments.")
    print(f"  {(w / 'principles.md').relative_to(ROOT)}   <- read this before writing copy")
    for s in ("sheet-a", "sheet-b"):
        print(f"  {(w / (s + '.json')).relative_to(ROOT)}")
    print(f"\nHand each sheet to a separate agent with {(w / 'brief.md').relative_to(ROOT)}, then:")
    print(f"  slides judge report {a.deck}")
    return 0


def cmd_report(a) -> int:
    w = ROOT / a.deck / "judge"
    state = json.loads((w / "state.json").read_text())
    items, key = state["items"], state["proposed_slot"]

    picks, reasons = {}, {}
    for sheet in ("sheet-a", "sheet-b"):
        p = w / f"out-{sheet}.json"
        if not p.exists():
            print(f"missing {p.relative_to(ROOT)}. Both sheets have to be judged.")
            return 1
        for v in json.loads(p.read_text())["verdicts"]:
            picks[(sheet, v["id"])] = v["pick"]
            reasons.setdefault(v["id"], []).append(
                {"criterion": v.get("criterion", ""), "why": v.get("why", "")})

    rows = []
    for it in items:
        votes = []
        for sheet in ("sheet-a", "sheet-b"):
            slot, got = key.get(f"{sheet}|{it['id']}"), picks.get((sheet, it["id"]))
            if slot and got:
                votes.append("proposed" if got == slot else "current")
        outcome = ("endorsed" if votes == ["proposed", "proposed"] else
                   "kept" if votes == ["current", "current"] else "split")
        rows.append({**it, "outcome": outcome, "votes": votes,
                     "reasons": reasons.get(it["id"], [])})

    counts = {k: sum(1 for r in rows if r["outcome"] == k)
              for k in ("endorsed", "kept", "split")}
    out = pathlib.Path(a.out) if a.out else ROOT / a.deck / "second-opinion.html"
    out.write_text(page(a.deck, rows, state["dropped"], counts))
    (w / "result.json").write_text(json.dumps(
        {"deck": a.deck, "counts": counts, "rows": rows}, indent=2) + "\n")

    print(f"endorsed {counts['endorsed']}, kept {counts['kept']}, "
          f"split {counts['split']}, of {len(rows)} units")
    for r in rows:
        print(f"  {r['outcome']:<9} {r['id']}")
    print(f"\nwrote {out.relative_to(ROOT)}")
    return 0


def page(deck, rows, dropped, counts) -> str:
    def block(r, open_):
        label = {"endorsed": "both readings prefer the rewrite",
                 "kept": "both readings keep your copy",
                 "split": "the two readings disagree"}[r["outcome"]]
        why = "".join(f"<li><span class=\"crit\">{html.escape(x['criterion'])}</span> "
                      f"{html.escape(x['why'])}</li>" for x in r["reasons"])
        tags = f"<span class=\"tag\">{html.escape(r['kind'])}</span>"
        if r["fixes"]:
            tags += f"<span class=\"tag good\">clears {html.escape(', '.join(x.split(':')[0] for x in r['fixes']))}</span>"
        return f"""
    <details class="pair"{' open' if open_ else ''}>
      <summary><span class="slide">{html.escape(r['id'])}</span>
        <span class="verdict {r['outcome']}">{label}</span>{tags}</summary>
      <p class="aim">{html.escape(r['aim'])}</p>
      <div class="cols">
        <div class="col{' win' if r['outcome'] == 'kept' else ''}">
          <h4>On the slide now</h4><p>{html.escape(r['current'])}</p></div>
        <div class="col{' win' if r['outcome'] == 'endorsed' else ''}">
          <h4>Proposed</h4><p>{html.escape(r['proposed'])}</p></div>
      </div>
      <ul class="why">{why}</ul>
      <p class="ctx"><strong>Rest of the slide</strong><br>
        {html.escape(r['context']).replace(chr(10), '<br>')}</p>
    </details>"""

    end = [r for r in rows if r["outcome"] == "endorsed"]
    spl = [r for r in rows if r["outcome"] == "split"]
    kept = [r for r in rows if r["outcome"] == "kept"]
    drop_rows = "".join(f"<tr><td>{html.escape(u)}</td><td>{html.escape(x)}</td></tr>"
                        for u, x in dropped)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Second opinion: {html.escape(deck)}</title>
<style>
  :root {{ --ink:#16181d; --mid:#5b6270; --line:#e3e6ec; --bg:#fbfbfc;
           --win:#166534; --winbg:#f0fdf4; --keep:#8a6d1f; --split:#9a3412; }}
  * {{ box-sizing:border-box }}
  body {{ margin:0; background:var(--bg); color:var(--ink);
    font:16px/1.6 ui-sans-serif,-apple-system,"Segoe UI",system-ui,sans-serif }}
  .wrap {{ max-width:63rem; margin:0 auto; padding:3.5rem 1.75rem 5rem }}
  .kicker {{ font-size:.75rem; letter-spacing:.09em; text-transform:uppercase;
    color:var(--mid); font-weight:600 }}
  h1 {{ font-size:1.8rem; line-height:1.28; margin:.5rem 0 1.1rem; letter-spacing:-.015em }}
  .lede {{ font-size:1.1rem; margin:0 0 1.6rem; max-width:47rem }}
  h2 {{ font-size:.78rem; letter-spacing:.08em; text-transform:uppercase;
    color:var(--mid); margin:2.6rem 0 .8rem; font-weight:650 }}
  table {{ width:100%; border-collapse:collapse; font-size:.9rem }}
  th {{ text-align:left; font-size:.71rem; letter-spacing:.06em; text-transform:uppercase;
    color:var(--mid); padding:0 .7rem .5rem; border-bottom:1px solid var(--line) }}
  td {{ padding:.6rem .7rem; border-bottom:1px solid var(--line); vertical-align:top }}
  td:first-child {{ font-family:ui-monospace,Menlo,monospace; font-size:.82rem; white-space:nowrap }}
  .pair {{ border:1px solid var(--line); border-radius:9px; background:#fff; margin:.55rem 0 }}
  .pair summary {{ cursor:pointer; padding:.8rem 1rem; display:flex; gap:.6rem;
    align-items:baseline; flex-wrap:wrap }}
  .slide {{ font-family:ui-monospace,Menlo,monospace; font-size:.82rem; color:var(--mid) }}
  .verdict {{ font-size:.78rem; font-weight:650 }}
  .verdict.endorsed {{ color:var(--win) }} .verdict.kept {{ color:var(--keep) }}
  .verdict.split {{ color:var(--split) }}
  .tag {{ font-size:.68rem; letter-spacing:.04em; text-transform:uppercase;
    color:var(--mid); border:1px solid var(--line); border-radius:99px;
    padding:.08rem .5rem }}
  .tag.warn {{ color:var(--split); border-color:#fed7aa; background:#fff7ed }}
  .tag.good {{ color:var(--win); border-color:#bbf7d0; background:var(--winbg) }}
  .aim {{ margin:0 1rem .85rem; font-size:.85rem; color:var(--mid);
    border-left:2px solid var(--line); padding-left:.75rem }}
  .cols {{ display:grid; grid-template-columns:1fr 1fr; gap:1px; background:var(--line);
    border-top:1px solid var(--line) }}
  .col {{ background:#fff; padding:1rem 1.1rem }} .col.win {{ background:var(--winbg) }}
  .col h4 {{ margin:0 0 .5rem; font-size:.71rem; letter-spacing:.06em;
    text-transform:uppercase; color:var(--mid); font-weight:650 }}
  .col p {{ margin:0; font-size:.95rem }}
  .why {{ margin:0; padding:.85rem 1.1rem .95rem 2rem; font-size:.85rem; color:var(--mid);
    border-top:1px solid var(--line) }}
  .crit {{ font-weight:650; color:var(--ink) }}
  .ctx {{ margin:0; padding:.8rem 1.1rem 1rem; font-size:.82rem; color:var(--mid);
    border-top:1px solid var(--line); background:#fcfcfd }}
  .note {{ font-size:.85rem; color:var(--mid); margin-top:2.6rem;
    border-top:1px solid var(--line); padding-top:1.1rem; max-width:47rem }}
  @media (max-width:44rem) {{ .cols {{ grid-template-columns:1fr }} }}
</style></head><body><div class="wrap">
  <p class="kicker">Second opinion &middot; {html.escape(deck)}</p>
  <h1>{counts['endorsed']} rewrites to look at, {counts['kept']} left alone,
  {counts['split']} too close to call.</h1>
  <p class="lede">Each candidate replaces one text element, and every one shown
  here already passed the linter without introducing a finding. Each was then
  judged twice, in opposite orders, by readers who did not see each other's
  answers. A rewrite is recommended only where both readings picked it. Nothing
  has been changed on the deck.</p>

  <h2>Worth a look</h2>
  {''.join(block(r, True) for r in end)
   or '<p class="lede">Nothing. Both readings preferred your copy everywhere.</p>'}

  {f'''<h2>Too close to call</h2>
  <p class="lede">The two readings disagreed, which usually means the two
  versions are genuinely close.</p>{''.join(block(r, False) for r in spl)}''' if spl else ''}

  {f'''<h2>Left alone</h2>{''.join(block(r, False) for r in kept)}''' if kept else ''}

  {f'''<h2>Dropped by the linter, never judged</h2>
  <p class="lede">These candidates introduced a finding the original did not
  have, so nobody was asked about them.</p>
  <table><thead><tr><th>Unit</th><th>What it broke</th></tr></thead>
  <tbody>{drop_rows}</tbody></table>''' if dropped else ''}

  <p class="note">This judge's accuracy has never been measured against a
  yardstick that holds up. The pairs it was scored on came from this repo's git
  history, on the assumption that a kept edit was a better edit, and that
  assumption failed inspection. What it has demonstrated is order-invariance: it
  names the same text when the slots swap, and it has no meaningful preference
  for either position. That is why a rewrite is only shown where both readings
  agree, and why this page proposes rather than applies. Every candidate here
  passed the linter first, which is the part of this pipeline that is actually
  validated. The judge reads one element at a time with the rest of its slide as
  context, so it has no view of the deck's argument.</p>
</div></body></html>
"""


def main(argv):
    ap = argparse.ArgumentParser(prog="slides judge", description=__doc__.split("\n")[1])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("units"); p.add_argument("deck"); p.set_defaults(fn=cmd_units)
    p = sub.add_parser("prepare"); p.add_argument("deck")
    p.add_argument("--candidates", required=True); p.set_defaults(fn=cmd_prepare)
    p = sub.add_parser("report"); p.add_argument("deck")
    p.add_argument("--out", default=None); p.set_defaults(fn=cmd_report)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
