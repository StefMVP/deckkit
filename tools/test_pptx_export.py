#!/usr/bin/env python3
"""Fixtures for the two defects that made the first real .pptx exports unusable.

Both shipped silently. The deck rendered correctly, the PDF was correct, the
export reported 100% editable text and every font "ok", and the file was still
wrong when somebody opened it in PowerPoint. So each case here asserts an
invariant about the exported artifact rather than about the deck.

  fonts       A deck may point four @font-face rules at one variable font and
              let the `wght` axis do the work. Chromium renders that perfectly.
              PowerPoint installs an embedded face through the system font
              loader, which reads the binary and not the CSS, so it saw four
              byte-identical faces all called "Inter Regular 400" with the same
              nameID 3 and refused every one of them with "General failure".
              Every run then fell back to a default face, which is why an
              ExtraBold headline arrived Regular.

              The invariant: no two faces in one export may share a unique id,
              each has to carry the weight and style bits its name claims, and
              every one has to pass fonts.validate_font.

  fragments   The house headline is "black text, <span>accent</span>, period",
              which is an element whose own text arrives as two text nodes with
              an inline child between them. Those nodes sit on the same visual
              row at different x. Grouping every line of an element into one
              text box turned the second node into a second paragraph, so the
              period dropped to the row below the headline and the box grew to
              two line-heights. Ten of the fourteen pages on the first deck
              checked were affected.

              The invariant: text nodes either side of an inline child keep
              their own box at their own measured x, and stay on one row.

  schema      Fixing the fonts was not enough, and this is why. PowerPoint
              still refused every font in the file, because
              CT_EmbeddedFontListEntry is an xsd:sequence and the slots were
              written in alphabetical order, so <p:bold> came before
              <p:regular>. PowerPoint does not skip an out-of-order element,
              it rejects the whole <p:embeddedFontLst>. One family with a real
              bold therefore breaks the fonts for the entire deck, and a family
              with only a regular slot cannot show the bug at all.

              The invariant: the parts of the package this exporter writes by
              hand are in schema order. Nothing else checks that, because
              nothing else here writes OOXML by hand.

Usage:  python3 tools/test_pptx_export.py
"""
import io
import pathlib
import re
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import fonts as fontpool  # noqa: E402
import pptx_export  # noqa: E402

POOL = pathlib.Path(__file__).resolve().parent.parent / "system" / "fonts"


# --------------------------------------------------------------------- fonts --
def css_with(face_bytes: bytes, family: str, weights) -> str:
    """A deck's fonts.css, pointing every weight at one file.

    This is the shape that broke: one source, several @font-face rules, the
    weight declared only in CSS. A variable font is the usual reason, and a
    static face reused across weights fails identically, which is what lets
    this fixture run off the pool instead of shipping a variable font.
    """
    import base64
    b64 = base64.b64encode(face_bytes).decode()
    return "".join(
        "@font-face{font-family:'%s';font-style:normal;font-weight:%d;"
        "src:url(data:font/woff2;base64,%s) format('woff2')}" % (family, w, b64)
        for w in weights)


