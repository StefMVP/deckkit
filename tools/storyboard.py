#!/usr/bin/env python3
"""
Lint a storyboard: the HTML page that plans a deck before any slide exists.

A storyboard is read once, by one person, to approve or redirect a build. The
failures are always the same four, and all four are checkable:

  * It documents its own edit history. "First draft said X, now it says Y."
    Nobody reading it cares, and it doubles the length. Git holds history.
  * It gets designed. Dark mode, cards inside cards, a theme toggle. It is a
    working document, so styling past a hairline and one accent is wasted.
  * Its ghost deck and its page specs drift, so the titles you approve are not
    the titles that get built.
  * The copy breaks the same rules the deck will be held to: British spelling,
    em dashes, topic titles instead of claims.

Run:

    ./slides storyboard <deck>                    # lints <deck>/storyboard.html
    python3 tools/storyboard.py <file.html>       # or any path

Markup the checker needs, all of it in the skill's template.html:

    <tr data-slide="01-heard">  ... <td class="ti">The action title.</td>
    <section class="page" data-slide="01-heard">
    <div class="opts"> with two or more <div class="opt" data-label="...">
    <dd class="said"> on every line that goes on the slide
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import contentlint  # noqa: E402
import deckparse  # noqa: E402
import usspell  # noqa: E402

# Words and shapes that mean the storyboard is narrating its own revisions
# rather than stating the current plan.
CHANGELOG = [
    (r"\bfirst draft\b", "the plan, not its drafts"),
    (r"\bsecond draft\b", "the plan, not its drafts"),
    (r"\bprevious(?:ly)?\s+(?:version|draft|plan)\b", "the plan, not its drafts"),
    (r"\bwhat changed\b", "state the current plan"),
    (r"\bused to\s+(?:be|say|read)\b", "state the current plan"),
    (r"\bwas\s*(?:→|->|:)\s*", "a was/now table is a changelog"),
    (r"\bwas\b[^.]{0,30}\bnow\b", "a was/now sentence is a changelog"),
    (r"\brewritten from\b", "state what it says now"),
    (r"\bin the (?:old|earlier|last) (?:version|draft)\b", "state the current plan"),
    (r"\brevision\s+\d", "git holds the revisions"),
]

# Styling a working document does not need. Each one showed up on a storyboard
# that then took longer to read than the deck it was planning.
OVERBUILT = [
    (r"data-theme|prefers-color-scheme|themeToggle|toggleTheme",
     "light only. A storyboard is read once, in daylight, and a theme switch is "
     "a feature nobody asked a plan for."),
    (r"linear-gradient|radial-gradient", "no gradients. A hairline separates a section."),
    (r"box-shadow:(?!\s*none)", "no shadows. Panels inside panels is the look this avoids."),
    (r"backdrop-filter|@keyframes|transition:\s*all", "no motion, no glass."),
]


def _text(html: str) -> str:
    """Visible text, script and style out. deckparse.clean does the entities."""
    html = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S | re.I)
    return deckparse.clean(html)


def check(path: Path) -> list:
    """[(severity, kind, message)]."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    text = _text(raw)
    out = []

    # A storyboard lives in the deck folder it plans, called storyboard.html, so
    # the plan and the deck are opened from the same place and nobody has to
    # remember what it was named. The skill's own template is the exception.
    if ".claude" not in path.parts and "system" not in path.parts:
        if path.name != "storyboard.html":
            out.append(("WARN", "home",
                        f"{path.name} sits outside the deck it plans. A storyboard is "
                        "<deck-folder>/storyboard.html, beside deck.html. "
                        "`./slides storyboard <deck> --new` puts it there."))
        elif not (path.parent / "deck.html").exists() and not (path.parent / "deck.json").exists():
            out.append(("WARN", "home",
                        f"{path.parent.name} holds no deck.html or deck.json, so this storyboard "
                        "is not beside the deck it plans."))

    # One file, opened over \\wsl.localhost from a Windows browser. A CDN link
    # or a stylesheet next door loads as nothing at all from there.
    for m in re.finditer(r'(?:href|src)="(https?://[^"]+)"', raw):
        out.append(("HIGH", "assets",
                    f"{m.group(1)[:60]}: a storyboard is one self-contained file. Inline the "
                    "style and the script, and draw skeletons rather than loading images."))
        break

    for pat, why in OVERBUILT:
        if re.search(pat, raw, re.I):
            out.append(("HIGH", "style", f"{pat.split('|')[0]}: {why}"))

    for pat, why in CHANGELOG:
        m = re.search(pat, text, re.I)
        if m:
            out.append(("HIGH", "changelog",
                        f"{m.group(0).strip()!r}: {why}. A storyboard is the current state of "
                        "the plan and nothing else."))

    # ASCII box drawing. It looks like a wireframe to whoever typed it and reads
    # as noise to whoever opens the file. Use legible HTML skeleton frames.
    for block in re.findall(r"<pre\b.*?</pre>", raw, re.S):
        if re.search(r"[│─┌└├┤┐┘┬┴┼╔╗╚╝║═]", block) or re.search(r"[+|]-{4,}", block):
            out.append(("HIGH", "wireframe",
                        "an ASCII wireframe. Draw the page as a `.sk` skeleton frame: a 16:9 box, "
                        "hairline panels, mono labels, chips for sliced bands. `<pre>` is for code "
                        "and file trees."))
            break

    # Sections that belong in the message rather than in the storyboard. The
    # storyboard is the slides.
    for h in re.findall(r"<h2[^>]*>(.*?)</h2>", raw, re.S):
        title = deckparse.clean(h).strip().lower()
        if title in {"build order", "open calls", "what has to be drawn", "how it gets built",
                     "next steps", "risks"}:
            out.append(("HIGH", "scope",
                        f"a section called {deckparse.clean(h).strip()!r}. A storyboard is the "
                        "ghost deck, the slides and the options on them. Say the build order and "
                        "the drawing notes in the message, and hang each option on the page it "
                        "changes."))

    # A standfirst. The deck's argument is the ghost deck twelve lines below, so a
    # headline claim and a summary paragraph above it say the same thing twice.
    head = raw.split("<section", 1)[0]
    for open_tag, para in re.findall(r"(<p\b[^>]*>)(.*?)</p>", head, re.S):
        if "meta" in open_tag:
            continue
        words = deckparse.clean(para).split()
        if len(words) > 25:
            out.append(("HIGH", "standfirst",
                        f"a {len(words)}-word paragraph above the ghost deck. A storyboard opens "
                        "on the deck name, the meta strip, and then the titles. Anything that "
                        "explains the shape in prose belongs in the message."))
            break

    if "—" in text:
        snip = re.search(r".{0,40}—.{0,40}", text)
        out.append(("HIGH", "emdash",
                    f"em dash in the copy. ...{snip.group(0).strip() if snip else ''}..."))

    for _, british, us in usspell.find(raw):
        out.append(("HIGH", "spelling", f"{british!r} is British spelling. Write {us!r}."))

    # Deck options: whole storylines, each with its own ghost deck and its own
    # pages, so the room picks the story before anybody argues a page. Every
    # per-deck check runs once per option, and the finding says which one.
    decks = _deck_options(raw)
    if len(decks) == 1:
        out.append(("WARN", "decks",
                    f"one deck option ({decks[0][0] or 'unlabeled'}). A single storyline needs no "
                    "tab set. Either give it a real alternative or drop the wrapper."))
    for label, chunk in decks or [("", raw)]:
        out += _per_deck(chunk, label)

    return out


