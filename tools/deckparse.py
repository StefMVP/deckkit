"""
Pull slides, headlines and visible text out of a deck.html without a browser.

Regex over HTML is usually a bad idea. It is the right call here because the
decks in this repo are hand-written to one narrow shape (`<section class="slide"
data-name="...">`, one `<h1>` per slide), the CLI already parses them this way
for `names` and `audit`, and the alternative is making every static command pay
for a Chromium launch.

Anything that needs real geometry belongs in check_layout.py, which does use the
browser.
"""
import html as htmlmod
import re

SECTION = re.compile(r'<section[^>]*\bclass="[^"]*\bslide\b[^"]*"[^>]*>.*?</section>', re.S)
ATTR = re.compile(r'(data-[\w-]+)="([^"]*)"')

# Elements that hold running prose rather than fragments. `<p>` plus the two
# class conventions every deck in this repo shares: `.sub` for the standfirst
# under the headline, `.foot` for the takeaway pill.
PROSE = re.compile(
    r'<p[\s>].*?</p>'
    r'|<[a-z]+[^>]*\bclass="[^"]*\b(?:sub|foot|lede|note)\b[^"]*"[^>]*>.*?</[a-z]+>',
    re.S | re.I)


def clean(fragment: str) -> str:
    """Visible text of an HTML fragment, whitespace collapsed.

    Tags become a space rather than nothing, so `machine<br>that builds` reads as
    two words. Without that every <br> silently welds two words together and the
    word-count rules undercount.
    """
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", fragment, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", htmlmod.unescape(s)).strip()
    # Tags becoming a space is right for word counts and wrong at punctuation:
    # a period inside its own span came out as "use case ." on 46 units, which
    # reads as broken text everywhere the extracted line is shown to a person.
    # Word counts are unaffected, since this only removes space next to marks.
    return re.sub(r"\s+([.,;:!?%)\]])", r"\1", s)


class Slide:
    def __init__(self, raw: str):
        self.raw = raw
        open_tag = raw[:raw.index(">") + 1]
        self.attrs = dict(ATTR.findall(open_tag))
        self.name = self.attrs.get("data-name", "")
        self.page = self.attrs.get("data-page", "")
        self.section = self.attrs.get("data-section", "")
        self.role = self.attrs.get("data-role", "")
        self.nofoot = "data-nofoot" in open_tag

    @property
    def headline(self) -> str:
        m = re.search(r"<h1[^>]*>(.*?)</h1>", self.raw, re.S)
        return clean(m.group(1)) if m else ""

    @property
    def text(self) -> str:
        """Everything visible on the slide, headline included."""
        return clean(self.raw)

    @property
    def body(self) -> str:
        """Visible text with the headline removed, for rules that must not count
        the title twice."""
        return clean(re.sub(r"<h1[^>]*>.*?</h1>", " ", self.raw, flags=re.S))

    @property
    def prose(self) -> list:
        """Just the running prose: paragraphs, the standfirst, the footer
        takeaway.

        Anything that measures sentences has to use this rather than `body`.
        Flattening a whole slide turns a diagram's labels into one enormous
        run-on ("Raw intent Delivery-ready 01 Strategy The objective...") and a
        sentence-length rule reading that reports a 221-word sentence on a slide
        whose longest real sentence is fourteen. Table cells, chips, card
        headings and axis labels are fragments by design.
        """
        out = []
        for m in PROSE.finditer(self.raw):
            text = clean(m.group(0))
            if text:
                out.append(text)
        return out

    def __repr__(self):
        return f"<Slide {self.name} {self.role or '-'}>"


def slides(deck) -> list:
    """Every slide in document order. `deck` is a Deck or a path to deck.html."""
    path = getattr(deck, "html", deck)
    return [Slide(m.group(0)) for m in SECTION.finditer(path.read_text())]


def main_line(items: list) -> list:
    """Slides before the appendix divider. Everything after it is the appendix,
    which is allowed to be enormous and is held to different rules."""
    for i, s in enumerate(items):
        if re.match(r"^\d+-div-appendix$", s.name):
            return items[:i]
    return items


def appendix(items: list) -> list:
    for i, s in enumerate(items):
        if re.match(r"^\d+-div-appendix$", s.name):
            return items[i:]
    return []
