"""
The example library.

Two halves, and the second is the useful one:

- `library/manifest.csv` is the research corpus: 52 public sources, kept as
  link-and-analyze. Official URL, pages of interest, the observed pattern, and a
  rights column. No copied decks, no firm brand assets. That policy is from the
  report and it is also the only defensible way to store other firms' work.

- `private/ours.csv`, in the deck workspace, indexes our own slides by the job
  they do. It holds real headlines out of real decks, which is why it sits with
  the decks and not here. This is the
  better retrieval corpus for our own work, because the honest answer to "what
  does a good value-bridge slide look like here" should be one of ours, already
  in the house voice, already rendered.

`ours.csv` is regenerated from the decks by `slides examples --reindex`. The two
hand-written columns, `archetype` and `why`, are preserved across a reindex,
keyed on deck+slide. Everything else is derived, so the index cannot rot while
the decks move on without it.

Two axes, and they answer different questions. `archetype` is what job the page
does, and it is how you find a page to argue with. `exhibit` is what shape it is
drawn as, and it is how you find a page to copy the geometry of. The second one
is derived from the markup, so it is complete on day one rather than waiting for
somebody to fill it in.
"""
import csv
import pathlib
import re

import contract
from deckparse import main_line, slides

import paths

# The research corpus is ours to share. The index of our own slides is not:
# every row carries a headline out of a client deck, so it lives in the
# workspace beside the decks it describes.
OURS = paths.PRIVATE / "ours.csv"
MANIFEST = paths.KIT / "library" / "manifest.csv"

FIELDS = ["deck", "slide", "archetype", "section", "headline", "render", "line",
          "exhibit", "why"]

# The eight structural motifs, drawn once each in `system/patterns` behind the
# appendix divider. `archetype` answers "what job does this page do"; `exhibit`
# answers "what shape is it drawn as", which is the question you have when you
# are about to draw the same thing for the fourth time.
#
# Derived from the markup rather than hand-typed, because 328 rows of hand
# annotation is how a column ends up like `why`: correct, and empty. Each test is
# the mechanical signature of the motif, and a wrong guess costs nothing, since
# this column only ever filters a search.
EXHIBITS = {
    "arrow":        lambda raw, css: "marker-end" in raw or "marker-start" in raw,
    "failure-path": lambda raw, css: "stroke-dasharray" in raw,
    "legend":       lambda raw, css: bool(re.search(r'class="[^"]*\b\w*(?:leg|key)\w*\b', raw))
                                     or "data-legend" in raw,
    "funnel":       lambda raw, css: "<polygon" in raw or "clip-path" in css,
    "chip":         lambda raw, css: bool(re.search(r'class="[^"]*\b\w*(?:chip|pill|tag)\w*\b', raw)),
    "card-row":     lambda raw, css: bool(re.search(r"grid-template-columns:\s*repeat\(\s*[2-6]", css)),
    "left-rail":    lambda raw, css: bool(re.search(r"grid-template-columns:\s*\d{2,3}px\s+1fr", css)),
    "stat":         lambda raw, css: bool(re.search(r"font-size:\s*(3[4-9]|[4-9]\d|1\d\d)px", css)),
}


HEADING_SEL = re.compile(r"\bh[1-4]\b|\.sub\b|\.kick\b|\.hero\b|\.title\b")


def deck_rules(deck) -> list:
    """[(selector, body)] from the deck's slides.css and its shared style blocks.

    A slide's own `<style>` block is not the whole story: most decks keep their
    grids in `slides.css` or a `<style data-shared>` block, and reading only the
    slide meant the motif detector saw a quarter of what is actually drawn.
    """
    path = getattr(deck, "html", deck)
    html = path.read_text()
    css = "\n".join(b for attrs, b in re.findall(r"<style([^>]*)>(.*?)</style>", html, re.S)
                    if "data-shared" in attrs)
    site = path.parent / "slides.css"
    if site.exists():
        css += "\n" + site.read_text()
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    return re.findall(r"([^{}]+)\{([^{}]*)\}", css)


def detect_exhibits(raw: str, rules=()) -> str:
    """Which of the eight motifs this slide is built out of, semicolon-joined.

    `rules` is the deck's shared CSS, from `deck_rules`. Only the rules whose
    selector names a class this slide actually uses are considered, so a grid
    defined for one slide does not tag every other slide in the deck.
    """
    used = set()
    for attr in re.findall(r'class="([^"]*)"', raw):
        used.update(attr.split())

    own = " ".join(re.findall(r"<style[^>]*>(.*?)</style>", raw, re.S))
    own = re.sub(r"/\*.*?\*/", " ", own, flags=re.S)
    parts = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", own) + list(rules):
        # Every deck sets its display headline at 40px or more, so a bare
        # font-size test on the whole stylesheet tagged 225 of 286 slides as a
        # big-stat page. A headline is not a stat.
        if HEADING_SEL.search(sel):
            continue
        names = set(re.findall(r"\.([A-Za-z][\w-]*)", sel))
        if names and not names <= used:
            continue                      # a rule for some other slide
        parts.append(body)
    parts += re.findall(r'style="([^"]*)"', raw)
    css = " ".join(parts)
    return ";".join(k for k, test in EXHIBITS.items() if test(raw, css))


