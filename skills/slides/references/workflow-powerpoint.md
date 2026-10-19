# PowerPoint

Command working directories and inline paths follow the skill/project root unless stated otherwise.

## The PowerPoint handoff, and where the fonts come from

`./slides pptx <deck>` writes a real .pptx: the graphics are one PNG per slide
and the text on top is real PowerPoint text, at the position Chromium measured.
So the file looks like the deck and the copy is still editable, searchable and
translatable.

**Every deck carries its own faces, base64 inside its own `fonts.css`.** That is
the same rule as everywhere else here: no shared stylesheet, because each deck
owns its client's identity and symlinking assets has already shipped a deck that
loaded with no CSS at all. `system/fonts` is a separate thing, a pool of
open-licensed static faces for when a brand face is licensed print-and-preview
only and cannot travel inside a file.

There is already a CLI for getting fonts, so do not go hunting for .ttf files by
hand:

```bash
./slides fonts                     # what is in the pool, and is it embeddable
./slides fonts add figtree         # fetch from Google Fonts, instance, sanitize, verify
./slides fonts check               # validate every pool face against what PowerPoint needs
./slides fonts install             # also install the pool on this machine, for rendering
./slides pptx <deck> --check       # what this deck's faces become in PowerPoint
./slides pptx <deck>               # non-zero if any two text lines land on top of each other
```

### A browser and a font installer read a font file differently

This is the whole reason the first real exports came back broken, and it is worth
understanding rather than memorizing.

A deck can point four `@font-face` rules at one **variable** font and let
`font-weight` pick the weight off the `wght` axis. Chromium does exactly that, so
the deck and the PDF are perfect. But PowerPoint does not read the CSS. It
installs each embedded face through the **system font loader**, which reads the
binary, and an uninstanced variable font says it is Regular 400 whatever the CSS
asked for. Four rules pointing at one file therefore embedded four
byte-identical faces, all called `Inter Regular`, all with the same unique id.

PowerPoint installs the whole embedded font list as a **batch**, so one collision
fails every face in the file. The recipient gets **"General failure"** and a deck
where every headline has fallen back to a default face. On 31 August 2026 that
was reported against three decks at once, and the export had reported 100%
editable text and every font `ok`.

`harvest()` in `tools/pptx_export.py` now instances the axis at the weight the
CSS declares and sanitizes the result, which is the same treatment
`slides fonts add` gives the pool. **You do not need to change a deck for this**,
and you should not: the exporter was wrong, not the twenty-three decks. Three
checks keep it fixed, and `doctor` runs the third:

| Where | What it says |
| --- | --- |
| `pptx --check` | faces whose binaries claim to be the same font |
| `build` | warns about duplicate face identities beside unembeddable fonts |
| `tools/test_pptx_export.py` | 27 package assertions covering EOT, slot order, font identities, headline fragments, and overlaps |
| `pptx-test` | whether a font-honoring reader actually uses the embedded faces. See below |

### The .pptx is hand-written XML in four places, and order is part of the format

The font fix above did not solve the file. PowerPoint kept refusing every font
because `CT_EmbeddedFontListEntry` is an `xsd:sequence`. Slots inside one
`<p:embeddedFont>` must follow **`regular`, `bold`, `italic`, `boldItalic`**.
The exporter wrote `sorted(slots)`, which put `bold` first.

PowerPoint rejects the whole `<p:embeddedFontLst>` when one element is out of
order. **One family with a real bold therefore breaks every embedded font.** A
valid Poppins ExtraBold failed beside broken Inter faces. Font-only checks could
not see the malformed surrounding XML.

The four places this exporter writes OOXML by hand, none of which python-pptx
sees and none of which any other tool here validates:

| Part | The constraint |
| --- | --- |
| `ppt/presentation.xml` | `embeddedFontLst` sits after `notesSz`, and `CT_Presentation` is a sequence |
| `<p:embeddedFont>` | slots in `regular`, `bold`, `italic`, `boldItalic` order. `FONT_SLOTS` is that list |
| `ppt/_rels/presentation.xml.rels` | every slot's `r:id` has to resolve to a part that is in the package |
| `[Content_Types].xml` | one `Default` for the `fntdata` extension |

