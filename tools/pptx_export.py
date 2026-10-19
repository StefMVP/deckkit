#!/usr/bin/env python3
"""
pptx - export a deck to a real PowerPoint file.

There are three ways to put an HTML deck into PowerPoint and the only difference
that matters is what the person who opens it can do with the result:

  image    one full-bleed PNG per slide. Pixel-exact, and every word on it is a
           picture. This is what every html-to-pptx converter ships, and it is
           why nobody trusts pptx export.
  hybrid   the graphics are that same PNG and the text is real PowerPoint text,
           placed where the browser put it. Looks identical, and the copy is
           selectable, searchable, spell-checkable, translatable and editable.
           This is the default.
  native   hybrid, plus leaf boxes and images emitted as real shapes and
           pictures. Experimental: fidelity never drops below hybrid because
           anything not claimed is still in the residual PNG underneath.

The geometry is exact by construction rather than fitted. The deck canvas is
1280x720 CSS px, a 16:9 PowerPoint slide is 13.333x7.5in, and CSS px are 1/96in,
so one px is exactly 9525 EMU. Nothing is scaled and no ratio is guessed.

What is measured in the browser and carried over:

  - the exact line breaks Chromium chose, baked in as hard breaks, so a
    substituted font cannot re-wrap a headline
  - line-box geometry, so vertical placement survives different font metrics:
    each line is centered in a box exactly one line-height tall
  - font family, size in points, weight, italic, color with alpha, letter
    spacing in 1/100pt, text-align, and text-transform applied for real, since
    PowerPoint has no such property
  - hyperlinks, and speaker notes from data-notes

Known gaps, all of them printed by --report rather than hidden:
  - fonts substitute unless the recipient has them. See `fonts` in deck.json.
  - text painted with background-clip:text stays in the PNG, on purpose.
  - native mode claims leaf boxes only, so nothing can cover a sibling.
"""
import argparse
import base64
import hashlib
import io
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import paths  # noqa: E402
import variants  # noqa: E402

EMU_PER_PX = 9525          # 914400 EMU/in / 96 px/in, exact
CANVAS_W, CANVAS_H = 1280, 720

# PowerPoint has no font-weight. A family with more than two weights is
# installed as several families ("Poppins", "Poppins SemiBold", "Poppins
# ExtraBold") and that suffixed name is what a run has to ask for. Asking for
# the base family with b="1" instead gets the 700 face, which is why the first
# version of this rendered an 800 headline noticeably lighter and wider than the
# deck. Override per deck in deck.json under "pptx": {"fonts": {...}}.
WEIGHT_SUFFIX = {100: "Thin", 200: "ExtraLight", 300: "Light", 500: "Medium",
                 600: "SemiBold", 800: "ExtraBold", 900: "Black"}


def face_for(family: str, weight: int, fonts: dict, flat: bool) -> tuple:
    """(typeface, bold). `fonts` maps either "Family" or "Family:weight"."""
    exact = fonts.get(f"{family}:{weight}")
    if exact:
        return exact, False
    family = fonts.get(family, family)
    if flat:
        return family, weight >= 600
    if weight >= 700 and weight < 750:
        return family, True
    suffix = WEIGHT_SUFFIX.get(weight)
    if suffix:
        return f"{family} {suffix}", False
    return family, weight >= 600


# ------------------------------------------------------------------ extract --