def font_cases() -> list:
    """(label, ok, detail) for the font invariants."""
    src = POOL / "Figtree-Regular.ttf"
    if not src.exists():
        return [("pool has no Figtree-Regular.ttf to build a fixture from",
                 False, f"looked in {POOL}")]

    weights = [400, 500, 600, 700]
    deck = pathlib.Path(tempfile.mkdtemp())
    (deck / "fonts.css").write_text(css_with(src.read_bytes(), "Figtree", weights))
    (deck / "deck.html").write_text("<section class='slide'></section>")

    faces = pptx_export.harvest(deck)
    out = []

    out.append(("harvest returns one face per declared weight",
                len(faces) == len(weights),
                f"got {len(faces)} for {len(weights)} @font-face rules"))
    if len(faces) != len(weights):
        return out

    from fontTools.ttLib import TTFont
    seen_uid, seen_sha, bad = {}, {}, []
    for f in faces:
        tt = TTFont(io.BytesIO(f["data"]))
        nm = {r.nameID: str(r) for r in tt["name"].names}
        w = f["weight"]
        uid = nm.get(3)
        seen_uid.setdefault(uid, []).append(w)
        seen_sha.setdefault(f["sha"], []).append(w)

        want_fam, want_sub, _, _, want_bold = fontpool.legacy_names("Figtree", w, False)
        if nm.get(1) != want_fam:
            bad.append(f"{w}: family {nm.get(1)!r}, wanted {want_fam!r}")
        if nm.get(2) != want_sub:
            bad.append(f"{w}: subfamily {nm.get(2)!r}, wanted {want_sub!r}")
        if tt["OS/2"].usWeightClass != w:
            bad.append(f"{w}: usWeightClass {tt['OS/2'].usWeightClass}")
        if bool(tt["OS/2"].fsSelection & (1 << 5)) != want_bold:
            bad.append(f"{w}: fsSelection bold bit is not {want_bold}")
        if bool(tt["head"].macStyle & 1) != want_bold:
            bad.append(f"{w}: macStyle bold bit is not {want_bold}")
        for p in fontpool.validate_font(f["data"]):
            bad.append(f"{w}: {p}")

        # The name the export asks PowerPoint for has to be the name the binary
        # answers to, or the run falls back with every font reported "ok".
        asked, _ = pptx_export.face_for(f["family"], w, {}, False)
        if asked != nm.get(1):
            bad.append(f"{w}: run asks for {asked!r}, face is {nm.get(1)!r}")

    dup_uid = {k: v for k, v in seen_uid.items() if len(v) > 1}
    dup_sha = {k: v for k, v in seen_sha.items() if len(v) > 1}
    out.append(("no two faces share a unique id (nameID 3)", not dup_uid,
                f"shared by weights {list(dup_uid.values())}"))
    out.append(("no two faces are the same binary", not dup_sha,
                f"identical across weights {list(dup_sha.values())}"))
    out.append(("every face is one PowerPoint will install", not bad,
                "; ".join(bad[:6])))
    return out


# ----------------------------------------------------------------- fragments --
FRAGMENT_DECK = """<!doctype html><meta charset="utf-8"><style>
  body{margin:0}
  .slide{position:relative;width:1280px;height:720px;background:#fff;overflow:hidden}
  h1{position:absolute;left:52px;top:120px;margin:0;font:800 40px/1.2 Arial,sans-serif}
  h1 .acc{color:#2f7}
  p.wrapped{position:absolute;left:52px;top:400px;width:300px;margin:0;
            font:400 20px/1.5 Arial,sans-serif}
</style>
<section class="slide" data-name="00-frag">
  <h1>Data, engineering and product <span class="acc">work together</span>.</h1>
  <p class="wrapped">A paragraph with no inline children that has to wrap over
  several lines so the run stays one editable block.</p>
</section>
"""


def fragment_cases() -> list:
    import slides as cli
    from playwright.sync_api import sync_playwright
    binary, ld = cli.resolve_chrome()
    if ld:
        import os
        os.environ["LD_LIBRARY_PATH"] = ld
    args = ["--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"]

    deck = pathlib.Path(tempfile.mkdtemp())
    html = deck / "deck.html"
    html.write_text(FRAGMENT_DECK)
    model, _ = pptx_export.extract(deck, html, 1, False,
                                   (sync_playwright, binary, args))[:2]

    items = [i for i in model[0]["items"] if i["kind"] == "text"]
    h1 = next((i for i in items if i["tag"] == "h1"), None)
    wrapped = next((i for i in items if i["tag"] == "p"), None)
    out = []
    if not h1 or not wrapped:
        return [("the fixture produced an h1 and a p", False,
                 f"tags found: {[i['tag'] for i in items]}")]

    # The h1 owns two text nodes: the lead-in and the trailing period.
    frags = {l.get("frag") for l in h1["lines"]}
    out.append(("text either side of an inline child gets its own fragment id",
                len(frags) == 2, f"fragment ids on the h1: {sorted(frags)}"))

    ys = {round(l["y"], 1) for l in h1["lines"]}
    out.append(("both fragments stay on one visual row", len(ys) == 1,
                f"rows: {sorted(ys)}"))

    period = [l for l in h1["lines"] if l["text"].strip() == "."]
    lead = [l for l in h1["lines"] if l["text"].startswith("Data")]
    out.append(("the trailing period is captured, to the right of the lead-in",
                bool(period) and bool(lead) and period[0]["x"] > lead[0]["x"],
                f"period at x={period[0]['x'] if period else None}, "
                f"lead-in at x={lead[0]['x'] if lead else None}"))

    # A run with no inline children must NOT be split, or every wrapped
    # paragraph in the deck stops being one editable block.
    wfrags = {l.get("frag") for l in wrapped["lines"]}
    out.append(("a wrapped run with no inline child stays one fragment",
                len(wrapped["lines"]) > 1 and len(wfrags) == 1,
                f"{len(wrapped['lines'])} lines across fragment ids {sorted(wfrags)}"))
    return out


