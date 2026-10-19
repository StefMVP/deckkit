"""
Static structure checks on a deck, with no browser.

These exist because three real bugs got past `check`, which measures rendered
geometry and cannot see any of them: a slide-local class silently restyling
another slide, a lifted slide arriving without the <style> block its neighbor
owned, and a main line that grew to 27 pages before anyone counted.

Lives in its own module rather than inside the CLI because it is a linter, every
other linter here is importable and tested, and this was the only one that was
neither.

`deck` is anything with `.html` (a path to deck.html), `.dir` and `.rel`.
"""
import re

import contract
import edit
import secondpass
import variants


# Static checks that need no browser. These exist because three real bugs got
# past `check`: a slide-local class silently restyling another slide, a lifted
# slide arriving without the <style> block that its neighbor owned, and a main
# line that grew to 27 pages before anyone counted.

LAYOUT_PROPS = ("position", "top", "right", "bottom", "left", "width", "height",
                "display", "grid-template", "transform", "float", "inset")


def _selector_anchors(css_text: str) -> dict:
    """Top-level class selectors -> does the rule move or size things.

    Only layout rules are dangerous when they leak. A shared color or type rule
    hitting two slides is a design-system decision, not a bug."""
    out = {}
    css_text = re.sub(r"/\*.*?\*/", "", css_text, flags=re.S)
    for sel_block, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css_text):
        layout = any(re.search(r"(^|;)\s*" + p + r"\s*:", body) for p in LAYOUT_PROPS)
        for sel in sel_block.split(","):
            sel = sel.strip()
            if not sel:
                continue
            m = re.match(r"^\.([A-Za-z][\w-]*)$", re.split(r"[\s>+~]", sel)[0])
            if m:
                out[m.group(1)] = out.get(m.group(1), False) or layout
    return out


def _family(name: str) -> str:
    """Twin slides (a light and a dark cut of the same page) legitimately share
    slide-local classes. Collapse them to one family name."""
    prev = None
    while prev != name:
        prev = name
        name = re.sub(r"-(dark|light|alt|alt\d+|v\d+|b)$", "", name)
    return name


