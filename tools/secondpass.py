"""Assemble the second pass, so the reading is the only work left.

The judgment passes in `review.md` and the `deck-second-pass` skill are well
written and they did not run. In one week, against 158 builds: `check` 291 times,
`humanizer` six times, the second pass zero. The reason is structural rather than
lazy. `check` is one command that returns an exit code in twenty seconds; the
second pass is five sweeps of reading, and every one of them starts with
gathering. Under time pressure the cheap step runs and the expensive one does not.

So this file does the gathering and nothing else. It makes no judgment, has no
opinion, and returns no exit code. It prints each sweep with this deck's own
content already pasted under it: the render paths, the section labels, the word
counts, the takeaway pills, the hue count. What is left is the reading, which is
the part that actually needed a person.
"""
import collections
import hashlib
import json
import re

import contract
import deckparse
import edit


def deck_hash(html) -> str:
    return hashlib.sha1(html.read_text().encode()).hexdigest()[:12]


def humanizer_state(d) -> tuple:
    """(stamped, current, stale). `stamped` is None when it never ran."""
    stamped = d.config.get("humanized")
    current = deck_hash(d.html)
    return stamped, current, stamped != current


HEX = re.compile(r"#([0-9a-fA-F]{3,8})\b")
# The near-neutrals every deck uses for type and rules. Counting them as hues
# turns "how many colors is this page carrying" into "does it have text".
def _neutral(h):
    h = h.lower()
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) < 6:
        return True
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return max(r, g, b) - min(r, g, b) < 24


def hues(raw) -> set:
    return {h.lower() for h in HEX.findall(raw) if not _neutral(h)}