`tools/test_pptx_export.py` exports a fixture deck whose family genuinely needs
both a bold and a regular, then reads the package back and asserts all four. **A
family with only a regular slot cannot expose the ordering bug**, which is
exactly why this shipped: four of the five faces in the deck had one slot each.

The OOXML envelope was the only unverified layer. Geometry and font binaries
were already verifiable locally. When an export is wrong despite valid content,
inspect XML order before revisiting the content.

### A .fntdata part uses the EOT container

The two fixes above were both real defects and **neither was what PowerPoint was
actually complaining about.** A `ppt/fonts/*.fntdata` part is **EOT**, Embedded
OpenType: a Microsoft header wrapped around the font, which PowerPoint converts
back to TrueType to install for the session. The exporter wrote the bare `.ttf`,
so PowerPoint could not read the part at all and every run in the deck fell back.

This one took three rounds to find, and the reason is worth internalizing:
**nothing about the font is wrong in that state.** `fonts check` passes,
`validate_font` passes, the OpenType Sanitizer passes, the names and weights and
style bits are all correct. Every check that looked at the font found a healthy
font, because the font *was* healthy and the container around it was wrong.

`eot_wrap` builds the header and `eot_unwrap` reads it back, so what gets written
can be checked rather than assumed. Flags is 0, meaning no MTX compression and no
XOR obfuscation, so the font data is appended verbatim.

**Round-trip font checks require LibreOffice 25.8 or newer.** PPTX embedded-font
import was introduced in 25.8 ([official release notes](https://whatsnew.libreoffice.org/25.8/)).
An older renderer substitutes locally installed fonts even when the package is
valid. Check the renderer version before diagnosing a font-container defect.

```bash
SLIDES_SOFFICE=/path/to/modern/soffice ./slides pptx-test <deck>
```

For embedding evidence, test with the deck's fonts unavailable through local
fontconfig, then inspect the fonts in the resulting PDF and actual slide images.
Text presence and in-bounds PowerPoint boxes do not prove visible glyphs fit.
Check headings, labels and neighboring text for clipping or collisions. A pixel
score alone cannot identify whether fonts came from the package or the machine.
The EOT container checks above remain necessary, but do not replace this test.
Windows PowerPoint behavior requires a separate test in PowerPoint.

### An inline span in a headline used to break the headline

The house headline is `<h1>plain text <span class="acc">accent phrase</span>.</h1>`.
Its `h1` owns **two** text nodes separated by an inline child on the same visual
row. Grouping every line into one box made the second node a second paragraph.
The period dropped below the headline and the box gained another line-height.
This caused the PDF/PPTX title gap on ten of fourteen pages in the first deck.

The export now keeps a fragment id per text node and gives each fragment its own
box at its own measured position. A run that genuinely wraps still stacks its
lines in one box, so a paragraph stays editable as a paragraph. **Keep writing
headlines with accent spans**; the deck syntax remains valid.

PowerPoint text-box behavior produced two rules, and both were bugs first:

- **Shared boxes require a shared left edge.** PowerPoint stacks every paragraph
  at the box's left edge. An inline fragment can start after a sibling, then wrap
  back to the margin. Grouping those lines pulled the first line onto its sibling.
  This middle-of-headline accent case survived the first fragment fix.
- **Measure from the first visible glyph.** A fragment after an inline sibling
  begins with a space that is stripped when written. Using the space's edge
  shifts the first glyph left and turns "resonated with" into "resonatedwith".

### The export checks itself for overlapping text

The browser never overlaps these runs, so the exporter introduced any PPTX
collision. `overlaps()` compares **one rect per line at its glyph width from the
box's left edge**. `pptx` reports the defect while writing and exits non-zero,
matching the geometry linter's `overlap` gate. It still writes the file for
diagnosis.

Both halves of that measurement are load-bearing, and getting either wrong makes
the check useless:

- **Use the box's x.** A mis-grouped line lands at that left edge. Comparing its
  intended browser position would hide the export defect.
- **Use each line's glyph width.** The widest line sets the box width. Comparing
  full box bounds falsely reports a collision when a short last line sits beside
  another run. The first version produced that false positive at 4996px2.

Sweeping all 23 decks after the fix found **zero** overlaps across 268 slides, so
no deck needed changing for any of this. If a page ever does report one, it is
the exporter's grouping to fix, not the slide.

See `README.md` at the repo root for the workspace layout and toolchain.
