#!/usr/bin/env python3
"""
fonts - the faces a deck can embed in a .pptx, and how they get there.

A deck's brand face is often licensed print-and-preview only, which means it
cannot travel inside a PowerPoint file: embedding it makes PowerPoint open the
whole deck read-only. The answer is a pool of open-licensed stand-ins that can
travel, and this manages it.

    slides fonts                    what is in the pool, and is it embeddable
    slides fonts check              validate every face against what PowerPoint needs
    slides fonts add figtree        fetch from Google Fonts, instance, sanitize, verify
    slides fonts add figtree --weights 400,700
    slides fonts install            also install the pool locally, for rendering

Why sanitizing is not optional. PowerPoint installs an embedded face into a
temporary font cache through the system font loader, and a font that loader
rejects produces "some of the embedded fonts in your presentation cannot be
installed". Three things in a naively instanced variable font cause it, and all
three were in the first Figtree build here:

  1. a leftover STAT table, which describes axes the static instance no longer
     has
  2. nameID 3, the unique identifier, copied unchanged from the source, so every
     weight claimed to be the same font and the second one collided with the
     first
  3. fsSelection and head.macStyle left at the source's values, so a face named
     Bold declared itself Regular in its style bits

`validate()` is the same list, run before anything is written and again before
anything is embedded, so a face that would fail is a message at export time
rather than a dialog on somebody else's laptop.
"""
import argparse
import io
import json
import pathlib
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import paths  # noqa: E402

POOL = paths.KIT / "system" / "fonts"
GF_RAW = "https://github.com/google/fonts/raw/main"
GF_DIRS = ("ofl", "apache", "ufl")

# The weights a deck actually sets. Instancing all nine is 350KB of pool for
# faces nothing references.
DEFAULT_WEIGHTS = (400, 500, 600, 700, 800)

# Same map as pptx_export.WEIGHT_SUFFIX, and the same reason: PowerPoint has no
# font-weight, so a family with more than two weights is several families.
SUFFIX = {100: "Thin", 200: "ExtraLight", 300: "Light", 500: "Medium",
          600: "SemiBold", 800: "ExtraBold", 900: "Black"}

# Tables that describe a variable font. A static instance that keeps them is
# lying about itself, and the system font loader is entitled to say no.
VARIATION_TABLES = ("fvar", "gvar", "avar", "cvar", "HVAR", "VVAR", "MVAR", "STAT")


def legacy_names(family: str, weight: int, italic: bool) -> tuple:
    """(family, subfamily, postscript name, is the bold member).

    The RIBBI pairing PowerPoint reads. Weight 400 and 700 are the Regular and
    Bold members of the base family; every other weight is the Regular member of
    its own suffixed family. This is deliberately the same rule
    `pptx_export.face_for` uses to name a run, so a run and the face it asks for
    cannot drift apart.
    """
    # 700 is deliberately absent from SUFFIX, because it is the Bold member of
    # the base family rather than a family of its own. It still needs its own
    # style word everywhere a name has to be unique, or the 400 and 700 faces
    # both come out as Figtree-Regular and the second overwrites the first.
    style = "Bold" if weight == 700 else SUFFIX.get(weight, "Regular")
    fam = family if weight in (400, 700) else f"{family} {SUFFIX[weight]}"
    sub = ("Bold" if weight == 700 else "Regular") + (" Italic" if italic else "")
    full = f"{family} {style}" + (" Italic" if italic else "")
    ps = re.sub(r"[^A-Za-z0-9]", "", family) + "-" + style + ("Italic" if italic else "")
    return fam, sub, ps, full, weight == 700


def sanitize(font, family: str, weight: int, italic: bool, tag: str = "DKKT"):
    """Make a static instance something a system font loader will accept."""
    for t in VARIATION_TABLES + ("DSIG",):
        if t in font:
            del font[t]

    fam, sub, ps, full, bold = legacy_names(family, weight, italic)
    os2, head = font["OS/2"], font["head"]
    os2.usWeightClass = weight

    fs = os2.fsSelection
    fs &= ~((1 << 0) | (1 << 5) | (1 << 6))          # italic, bold, regular
    if italic:
        fs |= 1 << 0
    if bold:
        fs |= 1 << 5
    if not italic and not bold:
        fs |= 1 << 6
    os2.fsSelection = fs
    head.macStyle = (1 if bold else 0) | (2 if italic else 0)

    ver = next((str(r) for r in font["name"].names if r.nameID == 5), "Version 1.000")
    unique = f"{ver.replace('Version ', '')};{tag};{ps}"
    records = {1: fam, 2: sub, 3: unique, 4: full, 6: ps, 16: family,
               17: (("Bold" if weight == 700 else SUFFIX.get(weight, "Regular"))
                    + (" Italic" if italic else ""))}
    font["name"].names = [r for r in font["name"].names if r.nameID not in records]
    for nid, value in records.items():
        font["name"].setName(value, nid, 3, 1, 0x409)     # Windows
        font["name"].setName(value, nid, 1, 0, 0)         # Mac, which some loaders want
    return font