def read_ours() -> list:
    if not OURS.exists():
        return []
    with OURS.open(encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def annotate(deck_rel, slide, why) -> bool:
    """Write the `why` note for one indexed slide. False if it is not indexed.

    `why` is the only column that helps choose between two similar pages, and it
    is the one people skip when annotation requires opening the CSV. It is a
    one-line habit at the moment a slide survives review: say what the page does
    that the next one like it should also do.
    """
    rows = read_ours()
    for r in rows:
        if r["deck"] == deck_rel and r["slide"] == slide:
            r["why"] = why
            write_ours(rows)
            return True
    return False


def unannotated(deck_rel=None) -> list:
    """Indexed slides with an archetype and no note. The ones worth a sentence."""
    return [r for r in read_ours()
            if r["archetype"].strip() and not r["why"].strip()
            and (deck_rel is None or r["deck"] == deck_rel)]


def write_ours(rows):
    OURS.parent.mkdir(parents=True, exist_ok=True)
    with OURS.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})


def reindex(decks, replace_all=False) -> tuple:
    """Re-index the given decks into ours.csv, keeping hand annotations.

    **Only the decks passed in are touched.** Rows belonging to any other deck
    are carried through byte for byte. That matters because this file is shared
    and more than one person can be working in this repo at once: a full rebuild
    reads every deck.html on disk and would write somebody else's half-finished
    edit into the index. Pass replace_all=True only when you genuinely mean to
    rebuild the whole thing.

    Returns (rows, kept, unknown) so the caller can report how many annotations
    carried over, which is the number worth watching: if it drops, a curated
    slide was renamed or deleted and its note just became orphaned.
    """
    prior = {(r["deck"], r["slide"]): r for r in read_ours()}
    touching = {d.rel for d in decks}
    rows, kept = [], 0
    if not replace_all:
        rows = [r for r in read_ours() if r["deck"] not in touching]

    for d in decks:
        items = slides(d)
        main = {s.name for s in main_line(items)}
        rules = deck_rules(d)
        for s in items:
            if not s.name:
                continue
            old = prior.get((d.rel, s.name), {})
            # A hand-set archetype wins over data-role: the index is allowed to
            # be more specific than the deck, and often is for appendix pages.
            archetype = old.get("archetype") or s.role or ""
            why = old.get("why", "")
            if old.get("archetype") or why:
                kept += 1
            png = d.renders / f"{s.name}.png"
            rows.append({
                "deck": d.rel,
                "slide": s.name,
                "archetype": archetype,
                "section": s.section,
                "headline": s.headline,
                "render": paths.disp(png) if png.exists() else "",
                "line": "main" if s.name in main else "appendix",
                "exhibit": detect_exhibits(s.raw, rules),
                "why": why,
            })

    rows.sort(key=lambda r: (r["deck"], r["slide"]))
    OURS.parent.mkdir(exist_ok=True)
    with OURS.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)

    # A hand-typed archetype that is not in the spec makes a row unreachable by
    # `examples --archetype`, and nothing else would ever say so.
    known = contract.archetypes()
    unknown = sorted({r["archetype"] for r in rows
                      if r["archetype"] and r["archetype"] not in known})
    return rows, kept, unknown


def find(archetype=None, family=None, curated_only=False, exhibit=None) -> list:
    """Our slides for a job. Annotated ones first: a slide someone wrote a note
    about is a better example than one that merely carries the right tag."""
    rows = [r for r in read_ours() if not archetype or r["archetype"] == archetype]
    if exhibit:
        rows = [r for r in rows if exhibit in r.get("exhibit", "").split(";")]
    if curated_only:
        rows = [r for r in rows if r["why"]]
    if family:
        fam_decks = {d for f in contract.families().values() if f["id"] == family
                     for d in f["decks_here"]}
        rows = [r for r in rows if any(r["deck"].startswith(x) for x in fam_decks)]
    return sorted(rows, key=lambda r: (not r["why"], r["line"] != "main", r["deck"]))


def public(archetype=None) -> list:
    """The research corpus. Filtered loosely, since its taxonomy is prose."""
    if not MANIFEST.exists():
        return []
    with MANIFEST.open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    if archetype:
        needle = archetype.replace("-", " ").lower()
        rows = [r for r in rows
                if needle in (r.get("observed_patterns", "") + r.get("deck_family", "")).lower()]
    return rows
