"""Structural edits to a deck.html, as verbs instead of throwaway regex.

The dominant editing mechanism in this repo was an inline Python script piped
through Bash: 1,183 of them in one week, 686 of which opened a deck file for
writing, against 460 tracked Edit calls. Six shapes accounted for almost all of
them, and every one is a verb here.

The risk is not hypothetical. A DOTALL delete regex started its match at a
`<style>` block many slides earlier and removed a deck's head stylesheet and 46
slides in one call. The lesson was written down as a paragraph of advice, so the
exposure never actually changed. A verb cannot make that mistake.

Everything here is text-in, text-out over `deck.html`. Nothing renders, nothing
launches a browser, and every function that writes takes the same route: read,
transform, `audit` still parses it, write.
"""
import re

import deckparse

SECTION_OPEN = r'<section[^>]*\bclass="[^"]*\bslide\b[^"]*"[^>]*>'


def _open_tags(text):
    """[(match, name)] for every slide's opening tag, in document order."""
    out = []
    for m in re.finditer(SECTION_OPEN, text):
        n = re.search(r'data-name="([^"]*)"', m.group(0))
        out.append((m, n.group(1) if n else ""))
    return out


def bounds(text, name):
    """(start, end) of one slide, style block included when it owns one.

    This is the algorithm SKILL.md documents in prose, and the whole reason it
    is documented is the bug it prevents. Anchor on `data-name`, end at the
    first `</section>` after it, and only step back to a `<style>` block when no
    `</section>` sits between the two. Never write a pattern with an optional
    `<style>` group in front of the section under DOTALL.
    """
    m = re.search(r'<section[^>]*data-name="%s"' % re.escape(name), text)
    if not m:
        raise KeyError(name)
    close = text.index("</section>", m.start())
    end = close + len("</section>")
    start = m.start()
    st = text.rfind("<style", 0, start)
    if st != -1 and "</section>" not in text[st:start]:
        start = st
    # Keep the blank line that separated this slide from the one above it with
    # the slide, so removing one does not weld its neighbors together.
    while start > 0 and text[start - 1] in " \t":
        start -= 1
    if start > 0 and text[start - 1] == "\n":
        start -= 1
    return start, end


# ------------------------------------------------------------------- find ----

def find(deck, needle):
    """Slides whose visible text contains `needle`, case-insensitively.

    Eighty-eight of 195 corrective turns in one week identified a slide by
    quoting a line of its copy, because that is what is visible on a rendered
    PDF and `data-name` is not. Each one cost a grep and sometimes a wrong
    guess.
    """
    want = re.sub(r"\s+", " ", needle).strip().lower()
    hits = []
    for s in deckparse.slides(deck):
        hay = s.text.lower()
        if want in hay:
            i = hay.index(want)
            hits.append((s, s.text[max(0, i - 30):i + len(want) + 30]))
    return hits


# ------------------------------------------------------------------ words ----

def words(deck):
    """[(slide, prose, exhibit)] per slide.

    Prose is what you would say out loud: the headline, paragraphs, the
    standfirst, the takeaway. Exhibit is what you would point at: chip labels,
    table cells, axis labels. They have different budgets and flattening the
    page into one number loses the distinction that matters.
    """
    out = []
    for s in deckparse.slides(deck):
        stripped = re.sub(r"<(script|style|svg|pre|code)[^>]*>.*?</\1>", " ",
                          s.raw, flags=re.S | re.I)
        total = len(deckparse.clean(stripped).split())
        prose = len(s.headline.split()) + sum(len(p.split()) for p in s.prose)
        out.append((s, prose, max(0, total - prose)))
    return out


# --------------------------------------------------------------- renumber ----

def renumber(text, start=0, appendix_at=40):
    """Rewrite `data-name` and `data-page` so both run in document order.

    The main line numbers contiguously from `start`. The appendix restarts at
    `appendix_at`, which is the convention that lets a slide be demoted without
    renumbering the whole file. `data-nofoot` slides keep their name but never
    get a page number, since nothing is printed on them.

    Returns (new_text, [(old_name, new_name)]).
    """
    tags = _open_tags(text)
    div = next((i for i, (_, n) in enumerate(tags)
                if re.match(r"^\d+-div-appendix$", n)), len(tags))

    # Variants of one page are one page: they share its number, they keep their
    # own suffix, and only the first of a run advances the counter. Without
    # this, `vary` and `renumber` fight and the second one wins.
    stems, seen = [], {}
    for m, name in tags:
        v = re.search(r'data-variant="([^"]*)"', m.group(0))
        stems.append(re.sub(r"[-_]" + re.escape(v.group(1)) + r"$", "", name) if v else name)
    slot, nxt = [], -1
    for i, s in enumerate(stems):
        if s not in seen:
            nxt += 1
            seen[s] = nxt
        slot.append(seen[s])

    renames, page, edits, last = [], 1, [], None
    for i, (m, old) in enumerate(tags):
        j = slot[i]
        n = (start + j) if i < div else (appendix_at + j - slot[div] if div < len(slot) else 0)
        v = re.search(r'data-variant="([^"]*)"', m.group(0))
        stem = re.sub(r"^\d+-", "", stems[i])
        new = f"{n:02d}-{stem}" if stem else f"{n:02d}"
        if v:
            new += f"-{v.group(1)}"
        tag = m.group(0)
        fixed = re.sub(r'data-name="[^"]*"', f'data-name="{new}"', tag)
        # A `data-nofoot` slide prints nothing, so it is not in the reader's
        # count and its `data-page` is left exactly as the author wrote it.
        # Deleting the attribute would be a change nobody asked for.
        if "data-nofoot" not in tag:
            # In the appendix the printed number follows the appendix numbering
            # rather than continuing the main line's count, which is the whole
            # point of restarting at `appendix_at`: a page labeled 41 tells the
            # reader it is an appendix page. Continuing to 19 threw that away,
            # and every deck in the repo already prints it the first way.
            shown = page if i < div else n
            if stems[i] == last:                # a sibling cut of the same page
                shown = shown - 1 if i < div else shown
            if 'data-page="' in fixed:
                fixed = re.sub(r'data-page="[^"]*"', f'data-page="{shown}"', fixed)
            else:
                fixed = fixed[:-1] + f' data-page="{shown}">'
            if stems[i] != last:
                page += 1
        last = stems[i]
        edits.append((m.start(), m.end(), fixed))
        if new != old:
            renames.append((old, new))

    for s, e, fixed in reversed(edits):          # right to left, offsets hold
        text = text[:s] + fixed + text[e:]
    return text, renames


