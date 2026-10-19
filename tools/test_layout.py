#!/usr/bin/env python3
"""Fixtures for the geometry checks in check_layout.py.

Same discipline as test_lint.py, and for the same reason. Every check here
opened its life excluding `<svg>` wholesale, because one diagonal `<path>`
reports a bounding box covering the whole diagram and every label inside it
looked occluded. That exclusion made the linter silent on the one slide type
this repo insists on. Sampling the real ink brings it back, and the only thing
that keeps a rule like that switched on is a negative fixture for every false
positive it has produced.

The negative cases are the valuable half. Each is a shape this repo actually
draws, and each one used to fire:

  a numbered badge riding on a ring        the ring crosses the label, and the
                                           badge is painted over the ring
  a label centered in a filled node        same, with the label as HTML on top
  a box outline around its own caption     the outline is the caption's frame
  a rule under a heading                   flush, and deliberate

Usage:  python3 tools/test_layout.py
"""
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import check_layout  # noqa: E402

PAGE = """<!doctype html><meta charset="utf-8"><style>
  body{margin:0;font:16px/1.4 Arial,sans-serif}
  .slide{position:relative;width:1280px;height:720px;background:#fff;overflow:hidden}
  svg{position:absolute;left:0;top:0}
  .lbl{position:absolute;font-size:15px;font-weight:700;color:#fff;
       width:92px;text-align:center}
</style>
%s
"""


MARK = ("data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")


def slide(name, body, nofoot=False):
    attr = " data-nofoot" if nofoot else ""
    return f'<section class="slide" data-name="{name}"{attr}>{body}</section>'


