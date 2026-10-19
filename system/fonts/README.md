# Faces a .pptx can carry inside it

A deck's brand face is often licensed print-and-preview only (`fsType 4`), which
means it cannot travel inside a PowerPoint file: embedding it makes PowerPoint
open the whole deck read-only, which costs more than the substitution it fixes.
The deck still renders in the brand face. Only the PowerPoint handoff
substitutes.

Everything here is SIL Open Font License, `fsType 0`, so it embeds freely and
the recipient sees the deck as drawn with nothing to install.

Each face has its license here as `OFL-<face>.txt`. The starter and pattern
decks also embed Inter and Poppins in their `fonts.css`; `OFL-inter.txt` and
`OFL-poppins.txt` cover them.

| Face | Stands in for | Why |
| --- | --- | --- |
| Figtree 400-800, roman and italic | Paralucent | Measured closest of seven candidates: 0.6% mean advance-width error across real headlines, 6.7% per-glyph RMS, x-height 0.500 against 0.510. Poppins, the obvious guess, was 10.2% out. |
| JetBrains Mono 400 and 700, printable Latin only | any `monospace` | A generic family resolves differently on every machine and cannot be embedded at all. |

Point a deck at one in its `deck.json`. A family-level mapping covers every
weight, because the exporter derives the weight-suffixed face name itself:

```json
"pptx": {"fonts": {"Paralucent": "Figtree"}}
```

## Managing the pool

```bash
./slides fonts                       # what is here, and is it embeddable
./slides fonts check                 # the same, as a gate
./slides fonts add figtree           # fetch from Google Fonts, instance, sanitize, verify
./slides fonts add "JetBrains Mono" --weights 400,700 --no-italic --subset "..."
./slides fonts fix <deck>            # rewrite a deck's own fonts.css the same way
./slides fonts install               # also install the pool on this machine, for rendering
```

## Why sanitizing is not optional

PowerPoint installs an embedded face through the system font loader, and a font
that loader refuses produces **"some of the embedded fonts in your presentation
cannot be installed"**. The deck looks perfect until somebody else opens it.

Three things in a naively instanced variable font cause it, and all three were
in the first build here:

1. **A leftover `STAT` table**, describing axes the static instance no longer
   has. `fvar`, `gvar`, `avar`, `HVAR`, `VVAR`, `MVAR`, `cvar` and `DSIG` go the
   same way.
2. **`nameID 3`, the unique identifier, copied unchanged from the source**, so
   every weight claimed to be the same font and the second one collided with the
   first. Ten faces, one identifier.
3. **`fsSelection` and `head.macStyle` left at the source's values**, so a face
   named Bold declared itself Regular in its style bits. A loader trusts the
   bits.

`slides fonts check` is that list. It runs before anything is written to this
folder, and again in `pptx_export` before anything is embedded, so a face that
would fail is a message at export time rather than a dialog on somebody else's
laptop.

A browser renders a variable font happily, which is why a deck can ship one for
years and look right while every pptx it exports is broken. `slides fonts fix`
rewrites a deck's own `fonts.css` into sanitized static instances. On the
28-slide pattern deck that took `fonts.css` from 330KB to 205KB and moved 0.018%
of rendered pixels, all of it hinting on glyph edges.

## Adding a face by hand

Drop a static `.ttf` or `.otf` here with its license, then `./slides fonts
check`. It must have a distinct `nameID 3`, consistent style bits, the
typographic family in `nameID 16`, the weight in `OS/2.usWeightClass`, and no
variation tables. Variable fonts are not read from this folder; instance them
first.
