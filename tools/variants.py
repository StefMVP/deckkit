"""
Several cuts of one page, of which exactly one ships.

`craft.md` already says four versions of one slide beats four slides. Doing it
by hand costs two chores every time: renumbering after the rejected options are
deleted, and remembering to delete them before the deck goes out. Both of those
are the tooling charging you for following its own advice.

A slide opts in with `data-variant`. Nothing else changes:

    <section class="slide" data-name="06-platform-b" data-variant="b"
             data-variant-label="Flywheel cut, no timeline" data-page="6">

The stem is the name without its variant suffix, so `06-platform-a` and
`06-platform-b` are two cuts of `06-platform`. `deck.json` records the choice:

    "picks": {"06-platform": "b"}

Every variant renders to `renders/`, so they can be looked at. Only the picked
one enters the PDF and the PPTX, and the length budget counts stems rather than
variants, so building three options does not read as a deck three pages over.

**A deck with no `data-variant` is unaffected**, which is the same bargain the
contract makes.
"""
import re

import deckparse


def slides_with_variant(deck) -> list:
    return [s for s in deckparse.slides(deck) if s.attrs.get("data-variant")]


def stem_of(name: str, variant: str) -> str:
    return re.sub(r"[-_]" + re.escape(variant) + r"$", "", name) or name


def groups(deck) -> dict:
    """stem -> [Slide], document order. Empty when the deck declares none."""
    out = {}
    for s in slides_with_variant(deck):
        out.setdefault(stem_of(s.name, s.attrs["data-variant"]), []).append(s)
    return out


def stems(deck) -> dict:
    """data-name -> stem, for every slide. A slide with no variant is its own
    stem, so callers can collapse a deck to its page list in one pass."""
    out = {}
    for s in deckparse.slides(deck):
        v = s.attrs.get("data-variant")
        out[s.name] = stem_of(s.name, v) if v else s.name
    return out


def picks(deck) -> dict:
    return dict(deck.config.get("picks") or {})


def chosen(deck, stem: str, items: list):
    """The variant that ships for one stem: the pick, else the first written."""
    want = picks(deck).get(stem)
    return next((s for s in items if s.attrs.get("data-variant") == want), items[0])


def shipped(deck) -> set:
    """data-names that belong in the PDF and the PPTX. Everything, unless the
    deck declares variants."""
    g = groups(deck)
    names = {s.name for s in deckparse.slides(deck)}
    for stem, items in g.items():
        keep = chosen(deck, stem, items)
        names -= {s.name for s in items if s.name != keep.name}
    return names


def dropped(deck) -> set:
    return {s.name for s in deckparse.slides(deck)} - shipped(deck)


def report(deck) -> list:
    """[(stem, [(variant, name, label, is_pick)])], document order of stems."""
    out = []
    for stem, items in groups(deck).items():
        keep = chosen(deck, stem, items)
        out.append((stem, [(s.attrs["data-variant"], s.name,
                            s.attrs.get("data-variant-label", ""), s.name == keep.name)
                           for s in items]))
    return out


def unknown_picks(deck) -> list:
    """Picks that name a stem or a variant the deck does not have. A pick that
    silently does nothing is worse than no pick: the deck ships the wrong page
    and nothing says so."""
    g = groups(deck)
    bad = []
    for stem, want in picks(deck).items():
        if stem not in g:
            bad.append(f"picks {stem!r}, which is not a variant stem in this deck")
        elif not any(s.attrs.get("data-variant") == want for s in g[stem]):
            have = ", ".join(sorted(s.attrs["data-variant"] for s in g[stem]))
            bad.append(f"picks {stem!r} variant {want!r}, and the deck has {have}")
    return bad