# -------------------------------------------------------------------- schema --
# Both are xsd:sequence in ECMA-376, so the order is part of the format rather
# than a convention. Only the entries this exporter writes by hand are listed.
FONT_SLOT_ORDER = ["regular", "bold", "italic", "boldItalic"]
PRESENTATION_ORDER = [
    "sldMasterIdLst", "notesMasterIdLst", "handoutMasterIdLst", "sldIdLst",
    "sldSz", "notesSz", "smartTags", "embeddedFontLst", "custShowLst",
    "photoAlbum", "custDataLst", "kinsoku", "defaultTextStyle",
    "modifyVerifier", "extLst",
]

SCHEMA_DECK = """<!doctype html><meta charset="utf-8">
<link rel="stylesheet" href="fonts.css">
<style>
  body{margin:0}
  .slide{position:relative;width:1280px;height:720px;background:#fff;overflow:hidden}
  h1{position:absolute;left:52px;top:120px;margin:0;font:700 40px/1.2 Figtree,sans-serif}
  p{position:absolute;left:52px;top:300px;margin:0;font:400 20px/1.5 Figtree,sans-serif}
</style>
<section class="slide" data-name="00-schema">
  <h1>A heading set in the bold weight</h1>
  <p>A paragraph set in the regular weight, so the family needs both slots.</p>
</section>
"""


def schema_cases() -> list:
    """Export a deck whose family needs a bold AND a regular, then read it back.

    A family with only a regular slot cannot expose an ordering bug, so the
    fixture has to be one that genuinely needs two.
    """
    import base64
    import os
    import zipfile

    import slides as cli
    from playwright.sync_api import sync_playwright
    binary, ld = cli.resolve_chrome()
    if ld:
        os.environ["LD_LIBRARY_PATH"] = ld
    args = ["--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"]

    reg, bold = POOL / "Figtree-Regular.ttf", POOL / "Figtree-Bold.ttf"
    if not reg.exists() or not bold.exists():
        return [("pool has Figtree Regular and Bold to build a fixture from",
                 False, f"looked in {POOL}")]

    deck = pathlib.Path(tempfile.mkdtemp())
    (deck / "deck.html").write_text(SCHEMA_DECK)
    (deck / "fonts.css").write_text("".join(
        "@font-face{font-family:'Figtree';font-style:normal;font-weight:%d;"
        "src:url(data:font/ttf;base64,%s) format('truetype')}"
        % (w, base64.b64encode(p.read_bytes()).decode())
        for w, p in ((400, reg), (700, bold))))

    target = deck / "out.pptx"
    # run() reports to stdout for a human at the CLI. Here it would bury the
    # one line this file is supposed to print.
    import contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        pptx_export.run(deck, (sync_playwright, binary, args), scale=1,
                        out=str(target))

    z = zipfile.ZipFile(target)
    pres = z.read("ppt/presentation.xml").decode()
    out = []

    lst = re.search(r"<p:embeddedFontLst>.*?</p:embeddedFontLst>", pres, re.S)
    out.append(("the export embedded a font list at all", bool(lst),
                "no <p:embeddedFontLst> in presentation.xml"))
    if not lst:
        return out

    entries = re.findall(r"<p:embeddedFont>.*?</p:embeddedFont>", lst.group(), re.S)
    two = [e for e in entries
           if len(re.findall(r"<p:(regular|bold|italic|boldItalic)\b", e)) > 1]
    out.append(("a family with more than one slot is present, or this proves nothing",
                bool(two), f"{len(entries)} entries, none with two slots"))

    wrong = []
    for e in entries:
        face = re.search(r'typeface="([^"]+)"', e)
        slots = re.findall(r"<p:(regular|bold|italic|boldItalic)\b", e)
        want = [s for s in FONT_SLOT_ORDER if s in slots]
        if slots != want:
            wrong.append(f"{face.group(1) if face else '?'}: {slots}, schema wants {want}")
    out.append(("every embeddedFont lists its slots in schema order", not wrong,
                "; ".join(wrong)))

    body = pres.split("<p:presentation", 1)[1]
    kids = [k for k in re.findall(r"<p:(\w+)[ />]", body) if k in PRESENTATION_ORDER]
    idx = [PRESENTATION_ORDER.index(k) for k in kids]
    out.append(("presentation.xml children are in schema order", idx == sorted(idx),
                f"{kids} -> {idx}"))

    # The relationship a slot points at has to resolve, or PowerPoint has a
    # font list referring to nothing.
    rels = z.read("ppt/_rels/presentation.xml.rels").decode()
    have = set(re.findall(r'Id="([^"]+)"', rels))
    names = set(z.namelist())
    missing = []
    for rid in re.findall(r'<p:(?:regular|bold|italic|boldItalic) r:id="([^"]+)"', lst.group()):
        if rid not in have:
            missing.append(f"{rid} has no relationship")
    for tgt in re.findall(r'Target="(fonts/[^"]+)"', rels):
        if f"ppt/{tgt}" not in names:
            missing.append(f"{tgt} is not in the package")
    out.append(("every slot resolves to a font part that exists", not missing,
                "; ".join(missing)))

    # And the parts themselves have to be EOT rather than the font on its own.
    # This is the end-to-end version of eot_cases: it reads what a real export
    # actually put in the package.
    raw, broken = [], []
    for n in (x for x in z.namelist() if x.endswith(".fntdata")):
        d = z.read(n)
        if d[:4] in SFNT_TAGS:
            raw.append(n)
            continue
        try:
            pptx_export.eot_unwrap(d)
        except Exception as e:
            broken.append(f"{n}: {e}")
    out.append(("every .fntdata part in the package is EOT", not raw,
                f"{len(raw)} part(s) are a bare font file: {raw[:3]}"))
    out.append(("every EOT part parses back to its font", not broken,
                "; ".join(broken[:3])))
    return out