# Runs in the page. Returns one record list per slide, in document order, plus
# the ids of every element whose text we claimed so the background pass can
# hide exactly those and nothing else.
EXTRACT_JS = r"""
() => {
  const px = v => parseFloat(v) || 0;
  const rgba = s => {
    const m = /rgba?\(([^)]+)\)/.exec(s || '');
    if (!m) return null;
    const p = m[1].split(',').map(x => parseFloat(x));
    return {r: p[0]|0, g: p[1]|0, b: p[2]|0, a: p.length > 3 ? p[3] : 1};
  };
  const cap = s => s.replace(/\b\w/g, c => c.toUpperCase());
  let seq = 0;
  const CAND = [];
  const TEXTOK = new Set();
  const IMGOK = new Map();

  function transform(raw, tt) {
    if (tt === 'uppercase') return raw.toUpperCase();
    if (tt === 'lowercase') return raw.toLowerCase();
    if (tt === 'capitalize') return cap(raw);
    return raw;
  }

  // Visual lines of one element's own text, as Chromium laid them out.
  // Character rects give the font box; the CSS line box is that box grown to
  // line-height around the same center, which is what PowerPoint anchors to.
  // A house headline is "black text, <span>accent phrase</span>, black period",
  // so the element's own text arrives as two text nodes with an inline child
  // between them. Those two nodes are on the SAME visual row at different x,
  // and grouping every line of the element into one box made the second node a
  // second paragraph: the period dropped to the row below the headline and the
  // box grew to two line-heights. Ten of fourteen pages on the first deck
  // checked had it. So each text node keeps its own fragment id, and a fragment
  // is what becomes a box. A fragment that genuinely wraps still stacks its
  // lines in one box, which is what keeps a paragraph editable as a paragraph.
  function textLines(el, cs, origin) {
    const lh = px(cs.lineHeight) || px(cs.fontSize) * 1.2;
    const tt = cs.textTransform;
    const lines = [];
    let frag = 0;
    for (const node of el.childNodes) {
      if (node.nodeType !== 3) continue;
      const raw = node.textContent;
      if (!raw.trim()) continue;
      frag++;
      const shown = transform(raw, tt);
      const range = document.createRange();
      let cur = null;
      for (let i = 0; i < raw.length; i++) {
        range.setStart(node, i);
        range.setEnd(node, i + 1);
        const r = range.getBoundingClientRect();
        const ch = shown.length === raw.length ? shown[i] : raw[i];
        // Collapsed whitespace: a source newline and its indent are one space
        // on screen, and pasting the raw run into a text box would print them.
        if (r.width === 0 && r.height === 0) {
          if (cur && !/\s$/.test(cur.text)) cur.text += ' ';
          continue;
        }
        const put = /\s/.test(ch) ? ' ' : ch;
        // Measure the glyphs, not the spaces. The text of a line is written out
        // with its leading and trailing whitespace stripped, so if the box were
        // placed at the left edge of a leading space the first glyph would land
        // one space to the left of where the browser drew it. A fragment that
        // follows an inline sibling always starts with that space, which is why
        // "resonated with" came out as "resonatedwith".
        if (!cur || Math.abs(r.top - cur.rtop) > 1.5) {
          cur = {rtop: r.top, top: r.top, bottom: r.bottom,
                 inkL: null, inkR: null, text: put, frag};
          lines.push(cur);
        } else {
          cur.top = Math.min(cur.top, r.top);
          cur.bottom = Math.max(cur.bottom, r.bottom);
          if (put !== ' ' || !/\s$/.test(cur.text)) cur.text += put;
        }
        if (put !== ' ') {
          cur.inkL = cur.inkL === null ? r.left : Math.min(cur.inkL, r.left);
          cur.inkR = cur.inkR === null ? r.right : Math.max(cur.inkR, r.right);
        }
      }
    }
    // A line with no glyphs at all, only collapsed whitespace, has nothing to
    // measure and nothing to say, so it goes before the geometry is computed.
    return lines.filter(l => l.inkL !== null &&
                             l.text.replace(/^\s+|\s+$/g, '').length > 0)
      .map(l => {
        const mid = (l.top + l.bottom) / 2;
        return {
          text: l.text.replace(/^\s+|\s+$/g, ''),
          x: l.inkL - origin.left,
          y: mid - lh / 2 - origin.top,
          w: Math.max(l.inkR - l.inkL, 1),
          h: lh,
          frag: l.frag,
        };
      });
  }

  // Vertical rails and rotated tags. Grouping characters by their top edge is
  // the right way to find line breaks in horizontal text and exactly the wrong
  // way here: every glyph in a vertical label has its own top, so each one came
  // out as a separate line and "THE GAP" exported as six stacked letters.
  // PowerPoint has no writing-mode, it has shape rotation, so these become one
  // unrotated box the size of the text, centered on what is painted, plus a
  // rotation. Anything that is not a clean quarter turn is left in the raster
  // layer untouched, which is always available as the answer.
  function angleOf(cs) {
    let a = 0;
    const wm = cs.writingMode || 'horizontal-tb';
    if (wm.indexOf('vertical') === 0) a = 90;
    if (cs.transform && cs.transform !== 'none') {
      const m = new DOMMatrixReadOnly(cs.transform);
      a += Math.round(Math.atan2(m.b, m.a) * 180 / Math.PI);
    }
    return ((a % 360) + 360) % 360;
  }

  function rotatedRun(el, cs, origin, ang) {
    const lh = px(cs.lineHeight) || px(cs.fontSize) * 1.2;
    let text = '';
    let bb = null;
    for (const node of el.childNodes) {
      if (node.nodeType !== 3 || !node.textContent.trim()) continue;
      text += transform(node.textContent, cs.textTransform);
      const range = document.createRange();
      range.selectNodeContents(node);
      const r = range.getBoundingClientRect();
      if (r.width === 0 && r.height === 0) continue;
      bb = bb ? {l: Math.min(bb.l, r.left), t: Math.min(bb.t, r.top),
                 r: Math.max(bb.r, r.right), b: Math.max(bb.b, r.bottom)}
              : {l: r.left, t: r.top, r: r.right, b: r.bottom};
    }
    text = text.replace(/\s+/g, ' ').trim();
    if (!text || !bb) return null;
    // Along the reading direction for a quarter turn, that is the painted height.
    const len = bb.b - bb.t;
    const cx = (bb.l + bb.r) / 2 - origin.left;
    const cy = (bb.t + bb.b) / 2 - origin.top;
    return {text, x: cx - len / 2, y: cy - lh / 2, w: len, h: lh, rot: ang,
            frag: 1};
  }

  function borderOf(cs) {
    const w = ['Top', 'Right', 'Bottom', 'Left'].map(s => px(cs['border' + s + 'Width']));
    const c = ['Top', 'Right', 'Bottom', 'Left'].map(s => cs['border' + s + 'Color']);
    const st = ['Top', 'Right', 'Bottom', 'Left'].map(s => cs['border' + s + 'Style']);
    const uniform = w.every(x => Math.abs(x - w[0]) < 0.01) &&
                    c.every(x => x === c[0]) && st.every(x => x === st[0]);
    return {w: w[0], color: rgba(c[0]), style: st[0], uniform, any: w.some(x => x > 0)};
  }

  function radiusOf(cs) {
    const r = ['TopLeft', 'TopRight', 'BottomRight', 'BottomLeft']
      .map(s => px(cs['border' + s + 'Radius']));
    return {v: r[0], uniform: r.every(x => Math.abs(x - r[0]) < 0.01)};
  }

  function collect(el, origin, acc, linkHref) {
    for (const child of el.children) {
      const cs = getComputedStyle(child);
      if (cs.display === 'none' || cs.visibility === 'hidden' || px(cs.opacity) === 0) continue;
      const tag = child.tagName.toLowerCase();
      const r = child.getBoundingClientRect();
      const box = {x: r.left - origin.left, y: r.top - origin.top, w: r.width, h: r.height};
      const href = tag === 'a' && child.getAttribute('href') ? child.getAttribute('href') : linkHref;

      if (tag === 'svg') {
        // Straight, single-run chart labels can remain editable even while
        // the surrounding chart geometry stays in the exact raster layer.
        for (const label of child.querySelectorAll('text')) {
          if (label.children.length || label.hasAttribute('textLength') ||
              label.hasAttribute('rotate')) continue;
          const lc = getComputedStyle(label), m = label.getScreenCTM();
          if (!m || Math.abs(m.b) > .001 || Math.abs(m.c) > .001 ||
              m.a <= 0 || Math.abs(m.a - m.d) > .001 ||
              lc.display === 'none' || lc.visibility === 'hidden' || px(lc.opacity) === 0)
            continue;
          const fill = rgba(lc.fill);
          if (!fill || (lc.stroke && lc.stroke !== 'none')) continue;
          const raw = label.textContent.trim();
          if (!raw) continue;
          const range = document.createRange(); range.selectNodeContents(label);
          const lr = range.getBoundingClientRect();
          if (!lr.width || !lr.height) continue;
          const size = px(lc.fontSize) * m.a, lh = size * 1.2;
          const family = (lc.fontFamily || '').split(',')[0].replace(/^["']|["']$/g, '').trim();
          const id = ++seq;
          label.setAttribute('data-pptx-svg-text', String(id));
          acc.push({kind:'text', id, tag:'svg-text', rot:0,
            lines:[{text:transform(raw,lc.textTransform), x:lr.left-origin.left,
              y:(lr.top+lr.bottom)/2-lh/2-origin.top, w:lr.width, h:lh, frag:1}],
            font:family, stack:lc.fontFamily, sizePt:size*.75,
            weight:resolveWeight(family,parseInt(lc.fontWeight,10)||400),
            weightAsked:parseInt(lc.fontWeight,10)||400,
            italic:lc.fontStyle==='italic', underline:false,
            color:fill, spacingPt:(lc.letterSpacing==='normal'?0:px(lc.letterSpacing))*m.a*.75,
            align:'left', href:null});
        }
        continue;
      }
      if (tag === 'script' || tag === 'style') continue;

      if (tag === 'img' && r.width > 0 && r.height > 0) {
        const nat = child.naturalWidth && child.naturalHeight
          ? child.naturalWidth / child.naturalHeight : 0;
        const fit = cs.objectFit || 'fill';
        const cropped = fit === 'cover' && nat > 0 &&
          Math.abs(nat - r.width / r.height) / (r.width / r.height) > 0.01;
        acc.push({kind: 'image', src: child.getAttribute('src') || '',
                  alt: child.getAttribute('alt') || '', cropped, radius: radiusOf(cs).v, ...box});
        IMGOK.set(child, !cropped && !/\.svg$/i.test(child.getAttribute('src') || ''));
      }

      const own = [...child.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
      if (own && cs.webkitBackgroundClip !== 'text' && cs.backgroundClip !== 'text') {
        const ang = angleOf(cs);
        let lines = null, rot = 0;
        if (ang === 0) {
          lines = textLines(child, cs, origin);
        } else if (ang === 90 || ang === 270) {
          const run = rotatedRun(child, cs, origin, ang);
          if (run) { lines = [run]; rot = ang; }
        }
        // ang is something else: skewed, flipped, an odd angle. Claim nothing,
        // blank nothing, and it stays exactly as Chromium drew it.
        if (lines && lines.length) {
          const id = ++seq;
          TEXTOK.add(child);
          child.setAttribute('data-pptx-text', String(id));
          const col = rgba(cs.color) || {r: 0, g: 0, b: 0, a: 1};
          acc.push({
            kind: 'text', id, lines, rot,
            font: (cs.fontFamily || '').split(',')[0].replace(/^["']|["']$/g, '').trim(),
            stack: cs.fontFamily,
            sizePt: px(cs.fontSize) * 0.75,
            weight: resolveWeight(
              (cs.fontFamily || '').split(',')[0].replace(/^["']|["']$/g, '').trim(),
              parseInt(cs.fontWeight, 10) || 400),
            weightAsked: parseInt(cs.fontWeight, 10) || 400,
            italic: cs.fontStyle === 'italic' || cs.fontStyle === 'oblique',
            underline: (cs.textDecorationLine || '').indexOf('underline') >= 0,
            color: col,
            spacingPt: (cs.letterSpacing === 'normal' ? 0 : px(cs.letterSpacing)) * 0.75,
            align: cs.textAlign,
            href: href || null,
            tag,
          });
        }
      }

      // Boxes are claimed in a second pass, because whether one is safe to
      // promote depends on what is inside it and what is drawn over it.
      const bg = rgba(cs.backgroundColor);
      const bd = borderOf(cs);
      const rad = radiusOf(cs);
      const paintsBox = (bg && bg.a > 0.02) || (bd.any && bd.color && bd.color.a > 0.02);
      const plain = cs.backgroundImage === 'none' && cs.boxShadow === 'none' &&
                    cs.transform === 'none' && rad.uniform &&
                    (!bd.any || (bd.uniform && bd.style === 'solid'));
      CAND.push({
        el: child, rect: r, box,
        paints: !!paintsBox || !!own || tag === 'img' || tag === 'svg' ||
                cs.backgroundImage !== 'none' || cs.boxShadow !== 'none',
        boxable: !!paintsBox && plain && r.width > 0.5 && r.height > 0.5,
        rec: {kind: 'box', fill: bg && bg.a > 0.02 ? bg : null,
              border: bd.any ? {w: bd.w, color: bd.color} : null,
              radius: rad.v, ...box},
        claimedLeaf: false,
      });

      collect(child, origin, acc, href);
    }
  }

  // Which weights the deck actually ships, per family. The CSS asks for 500 on
  // several elements and fonts.css carries 400 and 700, so Chromium painted 400
  // and the exporter was asking PowerPoint for a "Rubik Medium" that exists
  // nowhere: nineteen boxes silently fell back to a default face. Resolve the
  // weight the way CSS font matching does, and ask for what was painted.
  const AVAIL = {};
  try {
    for (const f of document.fonts) {
      const fam = (f.family || '').replace(/^["']|["']$/g, '');
      const w = parseInt(f.weight, 10) || 400;
      if (!AVAIL[fam]) AVAIL[fam] = [];
      if (AVAIL[fam].indexOf(w) < 0) AVAIL[fam].push(w);
    }
  } catch (e) { /* no FontFaceSet: fall through to the requested weight */ }
  for (const k in AVAIL) AVAIL[k].sort((a, b) => a - b);

  function resolveWeight(family, want) {
    const have = AVAIL[family];
    if (!have || !have.length || have.indexOf(want) >= 0) return want;
    const below = have.filter(w => w < want).reverse();
    const above = have.filter(w => w > want);
    // CSS font matching, section 5.2: 400 tries 500 first, 500 tries 400 first,
    // under 400 goes down before up, over 500 goes up before down.
    if (want === 400 && have.indexOf(500) >= 0) return 500;
    if (want === 500 && have.indexOf(400) >= 0) return 400;
    const order = want > 500 ? above.concat(below) : below.concat(above);
    return order.length ? order[0] : want;
  }

  // Which boxes can become real shapes without hiding anything.
  //
  // Two conditions, and both are about what the picture underneath would lose.
  // A shape drawn over the background PNG covers whatever is in that PNG behind
  // it, so a box may only be promoted if (1) everything painted inside it is
  // also promoted, and (2) nothing unclaimed that paints later in document
  // order overlaps it. Rejecting a box can disqualify its parent, so it runs to
  // a fixed point. Anything left over stays in the picture, which is why native
  // mode can never be worse than hybrid.
  function claimBoxes(cands) {
    const paintsAndUnclaimed = new Set();
    const claimed = new Set();
    for (const c of cands) {
      if (c.boxable) claimed.add(c.el);
      c.leafOK = TEXTOK.has(c.el) || IMGOK.get(c.el) === true;
    }
    const hits = (a, b) => !(a.right <= b.left || b.right <= a.left ||
                             a.bottom <= b.top || b.bottom <= a.top);
    for (let pass = 0; pass < 4; pass++) {
      let changed = false;
      paintsAndUnclaimed.clear();
      for (const c of cands)
        if (c.paints && !claimed.has(c.el) && !c.leafOK) paintsAndUnclaimed.add(c);
      for (const c of cands) {
        if (!claimed.has(c.el)) continue;
        let bad = false;
        for (const u of paintsAndUnclaimed) {
          if (u.el === c.el) continue;
          const inside = c.el.contains(u.el);
          const after = c.el.compareDocumentPosition(u.el) &
                        Node.DOCUMENT_POSITION_FOLLOWING;
          if (inside || (after && hits(c.rect, u.rect))) { bad = true; break; }
        }
        if (bad) { claimed.delete(c.el); changed = true; }
      }
      if (!changed) break;
    }
    return claimed;
  }

  const out = [];
  for (const s of document.querySelectorAll('.slide')) {
    const r = s.getBoundingClientRect();
    const acc = [];
    CAND.length = 0;
    collect(s, {left: r.left, top: r.top}, acc, null);
    const keep = claimBoxes(CAND);
    for (const c of CAND) {
      if (!keep.has(c.el)) continue;
      const id = ++seq;
      c.el.setAttribute('data-pptx-box', String(id));
      acc.push({...c.rec, id});
    }
    out.push({
      name: s.dataset.name || '',
      page: s.dataset.page || '',
      section: s.dataset.section || '',
      role: s.dataset.role || '',
      notes: s.dataset.notes || '',
      headline: (s.querySelector('h1') || {}).textContent || '',
      w: r.width, h: r.height,
      items: acc,
    });
  }
  return out;
}
"""

