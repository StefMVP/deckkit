# Imagery

Command working directories and inline paths follow the skill/project root unless stated otherwise.

## Imagery: no stroke icons

**Do not put feather-style stroke icons in card headers, pillar headers, or
anywhere they act as the visual for a concept.** They read as cheap clip art and
have been rejected on sight. The inline `data-ic` library still earns its place
at small sizes inside running text, list bullets, legends and inline callouts,
where a 13 to 22px glyph is punctuation rather than artwork.

**When a concept needs a visual, generate an isometric tile** with the
`gemini-image-studio` skill and drop it in as an image. The house style, proven
on an image-led deck:

> Minimal isometric 3D vignette, centered on a solid near-black background
> (#0B0B14) with generous empty dark space around the subject. Palette strictly
> deep indigo, electric blue #2F3BF5 and pale blue #8f9bff, thin glowing edge
> lines, soft bloom. Clean matte surfaces, single subject, no clutter, no text,
> no words, no letters, no logos, no people. Premium enterprise consulting
> illustration. Subject: `<the thing>`

Mechanics that took two passes to get right:

- Generate one subject per image, at `--size 2K`. Square (`1:1`) for large
  tiles, `16:9` when you want a band.
- **Gemini does not reliably center the subject.** Crop around the luminous
  centroid afterwards rather than trusting the framing: threshold the summed
  RGB at about 0.28 of max, take the mean of the non-zero coordinates, and crop
  a square around it.
- The container needs `display:block`. A `<span>` tile with `width`/`height` but
  no `display:block` lets the `<img>` render at natural size and the card blows
  through the bottom of the slide. `check` catches it as `bleed`, but only after
  you have wondered why the card is 600px tall.
- Dark tiles on a light slide is the intended contrast. Give them
  `overflow:hidden`, a 14px radius and a soft shadow.

Never generate art for a slide that a diagram would explain better. Mechanism
diagrams stay hand-built in CSS and SVG, because generated images cannot be
trusted to be accurate and cannot be edited when the content changes. See
**Every visual has to do work** above: that is the default, and generated art is
the exception you have to justify.
