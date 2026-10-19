#!/usr/bin/env python3
"""
US spelling, everywhere. One word list, three callers.

This is a US firm selling to US clients, so British spelling on a page reads as
somebody else's document. It kept slipping through anyway, in two ways: `programme`
in slide copy, and `colour` / `artefact` / `recolour` in the skill files that teach
the copy rules. A word list in prose does not enforce itself, so it lives here.

Callers:

  * `contentlint.R18`  - fails a deck build on any British spelling in slide copy.
  * `./slides spelling` - sweeps any path: decks, skills, storyboards, docs.
  * `tools/test_lint.py` - fixtures for both.

Escape hatches, because two legitimate cases exist:

  * `ALLOW` below holds the real strings that must keep their British form. Right
    now that is the launch lockup asset, `lockup-colour.png`, which is a filename
    on disk.
  * `data-spelling-ok` on any HTML element skips the whole element. For a proper
    noun that is genuinely spelled that way, such as a UK entity's registered
    name.
  * `spelling-ok` anywhere on a line skips that line. That is for source code
    that has to hold the British form on purpose, such as the R13 pattern that
    matches a client writing "their programme".
  * `spelling-ok:start` and `spelling-ok:end` skip everything between them, which
    is how a file that teaches this rule can print the words it bans.

Run standalone:

    python3 tools/usspell.py path [path...]      # one line per hit
    python3 tools/usspell.py --fix path [...]    # rewrite in place
"""
import re
import sys
from pathlib import Path