# Hides exactly the text we claimed, and nothing else. -webkit-text-fill-color
# is the right tool rather than `color`, because `color` is what currentColor
# resolves from: nulling it also blanks an SVG icon or a border inside the same
# element, which is how the first version of this lost every card outline.
HIDE_JS = r"""
(sel) => {
  const st = document.createElement('style');
  st.id = 'pptx-hide';
  st.textContent = sel.map(s => s + '{-webkit-text-fill-color:transparent!important;' +
    'text-shadow:none!important;-webkit-text-stroke:0!important}').join('\n') + '\n[data-pptx-svg-text]{fill:transparent!important;stroke:transparent!important}';
  document.head.appendChild(st);
}
"""


def extract(deck_dir: pathlib.Path, html: pathlib.Path, scale: int, claim_boxes: bool,
            launch):
    """Model + one background PNG per slide, from a single browser session."""
    sync_playwright, binary, chrome_args = launch
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=binary, args=chrome_args)
        pg = b.new_context(device_scale_factor=scale,
                           viewport={"width": 1400, "height": 900}).new_page()
        pg.goto(html.as_uri())
        pg.wait_for_timeout(400)
        try:
            pg.evaluate("document.fonts.ready")
        except Exception:
            pass
        pg.wait_for_timeout(400)
        model = pg.evaluate(EXTRACT_JS)

        sel = ["[data-pptx-text]"]
        if claim_boxes:
            sel.append("[data-pptx-box]")
        pg.evaluate(HIDE_JS, sel)
        if claim_boxes:
            pg.evaluate("""() => {
              for (const el of document.querySelectorAll('[data-pptx-box]')) {
                el.style.setProperty('background', 'none', 'important');
                el.style.setProperty('border-color', 'transparent', 'important');
              }
              for (const el of document.querySelectorAll('img[data-pptx-img]')) {
                el.style.setProperty('visibility', 'hidden', 'important');
              }
            }""")
        pg.wait_for_timeout(200)

        shots = {}
        for el in pg.query_selector_all(".slide"):
            name = el.get_attribute("data-name") or ""
            shots[name] = el.screenshot()
        b.close()
    return model, shots


# --------------------------------------------------------------- emit pptx --
class _Deck:
    """The two attributes variants.shipped() needs, without importing the CLI."""

    def __init__(self, deck_dir):
        self.dir = deck_dir
        self.html = deck_dir / "deck.html"

    @property
    def config(self):
        p = self.dir / "deck.json"
        return json.loads(p.read_text()) if p.exists() else {}


