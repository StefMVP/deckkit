#!/usr/bin/env python3
"""
slides - one CLI for every HTML deck in this repo.

A deck is any directory containing a `deck.html` whose slides are
`<section class="slide" data-name="...">` elements on a 1280x720 canvas.

    slides list [deck]              deck names; a fragment adds slide and PDF counts

Set SLIDES_DECK to a deck fragment and every command refuses to touch any other
deck. More than one agent works in this repo at a time.
    slides names <deck>             slide order: data-name, page, section
    slides render <deck> [names]    PNGs into <deck>/renders (all slides, or just those named)
    slides pdf <deck>               PDF next to deck.html, slides ordered by data-name
    slides pptx <deck>              PowerPoint: exact graphics, real editable text
    slides watch <deck>             one browser, held open, re-rendering on save
    slides build <deck>             render + pdf
    slides open <deck>              file:// URL for the browser
    slides audit <deck>             structure only, no browser: css collisions, dropped
                                    style blocks, dead rules, main-line length
    slides storyboard <deck>        the plan for a deck, at <deck>/storyboard.html:
                                    --new scaffolds it, --open opens it, --shot renders it
    slides doctor                   check the headless-Chromium toolchain, report fixes

Chromium's shared libraries are resolved automatically (see resolve_chrome).
No environment variables to export by hand.
"""
import argparse
import glob
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import contract  # noqa: E402  (same directory, not a package)
import cssaudit  # noqa: E402
import deckparse  # noqa: E402
import contentlint  # noqa: E402
import edit  # noqa: E402
import secondpass  # noqa: E402
import preserve  # noqa: E402
import library  # noqa: E402
import profiles  # noqa: E402
import standards  # noqa: E402
import storyline  # noqa: E402
import variants  # noqa: E402
import production  # noqa: E402

import paths  # noqa: E402

# Two roots since the tooling and the decks became separate repos: KIT is this
# repo, ROOT is the deck workspace. See tools/paths.py.
KIT = paths.KIT
ROOT = paths.DECKS
CACHE = pathlib.Path.home() / ".cache" / "slides-cli"
ENV_CACHE = CACHE / "chrome-env.json"

# Directories that have historically held the Chromium runtime libs this box is
# missing from /usr/lib. Scanned in order; the first hit for a soname wins.
# $SLIDES_LIB_DIRS is checked first, colon separated, for a machine that keeps
# them somewhere else.
LIB_SOURCES = [
    pathlib.Path(p) for p in os.environ.get("SLIDES_LIB_DIRS", "").split(":") if p
] + [
    pathlib.Path.home() / ".cache" / "slides-libs" / "usr" / "lib" / "x86_64-linux-gnu",
    pathlib.Path.home() / ".cache" / "slides-pdf-libs" / "usr" / "lib" / "x86_64-linux-gnu",
]
FIREFOX_BUNDLES = sorted(
    pathlib.Path(p) for p in glob.glob(str(pathlib.Path.home() / ".cache/ms-playwright/firefox-*/firefox"))
)

CHROME_ARGS = ["--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"]

# Import name, pip name, and what stops working without it. Kept next to
# requirements.txt so `doctor` and the manifest cannot drift apart: a package
# added to one and not the other shows up as a MISS or an unlisted import.
DEPS = [
    ("playwright", "playwright", "render, pdf, check, pptx, storyboard --shot"),
    ("pptx", "python-pptx", "pptx"),
    ("fontTools", "fonttools", "pptx font embedding"),
    ("brotli", "brotli", "reading the woff2 faces in fonts.css"),
    ("PIL", "pillow", "check geometry, pptx-test image diff"),
    ("pypdf", "pypdf", "the cut-down `exports` in deck.json"),
    ("pymupdf", "pymupdf", "pptx-test only"),
]


# ----------------------------------------------------------------- decks ----
class Deck:
    def __init__(self, html: pathlib.Path):
        self.html = html
        self.dir = html.parent
        self.rel = paths.disp(self.dir)
        self.renders = self.dir / "renders"

    @property
    def config(self) -> dict:
        cfg = self.dir / "deck.json"
        return json.loads(cfg.read_text()) if cfg.exists() else {}

    @property
    def pdf(self) -> pathlib.Path:
        """Output PDF: deck.json `pdf` key, else the PDF already sitting beside
        deck.html, else a slug of the <title>."""
        named = self.config.get("pdf")
        if named:
            return self.dir / named
        existing = sorted(self.dir.glob("*.pdf"))
        if len(existing) == 1:
            return existing[0]
        m = re.search(r"<title>(.*?)</title>", self.html.read_text(), re.S)
        title = re.sub(r"[^A-Za-z0-9]+", "-", m.group(1) if m else self.dir.name).strip("-")
        return self.dir / f"{title}.pdf"

    def slide_names(self) -> list:
        """data-name of every slide, in document order, without launching a browser."""
        html = self.html.read_text()
        return re.findall(r'<section[^>]*class="[^"]*\bslide\b[^"]*"[^>]*data-name="([^"]+)"', html)

    def __str__(self):
        return self.rel


def find_decks() -> list:
    seen, decks = set(), []
    # The workspace holds the decks. The pattern deck ships with the tooling,
    # because it is the drawn reference for the eight motifs and belongs to
    # whoever has the CLI, not to whoever has these clients.
    found = sorted(ROOT.glob("**/deck.html")) + sorted(KIT.glob("system/**/deck.html"))
    for path in found:
        if any(part in {".git", ".deckkit", "node_modules", "reference"} for part in path.parts):
            continue
        # system/starter is a template full of __TOKEN__ placeholders, not a deck.
        # system/patterns is a real deck and stays in the list.
        if path.parent == KIT / "system" / "starter":
            continue
        if path.parent in seen:
            continue
        seen.add(path.parent)
        decks.append(Deck(path))
    return decks


def cwd_deck(decks) -> "Deck | None":
    cwd = pathlib.Path.cwd().resolve()
    inside = [d for d in decks if d.dir == cwd or d.dir in cwd.parents]
    return max(inside, key=lambda d: len(d.rel)) if inside else None


def split_deck_and_slides(args):
    """`slides render 07 01-glance` and, from inside a deck folder,
    `slides render 01-glance` both work: a leading argument that is a slide name
    rather than a deck fragment is handed back to the slide list."""
    here = cwd_deck(find_decks())
    if args.deck and here and args.deck in here.slide_names():
        args.only = [args.deck] + list(args.only or [])
        args.deck = None
    return args


def scope() -> str:
    """The deck this process is allowed to touch, from $SLIDES_DECK.

    More than one agent works in this repo at a time. Set SLIDES_DECK to a deck
    fragment and every command in this process refuses to resolve anything else,
    so a wrong fragment or a fat-fingered command cannot render over, rebuild or
    reindex somebody else's deck. It is an environment variable rather than a
    file on purpose: a file would be shared between concurrent agents, which is
    exactly the thing being guarded against.
    """
    return os.environ.get("SLIDES_DECK", "").strip()


def enforce_scope(d: Deck) -> Deck:
    s = scope()
    if s and s.lower() not in d.rel.lower():
        die(f"SLIDES_DECK is {s!r}, so this process may only touch that deck.\n"
            f"  refusing to act on {d.rel}\n"
            "  another agent may be working in it. Unset SLIDES_DECK to override.")
    return d


def resolve_deck(arg) -> Deck:
    decks = find_decks()
    if not decks:
        die("no deck.html found under " + str(ROOT))
    if arg:
        hits = [d for d in decks if arg.lower() in d.rel.lower()]
        if len(hits) == 1:
            return enforce_scope(hits[0])
        if not hits:
            die(f"no deck matches {arg!r}. Known decks:\n  " + "\n  ".join(d.rel for d in decks))
        die(f"{arg!r} matches several decks:\n  " + "\n  ".join(d.rel for d in hits))
    if scope():
        return resolve_deck(scope())
    here = cwd_deck(decks)
    if here:
        return enforce_scope(here)
    if len(decks) == 1:
        return enforce_scope(decks[0])
    die("which deck? pass a name fragment. Known decks:\n  " + "\n  ".join(d.rel for d in decks))


# ---------------------------------------------------------------- chrome ----
def chrome_candidates() -> list:
    # Playwright's own override first: a container or CI image installs the browser
    # under $PLAYWRIGHT_BROWSERS_PATH, where no home directory is involved.
    roots = [r for r in (os.environ.get("PLAYWRIGHT_BROWSERS_PATH", ""), "~/.cache/ms-playwright") if r]
    pats = [
        f"{root}/{leaf}"
        for root in roots
        for leaf in ("chromium-*/chrome-linux64/chrome", "chromium-*/chrome-linux/chrome", "chromium_headless_shell-*/chrome-linux64/headless_shell")
    ]
    found = []
    for pat in pats:
        found += sorted(glob.glob(os.path.expanduser(pat)), reverse=True)
    found += [p for p in ("/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser") if os.path.exists(p)]
    return found


def missing_libs(binary: str, ld_path: str) -> list:
    env = {**os.environ, "LD_LIBRARY_PATH": ld_path} if ld_path else dict(os.environ)
    out = subprocess.run(["ldd", binary], capture_output=True, text=True, env=env).stdout
    return [line.split("=>")[0].strip() for line in out.splitlines() if "not found" in line]


def lib_dirs_for(sonames: list) -> list:
    """Find directories holding the given sonames, searching the known caches
    plus the NSS/NSPR libs that Playwright's Firefox bundle ships with."""
    dirs = []
    for soname in sonames:
        for src in LIB_SOURCES + FIREFOX_BUNDLES:
            if src.is_dir() and (src / soname).exists() and str(src) not in dirs:
                dirs.append(str(src))
                break
    return dirs