def audit_deck(d: "Deck") -> list:
    """Return [(severity, kind, message)]. HIGH means the deck is broken."""
    html = d.html.read_text()
    site_css = (d.dir / "slides.css").read_text() if (d.dir / "slides.css").exists() else ""

    first_section = html.find("<section")
    shared_blocks, local_blocks = [], []
    for m in re.finditer(r"<style([^>]*)>(.*?)</style>", html, re.S):
        # data-shared, or anything declared before the first slide, is deck-wide by convention
        if "data-shared" in m.group(1) or m.start() < first_section:
            shared_blocks.append(m.group(2))
        else:
            local_blocks.append(m.group(2))

    global_anchors = dict(_selector_anchors(site_css))
    for b in shared_blocks:
        global_anchors.update(_selector_anchors(b))

    every_css_class = set(re.findall(r"\.([A-Za-z][\w-]*)", site_css))
    for b in shared_blocks + local_blocks:
        every_css_class |= set(re.findall(r"\.([A-Za-z][\w-]*)", b))

    local_anchors = {}
    for b in local_blocks:
        for k, v in _selector_anchors(b).items():
            local_anchors[k] = local_anchors.get(k, False) or v

    slides = [(m.group(1), m.group(0))
              for m in re.finditer(r'<section[^>]*data-name="([^"]+)".*?</section>', html, re.S)]
    # Two cuts of one page share their slide-local classes on purpose, exactly
    # like a light and dark twin, so they collapse to one family here too.
    declared = variants.stems(d)

    used_by, findings = {}, []
    for name, body in slides:
        classes = set()
        for c in re.findall(r'class="([^"]*)"', body):
            classes.update(c.split())
        for a in local_anchors:
            if a in classes:
                used_by.setdefault(a, []).append(name)
        orphans = sorted(c for c in classes if c not in every_css_class)
        if orphans:
            findings.append(("HIGH", "unstyled",
                             f"{name}: class{'es' if len(orphans) > 1 else ''} "
                             f"{', '.join('.' + o for o in orphans)} match no CSS anywhere. "
                             "A lifted slide usually means its <style> block was left behind."))

        # Furniture: what got added that nobody asked for. Three prose rules
        # already say not to do these and all three are being walked past, so
        # this is the countable version. None of it fails a build. A number next
        # to the exact three shapes that get deleted by hand prompts a second
        # look, which is all a number can do.
        caps = len(re.findall(r'class="[^"]*\b(?:cap|capt|caption|desc|sub2|note)\b', body))
        band = bool(re.search(r'class="[^"]*\b(?:foot|band|bottombar|whymatters|wm)\b', body))
        page_hues = secondpass.hues(body)
        bits = []
        if caps >= 4:
            bits.append(f"{caps} captions under chips")
        if band:
            bits.append("a full-width band along the bottom")
        if len(page_hues) > 4:
            bits.append(f"{len(page_hues)} hues")
        if bits:
            findings.append(("INFO", "furniture",
                             f"{name}: {', '.join(bits)}. Which of these did the instruction "
                             "ask for? Delete what you cannot defend in a sentence."))

        # The house diagram standard asks for three things: real arrows with real
        # markers, a dashed amber failure path, and a legend naming what each
        # color means. Fourteen decks draw the arrows. Seven draw the legend. So
        # color is carrying meaning on twice as many decks as say what the
        # meaning is, and that is the half a script can see.
        if "marker-end" in body or "marker-start" in body:
            if not any(re.search(r"leg|key", c, re.I) for c in classes) \
                    and "data-legend" not in body:
                findings.append(("INFO", "legend",
                                 f"{name}: draws arrows with markers and has no legend. "
                                 "If the colors mean different things, say which. Give the "
                                 "legend a class with `leg` or `key` in it, or `data-legend`, "
                                 "so this check can see it."))

    for a in sorted(set(local_anchors) & set(global_anchors)):
        layout = local_anchors[a] or global_anchors[a]
        findings.append(("WARN" if layout else "INFO", "shadow",
                         f".{a} is a slide-local anchor but also exists in slides.css or a "
                         "data-shared block, so it overrides globally. Rename it."
                         + ("" if layout else " (styling only, so probably harmless.)")))

    for a, names in sorted(used_by.items()):
        if len(names) > 1 and len({_family(declared.get(n, n)) for n in names}) > 1:
            findings.append(("WARN" if local_anchors[a] else "INFO", "collide",
                             f".{a} is a top-level rule in a per-slide <style> block yet is used by "
                             f"{len(names)} slides ({', '.join(names[:4])}"
                             f"{'...' if len(names) > 4 else ''}). Prefix it, or move the rule into a "
                             "<style data-shared> block if it is meant to be shared."
                             + ("" if local_anchors[a] else " (styling only, so probably harmless.)")))

    dead = sorted(a for a in local_anchors if a not in used_by)
    if dead:
        findings.append(("INFO", "dead-css",
                         f"{len(dead)} rule(s) defined and used by no slide: "
                         f"{', '.join('.' + a for a in dead[:8])}{'...' if len(dead) > 8 else ''}"))

    # Whether the register pass actually ran. Humanizer is documented as "not
    # optional" in two files and ran six times against 158 builds in the week
    # this was measured. This forces nothing; it only makes the state legible,
    # which is the same trick as the contract. Stamped-then-changed is the
    # stronger signal, because it means the pass ran and the copy moved after.
    stamped, _, stale = secondpass.humanizer_state(d)
    if stamped and stale:
        findings.append(("WARN", "humanizer",
                         "the copy has changed since humanizer last ran on it. Run the "
                         "`humanizer` skill in file mode over deck.html, apply what it "
                         f"returns, then `slides humanized {d.rel}`."))
    elif not stamped and contract.has(d):
        findings.append(("INFO", "humanizer",
                         "humanizer has never been stamped on this deck. It catches the "
                         "register problems the linter cannot see, and it is where the "
                         f"copy complaints come from. `slides humanized {d.rel}` records it."))

    # Cross-references that renumbering leaves behind. Agenda pages print `p4`,
    # `p7`, `p21` in their copy, and 125 renumber scripts ran in one week with
    # nothing checking them afterward. They happen to be intact today.
    #
    # Only the dangling half is checked. The obvious second half, "does the
    # reference still land in the section it names", cannot be done without
    # false positives: an agenda row puts its label before the number
    # ("Perspectives p4") on some decks and after it ("p5 Sitting with the
    # business") on others, so on a row listing two entries either name is a
    # candidate for either number. A rule that guesses there would fire on
    # correct agendas, and a noisy rule gets switched off.
    for s, want, target, _ in edit.page_refs(d):
        if target is None:
            findings.append(("WARN", "pageref",
                             f"{s.name}: points at page {want}, and no slide prints that number. "
                             "Something moved and the reference did not."))
    # Page numbers drift. `renumber` fixes them and the dangling-reference check
    # catches half the fallout, but nothing looked at the numbers themselves,
    # and 125 renumber runs went through this repo in one week. The rule is the
    # same one renumber applies: the printed page number counts non-nofoot
    # slides in document order, starting at 1.
    page, wrong, in_appendix, last = 1, [], False, None
    stem_map = variants.stems(d)
    for m in re.finditer(r'<section[^>]*\bclass="[^"]*\bslide\b[^"]*"[^>]*>', html):
        tag = m.group(0)
        name = (re.search(r'data-name="([^"]*)"', tag) or [None, "?"])[1]
        stem = stem_map.get(name, name)
        if re.match(r"^\d+-div-appendix$", name):
            in_appendix = True
        if "data-nofoot" in tag:
            continue
        got = re.search(r'data-page="([^"]*)"', tag)
        # After the divider a page prints its own appendix number, which is what
        # restarting data-name at 40 is for: a page labeled 41 tells the reader
        # it is an appendix page. `edit.renumber` writes the same rule.
        want = (int(re.match(r"^(\d+)", name).group(1))
                if in_appendix and name[:1].isdigit() else page)
        # Cuts of one page all print that page's number, so only a new stem
        # advances the count.
        if stem == last:
            want = page - 1 if not in_appendix else want
        if not got or got.group(1).strip() != str(want):
            wrong.append((name, got.group(1) if got else "(none)", want))
        if stem != last:
            page += 1
        last = stem
    if wrong:
        shown = ", ".join(f"{n} prints {g or 'nothing'}, is page {w}" for n, g, w in wrong[:4])
        findings.append(("WARN", "pageno",
                         f"{len(wrong)} slide(s) print a page number that disagrees with their "
                         f"position: {shown}{'...' if len(wrong) > 4 else ''}. "
                         "`slides renumber` puts data-name and data-page back in order."))

    for msg in variants.unknown_picks(d):
        findings.append(("HIGH", "picks", f"deck.json {msg}"))
    groups = variants.report(d)
    if groups:
        bits = ", ".join(f"{stem} ({len(v)})" for stem, v in groups[:4])
        findings.append(("INFO", "variants",
                         f"{len(groups)} stem(s) with variants: {bits}"
                         f"{'...' if len(groups) > 4 else ''}. "
                         f"{len(variants.dropped(d))} slide(s) render but do not ship."))

    names = [n for n, _ in slides]
    cut = next((i for i, n in enumerate(names) if re.match(r"^\d+-div-appendix$", n)), len(names))
    # Variants of one page are one page. Without this, building three options
    # reads as a deck three pages over its budget, which is the tooling
    # punishing the thing craft.md asks for.
    stem_of = variants.stems(d)
    main = len({stem_of.get(n, n) for n in names[:cut]})
    tail = (f", appendix is {len(names) - cut}" if cut < len(names) else ", no appendix")

    # The budget comes from the deck's declared family. A status deck runs 5-12
    # and a thought-leadership piece 12-60, so one hardcoded ceiling was wrong for
    # most of this repo. A deck with no contract keeps the old rule of thumb.
    budget = contract.length_budget(d)
    waiver = contract.length_exception(d)
    if budget:
        lo, hi = budget
        fam = contract.get(d)["family"]
        if (main > hi or main < lo) and waiver:
            findings.append(("INFO", "length",
                             f"main line is {main}{tail}, outside the {fam} budget of {lo}-{hi} "
                             f"on a declared exception: {waiver}"))
        elif main > hi:
            findings.append(("WARN", "length",
                             f"main line is {main}{tail}. {fam} budgets {lo}-{hi}, so this is "
                             "a storyline that has not been cut yet."))
        elif main < lo:
            findings.append(("WARN", "length",
                             f"main line is {main}{tail}. {fam} budgets {lo}-{hi}, so this is "
                             "thin for the job it is doing."))
        else:
            findings.append(("INFO", "length",
                             f"main line is {main}{tail}. Within the {fam} budget of {lo}-{hi}."))
    else:
        sev = "WARN" if main > 15 else "INFO"
        findings.append((sev, "length",
                         f"main line is {main} slide(s)" + tail
                         + (". Over 15 in the main line is usually a storyline that has not been "
                            "cut yet. Declare a family in deck.json for the real budget."
                            if main > 15 else ".")))
    return findings