def build(model, shots, out: pathlib.Path, deck_dir: pathlib.Path, mode: str,
          fonts: dict, meta: dict, text_mode: str, flat_fonts: bool = False):
    from pptx import Presentation
    from pptx.util import Emu, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN, MSO_ANCHOR, MSO_AUTO_SIZE
    from pptx.oxml.ns import qn

    ALIGN = {"left": PP_ALIGN.LEFT, "start": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER,
             "right": PP_ALIGN.RIGHT, "end": PP_ALIGN.RIGHT, "justify": PP_ALIGN.JUSTIFY}

    prs = Presentation()
    prs.slide_width = Emu(CANVAS_W * EMU_PER_PX)
    prs.slide_height = Emu(CANVAS_H * EMU_PER_PX)
    blank = prs.slide_layouts[6]

    stats = {"slides": 0, "text": 0, "lines": 0, "boxes": 0, "images": 0,
             "fonts": {}, "skipped": [], "dropped": [], "collide": []}
    # Where every text box actually landed, per slide, so the export can be
    # checked against itself. See overlaps().
    placed = {}

    def solid(fill_el, c):
        fill_el.solid()
        fill_el.fore_color.rgb = RGBColor(c["r"], c["g"], c["b"])
        if c.get("a", 1) < 0.999:
            sf = fill_el.fore_color._xFill.find(qn("a:srgbClr"))
            al = sf.makeelement(qn("a:alpha"), {"val": str(int(round(c["a"] * 100000)))})
            sf.append(al)

    # Unpicked variants render for review and are not pages, same as the PDF.
    keep = variants.shipped(_Deck(deck_dir))
    order = sorted((s for s in model if s["name"] in keep), key=lambda s: s["name"])
    if len(order) < len(model):
        stats["dropped"] = sorted({s["name"] for s in model} - keep)
    for s in order:
        slide = prs.slides.add_slide(blank)
        slide.shapes._spTree.find(qn("p:nvGrpSpPr")).find(qn("p:cNvPr")).set("name", s["name"])
        stats["slides"] += 1

        png = shots.get(s["name"])
        if mode == "image":
            full = shots.get(s["name"])
            slide.shapes.add_picture(io.BytesIO(full), 0, 0,
                                     Emu(CANVAS_W * EMU_PER_PX), Emu(CANVAS_H * EMU_PER_PX))
        else:
            slide.shapes.add_picture(io.BytesIO(png), 0, 0,
                                     Emu(CANVAS_W * EMU_PER_PX), Emu(CANVAS_H * EMU_PER_PX))

        if mode != "image":
            # Shape order is z-order. Boxes were claimed in a second pass and
            # land at the end of the list, so sorting here rather than trusting
            # the list is what stops a promoted card from covering its own text.
            layer = {"box": 0, "image": 1, "text": 2}
            for it in sorted(s["items"], key=lambda x: layer.get(x["kind"], 3)):
                if it["kind"] == "box" and mode == "native":
                    from pptx.enum.shapes import MSO_SHAPE
                    shp_kind = MSO_SHAPE.ROUNDED_RECTANGLE if it["radius"] > 0.5 else MSO_SHAPE.RECTANGLE
                    shp = slide.shapes.add_shape(
                        shp_kind, Emu(round(it["x"] * EMU_PER_PX)), Emu(round(it["y"] * EMU_PER_PX)),
                        Emu(round(it["w"] * EMU_PER_PX)), Emu(round(it["h"] * EMU_PER_PX)))
                    if it["radius"] > 0.5:
                        adj = min(0.5, it["radius"] / max(1.0, min(it["w"], it["h"])))
                        shp.adjustments[0] = adj
                    if it["fill"]:
                        solid(shp.fill, it["fill"])
                    else:
                        shp.fill.background()
                    if it["border"] and it["border"]["color"]:
                        shp.line.width = Pt(it["border"]["w"] * 0.75)
                        c = it["border"]["color"]
                        shp.line.color.rgb = RGBColor(c["r"], c["g"], c["b"])
                    else:
                        shp.line.fill.background()
                    shp.shadow.inherit = False
                    stats["boxes"] += 1

                elif it["kind"] == "image" and mode == "native" and not it["cropped"]:
                    src = (deck_dir / it["src"]).resolve()
                    if not src.exists() or src.suffix.lower() == ".svg":
                        stats["skipped"].append(f"{s['name']}: image {it['src']} left in the raster layer")
                        continue
                    pic = slide.shapes.add_picture(
                        str(src), Emu(round(it["x"] * EMU_PER_PX)), Emu(round(it["y"] * EMU_PER_PX)),
                        Emu(round(it["w"] * EMU_PER_PX)), Emu(round(it["h"] * EMU_PER_PX)))
                    if it["alt"]:
                        pic._element._nvXxPr.cNvPr.set("descr", it["alt"])
                    stats["images"] += 1

                elif it["kind"] == "text":
                    face, is_bold = face_for(it["font"], it["weight"], fonts, flat_fonts)
                    stats["fonts"][face] = stats["fonts"].get(face, 0) + 1
                    rot = it.get("rot") or 0
                    if text_mode == "line" or rot:
                        groups = [[l] for l in it["lines"]]
                    else:
                        # One box per fragment, not per element. Two text nodes
                        # either side of an inline span sit on the same row at
                        # different x, and sharing a box turned the second one
                        # into a paragraph on the row below.
                        #
                        # Split again whenever a fragment's lines do not start at
                        # the same x. Lines in a box are paragraphs stacked at the
                        # box's left edge, so they can only share a box if they
                        # share a left edge. A fragment that follows an inline
                        # sibling and then wraps does not: its first line starts
                        # where the sibling ended and the rest start at the margin.
                        # Putting those in one box pulls the indented line back to
                        # the margin and paints it over the sibling, which is what
                        # broke the one page where an accent span was mid-headline
                        # rather than at the end.
                        groups = []
                        for ln in it["lines"]:
                            same = (groups
                                    and groups[-1][-1].get("frag") == ln.get("frag")
                                    and abs(groups[-1][-1]["x"] - ln["x"]) <= 0.5)
                            if not same:
                                groups.append([])
                            groups[-1].append(ln)
                    for g in groups:
                        x = min(l["x"] for l in g)
                        y = min(l["y"] for l in g)
                        w = max(l["x"] + l["w"] for l in g) - x
                        h = sum(l["h"] for l in g)
                        # A little slack to the right so a wider substituted face
                        # overflows into empty space instead of being clipped.
                        # A rotated box turns about its own center, so the slack
                        # has to be symmetric and the run centered, or the label
                        # lands half the slack away: 12px, which is exactly what
                        # the vertical rail was off by.
                        pad = 24
                        left = x - pad / 2 if rot else x
                        tb = slide.shapes.add_textbox(
                            Emu(round(left * EMU_PER_PX)), Emu(round(y * EMU_PER_PX)),
                            Emu(round((w + pad) * EMU_PER_PX)), Emu(round(h * EMU_PER_PX)))
                        tf = tb.text_frame
                        tf.word_wrap = False
                        tf.auto_size = MSO_AUTO_SIZE.NONE
                        tf.margin_left = tf.margin_right = 0
                        tf.margin_top = tf.margin_bottom = 0
                        tf.vertical_anchor = (MSO_ANCHOR.MIDDLE
                                              if text_mode == "line" or rot else MSO_ANCHOR.TOP)
                        if rot:
                            # PowerPoint turns a shape about its own center, and
                            # the box was built centered on the painted text, so
                            # the rotation lands without any offset arithmetic.
                            tb.rotation = rot
                        for i, ln in enumerate(g):
                            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                            para.alignment = PP_ALIGN.CENTER if rot else PP_ALIGN.LEFT
                            para.line_spacing = Pt(ln["h"] * 0.75)
                            para.space_before = Pt(0)
                            para.space_after = Pt(0)
                            run = para.add_run()
                            run.text = ln["text"]
                            f = run.font
                            f.name = face
                            f.size = Pt(round(it["sizePt"], 2))
                            f.bold = is_bold
                            f.italic = it["italic"]
                            f.underline = it["underline"]
                            f.color.rgb = RGBColor(it["color"]["r"], it["color"]["g"],
                                                   it["color"]["b"])
                            rPr = run._r.get_or_add_rPr()
                            if abs(it["spacingPt"]) > 0.01:
                                rPr.set("spc", str(int(round(it["spacingPt"] * 100))))
                            if it["color"].get("a", 1) < 0.999:
                                clr = rPr.find(qn("a:solidFill")).find(qn("a:srgbClr"))
                                clr.append(clr.makeelement(
                                    qn("a:alpha"),
                                    {"val": str(int(round(it["color"]["a"] * 100000)))}))
                            if it["href"]:
                                try:
                                    run.hyperlink.address = it["href"]
                                except Exception:
                                    pass
                            stats["lines"] += 1
                        stats["text"] += 1
                        if not rot:
                            # One rect per line, at the width of that line's own
                            # glyphs, because that is what a reader sees. A box
                            # is as wide as its widest line and paints nothing,
                            # so comparing boxes reports a collision every time a
                            # short last line sits beside a following run. The
                            # x is the box's, not the line's: paragraphs are
                            # left-aligned to the box, which is the whole reason
                            # a mis-grouped line lands in the wrong place.
                            # The overflow slack is left out; it is deliberate.
                            for ln in g:
                                placed.setdefault(s["name"], []).append(
                                    (x, ln["y"], ln["w"], ln["h"], ln["text"][:40]))

        if s["notes"]:
            slide.notes_slide.notes_text_frame.text = s["notes"]

    stats["collide"] = overlaps(placed)
    prs.core_properties.title = meta.get("title") or out.stem
    if meta.get("author"):
        prs.core_properties.author = meta["author"]
    prs.save(str(out))
    return stats


