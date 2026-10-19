#!/usr/bin/env python3
"""Layout linter for the HTML decks.

Catches the failure modes that are invisible in source but obvious on a slide:

  clip      text overflowing its own container (the "bottom is cut off" bug)
  overflow  a child box hanging out of the painted panel it sits in
  bleed     any element extending past the 1280x720 slide box
  overlap   two unrelated text runs sitting on top of each other
  crowd     two unrelated things a few px apart, which reads as touching
  wrap      a headline silently wrapping into the content below it
  edge      painted pixels closer than 8px to the slide edge
  ink       diagram geometry painted over a label, sampled from the real path
  dead      content stopping well above the footer, so the page is mis-sized

Usage:
    check_layout.py <deck-dir> [--json] [--slide NAME ...]

Exit code is 1 when any HIGH-severity issue is found, so it can gate a build.
"""
import sys, os, json, re, pathlib, glob, argparse

W, H = 1280, 720
EDGE_MIN = 8.0

JS = r"""
(localClasses) => {
  const W = 1280, H = 720;
  const results = [];
  const usage = {};
  const textOf = e => (e.textContent || '').replace(/\s+/g, ' ').trim();

  document.querySelectorAll('.slide').forEach(slide => {
    const sb = slide.getBoundingClientRect();
    const name = slide.dataset.name || '(unnamed)';
    const issues = [];
    const add = (sev, kind, msg) => issues.push({sev, kind, msg});
    const rel = r => ({
      top: r.top - sb.top, left: r.left - sb.left,
      bottom: r.bottom - sb.top, right: r.right - sb.left,
      w: r.width, h: r.height,
    });
    const label = e => {
      const c = (typeof e.className === 'string' && e.className) ? '.' + e.className.trim().split(/\s+/).join('.') : e.tagName.toLowerCase();
      return c.slice(0, 46);
    };

    // ---- 1. headline wrap -------------------------------------------------
    slide.querySelectorAll('h1, h2, h3, h4').forEach(h => {
      if (h.innerHTML.includes('<br')) return;           // deliberate break
      if (h.hasAttribute('data-wrap-ok')) return;        // multi-line by design
      const cs = getComputedStyle(h);
      const lh = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.2;
      const lines = Math.round(h.getBoundingClientRect().height / lh);
      if (lines > 1 && parseFloat(cs.fontSize) >= 30) {
        add('HIGH', 'wrap', `${h.tagName} wraps to ${lines} lines (${Math.round(parseFloat(cs.fontSize))}px): "${textOf(h).slice(0, 58)}"`);
      }
    });

    // ---- 2. clipped text inside its own container -------------------------
    // A container whose scroll extent exceeds its client box is hiding content.
    slide.querySelectorAll('*').forEach(e => {
      if (e.closest('svg') || e.tagName === 'SVG' || e.tagName === 'IMG') return;
      if (!textOf(e)) return;
      const cs = getComputedStyle(e);
      if (cs.overflow === 'visible' && cs.overflowY === 'visible') return;  // spills, not clipped
      const dy = e.scrollHeight - e.clientHeight;
      const dx = e.scrollWidth - e.clientWidth;
      if (dy > 2) add('HIGH', 'clip', `${label(e)} hides ${dy}px of text below the fold: "${textOf(e).slice(0, 46)}"`);
      else if (dx > 2) add('MED', 'clip', `${label(e)} hides ${dx}px horizontally: "${textOf(e).slice(0, 46)}"`);
    });

    // ---- 2b. text spilling out of its own styled box ----------------------
    // A box that paints a background or border is a visual container: if its
    // text ink extends past the padding edge, the text reads as cut off even
    // though nothing is technically clipped. This is the class of bug you get
    // from a colliding utility class that pins height/width.
    slide.querySelectorAll('*').forEach(e => {
      if (e.closest('svg') || e.tagName === 'SVG' || e.tagName === 'IMG') return;
      if (!textOf(e)) return;
      // Only Range-measure a text-bearing LEAF. On a layout container (grid or
      // flex with element children) a Range over node contents returns a rect
      // spanning subsequent siblings, which reported 60 phantom spills on one
      // table. Containers that genuinely hide content are caught by `clip`.
      if ([...e.children].some(c => textOf(c))) return;
      const cs = getComputedStyle(e);
      const paints = (cs.backgroundColor && cs.backgroundColor !== 'rgba(0, 0, 0, 0)')
                  || (cs.borderTopWidth !== '0px' || cs.borderBottomWidth !== '0px');
      if (!paints) return;
      const box = e.getBoundingClientRect();
      const rg = document.createRange();
      rg.selectNodeContents(e);
      const ink = rg.getBoundingClientRect();
      if (ink.width < 1 || ink.height < 1) return;
      const below = ink.bottom - box.bottom;
      const above = box.top - ink.top;
      const rightOf = ink.right - box.right;
      // A Range rect is built from font ascent/descent, not visible glyph ink, so a
      // tight line-height on large display type legitimately reports overhang. Ink
      // ABOVE a padded box is invisible anyway; ink BELOW is what reads as cut off.
      // So: strict downward, generous upward and scaled to the font size.
      // Overhang scales with the LARGEST type in the subtree, not the container's own size.
      const fs = Math.max(
        parseFloat(cs.fontSize) || 0,
        ...[...e.querySelectorAll('*')].map(c => parseFloat(getComputedStyle(c).fontSize) || 0),
        16);
      const aboveTol = Math.max(4, fs * 0.35);
      if (below > 2 || above > aboveTol) {
        const dir = below > 2 ? `${below.toFixed(0)}px below` : `${above.toFixed(0)}px above`;
        add('HIGH', 'spill',
            `${label(e)} text escapes its own box (${dir}); box is ${box.height.toFixed(0)}px tall: "${textOf(e).slice(0, 40)}"`);
      } else if (rightOf > 2) {
        add('MED', 'spill', `${label(e)} text escapes its box by ${rightOf.toFixed(0)}px horizontally`);
      }
    });

    // ---- 2c. a child box overflowing the panel it sits in -----------------
    // The `spill` rule above only sees a text leaf escaping its OWN box. It
    // cannot see a card that grew taller than the band it sits in, because
    // nothing is clipped and nothing is painted over: the card simply hangs out
    // the bottom of its parent and lands on whatever is underneath. That is the
    // most common real defect on a dense slide, and it shipped twice before this
    // rule existed. Parent has to paint, so we only flag boxes a reader can see
    // the edge of.
    slide.querySelectorAll('*').forEach(e => {
      if (e.closest('svg') || e.tagName === 'SVG') return;
      const cs = getComputedStyle(e);
      // A clipped parent is rule 2's job, not this one.
      if (cs.overflow !== 'visible' || cs.overflowY !== 'visible') return;
      const paints = (cs.backgroundColor && cs.backgroundColor !== 'rgba(0, 0, 0, 0)')
                  || parseFloat(cs.borderTopWidth) > 0 || parseFloat(cs.borderBottomWidth) > 0;
      if (!paints) return;
      const box = e.getBoundingClientRect();
      if (box.height < 12) return;
      const padBottom = box.bottom - parseFloat(cs.borderBottomWidth || 0)
                                   - parseFloat(cs.paddingBottom || 0);
      const padRight = box.right - parseFloat(cs.borderRightWidth || 0)
                                - parseFloat(cs.paddingRight || 0);
      let worst = null;
      [...e.children].forEach(c => {
        if (c.closest('svg') || c.tagName === 'SVG') return;
        const ccs = getComputedStyle(c);
        if (ccs.position === 'absolute' || ccs.position === 'fixed') return;
        if (ccs.display === 'none') return;
        const cb = c.getBoundingClientRect();
        if (cb.height < 1) return;
        const over = cb.bottom - padBottom;
        if (over > 2 && (!worst || over > worst.over)) worst = {el: c, over, side: 'below'};
        const overR = cb.right - padRight;
        if (overR > 2 && !worst) worst = {el: c, over: overR, side: 'right of'};
      });
      if (worst) {
        add(worst.side === 'below' ? 'HIGH' : 'MED', 'overflow',
            `${label(worst.el)} hangs ${worst.over.toFixed(0)}px ${worst.side} the ` +
            `${label(e)} it sits in: "${textOf(worst.el).slice(0, 44)}"`);
      }
    });

    // ---- 3. bleed past the slide box --------------------------------------
    slide.querySelectorAll('*').forEach(e => {
      if (e.closest('svg') || e.tagName === 'SVG') return;
      const r = e.getBoundingClientRect();
      if (r.width < 1 || r.height < 1) return;
      const b = rel(r);
      const over = [];
      if (b.bottom > H + 1.5) over.push(`bottom +${(b.bottom - H).toFixed(0)}`);
      if (b.right  > W + 1.5) over.push(`right +${(b.right - W).toFixed(0)}`);
      if (b.top    < -1.5)    over.push(`top ${b.top.toFixed(0)}`);
      if (b.left   < -1.5)    over.push(`left ${b.left.toFixed(0)}`);
      if (over.length) {
        const bg = getComputedStyle(e).backgroundImage;
        const isBleedImg = e.classList.contains('bg') || bg.includes('url(');
        add(isBleedImg ? 'LOW' : 'HIGH', 'bleed',
            `${label(e)} escapes the slide (${over.join(', ')})`);
      }
    });

    // ---- 4. overlapping text runs ----------------------------------------
    // Compare per-line fragment rects from getClientRects(), not the union box
    // from getBoundingClientRect(). A wrapped inline element's union box spans
    // its whole paragraph width and produces false overlaps against siblings,
    // which is why inline elements were previously skipped entirely. Skipping
    // them was worse: chips and tags in these decks are inline <span>s, so the
    // check was blind to the most common text element on a slide.
    // A line box is taller than the glyphs inside it, and the gap grows with
    // font size, so raw line rects report overlaps that are not visible. Inset
    // each rect toward the ink before comparing.
    // Minimum breathing room between two things that are not related. Below
    // this a gap reads as a collision even though nothing overlaps. 8px is the
    // smallest gap in these decks that still looks deliberate.
    const CROWD = 8;
    const inkRect = (e, r) => {
      const fs = parseFloat(getComputedStyle(e).fontSize) || 16;
      const top = r.top + fs * 0.14, bottom = r.bottom - fs * 0.07;
      return (bottom - top) > 2
        ? {top, bottom, left: r.left, right: r.right}
        : {top: r.top, bottom: r.bottom, left: r.left, right: r.right};
    };
    // A diagram label is an SVG <text>, and excluding everything under <svg>
    // made every hand-built diagram in the repo invisible to these checks. SVG
    // text measures the same way HTML text does, so it joins the pool; only the
    // non-text SVG geometry is handled separately, in 4d below.
    const UNRENDERED = 'defs, clipPath, mask, pattern, symbol, marker';
    const isSvgText = e => e.tagName === 'text' || e.tagName === 'tspan';
    const leaves = [];
    slide.querySelectorAll('*').forEach(e => {
      if (e.tagName === 'IMG') return;
      if (e.closest('svg') && !isSvgText(e)) return;
      if (e.closest(UNRENDERED)) return;                     // never painted
      if (!textOf(e)) return;
      if ([...e.children].some(c => textOf(c))) return;      // not a leaf
      if (e.closest('[data-overlap-ok]')) return;            // deliberate layering
      for (const r of e.getClientRects()) {
        if (r.width >= 4 && r.height >= 4) leaves.push({e, r: inkRect(e, r)});
      }
    });
    for (let i = 0; i < leaves.length; i++) {
      for (let j = i + 1; j < leaves.length; j++) {
        const A = leaves[i], B = leaves[j];
        if (A.e === B.e || A.e.contains(B.e) || B.e.contains(A.e)) continue;
        const ox = Math.min(A.r.right, B.r.right) - Math.max(A.r.left, B.r.left);
        const oy = Math.min(A.r.bottom, B.r.bottom) - Math.max(A.r.top, B.r.top);
        if (ox > 6 && oy > 5) {
          add('HIGH', 'overlap',
              `"${textOf(A.e).slice(0, 30)}" overlaps "${textOf(B.e).slice(0, 30)}" by ${ox.toFixed(0)}x${oy.toFixed(0)}px`);
        } else if (oy > 4 && ox <= 0 && ox > -CROWD) {
          // Same line band, all but touching. Legal geometry, and it reads as a
          // collision: two runs 2px apart look like one run with a typo in it.
          add('MED', 'crowd',
              `"${textOf(A.e).slice(0, 24)}" and "${textOf(B.e).slice(0, 24)}" sit ` +
              `${(-ox).toFixed(0)}px apart on the same line. Give them ${CROWD}px or more.`);
        }
      }
    }

    // ---- 5. slide-local layout class reused on another slide -------------
    localClasses.forEach(cn => {
      if (slide.querySelector('.' + cn)) usage[cn] = (usage[cn] || []).concat(name);
    });

    // ---- 4b. text hidden behind an opaque panel ---------------------------
    // Text-to-text comparison misses the commonest real failure: a card or band
    // painted over a text run that sits underneath it. The text is still in the
    // DOM and still "inside" the canvas, so nothing else flags it, but the
    // reader simply cannot see it.
    const opaque = [...slide.querySelectorAll('*')].filter(e => {
      if (e.closest('svg') || e.tagName === 'SVG') return false;
      const cs = getComputedStyle(e);
      const bg = cs.backgroundColor;
      if (!bg || bg === 'rgba(0, 0, 0, 0)' || bg === 'transparent') return false;
      const m = bg.match(/rgba?\(([^)]+)\)/);
      if (m) {                                   // ignore near-transparent washes
        const parts = m[1].split(',').map(v => parseFloat(v));
        if (parts.length > 3 && parts[3] < 0.55) return false;
      }
      if (e.closest('[data-overlap-ok]')) return false;   // deliberate layering
      const r = e.getBoundingClientRect();
      return r.width > 20 && r.height > 12;
    });
    // A text run inside its own painted box already has padding: the gap that
    // matters there is box-to-box, which is `collide`'s job. Only naked text,
    // with no painted ancestor of its own, can be crowded by someone else's
    // panel. Without this filter a tight stack of chips reports twenty
    // false positives, which is how a linter gets switched off.
    const paints1 = e => {
      const cs = getComputedStyle(e);
      return (cs.backgroundColor && cs.backgroundColor !== 'rgba(0, 0, 0, 0)'
              && cs.backgroundColor !== 'transparent')
          || cs.borderTopWidth !== '0px' || cs.borderLeftWidth !== '0px';
    };
    const inOwnBox = e => {
      for (let p = e; p && p !== slide; p = p.parentElement) if (paints1(p)) return true;
      return false;
    };
    leaves.forEach(({e, r}) => {
      const naked = !inOwnBox(e);
      opaque.forEach(o => {
        if (o === e || o.contains(e) || e.contains(o)) return;
        const ro = o.getBoundingClientRect();
        const ox = Math.min(r.right, ro.right) - Math.max(r.left, ro.left);
        const oy = Math.min(r.bottom, ro.bottom) - Math.max(r.top, ro.top);
        if (ox > 6 && oy > 5) {
          add('HIGH', 'occlusion',
              `${label(o)} is painted over text "${textOf(e).slice(0, 34)}" (${ox.toFixed(0)}x${oy.toFixed(0)}px)`);
        } else if (naked && ox > 12 && oy <= 0 && oy > -CROWD) {
          // Text pressed against the edge of a panel it does not belong to. The
          // legend under a row of cards on a client architecture page was
          // 1px clear of them: nothing flagged it, and it read as touching.
          add('MED', 'crowd',
              `text "${textOf(e).slice(0, 28)}" sits ${(-oy).toFixed(0)}px from the edge of ` +
              `${label(o)}. Give it ${CROWD}px or more so it does not read as touching.`);
        } else if (naked && oy > 8 && ox <= 0 && ox > -CROWD) {
          add('MED', 'crowd',
              `text "${textOf(e).slice(0, 28)}" sits ${(-ox).toFixed(0)}px from the side of ` +
              `${label(o)}. Give it ${CROWD}px or more.`);
        }
      });
    });

    // ---- 4c. two painted panels overlapping each other --------------------
    for (let i = 0; i < opaque.length; i++) {
      for (let j = i + 1; j < opaque.length; j++) {
        const a = opaque[i], b = opaque[j];
        if (a.contains(b) || b.contains(a)) continue;
        const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
        const ox = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left);
        const oy = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top);
        if (ox > 6 && oy > 6) {
          add('MED', 'collide',
              `${label(a)} and ${label(b)} overlap by ${ox.toFixed(0)}x${oy.toFixed(0)}px`);
        }
      }
    }

    // ---- 4d. diagram geometry painted over a label ------------------------
    // Every check above used to open with `if (e.closest('svg')) return`, which
    // switched the linter off on exactly the slide type this repo insists on:
    // the hand-built diagram. The reason was real. An SVG <path> reports a
    // bounding box, not its ink, so one diagonal arrow across a diagram claims a
    // box covering every label in it. The answer is to test the ink: sample the
    // real geometry for anything stroked, and only trust a bounding box for the
    // shapes whose box IS their ink.
    //
    // Two distinct defects, deliberately scored differently:
    //   fill   a solid rect/circle/ellipse/polygon painted AFTER a label in
    //          document order, which in SVG means painted on top of it. The
    //          normal idiom is box-then-label, so this only fires when the order
    //          is genuinely wrong. HIGH.
    //   stroke a line, arrow or outline whose path runs through a label. Ugly
    //          whichever way the paint order falls, but a grazed descender is
    //          not worth failing a build over. MED.
    const TRACEABLE = {path: 1, line: 1, polyline: 1, polygon: 1, rect: 1, circle: 1, ellipse: 1};
    const outlineable = t => !!TRACEABLE[t];
    const svgPt = (el, x, y) => {
      const m = el.getScreenCTM();
      return m ? new DOMPoint(x, y).matrixTransform(m) : null;
    };
    // Screen-space points along a shape's own outline. Returns null when the
    // shape is a kind we cannot trace, in which case it is left alone.
    const outline = (s) => {
      const pts = [], push = (x, y) => { const p = svgPt(s, x, y); if (p) pts.push(p); };
      const seg = (x1, y1, x2, y2) => {
        const n = Math.max(2, Math.ceil(Math.hypot(x2 - x1, y2 - y1) / 2));
        for (let i = 0; i <= n; i++) push(x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n);
      };
      const num = a => parseFloat(s.getAttribute(a)) || 0;
      switch (s.tagName) {
        case 'path': {
          let L = 0;
          try { L = s.getTotalLength(); } catch (err) { return null; }
          if (!L) return null;
          const step = Math.max(1.5, L / 400);
          for (let d = 0; d <= L; d += step) {
            const q = s.getPointAtLength(d);
            push(q.x, q.y);
          }
          return pts;
        }
        case 'line':
          seg(num('x1'), num('y1'), num('x2'), num('y2'));
          return pts;
        case 'polyline': case 'polygon': {
          const list = s.points;
          if (!list || list.numberOfItems < 2) return null;
          for (let i = 1; i < list.numberOfItems; i++) {
            const a = list.getItem(i - 1), b = list.getItem(i);
            seg(a.x, a.y, b.x, b.y);
          }
          if (s.tagName === 'polygon') {
            const a = list.getItem(list.numberOfItems - 1), b = list.getItem(0);
            seg(a.x, a.y, b.x, b.y);
          }
          return pts;
        }
        case 'rect': {
          const x = num('x'), y = num('y'), w = num('width'), h = num('height');
          if (w <= 0 || h <= 0) return null;
          seg(x, y, x + w, y); seg(x + w, y, x + w, y + h);
          seg(x + w, y + h, x, y + h); seg(x, y + h, x, y);
          return pts;
        }
        case 'circle': case 'ellipse': {
          const cx = num('cx'), cy = num('cy');
          const rx = s.tagName === 'circle' ? num('r') : num('rx');
          const ry = s.tagName === 'circle' ? num('r') : num('ry');
          if (rx <= 0 || ry <= 0) return null;
          const n = Math.max(24, Math.ceil(2 * Math.PI * Math.max(rx, ry) / 2));
          for (let i = 0; i <= n; i++) {
            const t = 2 * Math.PI * i / n;
            push(cx + rx * Math.cos(t), cy + ry * Math.sin(t));
          }
          return pts;
        }
      }
      return null;
    };
    const alpha = v => {
      if (!v) return 1;
      const m = String(v).match(/rgba?\(([^)]+)\)/);
      if (!m) return v === 'none' || v === 'transparent' ? 0 : 1;
      const p = m[1].split(',').map(parseFloat);
      return p.length > 3 ? p[3] : 1;
    };
    // A bounding box IS the ink for these, so they can be trusted for the fill
    // test. A filled <path> can be an L, a chevron or a funnel, where the box is
    // mostly empty, so it never takes part in the fill test: its outline still
    // does, through the stroke test above.
    const BOXY = {rect: 1, circle: 1, ellipse: 1, polygon: 1};
    const after = (a, b) =>   // does a paint after b, ie. on top of it
      !!(b.compareDocumentPosition(a) & Node.DOCUMENT_POSITION_FOLLOWING);

    // A label sitting on its own solid plate cannot be struck through, whatever
    // crosses underneath: the plate is painted over the line, and the line stops
    // at its edge. That is the numbered badge riding on a ring, the card a
    // diagram label lives in, and the panel a caption sits on. Without this the
    // check reports every well-drawn cycle diagram in the repo. Only naked text
    // on the canvas can really be crossed.
    // A line box is not a glyph. A centered label in a 92px box has its line
    // rect span the whole box, which is 2px wider than the badge it sits in and
    // was enough to defeat the plate test below. Range rects are the actual
    // text extent, which is what a reader sees a line cross or miss.
    const glyphs = e => {
      const rg = document.createRange();
      rg.selectNodeContents(e);
      const rs = [...rg.getClientRects()].filter(r => r.width >= 3 && r.height >= 3);
      return (rs.length ? rs : [...e.getClientRects()]).map(r => inkRect(e, r));
    };
    const inkTargets = [];
    new Set(leaves.map(l => l.e)).forEach(e => {
      for (const r of glyphs(e)) inkTargets.push({e, r});
    });

    const plates = [];
    slide.querySelectorAll('svg *').forEach(p => {
      if (!BOXY[p.tagName] || p.closest(UNRENDERED)) return;
      const pcs = getComputedStyle(p);
      if (pcs.display === 'none' || pcs.visibility === 'hidden') return;
      if (parseFloat(pcs.opacity) < 0.9) return;
      if (alpha(pcs.fill) * (parseFloat(pcs.fillOpacity) || 0) < 0.9) return;
      plates.push({el: p, b: p.getBoundingClientRect()});
    });
    opaque.forEach(o => plates.push({el: o, b: o.getBoundingClientRect()}));
    const shielded = (r, s) => plates.some(p =>
      p.el !== s && !p.el.contains(s) && after(p.el, s) &&
      p.b.left <= r.left + 1 && p.b.right >= r.right - 1 &&
      p.b.top <= r.top + 1 && p.b.bottom >= r.bottom - 1);

    slide.querySelectorAll('svg *').forEach(s => {
      if (isSvgText(s) || !outlineable(s.tagName)) return;
      if (s.closest(UNRENDERED)) return;
      if (s.closest('[data-overlap-ok]')) return;      // deliberate layering
      const cs = getComputedStyle(s);
      if (cs.display === 'none' || cs.visibility === 'hidden') return;
      if (parseFloat(cs.opacity) < 0.55) return;
      const sb = s.getBoundingClientRect();
      if (sb.width < 1 && sb.height < 1) return;

      const solid = alpha(cs.fill) * (parseFloat(cs.fillOpacity) || 0) >= 0.55
                    && BOXY[s.tagName];
      const strokeW = parseFloat(cs.strokeWidth) || 0;
      const stroked = cs.stroke && cs.stroke !== 'none' && strokeW >= 0.5
                      && alpha(cs.stroke) * (parseFloat(cs.strokeOpacity) || 0) >= 0.4;
      if (!solid && !stroked) return;

      // An SVG bounding box is the geometry, with no stroke on it, so a
      // perfectly horizontal rule reports zero height and a vertical one zero
      // width. Inflate by the half-stroke before using the box to reject
      // anything, or every axis-aligned line in the repo silently opts out.
      const pad = Math.max(strokeW / 2, 1);
      const gb = {left: sb.left - pad, right: sb.right + pad,
                  top: sb.top - pad, bottom: sb.bottom + pad};

      let path = undefined;   // sampled lazily, and only once per shape
      inkTargets.forEach(({e, r}) => {
        if (s === e || s.contains(e) || e.contains(s)) return;
        // Cheap reject first: no bbox intersection means no ink intersection.
        if (Math.min(gb.right, r.right) - Math.max(gb.left, r.left) <= 0) return;
        if (Math.min(gb.bottom, r.bottom) - Math.max(gb.top, r.top) <= 0) return;

        if (solid && after(s, e)) {
          const ox = Math.min(sb.right, r.right) - Math.max(sb.left, r.left);
          const oy = Math.min(sb.bottom, r.bottom) - Math.max(sb.top, r.top);
          if (ox > 6 && oy > 5) {
            add('HIGH', 'ink',
                `<${s.tagName}> is filled over the label "${textOf(e).slice(0, 34)}" ` +
                `(${ox.toFixed(0)}x${oy.toFixed(0)}px, and it is drawn after it)`);
            return;
          }
        }
        if (!stroked) return;
        if (shielded(r, s)) return;             // a plate is painted over the line
        if (path === undefined) path = outline(s);
        if (!path) return;
        // Inset toward the glyphs: a rule sitting flush under a caption is a
        // deliberate house pattern, and its line rect touches the text rect.
        const pad = 1.5;
        let hits = 0;
        for (const q of path) {
          if (q.x > r.left + pad && q.x < r.right - pad &&
              q.y > r.top + pad && q.y < r.bottom - pad) hits++;
        }
        // One or two samples is a grazed descender. Three means the line is
        // genuinely running through the words.
        if (hits >= 3) {
          add('MED', 'ink',
              `a <${s.tagName}> line runs through the label "${textOf(e).slice(0, 34)}". ` +
              `Route it around, or mark the svg data-overlap-ok.`);
        }
      });
    });

    // ---- 6. dead space above the footer -----------------------------------
    // Named the most common defect in three files, and all three hand it to a
    // human reading a render: "Content stopping 150px above the footer means
    // the slide is mis-sized. `check` will never tell you: the geometry is
    // legal." review.md calls its own Pass 3 the one people skip, and the week
    // this was measured it was skipped every time.
    //
    // INFO, never WARN. A deliberate poster page exists, and a noisy rule is
    // worse than a missing one. This will not judge hierarchy or whether the
    // point lands. It catches the mis-sized version, which is the common one.
    if (!slide.hasAttribute('data-nofoot') && !slide.hasAttribute('data-bleed')) {
      // The chrome, as slides.css defines it across every deck in the repo.
      const CHROME = '.brand,.rule,.sect,.conf,.foot,.kick,.clogo,.clogo-w,.pg,.pgn,.bg';
      const chrome = new Set();
      slide.querySelectorAll(CHROME).forEach(c => {
        chrome.add(c);
        c.querySelectorAll('*').forEach(x => chrome.add(x));
      });
      const painted = [];
      slide.querySelectorAll('*').forEach(e => {
        const cs = getComputedStyle(e);
        if (cs.display === 'none' || cs.visibility === 'hidden') return;
        const r = e.getBoundingClientRect();
        if (r.width < 2 || r.height < 2) return;
        painted.push({e, b: rel(r), bleed: cs.backgroundImage.includes('url(')});
      });
      // Only things a reader can see the bottom of. A layout container with no
      // background is usually `.body` itself, stretched to the footer by a
      // `bottom:` rule, and counting it means every page looks full.
      const visible = e => {
        if (!e.children.length) return true;              // a text leaf
        const cs = getComputedStyle(e);
        return (cs.backgroundColor && cs.backgroundColor !== 'rgba(0, 0, 0, 0)'
                && cs.backgroundColor !== 'transparent')
            || parseFloat(cs.borderBottomWidth) > 0
            || e.tagName === 'svg' || e.tagName === 'IMG';
      };
      let contentBottom = 0, lowest = null;
      painted.forEach(({e, b, bleed}) => {
        if (chrome.has(e) || bleed || !visible(e)) return;
        if (b.bottom > contentBottom) { contentBottom = b.bottom; lowest = e; }
      });
      // Measure to whatever comes next, not to the slide edge. On a page with a
      // takeaway band the empty region ends at the band, and reporting the whole
      // drop to y=720 overstates it by the height of the band.
      let nextTop = H, below = null;
      painted.forEach(({e, b}) => {
        if (b.top > contentBottom + 2 && b.top < nextTop) { nextTop = b.top; below = e; }
      });
      const gap = nextTop - contentBottom;
      // A cover or a divider is supposed to be thin, and a floor on how much
      // content there is keeps both of them out of this.
      if (lowest && contentBottom > 120 && gap > 110) {
        add('INFO', 'dead',
            `${gap.toFixed(0)}px of empty page between ${label(lowest)}, which ends at ` +
            `y=${contentBottom.toFixed(0)}, and ` +
            (below ? `${label(below)} below it` : 'the bottom of the slide') +
            `. Either the page is mis-sized or it is carrying less than it looks like it should.`);
      }
    }

    // ---- 7. the client mark, rendered too small to read -------------------
    // R16 asks a client-named deck to wear the client's mark, and it is a
    // static check: it reads the markup for `img.clogo` and stops there. The
    // first deck built to that convention put the mark in at 30px on the
    // content pages and 38px on the cover, which passed R16 and read as a
    // favicon beside a 40px headline. Nobody looking at the source can see it;
    // the number is only true once the page is laid out, which is what this
    // file is for.
    //
    // Height is the measure because these marks are wordmarks: a 4038x1616
    // lockup at 30px tall is 75px wide on a 1280px canvas, and its cap height
    // is about 14px. MED rather than HIGH: a mark that is small is a design
    // call gone wrong rather than text nobody can read, and a build that fails
    // on a design call is a linter somebody switches off.
    const MARK_MIN = 34;        // content page, beside the section label
    const MARK_MIN_BARE = 44;   // cover or divider, where the mark is the chrome
    if (!slide.hasAttribute('data-mark-ok')) {
      const bare = slide.hasAttribute('data-nofoot');
      const floor = bare ? MARK_MIN_BARE : MARK_MIN;
      slide.querySelectorAll('.clogo,.clogo-w').forEach(e => {
        if (e.hasAttribute('data-mark-ok')) return;
        const cs = getComputedStyle(e);
        // Light and dark twins of the same mark ship together and one of them
        // is always hidden. Measuring the hidden one reports 0px every time.
        if (cs.display === 'none' || cs.visibility === 'hidden') return;
        const h = e.getBoundingClientRect().height;
        if (h < 1) return;
        if (h < floor) {
          add('MED', 'mark',
              `the client mark ${label(e)} renders ${h.toFixed(0)}px tall. ` +
              `A ${bare ? 'cover or divider' : 'content page'} wants at least ` +
              `${floor}px, or the lockup reads as a favicon. ` +
              `Deliberate? Put data-mark-ok on it.`);
        }
      });
    }

    results.push({name, issues});
  });
  return {results, usage};
}
"""