def resolve_chrome(verbose=False) -> tuple:
    """Return (binary, LD_LIBRARY_PATH). Cached, and revalidated on every run
    because a system upgrade can pull libraries out from under us."""
    if ENV_CACHE.exists():
        try:
            c = json.loads(ENV_CACHE.read_text())
            if os.path.exists(c["binary"]) and not missing_libs(c["binary"], c["ld_path"]):
                return c["binary"], c["ld_path"]
        except Exception:
            pass

    problems = []
    for binary in chrome_candidates():
        gaps = missing_libs(binary, "")
        if not gaps:
            return cache_chrome(binary, "")
        dirs = lib_dirs_for(gaps)
        ld_path = ":".join(dirs)
        still = missing_libs(binary, ld_path) if dirs else gaps
        if not still:
            if verbose:
                print(f"note: {os.path.basename(binary)} needs {', '.join(gaps)}; using {ld_path}")
            return cache_chrome(binary, ld_path)
        problems.append((binary, still))

    lines = ["no usable headless Chromium found.", ""]
    for binary, still in problems:
        lines.append(f"  {binary}\n      missing: {', '.join(still)}")
    lines += [
        "",
        "Fix with either:",
        "  sudo apt-get install -y libnspr4 libnss3 libasound2t64",
        "  python3 -m playwright install --with-deps chromium",
        "",
        "Or drop the .so files into ~/.cache/slides-libs/usr/lib/x86_64-linux-gnu/",
    ]
    die("\n".join(lines))


def cache_chrome(binary: str, ld_path: str) -> tuple:
    CACHE.mkdir(parents=True, exist_ok=True)
    ENV_CACHE.write_text(json.dumps({"binary": binary, "ld_path": ld_path}, indent=2))
    return binary, ld_path


def playwright(verbose=False):
    """Resolve Chromium and export its lib path BEFORE the Playwright driver
    starts: the driver hands its own environment to the browser process, so a
    later os.environ change would never reach it."""
    binary, ld_path = resolve_chrome(verbose)
    if ld_path:
        os.environ["LD_LIBRARY_PATH"] = ld_path
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        die("playwright is not installed:  pip install playwright")
    return sync_playwright, binary


def browser(p, binary):
    return p.chromium.launch(executable_path=binary, args=CHROME_ARGS,
                             env={**os.environ})


# -------------------------------------------------------------- commands ----
def cmd_list(args):
    """Deck names only, unless you name one.

    Reading every deck.html to print slide counts means reading files another
    agent may be halfway through editing, and the count it reports is then a
    half-written deck. So the detail is opt-in per deck.
    """
    decks = find_decks()
    if scope() and not args.deck:
        args.deck = scope()
    if not args.deck:
        for d in decks:
            print(d.rel)
        print(f"\n\033[2m{len(decks)} decks. `slides list <fragment>` for slide and render "
              "counts, which reads that deck.\033[0m")
        return 0

    hits = [d for d in decks if args.deck.lower() in d.rel.lower()]
    if not hits:
        die(f"no deck matches {args.deck!r}. Known decks:\n  " + "\n  ".join(d.rel for d in decks))
    for d in hits:
        enforce_scope(d)
        names = d.slide_names()
        pdf = d.pdf
        pngs = len(list(d.renders.glob("*.png"))) if d.renders.exists() else 0
        stale = " (deck.html is newer)" if pdf.exists() and pdf.stat().st_mtime < d.html.stat().st_mtime else ""
        print(f"{d.rel}")
        print(f"    {len(names)} slides · {pngs} renders · {'pdf ' + ago(pdf) + stale if pdf.exists() else 'no pdf yet'}")
    return 0


def ago(path: pathlib.Path) -> str:
    mins = (time.time() - path.stat().st_mtime) / 60
    if mins < 60:
        return f"{int(mins)}m old"
    if mins < 60 * 48:
        return f"{int(mins / 60)}h old"
    return f"{int(mins / 1440)}d old"


def cmd_names(args):
    d = resolve_deck(args.deck)
    html = d.html.read_text()
    print(f"{d.rel}  ({len(d.slide_names())} slides)")
    for m in re.finditer(r'<section[^>]*class="[^"]*\bslide\b[^"]*"[^>]*>', html):
        tag = m.group(0)
        get = lambda a: (re.search(a + r'="([^"]*)"', tag) or [None, ""])[1]
        page = get("data-page") or ("-" if "data-nofoot" in tag else "?")
        print(f"  {get('data-name'):<22} page {page:<3} {get('data-section')}")


def cmd_secondpass(args):
    """Assemble the five sweeps with this deck's content under each heading."""
    d = resolve_deck(args.deck)
    if getattr(args, "mode", "final") == "iterative":
        secondpass.iterative_report(d)
    else:
        secondpass.report(d)
    return 0


def cmd_preserve(args):
    """Did the rewrite keep every tag, number, link and slide."""
    d = resolve_deck(args.deck)
    snap = preserve.snap_path(d)
    if args.snapshot:
        preserve.snapshot(d)
        print(f"{d.rel}: snapshot taken. Run the rewrite, then `slides preserve {d.rel}`.")
        return 0
    if not snap.exists():
        die(f"no snapshot for {d.rel}.\n"
            f"  take one BEFORE the rewrite:  slides preserve {d.rel} --snapshot")
    findings = preserve.compare(json.loads(snap.read_text()),
                                preserve.fingerprint(d.html.read_text()))
    if not findings:
        print(f"{d.rel}: nothing outside the prose changed.")
        return 0
    color = {"P0": "\033[31m", "P1": "\033[33m", "P2": "\033[2m"}
    for sev, kind, msg in findings:
        print(f"  {color[sev]}{sev}\033[0m {kind:9} {msg}")
    worst = findings[0][0]
    print(f"\n{len(findings)} finding(s), worst {worst}. "
          + ("Fix the P0s before anything else." if worst == "P0"
             else "Nothing is a credibility killer."))
    return 1 if worst == "P0" else 0


def cmd_humanized(args):
    """Stamp deck.json with the hash of the deck.html humanizer last ran on.

    It forces nothing. It stops "I finished" and "I ran the register pass" from
    being indistinguishable, which is the same trick as the contract: make the
    state legible and the behavior follows.
    """
    d = resolve_deck(args.deck)
    cfg_path = d.dir / "deck.json"
    cfg = d.config
    stamped, current, _ = secondpass.humanizer_state(d)
    if args.show:
        print(f"{d.rel}: " + ("never stamped" if not stamped
                              else f"stamped {stamped}, file is now {current}"
                              if stamped != current else f"current ({current})"))
        return 0
    cfg["humanized"] = current
    cfg_path.write_text(json.dumps(cfg, indent=2) + "\n")
    print(f"{d.rel}: humanizer stamped at {current}")
    return 0


def cmd_find(args):
    """Which slide is this line on."""
    d = resolve_deck(args.deck)
    hits = edit.find(d, args.text)
    if not hits:
        print(f"nothing on {d.rel} says {args.text!r}")
        return 1
    for s, ctx in hits:
        png = d.renders / f"{s.name}.png"
        print(f"  \033[1m{s.name}\033[0m  page {s.page or '-'}  {s.section}")
        print(f"    ...{ctx.strip()}...")
        print(f"    \033[2m{png if png.exists() else '(not rendered)'}\033[0m")
    return 0