def overlaps(placed: dict, floor: float = 3.0) -> list:
    """Text boxes this export put on top of each other. [(slide, a, b, area)].

    The browser never overlaps these runs, so any overlap here was introduced by
    the export, and that is a class of bug worth its own detector rather than an
    eye. Lines inside one box are paragraphs stacked at the box's left edge, so
    a group of lines can only share a box if they share a left edge; when that
    was not enforced, a headline fragment that followed an accent span and then
    wrapped got pulled back to the margin and painted over the span. This is
    what that looks like from the outside, on any deck, without a renderer.

    `floor` is in px. Glyph boxes are built from font ascent and descent rather
    than visible ink, so stacked lines of tight display type touch by a pixel or
    two as a matter of course.
    """
    out = []
    for name, boxes in sorted(placed.items()):
        for i in range(len(boxes)):
            ax, ay, aw, ah, at = boxes[i]
            for j in range(i + 1, len(boxes)):
                bx, by, bw, bh, bt = boxes[j]
                ox = min(ax + aw, bx + bw) - max(ax, bx)
                oy = min(ay + ah, by + bh) - max(ay, by)
                if ox > floor and oy > floor:
                    out.append((name, at, bt, round(ox * oy)))
    return sorted(out, key=lambda r: -r[3])


# --------------------------------------------------------------------- run --
def deck_meta(deck_dir: pathlib.Path) -> tuple:
    cfg = {}
    p = deck_dir / "deck.json"
    if p.exists():
        cfg = json.loads(p.read_text())
    px = cfg.get("pptx") or {}
    fonts = px.get("fonts") or {}
    name = px.get("file") or (cfg.get("pdf") or f"{deck_dir.name}.pdf").rsplit(".", 1)[0] + ".pptx"
    meta = {"title": px.get("title") or cfg.get("title"), "author": px.get("author")}
    return name, fonts, meta


def run(deck_dir: pathlib.Path, launch, mode="hybrid", scale=2, text_mode="block",
        out=None, report=False, flat_fonts=False, embed="auto"):
    html = deck_dir / "deck.html"
    name, fonts, meta = deck_meta(deck_dir)
    target = pathlib.Path(out) if out else deck_dir / name
    model, shots = extract(deck_dir, html, scale, mode == "native", launch)
    stats = build(model, shots, target, deck_dir, mode, fonts, meta, text_mode, flat_fonts)
    notes = (embed_fonts(target, deck_dir, fonts, flat_fonts, embed, set(stats["fonts"]))
             if embed != "off" else [])
    size = target.stat().st_size / 1e6
    print(f"wrote {target}  ({size:.1f} MB, {stats['slides']} slides, mode {mode})")
    if mode != "image":
        print(f"  {stats['text']} text box(es), {stats['lines']} line(s) of real text"
              + (f", {stats['boxes']} shape(s), {stats['images']} picture(s)"
                 if mode == "native" else ""))
        used = ", ".join(f"{k} x{v}" for k, v in sorted(stats["fonts"].items(),
                                                        key=lambda kv: -kv[1]))
        print(f"  fonts: {used}")
        subs = sorted({k: v for k, v in fonts.items()}.items())
        if subs:
            print("  substituting: "
                  + ", ".join(f"{k} -> {v}" for k, v in subs)
                  + "   (from system/fonts, see its README)")
    if stats["dropped"]:
        print(f"  {len(stats['dropped'])} unpicked variant(s) left out: "
              + ", ".join(stats["dropped"]))
    for m in notes:
        print(f"  font: {m}")
    if stats["collide"]:
        print(f"  \033[31m{len(stats['collide'])} text box(es) landed on top of each "
              "other.\033[0m The browser does not overlap\n       these runs, so the "
              "export moved something. Worst first:")
        for name, a, b, area in stats["collide"][:6]:
            print(f"       \033[2m{name}: {a!r} over {b!r} ({area}px2)\033[0m")
    for m in stats["skipped"]:
        print(f"  note: {m}")
    if report:
        rp = target.with_suffix(".model.json")
        rp.write_text(json.dumps({"stats": stats, "slides": model}, indent=1))
        print(f"  model -> {rp}")
    # The file is written either way, because looking at it is how you diagnose
    # this. Non-zero because overlapping text is broken output rather than a
    # judgment call, which is the same reason the geometry linter gates on
    # `overlap` instead of warning about it.
    return 1 if stats["collide"] else 0


# ------------------------------------------------------------ font embedding --
# The one thing that actually goes wrong. Geometry, color and line breaks all
# survive; the recipient not having the brand face is what makes an otherwise
# perfect export look like a different deck. PowerPoint can carry the fonts in
# the file, and every deck here already has them base64 in fonts.css, so there
# is nothing to go and find.
#
# fsType in OS/2 says what the foundry allows, and it is not decoration:
# embedding a Preview-and-Print-only face makes PowerPoint open the whole
# presentation read-only, which costs more than the substitution it fixes. So
# the default embeds the faces licensed for editing and names the ones it
# skipped rather than silently doing either thing.
FSTYPE = {0: "installable", 2: "restricted", 4: "print-preview", 8: "editable"}
FONT_REL = ("http://schemas.openxmlformats.org/officeDocument/2006/"
            "relationships/font")

# The order these have to be written in, and it is not negotiable.
# CT_EmbeddedFontListEntry is an xsd:sequence, so a .pptx that lists <p:bold>
# before <p:regular> is invalid OOXML. PowerPoint does not skip the offending
# element, it rejects the whole <p:embeddedFontLst>, so one out-of-order pair
# means the recipient gets a font error and the entire deck opens in fallback
# type. This list was `sorted(slots)` for its first three weeks, and alphabetical
# order puts bold first, so every deck whose family had a real bold shipped
# broken. A family with only a regular slot cannot show the bug, which is why
# four of the five faces looked fine on their own.
FONT_SLOTS = ("regular", "bold", "italic", "boldItalic")


# A .fntdata part is not a TrueType file. It is EOT, Embedded OpenType, which
# is a Microsoft header wrapped around the font, and PowerPoint converts it back
# to TrueType to install it for the session. Writing the bare .ttf produces a
# part PowerPoint cannot read at all, so it reports a font error and every run
# in the deck falls back, which is exactly what shipping raw sfnt did here for
# three rounds. Nothing in the font is wrong in that case, which is what makes
# it so slow to find: `validate_font` passes, the OpenType Sanitizer passes, and
# the container is the thing at fault.
#
# Flags 0 means no MTX compression and no XOR obfuscation, so the font data is
# appended verbatim. Version 0x00020001 is what the reference EOT-Lite writers
# emit and it is the smallest version that carries a root string field.
#
# Layout, all little-endian, from the W3C EOT submission:
#   4L    EOTSize, FontDataSize, Version, Flags
#   10B   FontPANOSE, from OS/2
#   2B    Charset (1, DEFAULT_CHARSET), Italic
#   L     Weight
#   2H    fsType, MagicNumber (0x504C)
#   7L    UnicodeRange1-4, CodePageRange1-2, CheckSumAdjustment
#   18x   Reserved1-4, then Padding1
#   then, four times: H size, the name in UTF-16LE, 2x which is the next padding
#   then  H RootStringSize (0), then the font data
EOT_HEADER = "<4L10B2BL2H7L18x"
EOT_VERSION = 0x00020001
EOT_MAGIC = 0x504C