# ----------------------------------------------------------------------- eot --
# The defect that survived both earlier rounds of fixes, because it is not in
# the font and not in the XML. A .fntdata part is EOT, a Microsoft header
# wrapped around the font, and PowerPoint converts it back to TrueType to
# install it. We wrote the bare .ttf, so PowerPoint could not read the part at
# all and every run in the deck fell back. Nothing about the font is wrong in
# that state, which is why fonts.validate_font passed, the OpenType Sanitizer
# passed, and three rounds of checking the font found nothing.
SFNT_TAGS = (b"\x00\x01\x00\x00", b"OTTO", b"true", b"ttcf")


def eot_cases() -> list:
    """(label, ok, detail) for the container the font travels in."""
    import struct
    src = POOL / "Figtree-Bold.ttf"
    if not src.exists():
        return [("pool has Figtree-Bold.ttf to build a fixture from", False,
                 f"looked in {POOL}")]
    sfnt = src.read_bytes()
    part = pptx_export.eot_wrap(sfnt)
    out = []

    out.append(("an EOT part is not a bare sfnt file",
                part[:4] not in SFNT_TAGS,
                f"part starts {part[:4]!r}, which is a font file rather than EOT"))

    magic = struct.unpack_from("<H", part, 34)[0]
    out.append(("the magic number is 0x504C", magic == 0x504C, f"got {magic:#06x}"))

    total, fontsize, version, flags = struct.unpack("<4L", part[:16])
    out.append(("EOTSize is the real length of the part", total == len(part),
                f"header says {total}, part is {len(part)}"))
    out.append(("FontDataSize is the real length of the font",
                fontsize == len(sfnt), f"header says {fontsize}, font is {len(sfnt)}"))
    out.append(("Flags is 0, so the font data is neither compressed nor obfuscated",
                flags == 0, f"flags {flags:#x}"))

    out.append(("the font comes back out byte for byte",
                pptx_export.eot_wrap(sfnt) and pptx_export.eot_unwrap(part) == sfnt,
                "eot_unwrap did not return the input"))

    # The header repeats weight and italic, and a reader may trust those over
    # the font, so they cannot disagree with what sanitize() wrote.
    from fontTools.ttLib import TTFont
    tt = TTFont(io.BytesIO(sfnt))
    weight = struct.unpack_from("<L", part, 28)[0]
    italic = part[27]
    out.append(("the header weight matches the font",
                weight == tt["OS/2"].usWeightClass,
                f"header {weight}, font {tt['OS/2'].usWeightClass}"))
    out.append(("the header italic bit matches the font",
                italic == (1 if tt["head"].macStyle & 2 else 0),
                f"header {italic}, macStyle {tt['head'].macStyle}"))
    return out