# British form -> the US form to write instead. Keys are matched
# case-insensitively on word boundaries, and the replacement keeps the original
# capitalization. Only unambiguous pairs belong here: a word that is correct in
# both dialects (analysis, synthesis, advertise, license as a verb) is not a
# finding, and a noisy linter gets switched off.
SWAPS = {
    # -re
    "centre": "center", "centres": "centers", "centred": "centered",
    "centring": "centering", "metre": "meter", "metres": "meters",
    "theatre": "theater", "fibre": "fiber", "litre": "liter",
    # -our
    "colour": "color", "colours": "colors", "coloured": "colored",
    "colouring": "coloring", "colourful": "colorful",
    "recolour": "recolor", "recoloured": "recolored", "recolouring": "recoloring",
    "behaviour": "behavior", "behaviours": "behaviors", "behavioural": "behavioral",
    "favour": "favor", "favours": "favors", "favoured": "favored",
    "favourite": "favorite", "favourites": "favorites", "favourable": "favorable",
    "labour": "labor", "labours": "labors", "laboured": "labored",
    "honour": "honor", "honours": "honors", "honoured": "honored",
    "neighbour": "neighbor", "neighbours": "neighbors", "neighbouring": "neighboring",
    "rumour": "rumor", "rumours": "rumors", "endeavour": "endeavor",
    "flavour": "flavor", "flavours": "flavors", "harbour": "harbor",
    "rigour": "rigor", "vigour": "vigor", "odour": "odor", "armour": "armor",
    "saviour": "savior", "splendour": "splendor",
    # -ise / -isation
    "organise": "organize", "organises": "organizes", "organised": "organized",
    "organising": "organizing", "organisation": "organization",
    "organisations": "organizations", "organisational": "organizational",
    "prioritise": "prioritize", "prioritises": "prioritizes",
    "prioritised": "prioritized", "prioritising": "prioritizing",
    "prioritisation": "prioritization",
    "recognise": "recognize", "recognises": "recognizes", "recognised": "recognized",
    "recognising": "recognizing",
    "modernise": "modernize", "modernises": "modernizes", "modernised": "modernized",
    "modernising": "modernizing", "modernisation": "modernization",
    "optimise": "optimize", "optimises": "optimizes", "optimised": "optimized",
    "optimising": "optimizing", "optimisation": "optimization",
    "standardise": "standardize", "standardises": "standardizes",
    "standardised": "standardized", "standardising": "standardizing",
    "standardisation": "standardization",
    "normalise": "normalize", "normalises": "normalizes", "normalised": "normalized",
    "normalising": "normalizing", "normalisation": "normalization",
    "specialise": "specialize", "specialises": "specializes",
    "specialised": "specialized", "specialising": "specializing",
    "specialisation": "specialization",
    "summarise": "summarize", "summarises": "summarizes", "summarised": "summarized",
    "summarising": "summarizing",
    "synthesise": "synthesize", "synthesises": "synthesizes",
    "synthesised": "synthesized", "synthesising": "synthesizing",
    "emphasise": "emphasize", "emphasises": "emphasizes", "emphasised": "emphasized",
    "emphasising": "emphasizing",
    "analyse": "analyze", "analyses": "analyzes", "analysed": "analyzed",
    "analysing": "analyzing",
    "utilise": "utilize", "utilises": "utilizes", "utilised": "utilized",
    "utilising": "utilizing", "utilisation": "utilization",
    "maximise": "maximize", "maximises": "maximizes", "maximised": "maximized",
    "maximising": "maximizing",
    "minimise": "minimize", "minimises": "minimizes", "minimised": "minimized",
    "minimising": "minimizing",
    "realise": "realize", "realises": "realizes", "realised": "realized",
    "realising": "realizing",
    "categorise": "categorize", "categorises": "categorizes",
    "categorised": "categorized", "categorising": "categorizing",
    "customise": "customize", "customises": "customizes", "customised": "customized",
    "customising": "customizing", "customisation": "customization",
    "digitise": "digitize", "digitised": "digitized", "digitisation": "digitization",
    "visualise": "visualize", "visualises": "visualizes", "visualised": "visualized",
    "visualising": "visualizing", "visualisation": "visualization",
    "criticise": "criticize", "criticised": "criticized", "criticising": "criticizing",
    "apologise": "apologize", "apologised": "apologized",
    "capitalise": "capitalize", "capitalised": "capitalized",
    "centralise": "centralize", "centralised": "centralized",
    "decentralise": "decentralize", "decentralised": "decentralized",
    "initialise": "initialize", "initialised": "initialized",
    "localise": "localize", "localised": "localized",
    "personalise": "personalize", "personalised": "personalized",
    "serialise": "serialize", "serialised": "serialized",
    "socialise": "socialize", "socialised": "socialized",
    "rationalise": "rationalize", "rationalised": "rationalized",
    "operationalise": "operationalize", "operationalised": "operationalized",
    "monetise": "monetize", "monetised": "monetized", "monetisation": "monetization",
    "incentivise": "incentivize", "incentivised": "incentivized",
    "productise": "productize", "productised": "productized",
    # -ce nouns
    "licence": "license", "licences": "licenses", "defence": "defense",
    "defences": "defenses", "offence": "offense", "offences": "offenses",
    "pretence": "pretense", "practise": "practice", "practised": "practiced",
    "practising": "practicing",
    # doubled consonants
    "modelling": "modeling", "modelled": "modeled", "modeller": "modeler",
    "labelling": "labeling", "labelled": "labeled",
    "travelling": "traveling", "travelled": "traveled", "traveller": "traveler",
    "cancelling": "canceling", "cancelled": "canceled",
    "counselling": "counseling", "counselled": "counseled", "counsellor": "counselor",
    "signalling": "signaling", "signalled": "signaled",
    "fuelling": "fueling", "fuelled": "fueled",
    "totalling": "totaling", "totalled": "totaled",
    "marvellous": "marvelous", "skilful": "skillful",
    "enrolment": "enrollment", "instalment": "installment",
    "fulfil": "fulfill", "fulfils": "fulfills", "fulfilment": "fulfillment",
    # the rest, each one seen in this repo or in a draft for it
    "programme": "program", "programmes": "programs",
    "artefact": "artifact", "artefacts": "artifacts",
    "grey": "gray", "greyed": "grayed", "greys": "grays", "greyish": "grayish",
    "catalogue": "catalog", "catalogues": "catalogs", "catalogued": "cataloged",
    "analogue": "analog",
    "judgement": "judgment", "judgements": "judgments",
    "acknowledgement": "acknowledgment", "acknowledgements": "acknowledgments",
    "whilst": "while", "amongst": "among", "learnt": "learned", "spelt": "spelled",
    "storey": "story", "storeys": "stories", "kerb": "curb", "tyre": "tire",
    "aluminium": "aluminum", "sulphur": "sulfur", "cheque": "check",
    "sceptical": "skeptical", "sceptic": "skeptic", "enquiry": "inquiry",
    "enquiries": "inquiries", "speciality": "specialty", "specialities": "specialties",
    "manoeuvre": "maneuver", "cosy": "cozy", "plough": "plow",
}

# Words whose British reading depends on what sits in front of them.
#
# `analyses` is the verb in "she analyses the data" and the plural of `analysis`
# in "the analyses agree", which is correct US English and by far the commoner
# of the two in a deck. R18 is an error and `spelling --fix` rewrites the file in
# place, so swapping it unconditionally silently corrupts a correct word. Line
# 156 already records that the singular noun is the same in both dialects; the
# plural was the one that got missed.
#
# The cue is a determiner, a quantifier or a number: those can only introduce a
# noun. Anything else, a pronoun above all, still reads as the verb and still
# gets flagged.
NOUN_CUE = re.compile(
    r"\b(?:the|a|an|these|those|its|our|their|his|her|my|your|both|all|"
    r"some|many|several|few|other|more|most|prior|previous|recent|further|"
    r"detailed|separate|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"of|and|\d+)\s+$", re.IGNORECASE)
CONTEXTUAL = {"analyses": NOUN_CUE}

# Words this list deliberately leaves alone, so nobody adds them back:
#   analysis, synthesis, emphasis  - the noun is the same in both dialects
#   license (verb), practice (noun) - already the US form
#   dialogue, cancellation          - standard US spelling despite the pattern
#   towards, afterwards             - both current in US business writing


# Real strings that keep their British form. Asset filenames on disk, mostly.
ALLOW = (
    "lockup-colour",
    "lockup_colour",
)