def eot_wrap(sfnt: bytes) -> bytes:
    """The EOT part PowerPoint expects, around a plain TrueType font."""
    import struct

    from fontTools.ttLib import TTFont
    f = TTFont(io.BytesIO(sfnt))
    os2, head = f["OS/2"], f["head"]
    names = {}
    for r in f["name"].names:
        if r.platformID == 3:
            names.setdefault(r.nameID, str(r))
    for r in f["name"].names:
        names.setdefault(r.nameID, str(r))

    pan = getattr(os2, "panose", None)
    panose = [getattr(pan, a, 0) or 0 for a in (
        "bFamilyType", "bSerifStyle", "bWeight", "bProportion", "bContrast",
        "bStrokeVariation", "bArmStyle", "bLetterForm", "bMidline", "bXHeight")]
    if len(panose) != 10:
        panose = [0] * 10

    # EOT carries italic and weight itself, and a reader is entitled to trust
    # these over the font, so they have to agree with what sanitize() wrote.
    italic = 1 if (head.macStyle & 2) else 0

    def name_record(value: str) -> bytes:
        data = (value or "").encode("utf-16-le")
        return struct.pack("<H", len(data)) + data + b"\0\0"

    body = (name_record(names.get(1, ""))            # family
            + name_record(names.get(2, ""))          # style
            + name_record(names.get(5, ""))          # version
            + name_record(names.get(4, ""))          # full name
            + struct.pack("<H", 0))                  # RootStringSize

    fixed = struct.calcsize(EOT_HEADER)
    total = fixed + len(body) + len(sfnt)
    header = struct.pack(
        EOT_HEADER,
        total, len(sfnt), EOT_VERSION, 0,
        *panose,
        1, italic,                                   # DEFAULT_CHARSET, italic
        os2.usWeightClass or 400,
        os2.fsType or 0, EOT_MAGIC,
        os2.ulUnicodeRange1, os2.ulUnicodeRange2,
        os2.ulUnicodeRange3, os2.ulUnicodeRange4,
        getattr(os2, "ulCodePageRange1", 0) or 0,
        getattr(os2, "ulCodePageRange2", 0) or 0,
        head.checkSumAdjustment or 0)
    return header + body + sfnt


def eot_unwrap(data: bytes) -> bytes:
    """The font back out of an EOT part, for checking what we wrote."""
    import struct
    fixed = struct.calcsize(EOT_HEADER)
    total, fontsize, version, flags = struct.unpack("<4L", data[:16])
    magic = struct.unpack_from("<H", data, 34)[0]
    if magic != EOT_MAGIC:
        raise ValueError(f"magic number is {magic:#06x}, not {EOT_MAGIC:#06x}")
    if total != len(data):
        raise ValueError(f"EOTSize says {total}, part is {len(data)}")
    if flags:
        raise ValueError(f"flags {flags:#x}: compressed or obfuscated font data")
    if fontsize > len(data) - fixed:
        raise ValueError("FontDataSize is larger than the part")
    return data[len(data) - fontsize:]


def permit(fs: int) -> str:
    if fs & 0x0002:
        return "restricted"
    if fs & 0x0008:
        return "editable"
    if fs & 0x0004:
        return "print-preview"
    return "installable"


def harvest(deck_dir: pathlib.Path) -> list:
    """Every @font-face the deck carries, decoded, as sfnt bytes.

    A browser renders a variable font at any weight off the `wght` axis, so a
    deck can point four @font-face rules at one variable file, look perfect on
    screen and in the PDF, and still export four byte-identical faces that all
    call themselves Regular 400. PowerPoint installs an embedded face through
    the system font loader, which reads the binary rather than the CSS, so it
    sees four fonts claiming the same name and unique id and refuses the lot
    with "General failure". Every run then falls back, which is why an
    ExtraBold headline arrived Regular and every inline fragment left a gap.

    So the weight the CSS declares is applied to the outlines here: instance
    the axis, then sanitize, which is the same treatment `fonts add` gives the
    pool. `harvest_dir` already refuses variable fonts outright; this is the
    other half of that rule, applied to the faces a deck carries inline.
    """
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer

    import fonts as fontpool
    css = ""
    for name in ("fonts.css", "slides.css"):
        p = deck_dir / name
        if p.exists():
            css += p.read_text()
    html = (deck_dir / "deck.html")
    if html.exists():
        css += html.read_text()
    out = []
    for m in re.finditer(r"@font-face\s*\{(.*?)\}", css, re.S):
        blk = m.group(1)
        fam = re.search(r"font-family:\s*['\"]?([^;'\"]+)", blk)
        b64 = re.search(r"base64,([A-Za-z0-9+/=\s]+?)\)", blk)
        if not fam or not b64:
            continue
        wt = re.search(r"font-weight:\s*(\d+)", blk)
        raw = base64.b64decode(re.sub(r"\s", "", b64.group(1)))
        family = fam.group(1).strip()
        weight = int(wt.group(1)) if wt else 400
        italic = "font-style:italic" in blk.replace(" ", "")
        try:
            f = TTFont(io.BytesIO(raw))
            f.flavor = None                      # woff2 -> plain sfnt
            if "fvar" in f:
                f = instancer.instantiateVariableFont(f, {"wght": weight},
                                                      inplace=False)
                f.flavor = None
            # Names, style bits and usWeightClass to match what face_for() is
            # about to ask PowerPoint for. Both sides read the same suffix map,
            # so the run and the face it wants cannot drift apart.
            fontpool.sanitize(f, family, weight, italic)
            buf = io.BytesIO()
            f.save(buf)
            fs = f["OS/2"].fsType if "OS/2" in f else 0
            cff = "CFF " in f or "CFF2" in f
        except Exception:
            continue
        out.append({
            "family": family,
            "weight": weight,
            "italic": italic,
            "data": buf.getvalue(),
            "fsType": fs, "permit": permit(fs), "cff": cff,
            "sha": hashlib.sha1(buf.getvalue()).hexdigest()[:8],
        })
    return out


# Where a substitute face can come from when the brand face cannot travel.
# The deck's own folder first, then the kit's pool, then a machine-local cache.
def font_dirs(deck_dir: pathlib.Path) -> list:
    return [deck_dir / "fonts", paths.KIT / "system" / "fonts",
            pathlib.Path.home() / ".cache" / "slides-fonts"]


def harvest_dir(d: pathlib.Path) -> list:
    """Static faces sitting in a directory, read the same way as an @font-face."""
    from fontTools.ttLib import TTFont
    out = []
    if not d.is_dir():
        return out
    for f in sorted(list(d.glob("*.ttf")) + list(d.glob("*.otf"))):
        try:
            font = TTFont(str(f))
            if "fvar" in font:            # a variable font has no one weight
                continue
            names = {r.nameID: str(r) for r in font["name"].names}
            fam = names.get(16) or names.get(1) or f.stem
            o = font["OS/2"]
            data = f.read_bytes()
        except Exception:
            continue
        out.append({
            "family": fam.strip(), "weight": o.usWeightClass or 400,
            "italic": bool(font["head"].macStyle & 2),
            "data": data, "fsType": o.fsType, "permit": permit(o.fsType),
            "cff": "CFF " in font or "CFF2" in font,
            "sha": hashlib.sha1(data).hexdigest()[:8], "src": str(f),
        })
    return out


def font_pool(deck_dir: pathlib.Path) -> list:
    faces = harvest(deck_dir)
    for d in font_dirs(deck_dir):
        faces += harvest_dir(d)
    return faces