def _deck_options(raw: str) -> list:
    """[(label, html)] for each deck option block, or [] when the file plans one
    deck. Options are siblings, so splitting on the marker is enough: a chunk
    ending inside the next option's opening tag changes no result."""
    parts = raw.split('<div class="deck"')[1:]
    out = []
    for part in parts:
        m = re.search(r'data-label="([^"]*)"', part.split(">", 1)[0])
        out.append((m.group(1) if m else "", part))
    return out


def _per_deck(raw: str, label: str = "") -> list:
    """The checks that are about one deck: its ghost deck, its titles, its pages.

    `label` names the deck option in every finding, because "8 main-line pages"
    is not actionable when three storylines are in the file."""
    out = []
    tag = f"{label}: " if label else ""

    # One line saying what this storyline argues. Without it the tabs are three
    # unlabeled doors, and with more than a line it is a standfirst.
    if label:
        m = re.search(r'class="dsum"[^>]*>(.*?)</p>', raw, re.S)
        if not m:
            out.append(("WARN", "dsum",
                        f"{tag}no `dsum` line. Say in one sentence what this storyline argues, so "
                        "the choice can be made before reading eight skeletons."))
        else:
            n = len(deckparse.clean(m.group(1)).split())
            if n > 28:
                out.append(("WARN", "dsum",
                            f"{tag}a {n}-word summary line. One sentence. The argument is the "
                            "ghost deck underneath it."))

    # The ghost deck, which is the half of the storyboard that gets approved.
    # Anchored on <tr, because a page spec carries the same data-slide and an
    # unanchored match ran from a <section> down to the next </tr> in the file.
    rows = re.findall(r'<tr[^>]*data-slide="([^"]+)"[^>]*>(.*?)</tr>', raw, re.S)
    ghost = []
    for name, body in rows:
        m = re.search(r'class="[^"]*\bti\b[^"]*"[^>]*>(.*?)</', body, re.S)
        ghost.append((name, deckparse.clean(m.group(1)) if m else ""))

    if not ghost:
        out.append(("HIGH", "ghost",
                    f"{tag}no ghost deck. Every storyboard opens with one row per slide, "
                    '<tr data-slide="01-name"> with the action title in <td class="ti">. '
                    "Without it there is nothing to approve."))
    else:
        # A cover and a divider are chrome. They belong in the ghost deck so the
        # read is complete, and they are not pages of the argument.
        chrome = re.compile(r"^(?:00-)?(?:cover|div(?:ider)?-|\d\d-div-)")
        main = [g for g in ghost
                if not re.match(r"^(9\d|4\d)-", g[0]) and not chrome.match(g[0])]
        if not 5 <= len(main) <= 11:
            sev = "HIGH" if len(main) > 11 else "WARN"
            out.append((sev, "length",
                        f"{tag}{len(main)} main-line pages. First pass is 5 to 11, whatever the "
                        "family. Move the rest behind the appendix divider."))
        for name, title in ghost:
            if not re.match(r"^\d\d-[a-z0-9-]+$", name):
                out.append(("WARN", "naming",
                            f"{tag}{name!r} is not a slide name. Use NN-slug, lowercase."))
            if not title:
                out.append(("HIGH", "ghost", f"{tag}{name}: no action title in the ghost row."))
                continue
            n = len(title.split())
            if n > 15:
                out.append(("WARN", "title",
                            f"{tag}{name}: {n}-word title. The ceiling is 15 and it wraps over it."))
            if not contentlint.is_claim(title):
                out.append(("WARN", "title",
                            f"{tag}{name}: {title!r} is a topic label. Say what is true about it."))
            if contentlint.counting_list(title):
                out.append(("WARN", "title",
                            f"{tag}{name}: {title!r} is a counted list rather than a claim."))
            if contentlint.counted_opener(title):
                out.append(("WARN", "title",
                            f"{tag}{name}: {title!r} opens on a bare count. Lead on what is true "
                            "and let the page carry the tally. R19."))
            if contentlint.INVENTORY.search(title):
                out.append(("WARN", "title",
                            f"{tag}{name}: tallies our own parts. Say what they do for the "
                            "reader. R19."))
            if contentlint.aphorism(title):
                out.append(("WARN", "title",
                            f"{tag}{name}: {title!r} is a maxim. Say what the mechanism is."))
            for pat in (contentlint.PERSONIFY, contentlint.ANALOGY):
                m = pat.search(title)
                if m:
                    out.append(("WARN", "title",
                                f"{tag}{name}: {m.group(0)!r} is scenery. Name the people and "
                                "say what they did. R20."))
                    break

        firsts = [t.split()[0].lower() for _, t in ghost if t]
        repeats = {w for w in firsts if firsts.count(w) > 2}
        if repeats:
            out.append(("WARN", "cadence",
                        f"{tag}{', '.join(sorted(repeats))} opens three or more titles. Read the "
                        "titles down the page and vary the first word."))

    # Ghost deck and page blocks have to name the same slides, or the titles that
    # get approved are not the titles that get built. The exception is a page
    # carrying `data-candidate`: a page somebody is proposing, drawn so it can be
    # compared against the deck as it stands. It is deliberately not in the ghost
    # deck, because putting it there would mean the decision had been made.
    specs, candidates = set(), set()
    for stag in re.findall(r"<section[^>]*>", raw):
        if "page" not in stag or "data-slide" not in stag:
            continue
        name = re.search(r'data-slide="([^"]+)"', stag).group(1)
        (candidates if "data-candidate" in stag else specs).add(name)
    names = {n for n, _ in ghost}
    chrome = re.compile(r"^(?:00-)?(?:cover|div(?:ider)?-|\d\d-div-)")
    for missing in sorted(names - specs):
        if chrome.match(missing):
            continue  # a cover and a divider carry their own spec in one line
        out.append(("WARN", "drift", f"{tag}{missing}: in the ghost deck with no page spec."))
    for extra in sorted(specs - names):
        out.append(("WARN", "drift",
                    f"{tag}{extra}: has a page block but is not in the ghost deck. Add the row, or mark "
                    "the block `data-candidate` if it is a page being proposed."))
    for both in sorted(candidates & names):
        out.append(("WARN", "drift",
                    f"{tag}{both}: marked `data-candidate` and already in the ghost deck. It is either "
                    "the plan or a proposal."))

    # Every page gets a skeleton. Reading a page spec as five labeled lines takes
    # longer than looking at one, which is the whole point of the format.
    for block in re.findall(r'<section[^>]*class="[^"]*\bpage\b[^"]*"[^>]*data-slide="([^"]+)"(.*?)</section>',
                            raw, re.S):
        name, body = block
        if 'class="sk"' not in body and "<img" not in body:
            out.append(("WARN", "skeleton",
                        f"{tag}{name}: no skeleton. Draw the page as a `.sk` frame so the layout can be "
                        "read at a glance."))

    # Options are tabs, and a single-option tab set is a paragraph pretending to
    # be a choice. Counted by splitting rather than by matching a closing tag: an
    # option now holds a whole skeleton, so any `</div></div>` regex ends the
    # block early and reports one option where there are two.
    for chunk in raw.split('class="opts"')[1:]:
        end = chunk.find("</section>")
        if end != -1:
            chunk = chunk[:end]
        labels = re.findall(r'<div class="opt"[^>]*data-label="([^"]*)"', chunk)
        if len(labels) < 2:
            out.append(("WARN", "options",
                        f"{tag}an options block on this page offers {len(labels)} option "
                        f"({', '.join(labels) or 'none'}). Either give it a real alternative or "
                        "write it as the decision."))
        # Two answers are compared in place, so every option after the first
        # shows its own skeleton, or says in a line what it changes.
        for part in chunk.split('<div class="opt"')[2:]:
            m = re.search(r'data-label="([^"]*)"', part)
            inner = part.split("</section>")[0]
            if 'class="sk"' in inner or re.search(r"<dt>\s*(Changes|Careful)\s*</dt>", inner):
                continue
            out.append(("WARN", "options",
                        f"{tag}option {m.group(1) if m else '?'} shows neither a skeleton nor a "
                        "`Changes` line, so there is nothing to compare it against."))

    # A page whose copy is all notes has nothing to approve. `said` is the mark
    # for a line that goes on the slide as written.
    for name, body in re.findall(
            r'<section[^>]*class="[^"]*\bpage\b[^"]*"[^>]*data-slide="([^"]+)"(.*?)</section>',
            raw, re.S):
        if 'class="copy"' in body and 'class="said"' not in body:
            out.append(("WARN", "copy",
                        f"{tag}{name}: no copy marked `said`. Write the lines that go on the slide and "
                        "mark them, so the reader can tell approved copy from a note about it."))

    return out


def main(argv) -> int:
    if not argv:
        print("usage: storyboard.py <file.html>")
        return 2
    rc = 0
    for arg in argv:
        path = Path(arg)
        if not path.exists():
            print(f"{arg}: no such file")
            return 2
        findings = check(path)
        print(f"\033[1m{path}\033[0m")
        for sev, kind, msg in findings:
            color = {"HIGH": "\033[31m", "WARN": "\033[33m", "INFO": "\033[2m"}[sev]
            print(f"  {color}{sev:4}\033[0m {kind:9} {msg}")
        if not findings:
            print("  clean")
        if any(s == "HIGH" for s, _, _ in findings):
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
