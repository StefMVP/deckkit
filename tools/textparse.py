"""
Turn a document into the same shape a deck is, so the writing rules can read it.

`profilelint` and the language half of `contentlint` never needed slides. They
need a list of things with `.name`, `.headline`, `.text`, `.body`, `.prose` and
`.role`, and `deckparse` happens to be what produces those from a deck.html.
This produces them from a memo, a README, a PR description or a plain note.

A block is a heading and the prose under it. Blocks are named `L<line>` so a
finding locates itself in the source without any rule having to change.

The deck-only rules -- roles, archetypes, length budgets, covers, footers,
confidentiality -- are not reachable from here and are not meant to be.
"""
import html as htmlmod
import re

FENCE = re.compile(r"^(```|~~~)")
QUOTE = re.compile(r"^\s{0,3}>")


class Block:
    """One heading and the prose under it, quacking like a deckparse.Slide."""

    def __init__(self, line: int, heading: str, paras: list, raw: str):
        self.line = line
        self.name = f"L{line}"
        self.headline = heading
        self._paras = paras
        self.raw = raw
        self.role = ""
        self.nofoot = False
        self.attrs = {}

    @property
    def prose(self) -> list:
        return list(self._paras)

    @property
    def body(self) -> str:
        return " ".join(self._paras)

    @property
    def text(self) -> str:
        return " ".join(x for x in [self.headline] + self._paras if x)

    def __repr__(self):
        return f"<Block {self.name} {self.headline[:32]!r}>"


def _strip_md(s: str) -> str:
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", s)          # images carry no prose
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)       # links keep their text
    s = re.sub(r"`[^`]*`", " code ", s)
    s = re.sub(r"[*_]{1,3}([^*_]+)[*_]{1,3}", r"\1", s)
    s = re.sub(r"^\s{0,3}>\s?", "", s)
    s = re.sub(r"^\s*[-*+]\s+", "", s)
    s = re.sub(r"^\s*\d+[.)]\s+", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _strip_html(s: str) -> str:
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", htmlmod.unescape(s)).strip()


def blocks(text: str, kind: str = "md") -> list:
    """Every heading-and-prose block, in document order.

    Fenced code, inline code, tables, block quotes and front matter are dropped
    rather than linted: a sentence-length rule reading a table row reports a
    40-word sentence on a document whose longest real sentence is eighteen,
    which is the same reason `deckparse.prose` exists.

    Inline code collapses to the token `code` rather than vanishing, so the
    sentence it sits in keeps its subject. A quoted span is somebody else's
    prose and the author cannot fix it, which is the whole argument for the
    exemption: a rule that fires on the example it is quoted beside teaches the
    reader to ignore it. This file is the only place that decision is made, so
    every rule inherits it without knowing it exists.
    """
    if kind == "html":
        text = _strip_html(text)
        return [Block(1, "", [p for p in re.split(r"(?<=[.!?])\s{2,}", text) if p], text)]

    lines = text.splitlines()
    out, heading, hline, paras, buf, fenced = [], "", 1, [], [], False
    if lines and lines[0].strip() == "---":                # YAML front matter
        end = next((i for i, l in enumerate(lines[1:], 1) if l.strip() == "---"), 0)
        lines = lines[end + 1:] if end else lines

    def flush_para():
        if buf:
            s = _strip_md(" ".join(buf))
            if s:
                paras.append(s)
            buf.clear()

    def flush_block(nxt_heading, nxt_line):
        nonlocal heading, hline, paras
        flush_para()
        if heading or paras:
            out.append(Block(hline, heading, paras, ""))
        heading, hline, paras = nxt_heading, nxt_line, []

    for i, raw in enumerate(lines, 1):
        if FENCE.match(raw.strip()):
            fenced = not fenced
            flush_para()
            continue
        if fenced:
            continue
        line = raw.rstrip()
        if line.lstrip().startswith("|") or re.match(r"^\s*[-=|: ]{4,}\s*$", line):
            flush_para()
            continue                                       # a table row is not a sentence
        if QUOTE.match(line):
            flush_para()
            continue                                       # a quote is not the author
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            flush_block(_strip_md(m.group(2)), i)
            continue
        if not line.strip():
            flush_para()
            continue
        buf.append(line)
    flush_block("", 0)
    return out


def read(path) -> tuple:
    """(blocks, kind) for a path, choosing the parser from the suffix."""
    import pathlib
    p = pathlib.Path(path)
    text = p.read_text()
    kind = {"html": "html", "htm": "html"}.get(p.suffix.lower().lstrip("."), "md")
    return blocks(text, kind), kind