def validate(path: pathlib.Path) -> list:
    return validate_font(path)


def validate_font(src) -> list:
    """Everything that would make a system font loader refuse this face.

    Takes a path or raw sfnt bytes, because a face embedded from a deck's own
    fonts.css never touches the disk and has to be held to the same bar.
    """
    import io as _io

    from fontTools.ttLib import TTFont
    out = []
    try:
        f = TTFont(_io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else str(src))
    except Exception as e:
        return [f"unreadable: {e}"]
    left = [t for t in VARIATION_TABLES if t in f]
    if left:
        out.append(f"variable-font table(s) left on a static face: {', '.join(left)}")
    names = {}
    for r in f["name"].names:
        names.setdefault(r.nameID, str(r))
    for nid, what in ((1, "family"), (2, "subfamily"), (3, "unique id"),
                      (4, "full name"), (6, "postscript name")):
        if not names.get(nid):
            out.append(f"name ID {nid} ({what}) is missing")
    if not any(r.platformID == 3 for r in f["name"].names):
        out.append("no Windows name records")
    os2, head = f["OS/2"], f["head"]
    bold_name = (names.get(2) or "").lower().startswith("bold")
    bold_bits = bool(os2.fsSelection & (1 << 5))
    if bold_name != bold_bits:
        out.append(f"subfamily says {names.get(2)!r} and fsSelection bold bit is "
                   f"{bold_bits}; a loader trusts the bits")
    if bool(head.macStyle & 1) != bold_bits:
        out.append("head.macStyle and OS/2.fsSelection disagree about bold")
    ital_name = "italic" in (names.get(2) or "").lower()
    if ital_name != bool(os2.fsSelection & 1):
        out.append("subfamily and fsSelection disagree about italic")
    if os2.fsType & 0x0002:
        out.append(f"fsType {os2.fsType}: the license forbids embedding")
    elif os2.fsType & 0x0004 and not os2.fsType & 0x0008:
        out.append(f"fsType {os2.fsType}: print-and-preview only, so embedding it "
                   "makes PowerPoint open the deck read-only")
    return out


def pool_faces() -> list:
    from fontTools.ttLib import TTFont
    out = []
    for p in sorted(list(POOL.glob("*.ttf")) + list(POOL.glob("*.otf"))):
        try:
            f = TTFont(str(p))
            names = {r.nameID: str(r) for r in f["name"].names}
            out.append({"path": p, "family": names.get(16) or names.get(1) or p.stem,
                        "weight": f["OS/2"].usWeightClass,
                        "italic": bool(f["head"].macStyle & 2),
                        "fsType": f["OS/2"].fsType,
                        "problems": validate(p)})
        except Exception as e:
            out.append({"path": p, "family": p.stem, "weight": 0, "italic": False,
                        "fsType": -1, "problems": [f"unreadable: {e}"]})
    return out


# ------------------------------------------------------------------- fetch --
def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "deckkit-fonts"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def find_on_google(slug: str) -> tuple:
    """(directory listing url, [file names]) for a Google Fonts family slug."""
    for d in GF_DIRS:
        api = f"https://api.github.com/repos/google/fonts/contents/{d}/{slug}"
        try:
            listing = json.loads(fetch(api))
        except Exception:
            continue
        files = [x["name"] for x in listing if x["type"] == "file"]
        if any(n.lower().endswith((".ttf", ".otf")) for n in files):
            return f"{GF_RAW}/{d}/{slug}", files
    return None, []