# ------------------------------------------------------------------- overlap --
# The accent span in the middle of a headline rather than at the end of it, which
# is the shape that broke after the fragment fix. The text after the span starts
# where the span ended and then wraps back to the margin, so its lines do not
# share a left edge. Lines in one box are paragraphs stacked at the box's left
# edge, so grouping those pulled the indented line back to the margin and painted
# it over the span. A deck author cannot see this coming and should not have to.
OVERLAP_DECK = """<!doctype html><meta charset="utf-8">
<link rel="stylesheet" href="fonts.css">
<style>
  body{margin:0}
  .slide{position:relative;width:1280px;height:720px;background:#fff;overflow:hidden}
  h1{position:absolute;left:52px;top:120px;width:940px;margin:0;
     font:700 54px/1.15 Figtree,sans-serif}
  h1 .t{color:#2b7a5b}
  p{position:absolute;left:52px;top:420px;width:420px;margin:0;
    font:400 15px/1.5 Figtree,sans-serif}
  p b{font-weight:700}
</style>
<section class="slide" data-name="00-overlap">
  <h1>Of everything you heard today,<br><span class="t">what most resonated</span> with each of you?</h1>
  <p><b>Every program sets its own baseline and settlement rules.</b> A new one meant
  an engineer changing code, and finance and operations settling from different numbers.</p>
</section>
"""


def overlap_cases() -> list:
    import contextlib
    import os

    import slides as cli
    from playwright.sync_api import sync_playwright
    binary, ld = cli.resolve_chrome()
    if ld:
        os.environ["LD_LIBRARY_PATH"] = ld
    args = ["--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"]

    reg, bold = POOL / "Figtree-Regular.ttf", POOL / "Figtree-Bold.ttf"
    if not reg.exists() or not bold.exists():
        return [("pool has Figtree Regular and Bold to build a fixture from", False,
                 f"looked in {POOL}")]

    import base64
    deck = pathlib.Path(tempfile.mkdtemp())
    (deck / "deck.html").write_text(OVERLAP_DECK)
    (deck / "fonts.css").write_text("".join(
        "@font-face{font-family:'Figtree';font-style:normal;font-weight:%d;"
        "src:url(data:font/ttf;base64,%s) format('truetype')}"
        % (w, base64.b64encode(p.read_bytes()).decode())
        for w, p in ((400, reg), (700, bold))))

    launch = (sync_playwright, binary, args)
    model, shots = pptx_export.extract(deck, deck / "deck.html", 1, False, launch)[:2]
    target = deck / "out.pptx"
    with contextlib.redirect_stdout(io.StringIO()):
        stats = pptx_export.build(model, shots, target, deck, "hybrid", {}, {},
                                  "block", False)
    out = []

    # The fixture has to actually contain the shape, or it proves nothing.
    h1 = next((i for i in model[0]["items"]
               if i["kind"] == "text" and i["tag"] == "h1"), None)
    wraps = h1 and len({round(l["x"], 1) for l in h1["lines"]}) > 1
    out.append(("the fixture headline really does wrap to a different x",
                bool(wraps),
                f"h1 line x values: {sorted({round(l['x'], 1) for l in h1['lines']}) if h1 else None}"))

    out.append(("no two text lines are placed on top of each other",
                not stats["collide"],
                "; ".join(f"{n}: {a!r} over {b!r} ({ar}px2)"
                          for n, a, b, ar in stats["collide"][:3])))

    # And the detector has to be capable of firing, or the case above is vacuous.
    fake = {"s": [(52, 100, 300, 40, "a"), (52, 100, 300, 40, "b")]}
    out.append(("the overlap detector fires on two rects in the same place",
                bool(pptx_export.overlaps(fake)),
                "overlaps() returned nothing for two identical rects"))
    # A short last line beside a following run is legal and must not fire, which
    # is the false positive that comparing box bounds instead of lines produced.
    ok = {"s": [(52, 100, 35, 18, "rules."), (90, 100, 275, 18, "A new one meant")]}
    out.append(("a run starting after a short line does not fire",
                not pptx_export.overlaps(ok),
                f"flagged {pptx_export.overlaps(ok)}"))
    return out



