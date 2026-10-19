#!/usr/bin/env python3
"""Fixtures for the static structure checks.

Every case is a minimal deck.html written to a temp directory and run through
`audit_deck`. The point is that each one is a bug that actually shipped here:
a slide-local class restyling its neighbor, a lifted slide arriving without its
style block, a page number left behind by a renumber.

    python3 tools/test_cssaudit.py
"""
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cssaudit  # noqa: E402

HEAD = '<!doctype html><html><head><title>T</title></head><body><div class="deck">'
TAIL = "</div></body></html>"


class FakeDeck:
    def __init__(self, d):
        self.dir = pathlib.Path(d)
        self.html = self.dir / "deck.html"
        self.rel = "fixture"

    @property
    def config(self):
        return {}


def run(body, css=""):
    with tempfile.TemporaryDirectory() as d:
        deck = FakeDeck(d)
        deck.html.write_text(HEAD + body + TAIL)
        if css:
            (deck.dir / "slides.css").write_text(css)
        return cssaudit.audit_deck(deck)


def slide(name, page=None, cls="", style="", inner="", nofoot=False):
    attrs = f' data-name="{name}"'
    if page is not None:
        attrs += f' data-page="{page}"'
    if nofoot:
        attrs += " data-nofoot"
    st = f"<style>{style}</style>" if style else ""
    return f'<section class="slide {cls}"{attrs}>{st}{inner}</section>'


CASES = []


def case(label, kind, want, body, css=""):
    CASES.append((label, kind, want, body, css))


# --- the three bugs this module exists for ---------------------------------
case("a lifted slide arrives without its style block", "unstyled", True,
     slide("01-a", 1, inner='<div class="lifted">x</div>'))

case("a slide-local layout class is used by two slides", "collide", True,
     slide("01-a", 1, style=".card{position:absolute;top:10px}",
           inner='<div class="card">a</div>')
     + slide("02-b", 2, inner='<div class="card">b</div>'))

case("twin slides may share a slide-local class", "collide", False,
     slide("01-a", 1, style=".card{position:absolute;top:10px}",
           inner='<div class="card">a</div>')
     + slide("01-a-dark", 2, inner='<div class="card">a</div>'))

case("a slide-local anchor shadows one in slides.css", "shadow", True,
     slide("01-a", 1, style=".body{position:absolute;top:99px}",
           inner='<div class="body">a</div>'),
     css=".body{position:absolute;top:104px}")

# --- page numbering --------------------------------------------------------
case("page numbers in order", "pageno", False,
     slide("00-cover", None, nofoot=True) + slide("01-a", 1) + slide("02-b", 2))

case("a renumber left a page number behind", "pageno", True,
     slide("00-cover", None, nofoot=True) + slide("01-a", 1) + slide("02-b", 3))

case("a slide prints no page number at all", "pageno", True,
     slide("01-a", 1) + slide("02-b", None))

case("appendix pages print their own appendix number", "pageno", False,
     slide("01-a", 1) + slide("40-div-appendix", 40, nofoot=True)
     + slide("41-motif", 41) + slide("42-motif", 42))

case("an appendix page still numbered from the main line", "pageno", True,
     slide("01-a", 1) + slide("40-div-appendix", 40, nofoot=True)
     + slide("41-motif", 2))

# --- length ----------------------------------------------------------------
case("a main line over the no-contract rule of thumb", "length", True,
     "".join(slide(f"{i:02d}-s", i) for i in range(1, 18)))


def main():
    bad = 0
    for label, kind, want, body, css in CASES:
        got = any(k == kind for _, k, _ in run(body, css))
        # `length` always reports; the fixture asserts severity instead.
        if kind == "length":
            got = any(k == kind and s != "INFO" for s, k, _ in run(body, css))
        ok = got == want
        bad += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {kind:9} {'fires' if want else 'quiet':5} {label}")
    print(f"\n{len(CASES)} structure cases")
    print("  all pass" if not bad else f"  {bad} failing")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