def cmd_add(a) -> int:
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer
    from fontTools import subset

    slug = re.sub(r"[^a-z0-9]", "", a.family.lower())
    base, files = find_on_google(slug)
    if not base:
        print(f"no Google Fonts family called {a.family!r} (looked for {slug!r} in "
              f"{', '.join(GF_DIRS)}).\n"
              "  Drop a static .ttf into system/fonts/ by hand instead, then "
              "`slides fonts check`.", file=sys.stderr)
        return 1

    weights = [int(w) for w in a.weights.split(",")] if a.weights else list(DEFAULT_WEIGHTS)
    POOL.mkdir(parents=True, exist_ok=True)
    lic = next((n for n in files if n.upper().startswith("OFL") or "LICENSE" in n.upper()), None)
    if lic:
        (POOL / f"{lic.split('.')[0]}-{slug}.txt").write_bytes(fetch(f"{base}/{urllib.parse.quote(lic)}"))

    made, family = [], None
    for ital in (False, True) if not a.no_italic else (False,):
        var = next((n for n in files if "[" in n and n.lower().endswith(".ttf")
                    and (("italic" in n.lower()) == ital)), None)
        srcs = []
        if var:
            data = fetch(f"{base}/{urllib.parse.quote(var)}")
            srcs = [(w, data) for w in weights]
        else:
            for w in weights:
                style = SUFFIX.get(w, "Regular") + ("Italic" if ital else "")
                cand = next((n for n in files
                             if n.lower().endswith((".ttf", ".otf"))
                             and n.lower().replace("-", "").replace("_", "")
                             .endswith(style.lower() + n.lower()[-4:])), None)
                if cand:
                    srcs.append((w, fetch(f"{base}/{urllib.parse.quote(cand)}")))
        for w, data in srcs:
            f = TTFont(io.BytesIO(data))
            if "fvar" in f:
                try:
                    f = instancer.instantiateVariableFont(f, {"wght": w}, inplace=False)
                except Exception as e:
                    print(f"  skip {w}{'i' if ital else ''}: {e}")
                    continue
            family = family or (
                {r.nameID: str(r) for r in f["name"].names}.get(16)
                or {r.nameID: str(r) for r in f["name"].names}.get(1) or a.family)
            if a.subset:
                opts = subset.Options(layout_features=["*"], notdef_outline=True,
                                      name_IDs=["*"], name_legacy=True,
                                      name_languages=["*"], drop_tables=["DSIG"])
                s = subset.Subsetter(options=opts)
                s.populate(text=a.subset)
                s.subset(f)
            sanitize(f, family, w, ital)
            _, _, ps, _, _ = legacy_names(family, w, ital)
            out = POOL / f"{ps}.ttf"
            f.save(str(out))
            made.append(out)

    if not made:
        print(f"{a.family}: nothing to instance at weights {weights}", file=sys.stderr)
        return 1
    print(f"{family}: wrote {len(made)} face(s) into {paths.disp(POOL)}")
    bad = 0
    for p in made:
        problems = validate(p)
        bad += bool(problems)
        mark = "\033[32m ok \033[0m" if not problems else "\033[31mBAD \033[0m"
        print(f"  {mark} {p.name:34} {p.stat().st_size / 1024:5.0f} KB")
        for m in problems:
            print(f"       \033[31m{m}\033[0m")
    print(f"\n  point a deck at it:  \"pptx\": {{\"fonts\": {{\"<BrandFace>\": \"{family}\"}}}}")
    return 1 if bad else 0