def local_layout_classes(deck_dir):
    """Bare single-class rules in the deck's own inline <style> blocks that set
    layout properties.

    Per-slide CSS lives in inline <style> blocks and is meant to be slide-local.
    A bare `.foo{position:...}` there silently restyles any other element that
    reuses the name. That has caused three real bugs in this repo: `.tl`
    collapsed a footer pill to padding-only, `.mk` broke a 5-column grid, and
    `.pt` absolutely positioned a panel title. All three were invisible in the
    source and none tripped the geometry checks in an obvious way.

    Shared utilities in slides.css are excluded, since those are meant to be
    reused across slides.
    """
    html = (deck_dir / "deck.html").read_text()
    blocks = re.findall(r"<style([^>]*)>(.*?)</style>", html, re.S)
    # `<style data-shared>` opts a block out: those classes are deliberately
    # reused across slides (page chrome, callouts, section dividers).
    inline = "\n".join(b for attrs, b in blocks if "data-shared" not in attrs)
    shared_css = "\n".join(b for attrs, b in blocks if "data-shared" in attrs)
    inline = re.sub(r"/\*.*?\*/", "", inline, flags=re.S)

    shared = set()
    css_file = deck_dir / "slides.css"
    for text in (css_file.read_text() if css_file.exists() else "", shared_css):
        for block in re.findall(r"([^{}]+)\{", text):
            for sel in block.split(","):
                for m in re.finditer(r"\.([A-Za-z][\w-]*)", sel):
                    shared.add(m.group(1))

    LAYOUT = ("position", "display", "height", "width", "top", "left", "right", "bottom", "grid")
    found = {}
    for block, body in re.findall(r"([^{}]+)\{([^{}]*)\}", inline):
        if "@" in block:
            continue
        props = body.lower()
        if not any(k in props for k in LAYOUT):
            continue
        for sel in block.split(","):
            m = re.fullmatch(r"\s*\.([A-Za-z][\w-]*)\s*", sel)
            if m and m.group(1) not in shared:
                found.setdefault(m.group(1), set()).update(
                    k for k in LAYOUT if k in props)
    return found