def embed_fonts(pptx_path: pathlib.Path, deck_dir: pathlib.Path, fonts: dict,
                flat: bool, policy: str, used: set = None) -> list:
    """Rewrite the saved package with the deck's own faces inside it.

    Done on the zip rather than through python-pptx, which has no model for
    embeddedFontLst, and it keeps the surface to four files.
    """
    import zipfile
    from xml.sax.saxutils import escape

    faces = font_pool(deck_dir)
    if not faces:
        return []
    allowed = {"editable", "installable"} if policy == "auto" else \
              {"editable", "installable", "print-preview"} if policy == "all" else set()

    # One embeddedFont per typeface name a run can ask for, which is the same
    # name face_for() produced, so the two cannot drift apart.
    # Candidates per (typeface name, slot). A deck that maps its brand face to
    # a substitute has both in the pool under the same name, so collect first
    # and choose after: an embeddable face beats a restricted one, and the
    # license warning only fires when a name has no embeddable source at all.
    cand, notes = {}, []
    for f in faces:
        # A pool face is referenced by its own natural name; only a face the
        # deck declares goes through the substitution map, or mapping
        # Paralucent to Figtree would rename Figtree to Figtree again.
        own = f.get("src") is None
        name, bold = face_for(f["family"], f["weight"], fonts if own else {}, flat)
        if used is not None and name not in used:
            continue
        slot = ("boldItalic" if bold and f["italic"] else "bold" if bold
                else "italic" if f["italic"] else "regular")
        cand.setdefault((name, slot), []).append(f)

    # A face the system font loader refuses is what produces "some of the
    # embedded fonts in your presentation cannot be installed", and the deck
    # looks fine right up until somebody else opens it. Checking here means the
    # message arrives at export time instead.
    import fonts as fontpool
    groups = {}
    for (name, slot), options in sorted(cand.items()):
        for f in options:
            f["problems"] = fontpool.validate_font(f["data"])
        clean = [f for f in options if not f["problems"]]
        if clean:
            options = clean
        elif options:
            notes.append(f"{name} ({slot}): {options[0]['problems'][0]}. "
                         "`slides fonts check` explains it; `slides fonts add` rebuilds it.")
        ok = [f for f in options if f["permit"] in allowed]
        if not ok:
            f = options[0]
            notes.append(f"{name} ({slot}): every candidate is fsType "
                         f"{f['fsType']} ({f['permit']}), so it cannot be embedded. "
                         "Map it to an embeddable face in deck.json.")
            continue
        # Prefer a face the deck itself declares, so a deck whose own brand face
        # is embeddable never silently ships a substitute.
        f = sorted(ok, key=lambda x: x.get("src") is not None)[0]
        groups.setdefault(name, {})[slot] = f
        if f["permit"] == "print-preview":
            notes.append(f"{name}: print-and-preview only, so PowerPoint will open "
                         "this file read-only")

    if not groups:
        return notes

    # Nothing chosen above may claim the same identity as anything else chosen.
    # Each face passes validation on its own, so this defect only exists between
    # them, and it fails the whole file rather than the pair.
    chosen = [f for slots in groups.values() for f in slots.values()]
    for who in identity_clashes(chosen, fonts, flat):
        notes.append(f"{', '.join(sorted(set(who)))} all embed a face claiming the "
                     "same name and unique id. PowerPoint installs embedded fonts "
                     "as a batch, so this fails all of them. It is what an "
                     "uninstanced variable font looks like.")

    parts, rels, lst = [], [], []
    for i, (name, slots) in enumerate(sorted(groups.items()), 1):
        entry = [f'<p:embeddedFont><p:font typeface="{escape(name)}" '
                 'pitchFamily="34" charset="0"/>']
        for slot in (s for s in FONT_SLOTS if s in slots):
            f = slots[slot]
            rid = f"rIdFont{i}{slot}"
            target = f"fonts/font{i}{slot}.fntdata"
            try:
                payload = eot_wrap(f["data"])
            except Exception as e:
                notes.append(f"{name} ({slot}): could not be wrapped as EOT ({e}), "
                             "so it is not embedded. PowerPoint cannot read a bare "
                             ".ttf in a .fntdata part.")
                continue
            parts.append((f"ppt/{target}", payload))
            rels.append(f'<Relationship Id="{rid}" Type="{FONT_REL}" Target="{target}"/>')
            entry.append(f'<p:{slot} r:id="{rid}"/>')
        if len(entry) == 1:          # every slot failed to wrap
            continue
        entry.append("</p:embeddedFont>")
        lst.append("".join(entry))
        if any(f["cff"] for f in slots.values()):
            notes.append(f"{name}: CFF outlines. PowerPoint on Windows reads these; "
                         "some older builds only accept TrueType.")

    src = zipfile.ZipFile(pptx_path)
    keep = {n: src.read(n) for n in src.namelist()}
    src.close()

    ct = keep["[Content_Types].xml"].decode()
    if "fntdata" not in ct:
        ct = ct.replace("<Types ", "<Types ", 1)
        ct = re.sub(r"(<Types[^>]*>)", r'\1<Default Extension="fntdata" '
                    r'ContentType="application/x-fontdata"/>', ct, count=1)
    keep["[Content_Types].xml"] = ct.encode()

    rl = keep["ppt/_rels/presentation.xml.rels"].decode()
    keep["ppt/_rels/presentation.xml.rels"] = rl.replace(
        "</Relationships>", "".join(rels) + "</Relationships>").encode()

    pres = keep["ppt/presentation.xml"].decode()
    if "embedTrueTypeFonts" not in pres:
        pres = re.sub(r"(<p:presentation\b)", r'\1 embedTrueTypeFonts="1"', pres, count=1)
    block = "<p:embeddedFontLst>" + "".join(lst) + "</p:embeddedFontLst>"
    # Schema order: embeddedFontLst follows notesSz, which follows sldSz.
    if "<p:notesSz" in pres:
        pres = re.sub(r"(<p:notesSz[^>]*/>)", r"\1" + block, pres, count=1)
    else:
        pres = re.sub(r"(<p:sldSz[^>]*/>)", r"\1" + block, pres, count=1)
    keep["ppt/presentation.xml"] = pres.encode()

    with zipfile.ZipFile(pptx_path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, data in keep.items():
            z.writestr(n, data)
        for n, data in parts:
            z.writestr(n, data)
    covered = set(groups) >= set(used or ())
    notes.insert(0, f"embedded {len(parts)} face(s) across {len(groups)} typeface name(s)"
                    + (". Every requested face is packaged; font support and rendered "
                       "fit still require a compatible-reader round-trip check."
                       if covered else
                       f". Not embedded: {', '.join(sorted(set(used or ()) - set(groups)))}"))
    return notes


# ------------------------------------------------------------ compatibility --
# The endgame is a file somebody else picks up and runs with, so the question
# that matters is not "does it look right" but "how much of it can they edit".
# This answers that as a number, and names every element that will arrive as a
# picture, before the deck is built rather than after it ships.
COMPAT_JS = r"""
() => {
  const px = v => parseFloat(v) || 0;
  const out = [];
  for (const s of document.querySelectorAll('.slide')) {
    const rec = {name: s.dataset.name || '', native: 0, raster: 0, reasons: {},
                 gradients: 0, shadows: 0, svgText: 0, svgs: 0, cropped: 0, families: {}};
    for (const el of s.querySelectorAll('*')) {
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden' || px(cs.opacity) === 0) continue;
      const tag = el.tagName.toLowerCase();
      if (tag === 'svg') rec.svgs++;
      if (cs.backgroundImage && cs.backgroundImage.indexOf('gradient') >= 0) rec.gradients++;
      if (cs.boxShadow && cs.boxShadow !== 'none') rec.shadows++;
      if (tag === 'img' && cs.objectFit === 'cover' && el.naturalWidth) {
        const r = el.getBoundingClientRect();
        const nat = el.naturalWidth / el.naturalHeight;
        if (r.height && Math.abs(nat - r.width / r.height) / (r.width / r.height) > 0.01) rec.cropped++;
      }

      let n = 0;
      for (const node of el.childNodes)
        if (node.nodeType === 3) n += node.textContent.trim().length;
      if (!n) continue;

      let why = null;
      if (el.closest('svg')) { why = 'text inside an SVG'; rec.svgText += n; }
      else if (cs.webkitBackgroundClip === 'text' || cs.backgroundClip === 'text')
        why = 'background-clip:text, so the letterforms are a gradient';
      else {
        let a = (cs.writingMode || '').indexOf('vertical') === 0 ? 90 : 0;
        if (cs.transform && cs.transform !== 'none') {
          const m = new DOMMatrixReadOnly(cs.transform);
          a += Math.round(Math.atan2(m.b, m.a) * 180 / Math.PI);
        }
        a = ((a % 360) + 360) % 360;
        if (a !== 0 && a !== 90 && a !== 270)
          why = 'turned ' + a + ' degrees, which is not a quarter turn';
      }
      const fam = (cs.fontFamily || '').split(',')[0].replace(/^["']|["']$/g, '').trim();
      if (fam) rec.families[fam] = (rec.families[fam] || 0) + n;
      if (why) {
        rec.raster += n;
        rec.reasons[why] = (rec.reasons[why] || 0) + n;
      } else {
        rec.native += n;
      }
    }
    out.push(rec);
  }
  return out;
}
"""


def scan_compat(deck_dir: pathlib.Path, launch, page=None) -> list:
    """Pass `page` to reuse a browser somebody else already opened, which is how
    `build` gets this for free instead of paying another 2.3s startup."""
    if page is not None:
        return page.evaluate(COMPAT_JS)
    sync_playwright, binary, chrome_args = launch
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=binary, args=chrome_args)
        pg = b.new_page()
        pg.goto((deck_dir / "deck.html").as_uri())
        pg.wait_for_timeout(400)
        try:
            pg.evaluate("document.fonts.ready")
        except Exception:
            pass
        pg.wait_for_timeout(300)
        rows = pg.evaluate(COMPAT_JS)
        b.close()
    return rows