def cmd_fix(a) -> int:
    """Rewrite a deck's own fonts.css into sanitized static instances.

    A browser renders a variable font happily, so a deck can ship one for years
    and look perfect, and the pptx it exports will still tell the recipient the
    fonts cannot be installed. This is the same sanitize() the pool gets,
    applied in place to what the deck already carries. Nothing about how the
    deck renders changes: the instance at the declared weight is the same
    outline the browser was drawing.
    """
    import base64
    import io as _io

    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer

    css = pathlib.Path(a.path)
    if css.is_dir():
        css = css / "fonts.css"
    if not css.exists():
        print(f"no fonts.css at {css}", file=sys.stderr)
        return 1
    text = css.read_text()
    before = len(text)
    out, cursor, changed, skipped = [], 0, 0, 0

    for m in re.finditer(r"@font-face\s*\{(.*?)\}", text, re.S):
        blk = m.group(1)
        fam = re.search(r"font-family:\s*['\"]?([^;'\"]+)", blk)
        b64 = re.search(r"base64,([A-Za-z0-9+/=\s]+?)\)", blk)
        if not fam or not b64:
            continue
        wt = re.search(r"font-weight:\s*(\d+)", blk)
        weight = int(wt.group(1)) if wt else 400
        ital = "font-style:italic" in blk.replace(" ", "")
        raw = base64.b64decode(re.sub(r"\s", "", b64.group(1)))
        try:
            f = TTFont(_io.BytesIO(raw))
            f.flavor = None
            if "fvar" in f:
                f = instancer.instantiateVariableFont(f, {"wght": weight}, inplace=False)
            sanitize(f, fam.group(1).strip(), weight, ital)
            buf = _io.BytesIO()
            f.flavor = "woff2"
            f.save(buf)
        except Exception as e:
            print(f"  skip {fam.group(1)} {weight}: {e}")
            skipped += 1
            continue
        new = base64.b64encode(buf.getvalue()).decode()
        s, e = m.start(1) + b64.start(1), m.start(1) + b64.end(1)
        out.append(text[cursor:s])
        out.append(new)
        cursor = e
        changed += 1
        print(f"  {fam.group(1):16} {weight:3d}{'i' if ital else ' '} "
              f"{len(raw) // 1024:4d}KB -> {len(buf.getvalue()) // 1024:4d}KB")
    out.append(text[cursor:])
    if not changed:
        print("nothing to rewrite")
        return 0
    if a.dry_run:
        print(f"\n{changed} face(s) would be rewritten. Nothing written.")
        return 0
    css.write_text("".join(out))
    after = css.stat().st_size
    print(f"\nrewrote {changed} face(s) in {paths.disp(css)}"
          + (f", {skipped} skipped" if skipped else ""))
    print(f"  {before // 1024}KB -> {after // 1024}KB")
    print("  re-render the deck. On the pattern deck this moved 0.018% of pixels,")
    print("  all of it hinting on glyph edges, but look at it rather than trust that.")
    return 0


def cmd_check(a) -> int:
    faces = pool_faces()
    if not faces:
        print(f"{paths.disp(POOL)} is empty. `slides fonts add <family>` fills it.")
        return 0
    bad = 0
    print(f"\033[1m{paths.disp(POOL)}\033[0m  {len(faces)} face(s)")
    for f in faces:
        bad += bool(f["problems"])
        mark = "\033[32m ok \033[0m" if not f["problems"] else "\033[31mBAD \033[0m"
        print(f"  {mark} {f['path'].name:34} {f['family']:20} {f['weight']:3d}"
              f"{'i' if f['italic'] else ' '}  fsType {f['fsType']}")
        for m in f["problems"]:
            print(f"       \033[31m{m}\033[0m")
    print(f"\n  {len(faces) - bad} face(s) a recipient's PowerPoint will accept."
          + (f" \033[31m{bad} it will not.\033[0m" if bad else ""))
    return 1 if bad else 0


def cmd_install(a) -> int:
    """Also put the pool on this machine, for rendering rather than embedding."""
    dest = pathlib.Path(a.dest).expanduser() if a.dest else pathlib.Path.home() / ".fonts"
    dest.mkdir(parents=True, exist_ok=True)
    n = 0
    for f in pool_faces():
        shutil.copy(f["path"], dest / f["path"].name)
        n += 1
    print(f"copied {n} face(s) to {dest}")
    if shutil.which("fc-cache"):
        subprocess.run(["fc-cache", "-f", str(dest)], capture_output=True)
        print("  fc-cache refreshed")
    else:
        print("  no fc-cache here; on macOS or Windows, open the folder and install them")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="slides fonts", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="action")

    p = sub.add_parser("add", help="fetch a Google Fonts family into the pool")
    p.add_argument("family")
    p.add_argument("--weights", help=f"comma separated (default {','.join(map(str, DEFAULT_WEIGHTS))})")
    p.add_argument("--no-italic", action="store_true")
    p.add_argument("--subset", help="restrict to these characters, for a big face")
    p.set_defaults(fn=cmd_add)

    sub.add_parser("check", help="validate every face in the pool").set_defaults(fn=cmd_check)

    p = sub.add_parser("fix", help="rewrite a deck's fonts.css into sanitized static instances")
    p.add_argument("path", help="a deck folder or a fonts.css")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_fix)

    p = sub.add_parser("install", help="also install the pool on this machine")
    p.add_argument("--dest", help="where (default ~/.fonts)")
    p.set_defaults(fn=cmd_install)

    a = ap.parse_args(argv)
    if not a.action:
        return cmd_check(a)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