def painted_bounds(png):
    """Last painted row / column from the rendered PNG, in slide coordinates."""
    try:
        from PIL import Image
    except ImportError:
        return None
    im = Image.open(png).convert("RGB")
    sx, sy = im.width / W, im.height / H
    px = im.load()
    # sample the dominant corner color as "background"
    bg = px[2, 2]
    def painted(x, y):
        r, g, b = px[x, y]
        return abs(r - bg[0]) + abs(g - bg[1]) + abs(b - bg[2]) > 20
    last_row = None
    for y in range(im.height - 1, -1, -1):
        if any(painted(x, y) for x in range(0, im.width, 8)):
            last_row = y / sy
            break
    return last_row


def chrome_binary():
    """The browser to render with, and its library path if it needs one.

    `slides check` already resolves this and hands us LD_LIBRARY_PATH, but this
    file is also run directly and by its own fixtures, and then a naked glob
    picks a binary whose system libraries may have been upgraded out from under
    it. Ask the CLI's resolver first, which knows where the spare .so files live,
    and keep the glob as the fallback so this stays runnable on its own.
    """
    try:
        import slides as cli
        binary, ld = cli.resolve_chrome()
        if ld:
            os.environ["LD_LIBRARY_PATH"] = ld
        return binary
    except Exception:
        return sorted(glob.glob(str(pathlib.Path.home()
                      / ".cache/ms-playwright/chromium-*/chrome-linux64/chrome")))[-1]