def cmd_words(args):
    """Prose and exhibit words per page, against the budgets in craft.md."""
    d = resolve_deck(args.deck)
    rows = edit.words(d)
    main = {s.name for s in deckparse.main_line([s for s, _, _ in rows])}
    prose_main = []
    print(f"\033[1m{d.rel}\033[0m")
    for s, prose, exhibit in rows:
        flag = ""
        if prose > 130:
            flag = "  \033[33m<- prose\033[0m"
        elif exhibit > 200:
            flag = "  \033[2m<- exhibit\033[0m"
        print(f"  {prose:4d} prose  {exhibit:4d} exhibit  {s.name}{flag}")
        if s.name in main:
            prose_main.append(prose)
    if prose_main:
        med = sorted(prose_main)[len(prose_main) // 2]
        print(f"\n  median prose across the main line: {med}. "
              f"{'Over' if med > 130 else 'Under'} the 130 the craft file asks for.")
    return 0


def cmd_renumber(args):
    """Put data-name and data-page back in document order."""
    d = resolve_deck(args.deck)
    text = d.html.read_text()
    new, renames = edit.renumber(text, appendix_at=args.appendix_at)
    if not renames and new == text:
        print("already in order")
        return 0
    for old, fresh in renames:
        print(f"  {old}  ->  {fresh}")
    if args.dry_run:
        print(f"\n{len(renames)} rename(s). Nothing written; drop --dry-run to apply.")
        return 0
    d.html.write_text(new)
    print(f"\n{len(renames)} rename(s) written. Renders for the old names are stale: "
          f"run `slides render {d.rel}` to prune them.")
    return 0


def cmd_rm(args):
    """Delete a slide and the style block it owns."""
    d = resolve_deck(args.deck)
    text = d.html.read_text()
    for name in args.slide:
        try:
            s, e = edit.bounds(text, name)
        except (KeyError, ValueError):
            die(f"no slide named {name!r} in {d.rel}\nrun: slides names {d.rel}")
        cut = text[s:e]
        print(f"  {name}: {len(cut)} chars"
              + (", style block included" if "<style" in cut else ""))
        text = text[:s] + text[e:]
    if args.dry_run:
        print("\nNothing written; drop --dry-run to apply.")
        return 0
    d.html.write_text(text)
    print(f"\n{len(args.slide)} slide(s) removed. Renumber and re-audit:"
          f"\n  slides renumber {d.rel} && slides audit {d.rel}")
    return 0


def cmd_move(args):
    """Move a slide, with its style block, before or after another."""
    d = resolve_deck(args.deck)
    text = d.html.read_text()
    try:
        new = edit.move(text, args.slide, before=args.before, after=args.after)
    except ValueError as e:
        die(str(e))
    except KeyError as e:
        die(f"no slide named {e.args[0]!r} in {d.rel}\nrun: slides names {d.rel}")
    if args.dry_run:
        print("would move; nothing written")
        return 0
    d.html.write_text(new)
    where = f"before {args.before}" if args.before else f"after {args.after}"
    print(f"moved {args.slide} {where}. Numbering is now out of order:"
          f"\n  slides renumber {d.rel}")
    return 0


class Session:
    """One Chromium, held open for as long as you need it.

    Starting the browser costs 2.28s on this machine and rendering a slide costs
    0.14s, so a one-slide re-render was 94% startup and `build` paid it twice.
    Every command that needs a browser now takes a Session, and the ones that
    need several passes open exactly one.
    """

    def __init__(self, verbose=False):
        self._sp, self.binary = playwright(verbose)

    def __enter__(self):
        self._ctx = self._sp()
        self._pw = self._ctx.__enter__()
        self.browser = browser(self._pw, self.binary)
        self._pages = {}
        return self

    def __exit__(self, *exc):
        try:
            self.browser.close()
        finally:
            self._ctx.__exit__(*exc)

    def page(self, url: str, scale: int = 2, viewport=None, reuse: bool = True):
        """A page on `url`. Reused across calls with the same key, and reloaded
        rather than recreated, which is what makes the watch loop cheap."""
        key = (scale, tuple(sorted((viewport or {}).items())))
        pg = self._pages.get(key) if reuse else None
        if pg is None:
            pg = self.browser.new_context(
                device_scale_factor=scale,
                viewport=viewport or {"width": 1400, "height": 760}).new_page()
            self._pages[key] = pg
            pg.goto(url)
        else:
            pg.goto(url)
            pg.reload()
        settle(pg)
        return pg


def settle(pg):
    """Wait for the things a screenshot actually depends on, not for a number.

    `goto` already waits for `load`, so images are in. What was left was fonts
    and one paint, and those were being covered by 700ms of fixed sleeps that
    turned out to be the entire cost of a watch iteration: reload is 20ms,
    fonts.ready is 3ms and the screenshot is 170ms. Waiting for the real signals
    takes the loop from 0.95s to about 0.25s. The fixed waits stay as the
    fallback for a browser that gives us neither."""
    try:
        pg.evaluate("document.fonts.ready")
        # Two frames: the first schedules the paint, the second means it landed.
        pg.evaluate("() => new Promise(r => requestAnimationFrame("
                    "() => requestAnimationFrame(r)))")
    except Exception:
        pg.wait_for_timeout(700)


def render_deck(d: Deck, sess: Session, only=None, scale=2, quiet=False) -> list:
    """PNG per slide. Returns the data-names it found, in document order."""
    only = set(only or [])
    d.renders.mkdir(exist_ok=True)
    pg = sess.page(d.html.as_uri(), scale=scale)
    current = []
    for i, s in enumerate(pg.query_selector_all(".slide")):
        name = s.get_attribute("data-name") or f"slide{i:02d}"
        current.append(name)
        if only and name not in only:
            continue
        s.screenshot(path=str(d.renders / f"{name}.png"))
        if not quiet:
            print("rendered", name)
    if not only:  # a full pass knows the whole slide list, so orphans are safe to drop
        for png in sorted(d.renders.glob("*.png")):
            if png.stem not in current:
                png.unlink()
                print("removed stale", png.name)
    return current


def pdf_deck(d: Deck, sess: Session):
    out = d.pdf
    pg = sess.page(d.html.as_uri(), scale=1, viewport={"width": 1400, "height": 900},
                   reuse=False)
    # Variants render for review and only the picked cut is a page.
    drop = variants.dropped(d)
    if drop:
        pg.evaluate("""names => names.forEach(n => {
          const el = document.querySelector('.slide[data-name="' + n + '"]');
          if (el) el.remove();
        })""", sorted(drop))
        print(f"  {len(drop)} unpicked variant(s) left out: {', '.join(sorted(drop))}")
    # deck.html keeps slides in edit order; the PDF follows data-name order
    pg.evaluate("""() => {
      const deck = document.querySelector('.deck') || document.body;
      [...document.querySelectorAll('.slide')]
        .sort((a, b) => (a.dataset.name || '').localeCompare(b.dataset.name || ''))
        .forEach(el => deck.appendChild(el));
    }""")
    pg.wait_for_timeout(300)
    pg.emulate_media(media="print")
    pg.pdf(path=str(out), prefer_css_page_size=True, print_background=True)
    pg.close()
    print(f"wrote {out}  ({out.stat().st_size / 1e6:.1f} MB, "
          f"{len(d.slide_names()) - len(drop)} pages)")
    write_exports(d, out)


def cmd_render(args):
    args = split_deck_and_slides(args)
    d = resolve_deck(args.deck)
    only = set(args.only or [])
    unknown = only - set(d.slide_names())
    if unknown:
        die(f"no such slide(s): {', '.join(sorted(unknown))}\nrun: slides names {d.rel}")
    with Session(args.verbose) as sess:
        render_deck(d, sess, only, args.scale)
    print("->", d.renders)


def cmd_pdf(args):
    d = resolve_deck(args.deck)
    with Session(args.verbose) as sess:
        pdf_deck(d, sess)


def write_exports(d, source: pathlib.Path):
    """Cut-down PDFs declared in deck.json, so a client copy never goes stale.

        "exports": [{"pdf": "Deck-Client.pdf", "slides": ["01-option-a"]}]

    Pages are pulled from the deck PDF that was just written, which is in
    data-name order, so a subset is a page selection rather than a second render.
    """
    exports = d.config.get("exports") or []
    if not exports:
        return
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        print("  skipped exports: pypdf is not installed")
        return
    order = sorted(variants.shipped(d))
    reader = PdfReader(str(source))
    for spec in exports:
        names = spec.get("slides") or []
        try:
            pages = [order.index(n) for n in names]
        except ValueError as e:
            raise SystemExit(f"export {spec.get('pdf')}: no slide named {e.args[0].split()[0]}")
        writer = PdfWriter()
        for i in pages:
            writer.add_page(reader.pages[i])
        target = d.dir / spec["pdf"]
        with open(target, "wb") as f:
            writer.write(f)
        print(f"wrote {target}  ({target.stat().st_size / 1e6:.1f} MB, "
              f"{len(pages)} page{'s' if len(pages) != 1 else ''}: {', '.join(names)})")


def cmd_audit(args):
    d = resolve_deck(args.deck)
    findings = cssaudit.audit_deck(d)
    # Content rules are opt-in: they return nothing at all unless the deck has
    # declared a contract, so decks written before any of this keep building.
    findings += contract.validate(d) if contract.has(d) else []
    findings += contentlint.check(d)
    findings += production.check(d)
    # Which standard produced these findings. Printed rather than assumed,
    # because a P-series finding is meaningless without knowing the profile that
    # asked for it.
    if contract.has(d):
        prof = profiles.for_contract(contract.get(d))
        print(f"  \033[2mprofile\033[0m   {prof.id}  ({', '.join(prof.composes)})")
    high = [f for f in findings if f[0] == "HIGH"]
    for sev, kind, msg in findings:
        color = {"HIGH": "\033[31m", "WARN": "\033[33m", "INFO": "\033[2m"}[sev]
        print(f"  {color}{sev:4}\033[0m {kind:9} {msg}")
    if not high:
        print("  no structural problems")
    return 1 if high else 0


def cmd_compose(args):
    """Regenerate an opted-in deck from its reviewed production plan."""
    d = resolve_deck(args.deck)
    if not d.config.get("production"):
        die("compose requires production.plan in deck.json")
    import compose
    try:
        compose.compose(d.dir)
    except ValueError as exc:
        die(str(exc))
    return cmd_audit(args)


def cmd_contract(args):
    """Show, validate, or scaffold the deck contract."""
    d = resolve_deck(args.deck)
    cfg_path = d.dir / "deck.json"

    if args.init:
        cfg = d.config
        if cfg.get("contract") and not args.force:
            die(f"{d} already has a contract. Pass --force to overwrite it.")
        fams = contract.families()
        if args.family not in fams:
            die("--family is required for --init. Known families:\n  "
                + "\n  ".join(f"{k:32} {v['name']}" for k, v in sorted(fams.items())))
        cfg["contract"] = contract.stub(args.family, args.mode)
        cfg_path.write_text(json.dumps(cfg, indent=2) + "\n")
        print(f"wrote contract stub to {paths.disp(cfg_path)}")
        print(f"\n\033[1m{fams[args.family]['name']}\033[0m answers these before you write:")
        for q in fams[args.family].get("routing_questions", []):
            print(f"  - {q}")
        print(f"\n  must contain: {', '.join(fams[args.family].get('must_have', []))}")
        print(f"  usual failure: {fams[args.family].get('common_failure', '')}")
        print("\nFill in ask, confidentiality and the governing question, then "
              "`slides contract` to check it.")
        return 0

    print(f"\033[1m{d}\033[0m  contract")
    c = contract.get(d)
    if c:
        for k in contract.REQUIRED:
            v = c.get(k)
            mark = "\033[32m ok \033[0m" if v else "\033[31mMISS\033[0m"
            print(f"  {mark} {k:18} {str(v)[:88]}")
    findings = contract.validate(d)
    if findings:
        print()
    for sev, kind, msg in findings:
        color = {"HIGH": "\033[31m", "WARN": "\033[33m", "INFO": "\033[2m"}[sev]
        print(f"  {color}{sev:4}\033[0m {kind:9} {msg}")
    return 1 if any(f[0] == "HIGH" for f in findings) else 0


def cmd_storyline(args):
    """The deck as titles only, plus drift against storyline.md."""
    d = resolve_deck(args.deck)
    path = d.dir / "storyline.md"

    if args.write:
        if path.exists() and not args.force:
            die(f"{paths.disp(path)} exists. Pass --force to overwrite it.")
        path.write_text(storyline.from_deck(d))
        print(f"wrote {paths.disp(path)} from the built deck")
        return 0

    items = deckparse.slides(d)
    main = deckparse.main_line(items)
    print(f"\033[1m{d}\033[0m  storyline, {len(main)} in the main line")
    c = contract.get(d)
    if c.get("governing_answer"):
        print(f"\n  \033[1manswer\033[0m  {c['governing_answer']}")
    print()
    app = deckparse.appendix(items)
    first_appendix = app[0].name if app else None
    for s in items:
        if s.name == first_appendix:
            print("  \033[2m--- appendix ---\033[0m")
        role = f"\033[2m{s.role or '?':17}\033[0m"
        print(f"  {s.name:17} {role} {s.headline or '\033[2m(no headline)\033[0m'}")

    if not path.exists():
        print("\n  \033[2mno storyline.md. `slides storyline --write` backfills one "
              "from the deck.\033[0m")
        return 0

    findings = storyline.drift(d, path.read_text())
    print()
    for sev, kind, msg in findings:
        color = {"HIGH": "\033[31m", "WARN": "\033[33m", "INFO": "\033[2m"}[sev]
        print(f"  {color}{sev:4}\033[0m {kind:9} {msg}")
    if not any(f[0] != "INFO" for f in findings):
        print("  storyline.md matches the deck")
    return 0


def cmd_new(args):
    """Scaffold a deck: real asset copies, a contract, an empty storyline."""
    fams = contract.families()
    if args.family not in fams:
        die("--family is required. Known families:\n  "
            + "\n  ".join(f"{k:32} {v['name']}" for k, v in sorted(fams.items())))

    slug = re.sub(r"[^a-z0-9-]+", "-", args.slug.lower()).strip("-")
    ROOT.mkdir(parents=True, exist_ok=True)
    nums = [int(m.group(1)) for d in ROOT.iterdir() if d.is_dir()
            for m in [re.match(r"^(\d+)-", d.name)] if m]
    target = ROOT / f"{max(nums, default=0) + 1:02d}-{slug}"
    if target.exists():
        die(f"{target.name} already exists.")

    starter = KIT / "system" / "starter"
    target.mkdir()
    (target / "img").mkdir()
    # Copy, never symlink. A symlinked stylesheet renders fine headless and
    # loads as nothing at all in a Windows browser over \\wsl.localhost\.
    for name in ("fonts.css", "slides.css"):
        shutil.copy(starter / name, target / name)

    fam = fams[args.family]
    role2 = {"sales-new-opportunity": "what-we-heard", "board-decision": "executive-answer",
             "steerco-status": "status", "thought-leadership": "why-now",
             "capability-credentials": "what-we-heard", "case-study": "case",
             "diagnostic-readout": "diagnostic"}.get(args.family, "executive-answer")
    html = (starter / "deck.html").read_text()
    for token, value in (("__TITLE__", args.title or slug.replace("-", " ").title()),
                         ("__BRAND__", args.brand), ("__SECTION__", "Opening"),
                         ("__KICKER__", fam["name"]), ("__ROLE2__", role2),
                         ("__STANDFIRST__", "One sentence that says what this is and why now.")):
        html = html.replace(token, value)
    (target / "deck.html").write_text(html)

    cfg = {"pdf": f"{args.title or slug}.pdf".replace(" ", "-"),
           "contract": contract.stub(args.family, args.mode)}
    (target / "deck.json").write_text(json.dumps(cfg, indent=2) + "\n")

    print(f"created \033[1m{target.name}\033[0m as a {fam['name']}")
    print(f"  length budget   {fam['length_slides']['main_min']}-"
          f"{fam['length_slides']['main_max']} in the main line")
    print(f"  must contain    {', '.join(fam['must_have'])}")
    print(f"  usual failure   {fam['common_failure']}")
    print("\n  answer these before writing a slide:")
    for q in fam["routing_questions"]:
        print(f"    - {q}")
    print(f"\n  1. fill in the contract:  {target.name}/deck.json")
    print(f"  2. write the titles:      {target.name}/storyline.md")
    print(f"  3. then build slides:     ./slides build {target.name[:2]}")
    if not fam["validated"]:
        print(f"\n  \033[2mnote: no other {args.family} deck exists here, so its family page is "
              "written from the blueprint rather than checked against real output.\033[0m")
    return 0


def cmd_examples(args):
    """Our own slides for a given slide job, plus the public patterns behind it."""
    if args.reindex:
        if args.all:
            if scope():
                die(f"SLIDES_DECK is {scope()!r}. --all reads every deck.html in the repo, "
                    "including decks other people are editing. Refusing.")
            print("\033[33mWARN\033[0m --all reads every deck on disk. If anyone else is "
                  "mid-edit, their half-written deck goes into the index.")
            targets = find_decks()
        else:
            targets = [resolve_deck(args.deck)]
        rows, kept, unknown = library.reindex(targets, replace_all=bool(args.all))
        print(f"indexed {sum(1 for r in rows if r['deck'] in {t.rel for t in targets})} slides "
              f"from {', '.join(t.rel for t in targets)}, kept {kept} hand annotation(s), "
              f"left {len(rows) - sum(1 for r in rows if r['deck'] in {t.rel for t in targets})} "
              f"other rows untouched -> {paths.disp(library.OURS)}")
        for a in unknown:
            print(f"  \033[33mWARN\033[0m archetype {a!r} is not in spec/archetypes.json, so "
                  "those rows are unreachable by --archetype")
        return 0

    if args.why is not None:
        target = args.slide or args.deck
        if not target or "/" not in str(args.why) and not args.slide:
            die("usage: slides examples --slide <deck>/<slide> --why \"<one sentence>\"")
        deck_rel, _, slide = target.rpartition("/")
        d = resolve_deck(deck_rel or None)
        if not library.annotate(d.rel, slide, args.why):
            die(f"{d.rel}/{slide} is not in the index. "
                f"`slides examples --reindex {d.rel}` first.")
        print(f"noted why {d.rel}/{slide} works.")
        return 0

    if args.missing:
        d = resolve_deck(args.deck) if args.deck else None
        gaps = library.unannotated(d.rel if d else None)
        print(f"{len(gaps)} indexed slide(s) with an archetype and no note.")
        print("`why` is the only column that helps choose between two similar pages.")
        print("Fill one the moment a slide survives review:\n")
        for r in gaps[:args.limit]:
            print(f"  {r['deck']:34} {r['slide']:18} {r['archetype']:16} {r['headline'][:44]}")
        if len(gaps) > args.limit:
            print(f"  ... {len(gaps) - args.limit} more")
        print(f"\n  slides examples --slide <deck>/<slide> --why \"<what this page does>\"")
        return 0

    arche = contract.archetypes()
    if args.archetype and args.archetype not in arche:
        die(f"{args.archetype!r} is not an archetype. Known:\n  " + "\n  ".join(sorted(arche)))

    if args.archetype:
        a = arche[args.archetype]
        print(f"\033[1m{a['name']}\033[0m  {a['job']}")
        print(f"  title    {a['title_pattern']}")
        print(f"  evidence {a['evidence']}")
        print(f"  avoid    {a['avoid']}\n")

    rows = library.find(args.archetype, args.family, args.curated, args.exhibit)
    if not rows:
        print("  nothing indexed. `slides examples --reindex` builds the index.")
    for r in rows[:args.limit]:
        star = "\033[33m*\033[0m" if r["why"] else " "
        print(f" {star} {r['deck']:34} {r['slide']:18} {r['headline'][:58]}")
        if r["why"]:
            print(f"     \033[2m{r['why']}\033[0m")
        if r["render"] and args.verbose:
            print(f"     \033[2m{r['render']}\033[0m")
    if len(rows) > args.limit:
        print(f"  ... {len(rows) - args.limit} more, --limit to see them")

    if args.html:
        out = pathlib.Path(args.html)
        cards = []
        for r in rows[:args.limit]:
            src = r["render"]
            rel = os.path.relpath(src, out.parent) if src and os.path.exists(src) else ""
            cards.append(
                "<figure>"
                + (f'<img src="{rel}" alt="{r["slide"]}" loading="lazy">' if rel
                   else '<div class=missing>not rendered</div>')
                + f'<figcaption><b>{r["slide"]}</b>'
                + f'<span class=tag>{r["archetype"] or "-"}</span>'
                + f'<div>{r["deck"]}</div>'
                + f'<div>{r["headline"][:110]}</div>'
                + (f'<div class=why>{r["why"]}</div>' if r["why"] else "")
                + "</figcaption></figure>")
        title = args.archetype or args.exhibit or "every indexed slide"
        out.write_text(
            "<!doctype html><meta charset=utf-8><title>" + title + "</title><style>"
            + SHEET_CSS + f"</style><h1>{title}</h1><p class=sub>{len(rows)} indexed "
            "slide(s) doing this job, from the decks already built. The italic line is "
            "the note somebody wrote when the slide survived review, which is the only "
            "column that helps choose between two similar pages.</p>"
            "<div class=grid>" + "".join(cards) + "</div>")
        print(f"\n  wrote {paths.disp(out)}\n  {out.as_uri()}")

    pub = library.public(args.archetype)
    if pub and args.archetype:
        print(f"\n\033[1mpublic patterns\033[0m  {len(pub)} source(s) in library/manifest.csv")
        for r in pub[:3]:
            print(f"   {r['firm']}: {r['title'][:60]}\n     \033[2m{r['url']}\033[0m")
    return 0


def cmd_check(args):
    """Lint slide layout: clipped text, bleed past the canvas, overlaps, wrapped headlines."""
    d = resolve_deck(args.deck)
    rc_audit = 0
    if not (getattr(args, "only", []) or []):
        print(f"\033[1m{d}\033[0m  structure")
        rc_audit = cmd_audit(args)
        print()
    binary, ld_path = resolve_chrome()
    script = KIT / "tools" / "check_layout.py"
    cmd = [sys.executable, str(script), str(d.html.parent)]
    for n in getattr(args, "only", []) or []:
        cmd += ["--slide", n]
    env = {**os.environ, "LD_LIBRARY_PATH": ld_path}
    return subprocess.run(cmd, env=env).returncode or rc_audit


def cmd_build(args):
    d = resolve_deck(args.deck)
    only = set(args.only or [])
    with Session(args.verbose) as sess:
        render_deck(d, sess, only, args.scale)
        print("->", d.renders)
        # A targeted preview must never turn into a partly checked deliverable.
        check_args = argparse.Namespace(**vars(args))
        check_args.only = []
        rc = cmd_check(check_args)
        if rc:
            print("build stopped: checks failed; existing PDF was preserved")
            return rc
        pdf_deck(d, sess)
        pptx_warn(d, sess)
    if rc:
        print("\nlayout check found high-severity issues (see above)")
    return rc


def pptx_warn(d, sess=None):
    """One line on what would not survive the PowerPoint handoff.

    A WARN rather than a gate, on the same reasoning as every other rule here:
    the deck still builds, and a check that blocks a build over a diagram label
    gets switched off. It fires only when there is something to say.
    """
    try:
        import pptx_export
    except ImportError:
        return
    try:
        _, fonts, _ = pptx_export.deck_meta(d.dir)
        page = sess.page(d.html.as_uri(), scale=1) if sess else None
        nat, ras, bad, clash = pptx_export.summary(
            d.dir, (None, None, CHROME_ARGS) if sess else (*playwright(False), CHROME_ARGS),
            fonts, False, page)
    except Exception:
        return
    tot = nat + ras
    if not tot:
        return
    bits = []
    if ras:
        bits.append(f"{ras} of {tot} characters ({ras / tot * 100:.0f}%) would arrive as a "
                    "picture rather than editable text")
    if bad:
        bits.append(f"{len(bad)} font(s) with no embeddable source: {', '.join(sorted(set(bad)))}")
    if clash:
        # The one that breaks rather than degrades: PowerPoint refuses the whole
        # batch and every run falls back.
        bits.append("faces claiming to be the same font, so PowerPoint installs none of "
                    "them: " + "; ".join(", ".join(sorted(set(v))) for v in clash))
    if bits:
        print(f"\n  \033[33mWARN\033[0m pptx      " + "; ".join(bits)
              + f"\n       \033[2m./slides pptx {d.rel} --check\033[0m")


def cmd_pptx(args):
    """Export to PowerPoint. See tools/pptx_export.py for what each mode keeps."""
    import pptx_export
    d = resolve_deck(args.deck)
    sync_playwright, binary = playwright(args.verbose)
    if args.check:
        _, fonts, _ = pptx_export.deck_meta(d.dir)
        return pptx_export.check(d.dir, (sync_playwright, binary, CHROME_ARGS),
                                 fonts, args.flat_fonts)
    return pptx_export.run(d.dir, (sync_playwright, binary, CHROME_ARGS),
                           mode=args.mode, scale=args.scale, text_mode=args.text,
                           out=args.out, report=args.report, flat_fonts=args.flat_fonts,
                           embed=args.embed)


def slide_hashes(html_text: str) -> dict:
    """data-name -> hash of that slide's markup, so a save only re-renders what
    actually changed. A one-word edit on page 9 should not cost 27 screenshots."""
    import hashlib
    out = {}
    for m in re.finditer(r'<section[^>]*\bclass="[^"]*\bslide\b[^"]*"[^>]*>.*?</section>',
                         html_text, re.S):
        name = re.search(r'data-name="([^"]*)"', m.group(0))
        if name:
            out[name.group(1)] = hashlib.sha1(m.group(0).encode()).hexdigest()
    return out


def cmd_watch(args):
    """Hold one browser open and re-render on save.

    The edit loop was 2.42s for a single slide, of which 2.28s was Chromium
    starting. Nothing about that is rendering. Keeping the browser and reloading
    the page instead turns the same edit into a fifth of a second, which is the
    difference between trying the third version of a slide and not bothering.

    Anything outside the slides -- the shared style block, slides.css, an image
    -- changes every page, so a change there re-renders everything.
    """
    d = resolve_deck(args.deck)
    watched = production.dependencies(d.html)
    print(f"\033[1m{d.rel}\033[0m  watching {', '.join(p.name for p in watched if p.exists())}", flush=True)
    print("  ctrl-c to stop\n", flush=True)

    prev_hashes = slide_hashes(d.html.read_text())
    stamps = production.stamps(d.html)
    with Session(args.verbose) as sess:
        t0 = time.time()
        render_deck(d, sess, None, args.scale, quiet=True)
        print(f"  \033[2mfirst pass, {len(prev_hashes)} slide(s), "
              f"{time.time() - t0:.2f}s\033[0m", flush=True)
        try:
            while True:
                time.sleep(0.25)
                now = production.stamps(d.html)
                if now == stamps:
                    continue
                changed_files = [p for p in now.keys() | stamps.keys()
                                 if stamps.get(p) != now.get(p)]
                stamps = now
                try:
                    text = d.html.read_text()
                except OSError:
                    continue                     # caught mid-write, try again
                hashes = slide_hashes(text)
                if not hashes:
                    continue
                if changed_files == [d.html]:
                    only = [n for n, h in hashes.items() if prev_hashes.get(n) != h]
                    gone = set(prev_hashes) - set(hashes)
                else:
                    only, gone = list(hashes), set()   # css moved: everything changed
                prev_hashes = hashes
                if not only and not gone:
                    continue
                t0 = time.time()
                render_deck(d, sess, only if not gone else None, args.scale, quiet=True)
                stamp = time.strftime("%H:%M:%S")
                what = ", ".join(only[:4]) + ("..." if len(only) > 4 else "")
                print(f"  {stamp}  {len(only)} slide(s) in {time.time() - t0:.2f}s"
                      f"  \033[2m{what}\033[0m", flush=True)
                for sev, kind, msg in cssaudit.audit_deck(d):
                    if sev == "HIGH":
                        print(f"            \033[31mHIGH\033[0m {kind:9} {msg}", flush=True)
        except KeyboardInterrupt:
            print("\n  stopped", flush=True)
    return 0


def cmd_variants(args):
    """The cuts of each page, which one ships, and a contact sheet of them."""
    d = resolve_deck(args.deck)
    rows = variants.report(d)
    if not rows:
        print(f"{d.rel}: no slide declares data-variant, so every slide ships.")
        print('  add data-variant="a" to two cuts of one page and pick between them:')
        print(f"  ./slides vary {d.rel} <slide> --n 3")
        return 0
    print(f"\033[1m{d.rel}\033[0m  {len(rows)} stem(s) with variants")
    for stem, items in rows:
        print(f"\n  \033[1m{stem}\033[0m")
        for v, name, label, is_pick in items:
            mark = "\033[32m*\033[0m" if is_pick else " "
            png = d.renders / f"{name}.png"
            print(f"   {mark} {v:3} {name:24} {label or '\033[2m(no label)\033[0m'}"
                  + ("" if png.exists() else "  \033[2m(not rendered)\033[0m"))
    for msg in variants.unknown_picks(d):
        print(f"\n  \033[31mHIGH\033[0m deck.json {msg}")
    print(f"\n  * ships. {len(variants.dropped(d))} slide(s) render but stay out of the "
          f"PDF and the PPTX.\n  ./slides pick {d.rel} <stem> <variant>")
    if args.html:
        path = write_variant_sheet(d, rows)
        print(f"  ./slides variants --html wrote {paths.disp(path)}")
        print(f"  {path.as_uri()}")
    return 0


def write_variant_sheet(d: Deck, rows) -> pathlib.Path:
    """One row per stem, its cuts side by side, at a size you can actually judge.

    The renders already exist; the only thing missing was ever putting two of
    them next to each other."""
    out = d.dir / "variants.html"
    cards = []
    for stem, items in rows:
        cells = []
        for v, name, label, is_pick in items:
            png = d.renders / f"{name}.png"
            src = png.name if png.exists() else ""
            cells.append(
                f'<figure class="{"pick" if is_pick else ""}">'
                + (f'<img src="renders/{src}" alt="{name}">' if src
                   else '<div class="missing">not rendered</div>')
                + f'<figcaption><b>{v}</b> {label or name}'
                + ('<span class="tag">ships</span>' if is_pick else '')
                + "</figcaption></figure>")
        cards.append(f'<section><h2>{stem}</h2><div class="row">'
                     + "".join(cells) + "</div></section>")
    out.write_text(
        "<!doctype html><meta charset=utf-8><title>" + d.dir.name + " variants</title>"
        "<style>body{font:14px/1.5 system-ui;background:#14181d;color:#e8edf2;margin:0;"
        "padding:28px 32px}h1{font-size:17px;margin:0 0 4px}p.sub{color:#8b98a5;margin:0 0 26px}"
        "h2{font-size:13px;font-weight:600;letter-spacing:.04em;color:#8b98a5;margin:26px 0 8px;"
        "text-transform:uppercase}.row{display:flex;gap:14px;flex-wrap:wrap}"
        "figure{margin:0;flex:1 1 340px;max-width:520px}"
        "figure img{width:100%;display:block;border:1px solid #2b323a;border-radius:6px}"
        "figure.pick img{border-color:#4ea3ff;box-shadow:0 0 0 2px rgba(78,163,255,.25)}"
        ".missing{aspect-ratio:16/9;border:1px dashed #2b323a;border-radius:6px;display:flex;"
        "align-items:center;justify-content:center;color:#5b6672;font-size:12px}"
        "figcaption{font-size:12.5px;color:#8b98a5;padding:7px 2px}figcaption b{color:#e8edf2;"
        "margin-right:6px}.tag{background:#4ea3ff;color:#08101a;font-size:10px;font-weight:700;"
        "letter-spacing:.06em;padding:1px 6px;border-radius:3px;margin-left:8px}</style>"
        f"<h1>{d.dir.name}</h1><p class=sub>Every cut of every page. The outlined one is what "
        "the PDF and the PPTX contain. <code>slides pick</code> changes it.</p>"
        + "".join(cards))
    return out


def cmd_pick(args):
    """Choose which cut of a page ships."""
    d = resolve_deck(args.deck)
    g = variants.groups(d)
    if args.stem not in g:
        die(f"{args.stem!r} is not a variant stem in {d.rel}. Known:\n  "
            + ("\n  ".join(sorted(g)) if g else "(none: no slide declares data-variant)"))
    have = sorted(s.attrs["data-variant"] for s in g[args.stem])
    if args.variant not in have:
        die(f"{args.stem} has variants {', '.join(have)}, not {args.variant!r}")
    cfg_path = d.dir / "deck.json"
    cfg = d.config
    cfg.setdefault("picks", {})[args.stem] = args.variant
    cfg_path.write_text(json.dumps(cfg, indent=2) + "\n")
    keep = next(s for s in g[args.stem] if s.attrs["data-variant"] == args.variant)
    print(f"{args.stem} now ships {args.variant}: {keep.name}"
          + (f"  ({keep.attrs.get('data-variant-label')})"
             if keep.attrs.get("data-variant-label") else ""))
    print(f"  {len(g[args.stem]) - 1} other cut(s) still render and stay out of the deck.")
    return 0


def cmd_vary(args):
    """Clone a slide into several cuts, so the options are one page not four."""
    d = resolve_deck(args.deck)
    text = d.html.read_text()
    letters = [chr(ord("a") + i) for i in range(args.n)]
    try:
        new, names = edit.vary(text, args.slide, letters)
    except (KeyError, ValueError):
        die(f"no slide named {args.slide!r} in {d.rel}\nrun: slides names {d.rel}")
    if args.dry_run:
        print(f"would write {len(names)} cut(s): {', '.join(names)}")
        return 0
    d.html.write_text(new)
    print(f"{args.slide} is now {len(names)} cut(s): {', '.join(names)}")
    print("  each clone's style block is scoped to its own data-name, so the original's"
          "\n  rules still reach it and its own rules win. Change one thing per cut.")
    print(f"\n  ./slides render {d.rel} && ./slides variants {d.rel} --html")
    print(f"  ./slides pick {d.rel} {re.sub(r'[-_][a-z]$', '', args.slide)} b")
    return 0


SHEET_CSS = (
    "body{font:14px/1.5 system-ui;background:#14181d;color:#e8edf2;margin:0;padding:28px 32px}"
    "h1{font-size:17px;margin:0 0 4px}p.sub{color:#8b98a5;margin:0 0 24px;max-width:62ch}"
    "h2{font-size:12px;font-weight:600;letter-spacing:.06em;color:#8b98a5;margin:26px 0 10px;"
    "text-transform:uppercase}.grid{display:grid;gap:16px;"
    "grid-template-columns:repeat(auto-fill,minmax(300px,1fr))}"
    "figure{margin:0}figure img{width:100%;display:block;border:1px solid #2b323a;"
    "border-radius:6px;background:#fff}"
    ".missing{aspect-ratio:16/9;border:1px dashed #2b323a;border-radius:6px;display:flex;"
    "align-items:center;justify-content:center;color:#5b6672;font-size:12px}"
    "figcaption{font-size:12.5px;color:#8b98a5;padding:7px 2px}"
    "figcaption b{color:#e8edf2;display:block;font-weight:600}"
    "figcaption .why{color:#c8d3de;font-style:italic;margin-top:3px}"
    "figcaption a{color:#4ea3ff;text-decoration:none;margin-right:10px}"
    ".tag{background:#232a32;color:#8b98a5;font-size:10px;letter-spacing:.05em;padding:1px 6px;"
    "border-radius:3px;margin-right:6px;text-transform:uppercase}")


def cmd_index(args):
    """One page for every deck: cover, family, length, and what is built.

    The renders already exist and the contract is already declared. Nothing here
    is new information; it is the first time any of it has been in one place you
    can look at rather than a command you have to remember to run.
    """
    decks = find_decks()
    if scope():
        decks = [d for d in decks if scope().lower() in d.rel.lower()]
    out = pathlib.Path(args.out) if args.out else ROOT / "index.html"
    print("\033[33mWARN\033[0m this reads every deck.html on disk. A deck somebody is "
          "mid-edit goes in as it currently stands.")
    cards = []
    for d in decks:
        try:
            names = d.slide_names()
            c = contract.get(d)
            items = deckparse.slides(d)
            main = len(deckparse.main_line(items))
        except Exception as e:
            cards.append(f"<figure><div class=missing>{d.rel}: unreadable ({e})</div></figure>")
            continue
        cover = next((n for n in names if "cover" in n), names[0] if names else "")
        png = d.renders / f"{cover}.png"
        rel = os.path.relpath(png, out.parent) if png.exists() else ""
        links = []
        for label, path in (("PDF", d.pdf), ("PPTX", d.pdf.with_suffix(".pptx"))):
            if path.exists():
                links.append(f'<a href="{os.path.relpath(path, out.parent)}">{label}</a>')
        links.append(f'<a href="{os.path.relpath(d.html, out.parent)}">deck.html</a>')
        fam = c.get("family", "")
        tags = "".join(f'<span class=tag>{x}</span>'
                       for x in (fam, c.get("mode", ""), c.get("confidentiality", "")) if x)
        built = ago(d.pdf) if d.pdf.exists() else "never built"
        cards.append(
            "<figure>"
            + (f'<img src="{rel}" alt="{d.rel}" loading="lazy">' if rel
               else '<div class=missing>not rendered</div>')
            + f"<figcaption><b>{d.rel}</b>{tags}"
            + f"<div>{main} in the main line, {len(names)} slides &middot; pdf {built}</div>"
            + (f'<div class=why>{c.get("governing_answer", "")[:150]}</div>'
               if c.get("governing_answer") else "")
            + f"<div>{' '.join(links)}</div></figcaption></figure>")
    out.write_text(
        "<!doctype html><meta charset=utf-8><title>decks</title><style>" + SHEET_CSS
        + f"</style><h1>{len(decks)} deck(s)</h1><p class=sub>Cover, declared family, "
        "length against the main line, and what is built. Generated by "
        "<code>slides index</code>; it reads the decks on disk and nothing else.</p>"
        "<div class=grid>" + "".join(cards) + "</div>")
    print(f"wrote {paths.disp(out)}\n  {out.as_uri()}")
    return 0


def cmd_open(args):
    d = resolve_deck(args.deck)
    print(d.html.as_uri())


def storyboard_path(target) -> pathlib.Path:
    """The storyboard for a deck fragment, or a path to one that already exists.

    A storyboard is `<deck>/storyboard.html`, so it opens from the same folder as
    the deck it plans. A literal path still works, for a file being moved in."""
    if target:
        p = pathlib.Path(target)
        if p.suffix.lower() == ".html" and p.exists():
            return p
    return resolve_deck(target).dir / "storyboard.html"


def storyboard_new(path: pathlib.Path, force: bool) -> int:
    """Copy the skill's template into the deck folder, tokens filled in."""
    tpl = KIT / "skills" / "storyboard" / "template.html"
    if not tpl.exists():
        die(f"no template at {tpl}")
    if path.exists() and not force:
        die(f"{paths.disp(path)} exists. Pass --force to overwrite it.")

    slug = path.parent.name
    m = re.match(r"^(\d+)-", slug)
    title = f"Deck {int(m.group(1))} storyboard" if m else f"{slug} storyboard"
    html = tpl.read_text()
    for token, value in (("__SLUG__", slug), ("__TITLE__", title),
                         ("__DATE__", time.strftime("%d %B %Y").lstrip("0"))):
        html = html.replace(token, value)
    path.write_text(html)

    print(f"wrote \033[1m{paths.disp(path)}\033[0m from the storyboard template")
    print("  1. the meta strip: room, session, length, ask")
    print("  2. the ghost deck: one row per slide, name and action title")
    print("  3. one block per page: skeleton, then the copy that goes on it")
    print(f"\n  ./slides storyboard {slug[:2]}          lint it")
    print(f"  ./slides storyboard {slug[:2]} --open   open it in the browser")
    return 0


def storyboard_shot(path: pathlib.Path, args) -> int:
    """A PNG per page block, plus the whole document, so the skeletons get looked
    at rather than trusted. The linter cannot see a panel sitting on top of a
    label."""
    out = pathlib.Path(args.shot_dir) if args.shot_dir else path.parent / "renders" / "storyboard"
    out.mkdir(parents=True, exist_ok=True)
    sync_playwright, binary = playwright(args.verbose)
    with sync_playwright() as p:
        b = browser(p, binary)
        pg = b.new_context(viewport={"width": 1280, "height": 900},
                           device_scale_factor=2).new_page()
        pg.goto(path.as_uri())
        pg.wait_for_timeout(400)
        # One pass per deck option, because a storyline that is not on screen
        # has no laid-out pages to screenshot.
        count = pg.evaluate("document.querySelectorAll('.deck').length") or 0
        for i in range(max(count, 1)):
            prefix = ""
            if count:
                pg.evaluate(f"showDeck({i}, false)")
                pg.wait_for_timeout(150)
                prefix = (pg.evaluate("document.querySelector('.deck[data-on]').dataset.key")
                          or str(i)) + "-"
            sel = ".deck[data-on] " if count else ""
            for block in pg.query_selector_all(sel + "section.page[data-slide]"):
                name = block.get_attribute("data-slide") or "page"
                block.screenshot(path=str(out / f"{prefix}{name}.png"))
                print("shot", prefix + name)
            pg.screenshot(path=str(out / f"_{prefix or ''}document.png"), full_page=True)
        b.close()
    print("->", paths.disp(out))
    return 0


def cmd_storyboard(args):
    """The storyboard that plans a deck: scaffold it, lint it, look at it."""
    import storyboard
    rc = 0
    for target in (args.target or [None]):
        path = storyboard_path(target)
        if args.new:
            rc = max(rc, storyboard_new(path, args.force))
            continue
        if not path.exists():
            die(f"no storyboard at {path}.\n"
                f"  ./slides storyboard {target or path.parent.name} --new  writes one from "
                "the template.")
        if args.open_it:
            print(path.as_uri())
            continue
        if args.shot:
            rc = max(rc, storyboard_shot(path, args))
        rc = max(rc, storyboard.main([str(path)]))
    return rc


def cmd_spelling(args):
    """US spelling, on any path. A deck fragment, a storyboard, a skill file.

    R18 already fails a deck build on British spelling in slide copy. This is
    the same word list pointed at anything else: the storyboard that plans the
    deck, `storyline.md`, the skill files, a scratch note. Those are where the
    British spellings were living, and no deck rule was ever going to reach
    them.  # spelling-ok
    """
    import usspell
    targets = list(args.paths or [])
    if not targets:
        targets = [str(resolve_deck(None).html.parent)]
    elif len(targets) == 1 and not pathlib.Path(targets[0]).exists():
        targets = [str(resolve_deck(targets[0]).html.parent)]
    return usspell.main((["--fix"] if args.fix else []) + targets)


def cmd_rewrite(args):
    """Propose, score, or apply candidate rewrites. See tools/rewrite.py."""
    import tempfile

    import rewrite
    d = resolve_deck(args.deck)
    out = d.dir / "rewrite"
    out.mkdir(exist_ok=True)

    if args.propose:
        path = out / f"order-{time.strftime('%Y%m%d-%H%M%S')}.json"
        order = rewrite.cmd_propose(d, args.only or None, path)
        print(f"{len(order['units'])} units from {d}, profile {order['profile']}")
        print(f"  wrote {paths.disp(path)}")
        print("  fill in each unit's `candidates` array, then:")
        print(f"  ./slides rewrite {args.deck or ''} --score {paths.disp(path)}")
        return 0

    if args.score:
        with tempfile.TemporaryDirectory() as td:
            order = rewrite.cmd_score(d, pathlib.Path(args.score), pathlib.Path(td))
        cal = order.get("calibration", {})
        print(f"\033[1m{d}\033[0m  profile {order['profile']}")
        print(f"  reward model: {'may select' if cal.get('may_gate') else 'advisory only'}"
              f"   margin {cal.get('suggested_margin')}")
        acc = 0
        for r in order["results"]:
            dec = r["decision"]
            if dec["action"] == "accept":
                acc += 1
                print(f"  \033[32mACCEPT\033[0m {r['unit']:<26} {dec['why']}")
                print(f"         was: {r['original'][:88]}")
                print(f"         now: {dec['text'][:88]}")
            elif r["n_candidates"]:
                print(f"  \033[2mabstain\033[0m {r['unit']:<26} {dec['why']}")
        skipped = sum(1 for r in order["results"] if not r["n_candidates"])
        rej = sum(r["n_rejected"] for r in order["results"])
        print(f"\n  {acc} accepted, "
              f"{len(order['results']) - acc - skipped} abstained, "
              f"{rej} candidates rejected, {skipped} units had no candidates")
        if rej:
            print("  rejection reasons:")
            seen = {}
            for r in order["results"]:
                for x in r["rejected"]:
                    for w in x["why"]:
                        key = re.sub(r"\d+", "N", w).split(",")[0][:64]
                        seen[key] = seen.get(key, 0) + 1
            for k, n in sorted(seen.items(), key=lambda kv: -kv[1])[:10]:
                print(f"    {n:>3}  {k}")
        print(f"\n  ./slides rewrite {args.deck or ''} --apply {args.score}")
        return 0

    if args.apply:
        applied, err = rewrite.cmd_apply(d, pathlib.Path(args.apply))
        if err:
            die(err)
        print(f"applied {len(applied)} edits to {d}")
        for r in applied:
            print(f"  {r['unit']:<26} {r['decision']['why']}")
        if applied:
            print("\nnow re-run the gates:")
            print(f"  ./slides check {args.deck or ''}")
            print("  python3 tools/test_lint.py && python3 tools/test_profiles.py")
        return 0

    die("pass one of --propose, --score <file> or --apply <file>")


def cmd_standards(args):
    """The writing-standards library: what we have, what it says, where it came
    from. Delegates to tools/standards.py, which owns the fetching."""
    return standards.main([args.action] + ([args.id] if args.id else []))


def cmd_profiles(args):
    """The profiles a deck can declare, and what each one changes."""
    problems = profiles.validate()
    if args.id:
        p = profiles.Profile(args.id)
        print(f"\033[1m{p.name}\033[0m  [{p.id}]")
        print(f"  composes  {', '.join(p.composes)}")
        print(f"  for       {p.for_}")
        print(f"  why       {p.why}")
        print("\n  voice cards")
        for sid, card in p.voice_cards:
            print(f"    \033[2m{sid}\033[0m {card}")
        if p.params:
            print("\n  params")
            for k, v in sorted(p.params.items()):
                print(f"    {k:28} {v}")
        if p.checks:
            print("\n  checks it switches on")
            for cid, sev in sorted(p.checks.items()):
                print(f"    {cid} {sev:8} {p.check_descriptions.get(cid, '')}")
        if p.rule_severity:
            print("\n  existing rules it changes")
            for rid, sev in sorted(p.rule_severity.items()):
                print(f"    {rid} -> {sev:6} {p.rule_severity_why.get(rid, '')}")
        print(f"\n  never silenced: {', '.join(p.firm_rules)}")
        print(f"  words to avoid: {len(p.avoid_words)}")
    else:
        default = profiles.spec()["default"]
        print(f"{'id':<18} {'checks':>6} {'changes':>7}  composes")
        for pid in profiles.names():
            p = profiles.Profile(pid)
            star = " *" if pid == default else "  "
            print(f"{pid:<16}{star} {len(p.checks):>6} {len(p.rule_severity):>7}  "
                  f"{', '.join(p.composes)}")
        print(f"\n  * default. Declare another as `writing_profile` in the deck contract.")
    for msg in problems:
        print(f"  \033[31mSPEC\033[0m {msg}")
    return 1 if problems else 0


def cmd_doctor(args):
    print("deckkit   ", KIT)
    print("decks     ", ROOT, f"({len(find_decks())} found)")
    print("private   ", paths.PRIVATE if paths.PRIVATE.is_dir()
          else f"{paths.PRIVATE}  MISSING -> falling back to {paths.EXAMPLES}")
    print("\npython packages   (pip install -r requirements.txt)")
    missing = []
    for mod, dist, unlocks in DEPS:
        try:
            m = __import__(mod)
            ver = getattr(m, "__version__", "") or getattr(m, "version", "")
            print(f"  \033[32m ok \033[0m {dist:14} {str(ver)[:12]:14} {unlocks}")
        except ImportError:
            missing.append(dist)
            print(f"  \033[31mMISS\033[0m {dist:14} {'':14} {unlocks}")
    if missing:
        print(f"       pip install {' '.join(missing)}")
    print()
    binary, ld_path = resolve_chrome(verbose=True)
    print("chromium  ", binary)
    ver = subprocess.run([binary, "--version"], capture_output=True, text=True,
                         env={**os.environ, "LD_LIBRARY_PATH": ld_path}).stdout.strip()
    print("version   ", ver or "(no output)")
    print("lib path  ", ld_path or "(system libs are complete)")
    print("cache     ", ENV_CACHE)

    print("\nspec")
    try:
        fams = contract.families()
        print(f"  families   {len(fams)} ({sum(f['validated'] for f in fams.values())} with a deck here)")
        print(f"  archetypes {len(contract.archetypes())}")
        active = [r for r in contract.rules() if r["status"] == "active"]
        det = [r for r in active if r["kind"] == "deterministic"]
        print(f"  rules      {len(det)} deterministic, {len(active) - len(det)} critic")
        import profilelint
        print(f"  standards  {len(standards.all_ids())} distilled, "
              f"{sum(1 for s in standards.SOURCES.values() if s['mode'] == 'vendor')} vendored")
        print(f"  profiles   {len(profiles.names())}, default {profiles.spec()['default']}, "
              f"{len(profilelint.CHECKS)} P-series checks")
        for msg in profiles.validate():
            print(f"  \033[31mprofile spec: {msg}\033[0m")
    except Exception as e:
        print(f"  spec/ unreadable: {e}")

    print("\ncontent rules")
    rc = subprocess.run([sys.executable, str(KIT / "tools" / "test_lint.py")],
                        capture_output=True, text=True)
    print("  " + rc.stdout.strip().replace("\n", "\n  "))

    print("\nstructure rules")
    rc_css = subprocess.run([sys.executable, str(KIT / "tools" / "test_cssaudit.py")],
                            capture_output=True, text=True)
    print("  " + (rc_css.stdout.strip().splitlines() or ["(no output)"])[-2:][0].strip()
          + "\n  " + (rc_css.stdout.strip().splitlines() or ["", ""])[-1].strip())

    # The geometry fixtures need a browser, so they only run when there is one.
    print("\nlayout rules")
    rc_layout = subprocess.run([sys.executable, str(KIT / "tools" / "test_layout.py")],
                               capture_output=True, text=True,
                               env={**os.environ, "LD_LIBRARY_PATH": ld_path})
    print("  " + (rc_layout.stdout.strip() or rc_layout.stderr.strip()[-300:]
                  ).replace("\n", "\n  "))

    # These need a browser too, and they assert things about the exported
    # artifact rather than about a deck: a deck can be perfect and the .pptx
    # still arrive in fallback type with its headlines broken.
    print("\npptx export")
    rc_pptx = subprocess.run([sys.executable, str(KIT / "tools" / "test_pptx_export.py")],
                             capture_output=True, text=True,
                             env={**os.environ, "LD_LIBRARY_PATH": ld_path})
    print("  " + (rc_pptx.stdout.strip() or rc_pptx.stderr.strip()[-300:]
                  ).replace("\n", "\n  "))

    bad = (rc.returncode or rc_layout.returncode or rc_css.returncode
           or rc_pptx.returncode)
    print("\nok" if not bad else "\nrule tests are failing")
    return bad


def die(msg: str):
    print(msg, file=sys.stderr)
    sys.exit(1)


def main():
    # Subcommands that are whole tools with their own flag sets. Handed the rest
    # of argv verbatim so `slides mine --rule R02` and
    # `slides principles --write-skill` reach the module that defines them.
    if len(sys.argv) > 1 and sys.argv[1] in ("mine", "principles", "critique", "judge",
                                             "pref", "pptx-test", "fonts", "improve"):
        mod = __import__({"judge": "judge_review", "pref": "preflab",
                          "pptx-test": "test_pptx"}.get(sys.argv[1], sys.argv[1]))
        sys.exit(mod.main(sys.argv[2:]) or 0)

    ap = argparse.ArgumentParser(prog="slides", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-v", "--verbose", action="store_true", help="explain toolchain resolution")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def deck_arg(p, only=False):
        p.add_argument("deck", nargs="?", help="name fragment, e.g. 07 or technology-org (default: deck in cwd)")
        if only:
            p.add_argument("only", nargs="*", help="render just these data-names")
            p.add_argument("--scale", type=int, default=2, help="device pixel ratio (default 2)")
        return p

    p = sub.add_parser("list", help="deck names; pass a fragment for slide and render counts")
    p.add_argument("deck", nargs="?", help="deck fragment. Without one, names only.")
    p.set_defaults(fn=cmd_list)
    deck_arg(sub.add_parser("names", help="slide order and sections")).set_defaults(fn=cmd_names)

    # The structural edits. Each of these was, until now, an inline Python
    # script written fresh every time: 686 of them wrote a deck file in one week.
    p = deck_arg(sub.add_parser("find", help="which slide is this line on"))
    p.add_argument("text", help="a quoted line of copy, as it reads on the page")
    p.set_defaults(fn=cmd_find)

    deck_arg(sub.add_parser("words", help="prose and exhibit words per page")
             ).set_defaults(fn=cmd_words)

    p = deck_arg(sub.add_parser("secondpass", help="actual-artifact iterative review or five final sweeps"))
    p.add_argument("--mode", choices=["iterative", "final"], default="final")
    p.set_defaults(fn=cmd_secondpass)

    p = deck_arg(sub.add_parser("preserve", help="did the rewrite keep every tag, number and link"))
    p.add_argument("--snapshot", action="store_true", help="take the before-picture")
    p.set_defaults(fn=cmd_preserve)

    p = deck_arg(sub.add_parser("humanized", help="stamp deck.json after running humanizer"))
    p.add_argument("--show", action="store_true", help="report the stamp instead of writing it")
    p.set_defaults(fn=cmd_humanized)

    p = deck_arg(sub.add_parser("renumber", help="put data-name and data-page back in order"))
    p.add_argument("--appendix-at", type=int, default=40,
                   help="where appendix numbering restarts (default 40)")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_renumber)

    p = deck_arg(sub.add_parser("rm", help="delete a slide and the style block it owns"))
    p.add_argument("slide", nargs="+")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_rm)

    p = deck_arg(sub.add_parser("move", help="move a slide before or after another"))
    p.add_argument("slide")
    p.add_argument("--before")
    p.add_argument("--after")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_move)
    deck_arg(sub.add_parser("render", help="PNGs into <deck>/renders"), only=True).set_defaults(fn=cmd_render)
    deck_arg(sub.add_parser("pdf", help="build the deck PDF")).set_defaults(fn=cmd_pdf)

    p = deck_arg(sub.add_parser("pptx", help="export to PowerPoint: editable text on an exact background"))
    p.add_argument("--mode", choices=["hybrid", "native"], default="hybrid",
                   help="hybrid: exact graphics + real editable text (default). "
                        "native: also emit leaf boxes and images as real shapes.")
    p.add_argument("--check", action="store_true",
                   help="do not export: report how much of this deck survives as editable "
                        "PowerPoint, and which fonts can travel inside the file")
    p.add_argument("--text", choices=["block", "line"], default="block",
                   help="block: one box per paragraph, browser line breaks baked in (editable). "
                        "line: one box per visual line (pixel-exact, less editable).")
    p.add_argument("--scale", type=int, default=2, help="background raster device pixel ratio")
    p.add_argument("--out", help="output path (default: deck.json pptx.file, else the PDF name)")
    p.add_argument("--flat-fonts", action="store_true",
                   help="ask for the base family plus bold instead of the weight-suffixed "
                        "face name, for a recipient who only has Regular and Bold installed")
    p.add_argument("--embed", choices=["auto", "all", "off"], default="auto",
                   help="carry the deck's own faces inside the file. auto embeds the ones "
                        "licensed for editing and names the ones it skipped; all includes "
                        "print-and-preview faces, which makes PowerPoint open the deck "
                        "read-only; off substitutes on the recipient's machine.")
    p.add_argument("--report", action="store_true", help="also write the extracted model as JSON")
    p.set_defaults(fn=cmd_pptx)
    deck_arg(sub.add_parser("check", help="lint layout: clipped text, bleed, overlap, wrapped headlines"),
             only=True).set_defaults(fn=cmd_check)
    deck_arg(sub.add_parser("build", help="render + check + pdf"), only=True).set_defaults(fn=cmd_build)
    deck_arg(sub.add_parser("open", help="print the file:// URL")).set_defaults(fn=cmd_open)

    p = sub.add_parser("index", help="one page for every deck: cover, family, what is built")
    p.add_argument("--out", help="where to write it (default: the deck workspace root)")
    p.set_defaults(fn=cmd_index)

    p = deck_arg(sub.add_parser("variants", help="the cuts of each page, and which one ships"))
    p.add_argument("--html", action="store_true", help="write <deck>/variants.html, cuts side by side")
    p.set_defaults(fn=cmd_variants)

    p = deck_arg(sub.add_parser("pick", help="choose which cut of a page ships"))
    p.add_argument("stem")
    p.add_argument("variant")
    p.set_defaults(fn=cmd_pick)

    p = deck_arg(sub.add_parser("vary", help="clone a slide into several cuts"))
    p.add_argument("slide")
    p.add_argument("--n", type=int, default=3, help="how many cuts (default 3)")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_vary)

    p = deck_arg(sub.add_parser("watch", help="hold one browser open and re-render on save"))
    p.add_argument("--scale", type=int, default=2, help="device pixel ratio (default 2)")
    p.set_defaults(fn=cmd_watch)
    deck_arg(sub.add_parser("audit", help="static structure check: css collisions, dropped style blocks, deck length")).set_defaults(fn=cmd_audit)

    deck_arg(sub.add_parser("compose", help="compose HTML, storyline and storyboard from a production plan")).set_defaults(fn=cmd_compose)

    p = deck_arg(sub.add_parser("contract", help="show, validate or scaffold the deck contract"))
    p.add_argument("--init", action="store_true", help="write a contract stub into deck.json")
    p.add_argument("--family", help="family id for --init (see spec/families.json)")
    p.add_argument("--mode", default="read_alone",
                   help="how it is consumed: " + ", ".join(contract.MODES))
    p.add_argument("--force", action="store_true", help="overwrite an existing contract")
    p.set_defaults(fn=cmd_contract)

    p = deck_arg(sub.add_parser("storyline", help="titles only, and drift against storyline.md"))
    p.add_argument("--write", action="store_true", help="backfill storyline.md from the built deck")
    p.add_argument("--force", action="store_true", help="overwrite an existing storyline.md")
    p.set_defaults(fn=cmd_storyline)

    p = sub.add_parser("new", help="scaffold a new deck from system/starter")
    p.add_argument("slug", help="folder slug, e.g. firm-x-acme")
    p.add_argument("--family", help="deck family (see spec/families.json)")
    p.add_argument("--mode", default="read_alone", help=", ".join(contract.MODES))
    p.add_argument("--title", default="", help="deck title")
    p.add_argument("--brand", default=paths.workspace_config().get("default_brand", ""), help="brand line in the header (workspace default when configured)")
    p.set_defaults(fn=cmd_new)

    p = sub.add_parser("examples", help="our own slides for a slide job")
    p.add_argument("--archetype", help="slide job, e.g. value-bridge (see spec/archetypes.json)")
    p.add_argument("--family", help="restrict to decks of one family")
    p.add_argument("--curated", action="store_true", help="only slides with a written note")
    p.add_argument("--exhibit", help="structural motif, e.g. arrow, card-row, left-rail, "
                                     "stat, chip, legend, funnel, failure-path. "
                                     "See system/patterns, appendix.")
    p.add_argument("deck", nargs="?", help="deck fragment, required by --reindex")
    p.add_argument("--reindex", action="store_true",
                   help="re-index one deck into library/ours.csv, leaving every other deck's rows alone")
    p.add_argument("--all", action="store_true",
                   help="with --reindex, rebuild from every deck on disk. Reads decks other people may be editing.")
    p.add_argument("--limit", type=int, default=12)
    p.add_argument("--slide", help="with --why: <deck>/<slide>")
    p.add_argument("--why", help="one sentence on what this page does that the next "
                                 "one like it should also do. Write it when a slide "
                                 "survives review.")
    p.add_argument("--missing", action="store_true",
                   help="indexed slides with an archetype and no note")
    p.add_argument("--html", metavar="PATH",
                   help="write a contact sheet of the matching slides to PATH")
    p.set_defaults(fn=cmd_examples)

    p = sub.add_parser("storyboard", help="the plan for a deck: scaffold, lint, open, shoot")
    p.add_argument("target", nargs="*",
                   help="deck fragment, e.g. 21 (default: deck in cwd), or a path to a storyboard")
    p.add_argument("--new", action="store_true", help="write <deck>/storyboard.html from the template")
    p.add_argument("--force", action="store_true", help="with --new, overwrite an existing one")
    p.add_argument("--open", action="store_true", dest="open_it", help="print the file:// URL")
    p.add_argument("--shot", action="store_true", help="PNG per page block, then lint")
    p.add_argument("--shot-dir", help="where --shot writes (default <deck>/renders/storyboard)")
    p.set_defaults(fn=cmd_storyboard)

    p = sub.add_parser("spelling", help="US spelling sweep of a deck, a storyboard, or any path")
    p.add_argument("paths", nargs="*",
                   help="deck fragment, file or folder. Defaults to the deck you are in.")
    p.add_argument("--fix", action="store_true", help="rewrite in place, keeping capitalization")
    p.set_defaults(fn=cmd_spelling)

    p = deck_arg(sub.add_parser("rewrite", help="propose, score and apply candidate rewrites"))
    p.add_argument("only", nargs="*", help="restrict to these data-names")
    p.add_argument("--propose", action="store_true", help="write a work order")
    p.add_argument("--score", metavar="ORDER", help="reject, rank and decide")
    p.add_argument("--apply", metavar="ORDER", help="write the accepted edits into deck.html")
    p.set_defaults(fn=cmd_rewrite)

    # `mine` and `principles` are listed for --help and then handled before
    # argparse ever sees them, in main() below. They own their own flags, and
    # threading those through a subparser means declaring every one of them
    # twice and keeping the two copies in step.
    sub.add_parser("mine", help="learn rules from the repo's own edit history")
    sub.add_parser("principles", help="only the writing guidance this deck's profile needs")
    sub.add_parser("critique", help="the twelve judgment rules, one question at a time")
    sub.add_parser("judge", help="second opinion on a deck's copy: prepare, report")
    sub.add_parser("pref", help="preference dataset: slots, build, labeler, score")
    sub.add_parser("pptx-test", help="measure what the pptx export cost, against a floor")
    sub.add_parser("fonts", help="the faces a deck can embed: list, check, add, install")
    sub.add_parser("improve", help="artifact capture, blind AB/BA critique, and champion promotion")

    p = sub.add_parser("standards", help="the writing-standards library: list, fetch, show")
    p.add_argument("action", choices=["list", "fetch", "show"], nargs="?", default="list")
    p.add_argument("id", nargs="?", help="a standard id, e.g. sec-plain-english")
    p.set_defaults(fn=cmd_standards)

    p = sub.add_parser("profiles", help="the writing profiles a deck can declare")
    p.add_argument("id", nargs="?", help="a profile id, e.g. plain-regulated")
    p.set_defaults(fn=cmd_profiles)

    sub.add_parser("doctor", help="check the render toolchain").set_defaults(fn=cmd_doctor)

    args = ap.parse_args()
    for attr, default in (("only", []), ("scale", 2), ("deck", None)):
        if not hasattr(args, attr):
            setattr(args, attr, default)
    # Propagate the command's exit code. Without this `build` reported success
    # on a deck with HIGH findings, which is the opposite of what it promises.
    sys.exit(args.fn(args) or 0)


if __name__ == "__main__":
    main()
