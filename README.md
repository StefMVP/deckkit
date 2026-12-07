<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/banner-dark.webp">
  <img src="docs/readme/banner-light.webp" width="100%" alt="slides check passes the storyline and layout checks on a benchmark slide from the M5 Ultra example deck">
</picture>

# deckkit

Make slide decks as HTML files, check the argument, writing and layout, then export to PDF and editable PowerPoint.

## Why

- **The argument comes first.** `deck.json` states the job, audience and request of the deck. `storyline.md` has one title for each slide, and the titles alone must make the argument.
- **Writing rules from published standards.** The linter checks each title and sentence against 73 rules from 13 standards, for example Minto and Assertion-Evidence.
- **Layout checks in a real browser.** `./slides check` measures the rendered slides in Chromium. It finds clipped text, overflow, overlap and wrapped titles.
- **Editable PowerPoint.** The PowerPoint export keeps the text editable.
- **Your visual design.** Each deck has its own styles. deckkit does not set a visual design.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/example-slide-dark.webp">
  <img src="docs/readme/example-slide-light.webp" width="100%" alt="The last slide of the M5 Ultra example deck: choose M5 Ultra when a model needs more than 128GB">
</picture>

The slide above is from the example deck in `examples/01-m5-ultra/`. Its data comes from Apple's public M5 Ultra announcement. deckkit has no relation to Apple.

## Quick start

You need Linux, Python 3 and Git.

deckkit uses the folder around the clone as its workspace. Make an empty folder and clone deckkit into it:

```bash
mkdir slides && cd slides
git clone https://github.com/StefMVP/deckkit
cd deckkit
python3 -m venv ../.venv
. ../.venv/bin/activate
pip install -r requirements.txt
python3 -m playwright install chromium
./bootstrap
./slides doctor
```

`./bootstrap` adds links in the workspace folder and puts `lint` in `~/.local/bin`. `./slides doctor` shows missing libraries and the commands that install them.

Build the example deck:

```bash
SLIDES_DECKS=examples ./slides build m5
```

`build` renders the slides to PNG, checks them and writes `M5-Ultra.pdf` next to `deck.html`.

## Make a deck

```bash
./slides new acme --family board-decision
```

This makes a deck folder in `../decks/`. Write the contract in `deck.json`, one title for each slide in `storyline.md`, and the slides in `deck.html`.

```bash
./slides watch acme
./slides build acme
./slides pptx acme
```

`watch` renders the deck again each time you save. `build` checks the deck and writes the PDF; it stops on a HIGH finding. `pptx` writes the PowerPoint file.

## How deckkit checks a deck

- **Contract.** `deck.json` states the job of the deck, its audience and its request. The contract sets the length and the rules that apply.
- **Storyline.** Write `storyline.md` before the slides. Each title is a claim. `./slides storyline acme` compares the file with the deck.
- **Writing rules.** The linter finds topic titles, long sentences, filler words, em dashes and British spelling. `./slides principles acme` shows the rules for one deck.
- **Layout.** `./slides check acme` finds clipped text, overflow, overlap and wrapped titles in the rendered slides.

The same writing rules work on any document:

```bash
lint notes.md
lint notes.md --json
```

```text
notes.md  1 block(s), firm rules and spelling only
  HIGH R01   L1: em dash in slide copy.
  HIGH R18   L1: 'utilise' is British spelling. Write 'utilize'.
  WARN R04   L1: 'robust'. Say what makes it hold up.
```

## Decks and private data

Keep `decks/` in a separate repository. To use a different folder, set `SLIDES_DECKS`.

The linters learn from the client names, review quotes and slide titles in `decks/private/`. Without that folder, they use `spec/examples/`.

When more than one agent works on the decks, set `SLIDES_DECK` to one deck. Commands then do not change other decks.

## Fonts in PowerPoint

Some font licenses do not allow embedding. Replace such a font with one from `system/fonts/` in `deck.json`:

```json
"pptx": {"fonts": {"Paralucent": "Figtree"}}
```

## More options

```bash
./slides --help
```

Run checks with `./slides doctor`. Each `tools/test_*.py` file also runs alone; `test_pptx.py` needs a deck name.

## License

deckkit uses the [MIT license](LICENSE). The fonts in `system/fonts/` use the SIL Open Font License.