def analyze(html, local_classes=()):
    """Run the checks against a rendered deck.html. {results, usage}."""
    from playwright.sync_api import sync_playwright
    chrome = chrome_binary()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=chrome,
                              args=["--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"])
        pg = b.new_context(device_scale_factor=1, viewport={"width": 1400, "height": 760}).new_page()
        pg.goto(pathlib.Path(html).as_uri())
        pg.wait_for_timeout(500)
        try:
            pg.evaluate("document.fonts.ready")
        except Exception:
            pass
        pg.wait_for_timeout(400)
        raw = pg.evaluate(JS, sorted(local_classes))
        b.close()
    return raw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("deck")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--slide", action="append", default=[])
    ap.add_argument("--hints", action="store_true",
                    help="also list slide-local classes reused across slides")
    a = ap.parse_args()

    deck = pathlib.Path(a.deck).resolve()
    html = deck / "deck.html"
    if not html.exists():
        sys.exit(f"no deck.html in {deck}")

    local = local_layout_classes(deck)
    raw = analyze(html, local.keys())
    res = raw["results"]
    usage = raw["usage"]

    if a.slide:
        res = [r for r in res if r["name"] in a.slide]

    # augment with pixel-level edge check against the renders
    renders = deck / "renders"
    for r in res:
        png = renders / f"{r['name']}.png"
        if png.exists():
            lr = painted_bounds(png)
            if lr is not None and lr > H - EDGE_MIN:
                r["issues"].append({"sev": "MED", "kind": "edge",
                                    "msg": f"painted pixels reach y={lr:.0f} (within {H - lr:.0f}px of the bottom edge)"})

    collisions = []
    for cn, slides in sorted(usage.items()):
        uniq = sorted(set(slides))
        if len(uniq) > 1:
            props = ", ".join(sorted(local.get(cn, [])))
            collisions.append(
                f"`.{cn}{{}}` sets {props} and is slide-local CSS, "
                f"but appears on {len(uniq)} slides: {', '.join(uniq[:4])}"
                + (" ..." if len(uniq) > 4 else ""))

    if a.json:
        print(json.dumps({"slides": res, "collisions": collisions}, indent=2))
        return 0

    high = med = info = 0
    # Informational only. The geometry checks above are the real detector: every
    # known collision in this repo showed up as spill, overlap or occlusion.
    # Reported as a hint for diagnosing those, never as a build gate, because
    # light/dark twin slides and decks that keep their design system inline
    # legitimately reuse names across slides.
    if collisions and not a.slide and a.hints:
        print("\n\033[1mReused slide-local classes (hint, not a defect)\033[0m")
        for c in collisions:
            print(f"  \033[90mLOW \033[0m reuse {c}")

    for r in res:
        if not r["issues"]:
            continue
        # de-dup identical messages
        seen, uniq = set(), []
        for i in r["issues"]:
            k = (i["kind"], i["msg"])
            if k not in seen:
                seen.add(k)
                uniq.append(i)
        print(f"\n\033[1m{r['name']}\033[0m")
        rank = {"HIGH": 0, "MED": 1, "LOW": 2, "INFO": 3}
        for i in sorted(uniq, key=lambda x: rank[x["sev"]]):
            tag = {"HIGH": "\033[31mHIGH\033[0m", "MED": "\033[33mMED \033[0m",
                   "LOW": "\033[90mLOW \033[0m", "INFO": "\033[2mINFO\033[0m"}[i["sev"]]
            print(f"  {tag} {i['kind']:8s} {i['msg']}")
            if i["sev"] == "HIGH":
                high += 1
            elif i["sev"] == "MED":
                med += 1
            elif i["sev"] == "INFO":
                info += 1

    total = len(res)
    # An INFO is a prompt to look, not a defect, so it does not make a slide
    # dirty. `dead` in particular is right on a deliberate poster page.
    clean = sum(1 for r in res if not any(i["sev"] != "INFO" for i in r["issues"]))
    tail = f", {info} info" if info else ""
    print(f"\n{clean}/{total} slides clean   {high} high, {med} medium{tail}")
    return 1 if high else 0


if __name__ == "__main__":
    sys.exit(main())