def svg_label_cases() -> list:
    import base64
    import contextlib
    import slides as cli
    from PIL import Image
    from pptx import Presentation
    reg = POOL / "Figtree-Regular.ttf"
    with tempfile.TemporaryDirectory() as tmp:
        deck = pathlib.Path(tmp)
        font = base64.b64encode(reg.read_bytes()).decode()
        markup = """<!doctype html><style>
        @font-face{font-family:Figtree;src:url(data:font/ttf;base64,FONTDATA)}
        body{margin:0}.slide{width:1280px;height:720px;background:white}
        p{position:absolute;left:40px;top:300px;font:19px Figtree}
        svg{width:600px;height:200px}text{font-family:Figtree}
        </style><section class="slide" data-name="01-chart">
        <svg viewBox="0 0 300 100"><rect x="10" y="70" width="100" height="8" fill="#ff0000"/>
        <text x="130" y="38" font-size="12" fill="#123456" text-anchor="end">9.47%</text>
        <text x="280" y="38" font-size="12" fill="#123456" text-anchor="middle">8.54%</text>
        <text x="100" y="90" font-size="9" transform="rotate(20 100 90)">angled</text>
        </svg><p>Precise 14.25 point text</p></section>""".replace("FONTDATA",font)
        (deck / "deck.html").write_text(markup)
        sync, binary = cli.playwright(False)
        model, shots = pptx_export.extract(deck,deck / "deck.html",1,False,
                                          (sync,binary,cli.CHROME_ARGS))
        labels = [i for i in model[0]["items"] if i.get("tag")=="svg-text"]
        target = deck / "test.pptx"
        pptx_export.build(model,shots,target,deck,"hybrid",{}, {},"block")
        prs = Presentation(target)
        texts = [sh.text for sh in prs.slides[0].shapes if sh.has_text_frame]
        sizes = [r.font.size.pt for sh in prs.slides[0].shapes if sh.has_text_frame
                 for p in sh.text_frame.paragraphs for r in p.runs
                 if r.text.startswith("Precise")]
        bg = Image.open(io.BytesIO(shots["01-chart"])).convert("RGB")
        return [
            ("plain SVG labels become native text",len(labels)==2 and
             "9.47%" in texts and "8.54%" in texts,repr(texts)),
            ("SVG viewBox scaling reaches native font size",all(abs(i["sizePt"]-18)<.01 for i in labels),repr(labels)),
            ("angled SVG labels remain in the raster",not any("angled" in t for t in texts),repr(texts)),
            ("claimed SVG labels are absent from the background",all(px==(255,255,255) for px in bg.crop((100,30,580,90)).getdata()),"label area must be white"),
            ("chart geometry remains in the background",bg.getpixel((50,145))==(255,0,0),repr(bg.getpixel((50,145)))),
            ("quarter-point font sizes survive OOXML",sizes==[14.25],repr(sizes)),
        ]


def run() -> int:
    groups = [("font", font_cases), ("eot", eot_cases)]
    try:
        groups.append(("fragment", fragment_cases))
        groups.append(("schema", schema_cases))
        groups.append(("overlap", overlap_cases))
        groups.append(("svg-label", svg_label_cases))
    except Exception:
        pass

    total, failures = 0, []
    for label, fn in groups:
        try:
            cases = fn()
        except Exception as e:
            failures.append(f"{label} cases could not run: {e}")
            continue
        for name, ok, detail in cases:
            total += 1
            if not ok:
                failures.append(f"{name}: {detail}")

    print(f"{total} pptx export cases")
    for f in failures:
        print("  FAIL " + f)
    if not failures:
        print("  all pass")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(run())
