# DeckKit

Make slide decks as HTML files, check them, and export them to PDF and PowerPoint.

DeckKit checks the argument, the writing and the layout of a deck against the rules in `spec/`. The PowerPoint export keeps the text editable. Each deck has its own styles; DeckKit does not set a visual design.

![Three slides made with DeckKit from Apple's public M5 Ultra data](examples/01-m5-ultra/preview.png)

The deck above is in `examples/01-m5-ultra/`. Its data comes from Apple's public M5 Ultra announcement. DeckKit has no relation to Apple.

## Setup

You need Linux, Python 3 and Git.

DeckKit uses the folder around the clone as its workspace. Make an empty folder and clone DeckKit into it:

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

To build the example deck:

```bash
SLIDES_DECKS=examples ./slides build m5
```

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

## How DeckKit checks a deck

- **Contract.** `deck.json` states the job of the deck, its audience and its request. The contract sets the length and the rules that apply.
- **Storyline.** `storyline.md` has one title for each slide. Write it before the slides. Each title is a claim, and the titles alone must make the argument. `./slides storyline acme` compares the file with the deck.
- **Writing rules.** The linter checks each title and sentence against published standards, for example Minto and Assertion-Evidence. It finds topic titles, long sentences, filler words, em dashes and British spelling. `./slides principles acme` shows the rules for one deck.
- **Layout.** `./slides check acme` measures the rendered slides in Chromium. It finds clipped text, overflow, overlap and wrapped titles.

The same writing rules work on any document:

```bash
lint notes.md
lint notes.md --json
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

DeckKit uses the [MIT license](LICENSE). The fonts in `system/fonts/` use the SIL Open Font License.