def report(d, out=print):
    items = deckparse.slides(d)
    main = deckparse.main_line(items)
    app = deckparse.appendix(items)
    c = contract.get(d) or {}
    raw = d.html.read_text()

    def head(n, title):
        out(f"\n\033[1mSweep {n}. {title}\033[0m")

    out(f"\033[1m{d.rel}\033[0m  second pass")
    out(f"  {len(main)} in the main line, {len(app)} in the appendix, "
        f"contract: {c.get('family', 'none')} / {c.get('confidentiality', '-')}")

    # ---------------------------------------------------------- 1. brand ----
    head(1, "Brand and chrome")
    first = d.renders / f"{items[0].name}.png" if items else None
    out(f"  open first: {first if first and first.exists() else '(not rendered)'}")
    out(f"  client mark in the chrome: "
        + ("img.clogo present" if "clogo" in raw else "\033[33mno img.clogo\033[0m")
        + (", img.clogo-w present" if "clogo-w" in raw else ""))
    img = d.dir / "img"
    if img.exists():
        links = [f.name for f in img.iterdir() if f.is_symlink()]
        out(f"  img/: {len(list(img.iterdir()))} files"
            + (f", \033[33m{len(links)} SYMLINKED: {', '.join(links)}\033[0m" if links else ""))
    for f in ("slides.css", "fonts.css"):
        p = d.dir / f
        if not p.exists():
            out(f"  \033[33m{f} is missing\033[0m")
        elif p.is_symlink():
            out(f"  \033[33m{f} is a symlink\033[0m")
    deck_hues = sorted(hues(raw))
    out(f"  hues in the file: {len(deck_hues)}  {' '.join('#' + h for h in deck_hues[:14])}"
        + (" ..." if len(deck_hues) > 14 else ""))
    out("  Does the palette belong to the client, or is this a template with a logo on it?")

    # ------------------------------------------------------- 2. audience ----
    head(2, "Who is this for, in the copy")
    labels = []
    for s in items:
        if s.section and s.section not in labels:
            labels.append(s.section)
    out(f"  data-section labels, read these as the room would: {', '.join(labels) or '(none)'}")
    third = re.compile(r"\btheir\s+(?:own\s+)?\w+|\bthe prospect\b|\bthe client\b", re.I)
    hits = [(s.name, m.group(0)) for s in items for m in [third.search(s.text)] if m]
    if hits:
        out("  third-person shapes to read in place:")
        for n, phrase in hits[:12]:
            out(f"    {n}: {phrase!r}")
    else:
        out("  no third-person shapes matched.")
    sub = [s for s in main if s.name and not re.search(r"cover|div-", s.name)]
    if sub:
        out(f"  first page after the cover: {sub[0].name} — {sub[0].headline!r}")
        out("  Is that about them or about us?")

    # --------------------------------------------------------- 3. length ----
    head(3, "Length and duplication")
    budget = contract.length_budget(d)
    if budget:
        lo, hi = budget
        verdict = "inside" if lo <= len(main) <= hi else "\033[33moutside\033[0m"
        out(f"  main line is {len(main)}, budget {lo}-{hi}: {verdict}")
    else:
        out(f"  main line is {len(main)}, no family declared so no budget.")
    out("  words per page, prose then exhibit:")
    for s, prose, exhibit in edit.words(d):
        flag = "  <- prose" if prose > 130 else ("  <- exhibit" if exhibit > 200 else "")
        out(f"    {prose:4d} {exhibit:5d}  {s.name}{flag}")
    stems = collections.Counter(re.sub(r"^\d+-|-[a-e]$", "", s.name) for s in main)
    dupes = [f"{k} x{v}" for k, v in stems.items() if v > 1]
    if dupes:
        out(f"  repeated stems, so these are versions of one page: {', '.join(dupes)}")
        out("  Are they labeled Option A to D in the kicker?")

    # ----------------------------------------------------------- 4. slop ----
    head(4, "Slop")
    stamped, current, stale = humanizer_state(d)
    out("  humanizer: " + ("never run on this deck" if not stamped
                           else "stale, the file changed since" if stale
                           else f"current ({stamped})"))
    pills = [(s.name, deckparse.clean(m.group(0)))
             for s in items
             for m in re.finditer(r'<[a-z]+[^>]*class="[^"]*\bfoot\b[^"]*"[^>]*>.*?</[a-z]+>',
                                  s.raw, re.S | re.I)]
    if pills:
        out("  every takeaway pill, end to end. Delete the ones that would not change a decision:")
        for n, text in pills:
            out(f"    {n}: {text[:96]}")
    for s in items:
        page_hues = hues(s.raw)
        if len(page_hues) > 4:
            out(f"  \033[33m{s.name} carries {len(page_hues)} hues\033[0m: "
                + " ".join("#" + h for h in sorted(page_hues)))

    # -------------------------------------------------------- 5. renders ----
    head(5, "What the renders show")
    out("  Read the PNGs, not the HTML. Dead space, the three-second test, "
        "consistency, leftovers.")
    missing = [s.name for s in items if not (d.renders / f"{s.name}.png").exists()]
    if missing:
        out(f"  \033[33m{len(missing)} slide(s) have no render\033[0m: {', '.join(missing[:8])}")
    out(f"  {d.renders}/")
    out("  `slides check` reports dead space as INFO `dead`; it cannot judge hierarchy.")

    out("\nGroup findings by sweep, most severe first, page and quoted line for each, "
        "\nand the fix in one sentence. Do not rewrite the argument in a review pass.")


def iterative_report(d, out=print):
    """The cheap mid-build pass: actual artifacts, one gap, no final polish sweep."""
    items = deckparse.main_line(deckparse.slides(d))
    bars = d.config.get("quality_bars") or []
    state_file = d.dir / ".deckkit" / "improvement" / "state.json"
    state = json.loads(state_file.read_text()) if state_file.exists() else {}
    out(f"\033[1m{d.rel}\033[0m  iterative artifact review")
    out("  Inspect these PNGs, not the HTML and not the builder's explanation:")
    for slide in items:
        render = d.renders / f"{slide.name}.png"
        out(f"    {render if render.exists() else str(render) + '  [missing]'}")
    out("\n  compositional quality bars:")
    for bar in bars:
        artifact = d.dir / bar.get("artifact", "")
        out(f"    {bar.get('id', '?')}: {bar.get('quality', '')}\n      {artifact}")
    if not bars:
        out("    [none declared]")
    locks = state.get("whatMustNotRegress") or []
    out("\n  what must not regress:")
    for lock in locks:
        out(f"    - {lock}")
    if not locks:
        out("    [none recorded yet]")
    out("\n  Return exactly one DECISIVE_GAP with artifact evidence. The builder chooses the fix.")
    out("  For promotion, use `slides improve prepare`, two fresh swapped-order critics, then resolve.")
