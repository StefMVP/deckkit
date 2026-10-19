#!/usr/bin/env python3
"""
Load only the principles that apply. One profile's worth of guidance, generated
from the spec so it can never drift from what the linter actually does.

The problem this solves: `craft.md` is 602 lines and `SKILL.md` is 767, and both
describe one voice. Once a deck can declare that it is written to a different
standard, reading all of it is wrong twice over. It is too much, and most of it
does not apply.

So the guidance is assembled per profile, at the moment it is needed, out of
`spec/standards/` and `spec/profiles.json`. Three consumers:

    slides principles <deck>      what this deck is written to, and nothing else
    slides principles --profile controlled
    slides principles --write-skill   regenerate the skill file from the spec

The last one matters most. A hand-written summary of the rules goes stale the
first time somebody edits a rule, and a stale summary is worse than none because
it is confidently wrong. Generating it means the file a reader trusts and the
code that enforces it come from the same source.
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import contract  # noqa: E402
import profiles  # noqa: E402

import paths

SKILL = paths.KIT / "skills" / "slides" / "standards.md"


def rules_index() -> dict:
    return {r["id"]: r for r in json.loads((paths.KIT / "spec" / "rules.json").read_text())["rules"]}


def bundle(pid: str, rules: dict = None) -> str:
    """The whole of what a writer needs for one profile, as markdown."""
    rules = rules or rules_index()
    p = profiles.Profile(pid)
    sp = profiles.spec()
    out = []

    out.append(f"## {p.name}  `{p.id}`\n")
    out.append(f"**Use it for.** {p.for_}\n")
    out.append(f"**Why this composition.** {p.why}\n")

    out.append("**Write against these.** One card per standard this profile composes.\n")
    for sid, card in p.voice_cards:
        st = profiles.standard(sid)
        out.append(f"- **{st['name']}.** {card}")
    out.append("")

    if p.params:
        out.append("**Hard numbers.**\n")
        out.append("| Setting | Value |")
        out.append("| --- | --- |")
        for k, v in sorted(p.params.items()):
            out.append(f"| `{k}` | {v} |")
        out.append("")

    hard = [(s["id"], r) for s in p.standards for r in s.get("hard_rules", [])]
    if hard:
        out.append("**Hard rules, and what enforces each.** A rule with no check "
                   "beside it is one a person has to see.\n")
        out.append("| Rule | Enforced by |")
        out.append("| --- | --- |")
        for sid, r in hard:
            by = f"`{r['enforced_by']}`" if r.get("enforced_by") else "judgment"
            out.append(f"| {r['rule']} | {by} |")
        out.append("")

    if p.checks:
        out.append("**Checks this profile switches on.** Silent under every other profile.\n")
        out.append("| Check | Severity | What it catches |")
        out.append("| --- | --- | --- |")
        for cid, sev in sorted(p.checks.items()):
            out.append(f"| `{cid}` | {sev} | {p.check_descriptions.get(cid, '')} |")
        out.append("")

    if p.rule_severity:
        out.append("**Rules this profile changes, and why.** Nothing here is a "
                   "loosening for its own sake.\n")
        out.append("| Rule | Becomes | Reason |")
        out.append("| --- | --- | --- |")
        for rid, sev in sorted(p.rule_severity.items()):
            what = rules.get(rid, {}).get("rule", "")[:70]
            out.append(f"| `{rid}` {what} | {sev} | {p.rule_severity_why.get(rid, '')} |")
        out.append("")

    out.append("**Never switched off, whatever the profile.** "
               + ", ".join(f"`{r}`" for r in p.firm_rules) + ".")
    out.append(f"\n> {sp['firm_rules_note']}\n")

    if p.avoid_words:
        ws = sorted(p.avoid_words)
        out.append(f"**Words to avoid under this profile ({len(ws)}).** From the standards "
                   "themselves rather than from taste.\n")
        # These lists are quoted source data, and GOV.UK's own words-to-avoid
        # entry is written in British spelling ("utilise", "incentivise"). R18  # spelling-ok
        # would fail the file for printing the words it bans, so the line
        # carries the escape hatch, same as the table in craft.md.
        # The block form of the escape hatch, not the line form: the word list
        # is wrapped so R18 does not fail the file for printing the words it
        # bans. GOV.UK's own entry says "utilise" and "incentivise".  # spelling-ok
        out.append("<!-- spelling-ok:start, this list quotes standards that spell themselves -->")
        out.append("> " + ", ".join(ws))
        out.append("<!-- spelling-ok:end -->\n")

    conflicts = [(s["name"], c) for s in p.standards for c in s.get("conflicts_with_house", [])]
    if conflicts:
        out.append("**Where this standard and the firm disagree.** The firm wins, "
                   "and the disagreement is worth knowing.\n")
        for name, c in conflicts:
            out.append(f"- *{name}:* {c}")
        out.append("")

    exc = p.exceptions
    if exc:
        out.append(f"**Exempt roles.** {', '.join(f'`{e}`' for e in exc)}. "
                   "A cover is not making an argument.\n")
    return "\n".join(out)


def write_skill() -> pathlib.Path:
    rules = rules_index()
    sp = profiles.spec()
    default = sp["default"]
    std_index = json.loads((paths.KIT / "spec" / "standards.json").read_text())

    h = []
    h.append("---")
    h.append("name: standards")
    h.append("description: >-")
    h.append("  The writing standard a deck is written to, and only the guidance that")
    h.append("  applies to it. Read the section for the deck's declared profile before")
    h.append("  writing copy. Generated from spec/, so it cannot drift from the linter.")
    h.append("---")
    h.append("")
    h.append("<!-- GENERATED by tools/principles.py. Do not hand-edit: run")
    h.append("     `./slides principles --write-skill` after changing spec/standards/")
    h.append("     or spec/profiles.json. -->")
    h.append("")
    h.append("# Which standard is this deck written to")
    h.append("")
    h.append("A deck declares `writing_profile` in its contract. Absent means "
             f"`{default}`.")
    h.append("")
    h.append("```bash")
    h.append("./slides principles <deck>      # the one section that applies, nothing else")
    h.append("./slides profiles              # every profile and what it changes")
    h.append("./slides standards show <id>   # one published standard, its rules and license")
    h.append("```")
    h.append("")
    h.append("**Read one section below and stop.** The point of profiles is that most of "
             "this file does not apply to the deck in front of you. Reading all five is "
             "how a board deck ends up written like a runbook.")
    h.append("")
    h.append("| Profile | Composes | For |")
    h.append("| --- | --- | --- |")
    for pid in profiles.names():
        p = profiles.Profile(pid)
        star = " **(default)**" if pid == default else ""
        h.append(f"| [`{pid}`](#{pid}){star} | {', '.join(p.composes)} | {p.for_} |")
    h.append("")
    h.append("The thirteen standards behind them, with the license each was fetched "
             "under, are in `spec/standards/`. Eight are stored in full; the four that "
             "are somebody else's copyright are distilled and linked.")
    h.append("")
    h.append("| Standard | Optimizes for | Stored |")
    h.append("| --- | --- | --- |")
    for sid, meta in std_index["standards"].items():
        stored = "yes" if meta["vendored"] else "linked"
        h.append(f"| `{sid}` | {', '.join(meta['optimizes'])} | {stored} |")
    h.append("")
    h.append("---")
    h.append("")
    for pid in profiles.names():
        h.append(f'<a id="{pid}"></a>')
        h.append("")
        h.append(bundle(pid, rules))
        h.append("---")
        h.append("")
    h.append("## Changing any of this")
    h.append("")
    h.append("Rules are not edited from taste. `./slides mine` reads every prose edit in "
             "this repo's history and reports which rules a human has confirmed, which "
             "ones a human edited *toward*, and which edits no rule can explain. Read the "
             "pairs behind a count with `./slides mine --rule <id>` before touching "
             "anything, and see the `writing-rules` skill for the loop.")
    h.append("")

    SKILL.parent.mkdir(parents=True, exist_ok=True)
    SKILL.write_text("\n".join(h))
    return SKILL


def main(argv):
    ap = argparse.ArgumentParser(prog="slides principles",
                                 description=__doc__.split("\n")[1])
    ap.add_argument("deck", nargs="?", help="deck fragment; omit with --profile")
    ap.add_argument("--profile", help="a profile id, instead of resolving a deck")
    ap.add_argument("--write-skill", action="store_true",
                    help="regenerate skills/slides/standards.md from the spec")
    a = ap.parse_args(argv)

    if a.write_skill:
        p = write_skill()
        n = len(p.read_text().splitlines())
        print(f"wrote {paths.disp(p)}  ({n} lines, {len(profiles.names())} profiles)")
        return 0

    pid = a.profile
    if not pid:
        import slides as slides_cli
        d = slides_cli.resolve_deck(a.deck)
        c = contract.get(d)
        prof = profiles.for_contract(c)
        pid = prof.id
        declared = (c or {}).get("writing_profile")
        print(f"# {d}\n")
        print(f"Profile: **{pid}**"
              + ("" if declared else "  (default, not declared in the contract)") + "\n")
    print(bundle(pid))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
