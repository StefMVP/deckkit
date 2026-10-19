"""Did the rewrite keep everything that was not prose.

We run `humanizer` in file mode over `deck.html`. It is a prose tool that does
not know HTML, and the only guard on it was the instruction to re-run `check`
afterward, which catches a broken layout and not a lost number, a dropped chip or
a reintroduced em dash inside an attribute.

So: snapshot the countable things before, compare after. Tags, attributes,
numbers, URLs, file paths and slide names. This makes no judgment about the copy.
It answers one question, deterministically: is anything that was not prose
different now.

    ./slides preserve <deck> --snapshot     # before the rewrite
    ./slides preserve <deck>                # after it

Findings come back P0, P1, P2, worst first, because an undifferentiated list is
one of the reasons the pass did not get applied.
"""
import collections
import json
import pathlib
import re

CACHE = pathlib.Path.home() / ".cache" / "slides-cli" / "preserve"

TAG = re.compile(r"<\s*(/?)([a-zA-Z][\w:-]*)")
ATTR = re.compile(r'\b([a-zA-Z-]+)="([^"]*)"')
# A number a reader would treat as a fact. Not a CSS length, not a hex color.
NUMBER = re.compile(r"(?<![\w#.-])(\d[\d,]*(?:\.\d+)?)\s*(%|x|k|m|b|bn)?(?![\w%.-])", re.I)
URL = re.compile(r"https?://[^\s\"'<>)]+")
PATH = re.compile(r"(?:img|renders|assets)/[\w./-]+")

# Things that must never be in a deck, checked on the way out because a prose
# tool can reintroduce them while fixing something else.
BANNED = {"em dash": "—"}


def _strip_style(html):
    return re.sub(r"<(style|script)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)


def fingerprint(html: str) -> dict:
    body = _strip_style(html)
    return {
        "tags": dict(collections.Counter(f"{s}{n.lower()}" for s, n in TAG.findall(body))),
        "attrs": dict(collections.Counter(
            f"{k}={v}" for k, v in ATTR.findall(body)
            if k.startswith("data-") or k in ("src", "href", "id"))),
        "numbers": dict(collections.Counter(
            (m.group(1) + (m.group(2) or "")).lower() for m in NUMBER.finditer(body))),
        "urls": dict(collections.Counter(URL.findall(body))),
        "paths": dict(collections.Counter(PATH.findall(body))),
        "slides": re.findall(r'data-name="([^"]+)"', body),
        "banned": {name: body.count(ch) for name, ch in BANNED.items()},
    }


def snap_path(deck) -> pathlib.Path:
    return CACHE / (deck.rel.replace("/", "__") + ".json")


def snapshot(deck) -> pathlib.Path:
    p = snap_path(deck)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(fingerprint(deck.html.read_text()), indent=2))
    return p


def _diff(before: dict, after: dict, key: str):
    """[(item, before_count, after_count)] for anything that changed."""
    b, a = before.get(key, {}), after.get(key, {})
    out = []
    for item in sorted(set(b) | set(a)):
        if b.get(item, 0) != a.get(item, 0):
            out.append((item, b.get(item, 0), a.get(item, 0)))
    return out


def compare(before: dict, after: dict) -> list:
    """[(severity, kind, message)] worst first.

    P0  a credibility killer: a number changed, a slide vanished, a link broke,
        or something banned came back. Fix before anything else.
    P1  structure moved: tags or data attributes are not what they were.
    P2  worth a look and possibly correct.
    """
    out = []

    for name, n in after.get("banned", {}).items():
        was = before.get("banned", {}).get(name, 0)
        if n > was:
            out.append(("P0", "banned",
                        f"{n - was} {name}(s) appeared that were not there before. "
                        "The rewrite reintroduced something the linter bans."))

    lost = set(before.get("slides", [])) - set(after.get("slides", []))
    gained = set(after.get("slides", [])) - set(before.get("slides", []))
    if lost:
        out.append(("P0", "slides", f"slide(s) gone: {', '.join(sorted(lost))}"))
    if gained:
        out.append(("P1", "slides", f"slide(s) appeared: {', '.join(sorted(gained))}"))

    for item, b, a in _diff(before, after, "numbers"):
        sev = "P0" if b and not a else ("P0" if a and not b else "P1")
        what = ("gone" if not a else "new" if not b else f"{b} -> {a} times")
        out.append((sev, "number", f"{item!r} is {what}. A number the reader treats "
                                   "as a fact must survive a rewrite unchanged."))

    for key, label in (("urls", "url"), ("paths", "asset path")):
        for item, b, a in _diff(before, after, key):
            out.append(("P0", label, f"{item} {'gone' if not a else 'new' if not b else 'changed'}"))

    for item, b, a in _diff(before, after, "attrs"):
        out.append(("P1", "attribute", f"{item} {'gone' if not a else 'new' if not b else f'{b} -> {a}'}"))

    for item, b, a in _diff(before, after, "tags"):
        out.append(("P2", "tag", f"<{item}> {b} -> {a}"))

    rank = {"P0": 0, "P1": 1, "P2": 2}
    return sorted(out, key=lambda f: rank[f[0]])
