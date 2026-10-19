"""
The storyline: the deck as nothing but its action titles.

`craft.md` has told us to write the ghost deck first since the day it was
written, and nothing ever held us to it, because the titles only existed inside
the HTML where fixing them costs a rebuild. `storyline.md` makes the ghost deck a
file you can write, read end to end, and argue about before any layout exists.

Format, deliberately loose enough to type from scratch:

    ## Main line
    - 00-title | cover | Dealer Portal 2.0
    - 01-summary | executive-answer | Three workstreams, one 120-day mobilization

    ## Appendix
    - 91-commercial | team | Three workstreams, one team, one program manager

The name and role are optional. Before slides exist a bare title is enough:

    - Three programs are starting at once against a date that does not move

Once the deck is built, `slides storyline` diffs the file against the HTML and
reports drift in both directions.
"""
import re

from deckparse import appendix, main_line, slides

ENTRY = re.compile(r"^\s*(?:[-*]|\d+\.)\s+(.*\S)\s*$")


SLUG = re.compile(r"^[\w.-]+$")


class Entry:
    """One storyline line: `name | role | title`, `name | title`, or a bare title.

    Split with maxsplit so a title may itself contain a pipe, which several
    headlines in this repo do ("Three workstreams | One 120-day mobilization").
    A leading field only counts as a slide name if it looks like one, so a bare
    title starting with a short word is not mistaken for a data-name.
    """

    def __init__(self, line: str, in_appendix: bool):
        parts = [p.strip() for p in line.split("|", 2)]
        self.name = self.role = ""
        if len(parts) == 3 and SLUG.match(parts[0]):
            self.name, self.role, self.title = parts[0], parts[1], parts[2]
        elif len(parts) == 2 and SLUG.match(parts[0]):
            self.name, self.title = parts[0], parts[1]
        else:
            self.title = line.strip()
        self.appendix = in_appendix

    def __repr__(self):
        return f"<Entry {self.name or '(unnamed)'} {self.title[:40]!r}>"


def parse(text: str) -> list:
    """Entries from a storyline.md. Headings starting 'appendix' switch section."""
    out, in_appendix = [], False
    for line in text.splitlines():
        if line.startswith("#"):
            in_appendix = "appendix" in line.lower()
            continue
        m = ENTRY.match(line)
        if m and not line.lstrip().startswith(("- **", "* **")):
            out.append(Entry(m.group(1), in_appendix))
    return out


def from_deck(deck) -> str:
    """Render the built deck back out as a storyline.md. Used by --write to
    backfill a deck that was authored before any of this existed."""
    items = slides(deck)
    main, app = main_line(items), appendix(items)
    c = (deck.config.get("contract") or {})

    lines = [f"# Storyline: {deck.dir.name}", ""]
    if c:
        lines += [f"**Family** `{c.get('family','?')}`  ",
                  f"**Mode** `{c.get('mode','?')}`", ""]
    if c.get("governing_answer"):
        lines += [f"**Governing answer.** {c['governing_answer']}", ""]
    if c.get("ask"):
        lines += [f"**The ask.** {c['ask']}", ""]

    lines += ["Read the titles below end to end and nothing else. If the argument",
              "does not survive that read, the deck does not work.", "", "## Main line", ""]
    for s in main:
        lines.append(f"- {s.name} | {s.role or '?'} | {s.headline or '(no headline)'}")
    if app:
        lines += ["", "## Appendix", ""]
        for s in app:
            lines.append(f"- {s.name} | {s.role or '?'} | {s.headline or '(no headline)'}")
    return "\n".join(lines) + "\n"


def drift(deck, text: str) -> list:
    """[(severity, kind, message)] comparing storyline.md against the built deck.

    Matched on data-name. Entries with no name are treated as not yet built,
    which is the normal state while the storyline is still being written.
    """
    entries = parse(text)
    built = {s.name: s for s in slides(deck)}
    out = []

    named = [e for e in entries if e.name]
    unnamed = [e for e in entries if not e.name]
    if unnamed:
        out.append(("INFO", "storyline",
                    f"{len(unnamed)} entr{'y' if len(unnamed) == 1 else 'ies'} with no slide name, "
                    "so not yet built. That is the expected state while drafting."))

    for e in named:
        s = built.get(e.name)
        if not s:
            out.append(("WARN", "storyline",
                        f"{e.name} is in the storyline but not in the deck."))
            continue
        if e.role and s.role and e.role != s.role:
            out.append(("WARN", "storyline",
                        f"{e.name}: storyline says role {e.role!r}, deck says {s.role!r}."))
        if _differs(e.title, s.headline):
            out.append(("WARN", "storyline",
                        f"{e.name} was reworded in the deck and the storyline was not updated.\n"
                        f"           storyline: {e.title}\n"
                        f"           deck:      {s.headline}"))

    in_storyline = {e.name for e in named}
    for name, s in built.items():
        if name not in in_storyline:
            out.append(("WARN", "storyline",
                        f"{name} is in the deck but not in the storyline. "
                        "A slide added without a storyline decision is how decks grow."))
    return out


def _differs(a: str, b: str) -> bool:
    norm = lambda s: re.sub(r"[^a-z0-9 ]", "", s.lower()).split()
    return norm(a) != norm(b)