# --------------------------------------------------------------------- rm ----

def rm(text, name):
    """Remove one slide and the style block it owns. Returns the new text."""
    s, e = bounds(text, name)
    return text[:s] + text[e:]


# ------------------------------------------------------------------- move ----

def move(text, name, before=None, after=None):
    """Lift a slide with its style block and reinsert it. Returns the new text.

    `rm` plus reinsert, so the same anchoring rules apply and the same bug stays
    impossible.
    """
    if bool(before) == bool(after):
        raise ValueError("move needs exactly one of before= or after=")
    s, e = bounds(text, name)
    block = text[s:e]
    rest = text[:s] + text[e:]

    anchor = before or after
    a_s, a_e = bounds(rest, anchor)
    at = a_s if before else a_e
    return rest[:at] + block + rest[at:]


# ---------------------------------------------------------------- refs -------

PAGE_REF = re.compile(r"\bp\.?\s?(\d{1,2})\b")


def page_refs(deck):
    """[(slide, page, resolved_slide_or_None, surrounding_text)] for every `p7`
    style cross-reference in the copy.

    Agenda pages print these in their copy and 125 renumber scripts ran in one
    week. Nothing verified them afterward. They happen to be intact today.

    The surrounding text comes back with the hit because the second half of the
    check needs it: an agenda row names a section as well as a page, and a
    number that still resolves can still be pointing into the wrong section.
    """
    items = deckparse.slides(deck)
    by_page = {}
    for s in items:
        if s.page:
            by_page.setdefault(str(int(s.page)) if s.page.isdigit() else s.page, s)
    out = []
    for s in items:
        text = s.text
        own = str(int(s.page)) if s.page.isdigit() else None
        for m in PAGE_REF.finditer(text):
            n = str(int(m.group(1)))
            # Every slide prints its own number in the chrome, and flattening
            # the page puts that badge in the same string as the copy. A slide
            # is not a cross-reference to itself.
            if n == own:
                continue
            # An agenda row reads "p5 Sitting with the business", so the label
            # that belongs to the reference is the text after it. Reaching
            # backwards picks up the section rail, which names every section in
            # the deck and matched all of them.
            near = text[m.end():m.end() + 70]
            out.append((s, n, by_page.get(n), near))
    return out


# ------------------------------------------------------------------ vary ----

def _scope_style(block: str, name: str) -> str:
    """Scope a per-slide <style> block to one slide by data-name.

    A cloned variant carries the same classes as the slide it came from, so its
    own block has to be narrowed or the two fight. Prefixing each selector with
    `section[data-name="..."]` is what a person does by hand: the original's
    rules still reach the clone, which is the "start identical" half, and the
    clone's own rules win on specificity, which is the "change one thing" half.
    """
    def one(m):
        sel, body = m.group(1), m.group(2)
        if sel.strip().startswith("@"):
            return m.group(0)
        parts = [f'section[data-name="{name}"] {s.strip()}'
                 for s in sel.split(",") if s.strip()]
        return ",".join(parts) + "{" + body + "}"
    return re.sub(r"([^{}]+)\{([^{}]*)\}", one, block)


def vary(text, name, letters):
    """Clone a slide into variants, returning (new_text, [new names]).

    The source becomes the first variant and keeps its markup untouched. Each
    clone gets its own data-name, its data-variant, and its style block scoped
    to itself.
    """
    s, e = bounds(text, name)
    block = text[s:e]
    open_tag = block[:block.index(">") + 1]
    stem = re.sub(r"[-_][a-z]$", "", name)

    made, out = [], []
    for i, letter in enumerate(letters):
        new_name = f"{stem}-{letter}"
        tag = open_tag
        tag = re.sub(r'data-name="[^"]*"', f'data-name="{new_name}"', tag)
        if "data-variant=" in tag:
            tag = re.sub(r'data-variant="[^"]*"', f'data-variant="{letter}"', tag)
        else:
            tag = tag[:-1] + f' data-variant="{letter}"' + \
                (f' data-variant-label="option {letter.upper()}"' if i else "") + ">"
        body = tag + block[len(open_tag):]
        if i:                                   # the first keeps its markup as written
            body = re.sub(r"(<style[^>]*>)(.*?)(</style>)",
                          lambda m: m.group(1) + _scope_style(m.group(2), new_name) + m.group(3),
                          body, flags=re.S)
        made.append(body)
        out.append(new_name)
    return text[:s] + "\n".join(made) + text[e:], out