def unembeddable(deck_dir: pathlib.Path, rows: list, fonts: dict, flat: bool) -> list:
    """Typeface names this deck sets that no face in the pool can supply."""
    own, pool = harvest(deck_dir), font_pool(deck_dir)
    declared = {f["family"] for f in own}
    bad = []
    for f in own:
        name, bold = face_for(f["family"], f["weight"], fonts, flat)
        if not [c for c in pool
                if face_for(c["family"], c["weight"],
                            fonts if c.get("src") is None else {}, flat)[0] == name
                and bool(c["italic"]) == bool(f["italic"])
                and c["permit"] in ("editable", "installable")]:
            bad.append(name)
    for r in rows:
        for fam in r.get("families", {}):
            if fam not in declared:
                bad.append(fam)
    return bad


def identity_clashes(faces: list, fonts: dict, flat: bool) -> list:
    """Groups of typeface names whose binaries claim to be the same font.

    The defect that produced "General failure" on the first real export, and the
    reason it needs its own check: every face passed validation on its own. Four
    @font-face rules pointed at one variable font, so the CSS asked for 400,
    500, 600 and 700 and the four binaries were byte-identical, each calling
    itself Inter Regular with the same nameID 3. PowerPoint installs the
    embeddedFontLst as a batch through the system font loader, so one collision
    fails every face in the file and the whole deck opens in fallback type.
    """
    from fontTools.ttLib import TTFont
    ident = {}
    for f in faces:
        try:
            nm = {r.nameID: str(r) for r in TTFont(io.BytesIO(f["data"]))["name"].names}
        except Exception:
            continue
        name, _ = face_for(f["family"], f["weight"], fonts, flat)
        ident.setdefault((nm.get(1), nm.get(2), nm.get(3)), []).append(name)
    return [v for v in ident.values() if len(v) > 1]


def summary(deck_dir: pathlib.Path, launch, fonts: dict, flat: bool, page=None) -> tuple:
    """(native chars, raster chars, unembeddable names, identity clashes). For `build`.

    Deliberately does not include the overlap check. That one needs the text
    placed, which means running the whole export, and `build` already renders the
    deck twice. `pptx` reports it at the moment it writes the file, which is when
    it is actionable.
    """
    rows = scan_compat(deck_dir, launch, page)
    return (sum(r["native"] for r in rows), sum(r["raster"] for r in rows),
            unembeddable(deck_dir, rows, fonts, flat),
            identity_clashes(harvest(deck_dir), fonts, flat))


def check(deck_dir: pathlib.Path, launch, fonts: dict, flat: bool) -> int:
    """How much of this deck survives as editable PowerPoint, and what does not."""
    rows = scan_compat(deck_dir, launch)

    nat = sum(r["native"] for r in rows)
    ras = sum(r["raster"] for r in rows)
    tot = nat + ras or 1
    print(f"\033[1m{paths.disp(deck_dir)}\033[0m  PowerPoint compatibility")
    print(f"\n  \033[1m{nat / tot * 100:.1f}%\033[0m of the visible characters export as editable "
          f"text ({nat} of {tot}).")

    reasons = {}
    for r in rows:
        for k, v in r["reasons"].items():
            reasons[k] = reasons.get(k, 0) + v
    if reasons:
        print("\n  what arrives as a picture instead")
        for k, v in sorted(reasons.items(), key=lambda kv: -kv[1]):
            print(f"    {v:5d} chars  {k}")
    worst = sorted((r for r in rows if r["raster"]), key=lambda r: -r["raster"])[:6]
    for r in worst:
        print(f"      \033[2m{r['name']}: {r['raster']} chars\033[0m")

    print("\n  stays in the raster layer by design, in every mode")
    print(f"    {sum(r['svgs'] for r in rows):4d} SVG element(s)")
    print(f"    {sum(r['gradients'] for r in rows):4d} gradient background(s)")
    print(f"    {sum(r['shadows'] for r in rows):4d} box-shadow(s)")
    print(f"    {sum(r['cropped'] for r in rows):4d} image(s) cropped by object-fit:cover")

    own = harvest(deck_dir)
    pool = font_pool(deck_dir)
    used_fams = {}
    for r in rows:
        for k, v in r["families"].items():
            used_fams[k] = used_fams.get(k, 0) + v
    declared = {f["family"] for f in own}
    undeclared = {k: v for k, v in used_fams.items() if k not in declared}
    print("\n  fonts: what each one becomes in PowerPoint, and whether it travels")
    if not own:
        print("    no @font-face in this deck, so it depends entirely on the recipient's "
              "installed fonts. That is the riskiest setup there is.")
    bad = []
    for f in sorted(own, key=lambda f: (f["family"], f["weight"], f["italic"])):
        name, bold = face_for(f["family"], f["weight"], fonts, flat)
        slot = ("boldItalic" if bold and f["italic"] else "bold" if bold
                else "italic" if f["italic"] else "regular")
        src = [c for c in pool
               if face_for(c["family"], c["weight"],
                           fonts if c.get("src") is None else {}, flat)[0] == name
               and bool(c["italic"]) == bool(f["italic"])
               and c["permit"] in ("editable", "installable")]
        ital = "i" if f["italic"] else " "
        via = ("its own file" if src and src[0].get("src") is None
               else pathlib.Path(src[0]["src"]).name if src else "-")
        mark = "\033[32m ok \033[0m" if src else "\033[31mNO  \033[0m"
        print(f"    {mark} {f['family']:12} {f['weight']:3d}{ital} -> {name:22} "
              f"fsType {f['fsType']} ({f['permit']:13}) embeds from {via}")
        if not src:
            bad.append(name)
    for fam, n in sorted(undeclared.items(), key=lambda kv: -kv[1]):
        generic = fam.lower() in {"monospace", "ui-monospace", "sans-serif", "serif",
                                  "system-ui", "cursive", "fantasy", "ui-sans-serif",
                                  "ui-serif", "ui-rounded", "-apple-system"}
        print(f"    \033[31mNO  \033[0m {fam:12} {'':4} -> {fam:22} "
              + ("a generic family, so every machine picks something different"
                 if generic else "no @font-face declares it, so it cannot be embedded")
              + f"  ({n} chars)")
        bad.append(fam)
    if bad:
        print(f"\n  \033[33m{len(set(bad))} face(s) have no embeddable source.\033[0m A recipient "
              "without them gets a\n  substitution, and --embed all would make PowerPoint open the "
              "deck read-only.\n  Map them to a face in system/fonts, which is what it is for:\n"
              '      "pptx": {"fonts": {"' + own[0]["family"] + '": "Figtree"}}')
    else:
        print("\n  \033[32mEvery face this deck sets has an embeddable source.\033[0m The "
              "recipient sees the\n  deck as drawn, with no font installed and nothing to "
              "install.")

    # Say what the binaries claim to be, not what the CSS asked for. A deck
    # pointing several @font-face rules at one variable file reports every face
    # "ok" above and still fails to install, because the loader reads the file.
    clash = identity_clashes(own, fonts, flat)
    if clash:
        print("\n  \033[31mFaces that claim to be the same font:\033[0m "
              + "; ".join(", ".join(v) for v in clash))
        print("    PowerPoint installs embedded fonts as a batch, so one collision "
              "fails all of\n    them and the whole deck opens in fallback type.")
        bad.append("identity collision")

    return 1 if bad else 0