# Each case is (name, body, must-fire kinds, must-not-fire kinds).
CASES = [
    # ---------------------------------------------------------------- fires --
    # The complaint from 24 August: "'The agents / in parallel' is overlapping
    # the arrow. it looks good just gotta fix the layout". A naked label with an
    # arrow drawn straight through it, which is what that was.
    ("an arrow drawn through a naked label",
     '<svg width="600" height="300">'
     '<path d="M40 150 L560 150" stroke="#333" stroke-width="3" fill="none"/>'
     '<text x="240" y="155" font-size="18" fill="#111">The agents in parallel</text>'
     '</svg>',
     ["ink"], []),

    # A filled panel drawn AFTER the label it covers. In SVG that is paint
    # order, so the label is simply gone.
    ("a filled rect painted over the label under it",
     '<svg width="600" height="300">'
     '<text x="120" y="150" font-size="18" fill="#111">Hidden underneath</text>'
     '<rect x="100" y="120" width="260" height="50" fill="#16215C"/>'
     '</svg>',
     ["ink"], []),

    # ------------------------------------------------------------ stays quiet --
    # the energy demo deck's 03-cycle and the bank deck's 94-closedloop. The ring runs
    # exactly through the badge, which is the whole point of the drawing, and
    # the badge is opaque and painted after it.
    ("a numbered badge riding on a ring",
     '<svg width="600" height="400">'
     '<ellipse cx="300" cy="200" rx="200" ry="120" fill="none" '
     'stroke="#16215C" stroke-width="6"/>'
     '<circle cx="300" cy="80" r="18" fill="#fff" stroke="#16215C" stroke-width="2"/>'
     '<text x="295" y="86" font-size="14" fill="#16215C">2</text>'
     '</svg>',
     [], ["ink"]),

    # Same shape with the label as HTML positioned over the node, which is how
    # deck 10 draws it. The label box is 2px wider than the node, so the plate
    # test has to work on glyph ink rather than the line box.
    ("an HTML label centered on a filled node",
     '<div style="position:relative;width:600px;height:400px">'
     '<svg width="600" height="400">'
     '<circle cx="300" cy="200" r="118" fill="none" stroke="#EDEFF3" stroke-width="7"/>'
     '<circle cx="300" cy="82" r="46" fill="#16215C"/>'
     '</svg>'
     '<div class="lbl" style="left:254px;top:74px">Build</div>'
     '</div>',
     [], ["ink"]),

    # The outline around a caption is the caption's own frame. Its perimeter is
    # nowhere near the glyphs, which is exactly what sampling the outline rather
    # than the bounding box proves.
    ("a stroked box around its own caption",
     '<svg width="600" height="300">'
     '<rect x="100" y="120" width="260" height="50" fill="none" '
     'stroke="#16215C" stroke-width="2"/>'
     '<text x="120" y="150" font-size="18" fill="#111">Inside its own box</text>'
     '</svg>',
     [], ["ink"]),

    # A rule sitting flush under a heading. House pattern, and its line rect
    # touches the text rect.
    ("a rule flush under a heading",
     '<svg width="600" height="300">'
     '<text x="100" y="150" font-size="18" fill="#111">Section heading</text>'
     '<line x1="100" y1="156" x2="400" y2="156" stroke="#CC0000" stroke-width="3"/>'
     '</svg>',
     [], ["ink"]),

    # The deliberate case, opted out on the svg itself.
    ("data-overlap-ok on the svg silences it",
     '<svg width="600" height="300" data-overlap-ok>'
     '<path d="M40 150 L560 150" stroke="#333" stroke-width="3" fill="none"/>'
     '<text x="240" y="155" font-size="18" fill="#111">Deliberately layered</text>'
     '</svg>',
     [], ["ink"]),

    # An arrow that grazes a descender is not a defect. Three sampled points is
    # the floor, and a line clipping the very bottom of one line of type stays
    # under it.
    ("an arrow passing just clear of the type",
     '<svg width="600" height="300">'
     '<path d="M40 175 L560 175" stroke="#333" stroke-width="2" fill="none"/>'
     '<text x="240" y="150" font-size="18" fill="#111">Clear of the line</text>'
     '</svg>',
     [], ["ink"]),

    # ---------------------------------------------------------------- dead --
    # "Content stopping 150px above the footer means the slide is mis-sized.
    # `check` will never tell you: the geometry is legal." It does now.
    ("content stopping well above the footer",
     '<h1 style="margin:40px 0 0 60px">A page that ran out</h1>'
     '<div style="margin:20px 60px;height:180px;background:#eef"></div>'
     '<div class="foot" style="position:absolute;left:60px;right:60px;bottom:20px;'
     'height:44px;background:#33f"></div>',
     ["dead"], []),

    ("a page that fills its own height",
     '<h1 style="margin:40px 0 0 60px">A page that carries its weight</h1>'
     '<div style="margin:20px 60px;height:480px;background:#eef"></div>'
     '<div class="foot" style="position:absolute;left:60px;right:60px;bottom:20px;'
     'height:44px;background:#33f"></div>',
     [], ["dead"]),

    # A poster page is deliberately thin, and `data-nofoot` is how this repo
    # already says so.
    ("data-nofoot opts a poster page out",
     '<h1 style="margin:40px 0 0 60px">One line, on purpose</h1>'
     '<div style="margin:20px 60px;height:120px;background:#eef"></div>',
     [], ["dead"]),

    # ---------------------------------------------------------------- mark --
    # R16 reads the markup for `img.clogo` and passes as soon as it is there.
    # The first deck written to that convention set it 30px tall on the content
    # pages and 38px on the cover, which is a 75px-wide wordmark on a 1280px
    # canvas. Static checking cannot see that; laid-out geometry can.
    ("a client mark too small on a content page",
     '<div class="brand" style="position:absolute;top:52px;left:52px">'
     '<img class="clogo" src="' + MARK + '" style="height:30px;width:75px">'
     '</div>'
     '<h1 style="margin:120px 0 0 52px">A page with a favicon for a logo</h1>',
     ["mark"], []),

    ("a client mark too small on a cover",
     '<img class="clogo-w" src="' + MARK + '" '
     'style="position:absolute;top:52px;left:52px;height:38px;width:95px">'
     '<h1 style="margin:300px 0 0 52px">Cover</h1>',
     ["mark"], []),

    # ------------------------------------------------------------ stays quiet --
    ("a client mark sized to be read",
     '<div class="brand" style="position:absolute;top:52px;left:52px">'
     '<img class="clogo" src="' + MARK + '" style="height:44px;width:110px">'
     '</div>'
     '<h1 style="margin:120px 0 0 52px">A page wearing its client mark</h1>',
     [], ["mark"]),

    # Light and dark twins of the same lockup ship in the same deck and one of
    # them is always display:none. Measuring the hidden one reports 0px, which
    # is how a rule like this becomes noise on every deck that does it right.
    ("the hidden twin of a light and dark lockup",
     '<div class="brand" style="position:absolute;top:52px;left:52px">'
     '<img class="clogo" src="' + MARK + '" style="height:44px;width:110px">'
     '<img class="clogo-w" src="' + MARK + '" style="display:none;height:44px">'
     '</div>'
     '<h1 style="margin:120px 0 0 52px">Both marks, one shown</h1>',
     [], ["mark"]),

    # The escape hatch, for a deck whose mark is a small square glyph on
    # purpose rather than a wordmark.
    ("data-mark-ok on the mark silences it",
     '<div class="brand" style="position:absolute;top:52px;left:52px">'
     '<img class="clogo" data-mark-ok src="' + MARK + '" style="height:26px;width:26px">'
     '</div>'
     '<h1 style="margin:120px 0 0 52px">A deliberately small glyph</h1>',
     [], ["mark"]),
]

# The nofoot case has to carry the attribute on the <section> itself.
NOFOOT = {"data-nofoot opts a poster page out",
          "a client mark too small on a cover"}


def run():
    body = "".join(slide(f"{i:02d}-{n.replace(' ', '-')[:28]}", b, n in NOFOOT)
                   for i, (n, b, _, _) in enumerate(CASES))
    tmp = pathlib.Path(tempfile.mkdtemp()) / "deck.html"
    tmp.write_text(PAGE % body)

    raw = check_layout.analyze(tmp)
    by_slide = {r["name"]: {i["kind"] for i in r["issues"]} for r in raw["results"]}

    failures = []
    for i, (name, _, must, must_not) in enumerate(CASES):
        key = f"{i:02d}-{name.replace(' ', '-')[:28]}"
        got = by_slide.get(key, set())
        for kind in must:
            if kind not in got:
                failures.append(f"{name}: expected {kind}, got {sorted(got) or 'nothing'}")
        for kind in must_not:
            if kind in got:
                failures.append(f"{name}: {kind} fired and should not have")

    print(f"{len(CASES)} layout cases")
    for f in failures:
        print("  FAIL " + f)
    if not failures:
        print("  all pass")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(run())