WORDS = re.compile(r"\b(" + "|".join(sorted(SWAPS, key=len, reverse=True)) + r")\b",
                   re.IGNORECASE)

# An element carrying data-spelling-ok, opening tag through closing tag. Coarse
# on purpose: it blanks the element's own attributes and everything up to the
# next close, which is enough for a proper noun in a chip or a cell.
OPTOUT = re.compile(r"<(\w+)[^>]*\bdata-spelling-ok\b.*?</\1>", re.IGNORECASE | re.DOTALL)

# Any line saying spelling-ok is left alone, whole line. A start/end pair skips
# the block between them, so a file can quote the words it bans.
OPTOUT_BLOCK = re.compile(r"spelling-ok:start.*?spelling-ok:end", re.IGNORECASE | re.DOTALL)
OPTOUT_LINE = re.compile(r"^.*\bspelling-ok\b.*$", re.IGNORECASE | re.MULTILINE)


def _blank(m) -> str:
    """Same length, newlines kept, so offsets and line numbers both survive."""
    return "".join("\n" if c == "\n" else " " for c in m.group(0))


def _match_case(british: str, us: str) -> str:
    if british.isupper():
        return us.upper()
    if british[:1].isupper():
        return us[:1].upper() + us[1:]
    return us


def find(text: str, skip_optout: bool = True) -> list:
    """[(offset, british, us)] for every British spelling in `text`.

    Allowed strings and `data-spelling-ok` elements are blanked to spaces first,
    so offsets stay true to the original text.
    """
    scan = text
    for token in ALLOW:
        scan = re.sub(re.escape(token), " " * len(token), scan, flags=re.IGNORECASE)
    if skip_optout:
        scan = OPTOUT.sub(_blank, scan)
        scan = OPTOUT_BLOCK.sub(_blank, scan)
        scan = OPTOUT_LINE.sub(_blank, scan)
    out = []
    for m in WORDS.finditer(scan):
        british = m.group(1)
        us = SWAPS[british.lower()]
        if us.lower() == british.lower():
            continue
        cue = CONTEXTUAL.get(british.lower())
        if cue and cue.search(scan[max(0, m.start() - 60):m.start()]):
            continue                       # plural noun, correct as written
        out.append((m.start(), british, _match_case(british, us)))
    return out


def fix(text: str) -> tuple:
    """(new_text, count). Rewrites right to left so offsets hold."""
    hits = find(text)
    for offset, british, us in reversed(hits):
        text = text[:offset] + us + text[offset + len(british):]
    return text, len(hits)


def report(path: Path) -> list:
    """['file:line: british -> us  | ...context...'] for one file."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return [f"{path}: cannot read, {e}"]
    lines = []
    starts = [0]
    for line in text.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    for offset, british, us in find(text):
        n = max(i for i, s in enumerate(starts) if s <= offset) + 1
        line = text[starts[n - 1]:starts[n]].strip() if n < len(starts) else ""
        lines.append(f"{path}:{n}: {british!r} -> {us!r}  | {line[:90]}")
    return lines


def walk(paths) -> list:
    """Every file under `paths` worth checking, deck renders and binaries out."""
    exts = {".html", ".md", ".py", ".json", ".css", ".js", ".txt", ".csv"}
    # `standards` holds text distilled from published sources: GOV.UK's own
    # style entry lists "utilise" and "incentivise" as words it bans, and the
    # Open Government Licence is the name of a thing. A sweep across it turned
    # those into their US forms and broke a regex alternation
    # (theatre|theater became theater|theater). Quotations are not our copy.
    skip = {".git", "renders", "img", "__pycache__", "node_modules", "unorganized",
            "standards", "benchmark"}
    # The word list and its fixtures are made of British spellings by
    # definition. Named explicitly they still get read; swept, they are noise.
    # standards.json is the index of those same vendored sources, and it names
    # the Open Government Licence, which is a title rather than a spelling.
    skipfile = {"usspell.py", "test_lint.py", "standards.json"}
    out = []
    for raw in paths:
        p = Path(raw)
        if p.is_file():
            out.append(p)
        elif p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.is_file() and f.suffix.lower() in exts \
                        and f.name not in skipfile and not set(f.parts) & skip:
                    out.append(f)
    return out


def main(argv) -> int:
    do_fix = "--fix" in argv
    paths = [a for a in argv if not a.startswith("-")]
    if not paths:
        print(__doc__.strip().splitlines()[-3].strip())
        return 2
    files = walk(paths)
    total = 0
    for f in files:
        if do_fix:
            text = f.read_text(encoding="utf-8", errors="replace")
            new, n = fix(text)
            if n:
                f.write_text(new, encoding="utf-8")
                print(f"{f}: fixed {n}")
            total += n
        else:
            for line in report(f):
                print(line)
                total += 1
    if not do_fix:
        print(f"\n{total} British spelling{'' if total == 1 else 's'} "
              f"in {len(files)} file{'' if len(files) == 1 else 's'}.")
    return 1 if total and not do_fix else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
