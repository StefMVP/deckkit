#!/usr/bin/env python3
"""
Fixtures for the content rules. Run: python3 tools/test_lint.py

Each case is a scrap of deck HTML plus the rule ids it must and must not
produce. The negative cases matter more than the positive ones: every one of
them is a real false positive this linter produced against a real deck before
the rule was narrowed, and the fixture is what stops it coming back.
"""
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import contentlint  # noqa: E402
import paths  # noqa: E402

# R03 matches against the client list, and the real one lives in whichever deck
# workspace happens to be next door. Pin the fixtures to the shipped example so
# this suite answers the same everywhere.
contentlint.NAMES_PATH = paths.EXAMPLES / "client-names.json"

CONTRACT ={"family": "sales-new-opportunity", "mode": "read_alone", "audience": "a",
            "outcome": "o", "ask": "k", "confidentiality": "client-named"}


class FakeDeck:
    def __init__(self, body_html, contract=None, tmp=None):
        self.config = {"contract": {**CONTRACT, **(contract or {})}}
        self.html = pathlib.Path(tmp.name)
        self.html.write_text("<html><body>" + body_html + "</body></html>")
        self.dir = self.html.parent


def slide(name, headline, body="", role="", extra=""):
    r = f' data-role="{role}"' if role else ""
    return (f'<section class="slide" data-name="{name}" data-section="S"{r}{extra}>'
            f'<h1>{headline}</h1>{body}</section>')


CASES = [
    # ---- must fire -------------------------------------------------------
    ("em dash in copy",
     slide("01-a", "Revenue grew 12%", "<p>The team shipped weekly — and kept quality.</p>"),
     {}, ["R01"], []),

    ("X, not Y",
     slide("01-a", "The funnel produces contracts, not vibes"),
     {}, ["R02"], []),

    ("banned vocabulary",
     slide("01-a", "We leverage a robust platform"),
     {}, ["R04"], []),

    # R08. The line that produced this rule: a cover padded with procurement
    # register purely to clear the L24 body-length warning.
    ("sales-desk register",
     slide("01-a", "One engagement and one number",
           "<p>There is nothing to re-procure halfway through.</p>"),
     {}, ["R08"], []),

    ("sales-desk register, second phrase",
     slide("01-a", "The platform holds",
           "<p>A single pane of glass across every workstream.</p>"),
     {}, ["R08"], []),

    # Negative. "Procure" on its own is a normal English verb and a real thing
    # clients do; only the desk-talk compounds are banned. Flagging this would
    # make the rule noise and get it switched off.
    ("plain procurement language is fine",
     slide("01-a", "They procure the licenses directly",
           "<p>The client procures the licenses and we deploy against them.</p>"),
     {}, [], ["R08"]),

    # Negative. A cover is meant to be thin. L24 used to fire here and the fix
    # people reach for is padding the page, which is what R08 now catches.
    ("thin cover does not trigger L24",
     slide("00-cover", "One team, one outcome", "<p>How we build.</p>",
           extra=" data-nofoot"),
     {"mode": "read_alone"}, [], ["L24"]),

    ("topic titles back to back",
     slide("01-a", "Market overview", role="fact-base")
     + slide("02-b", "Our approach", role="workplan"),
     {}, ["L04"], []),

    ("headline over 15 words",
     slide("01-a", "This headline runs on and on and on and on and on and on "
                   "and on past every reasonable ceiling"),
     {}, ["L08"], []),

    ("board deck with no ask",
     slide("01-a", "We recommend the reallocation", role="recommendation"),
     {"family": "board-decision"}, ["L16", "L29"], []),

    ("closes on Questions",
     slide("01-a", "We recommend the reallocation", role="recommendation")
     + slide("02-b", "Questions?", role="ask"),
     {}, ["L29"], []),

    ("pitch opens with the seller",
     slide("00-c", "Cover", role="cover") + slide("01-a", "Our team has run this before",
                                                  role="team"),
     {}, ["L14"], []),

    ("client name on a thought-leadership deck",
     slide("01-a", "Example Bank needs one path to delivery-ready work"),
     {"confidentiality": "thought-leadership"}, ["R03"], []),

    ("30-word sentence in prose",
     slide("01-a", "The work changed",
           "<p>" + " ".join(["word"] * 34) + ".</p>"),
     {}, ["R05"], []),

    ("unknown archetype",
     slide("01-a", "The work changed", role="not-a-real-role"),
     {}, ["R07"], []),

    ("spaced en dash in prose is an em dash in disguise",
     slide("01-a", "The work changed",
           "<p>The team shipped weekly &ndash; and quality held.</p>"),
     {}, ["R01"], []),

    # ---- must NOT fire ---------------------------------------------------
    # Every one of these fired against a real deck before the rule was narrowed.
    ("en dash as an empty table cell is not an em dash",
     # The exact shape from the capability matrix in deck 08 and three
     # other decks: a dash between bullet glyphs meaning "not applicable".
     slide("01-a", "Capability coverage",
           '<table><tr><td>rules engine, partner API, portal</td>'
           '<td>&#9679; &#9679; &#9679; &ndash; &#9679;</td>'
           '<td>Insurance</td></tr></table>'),
     {}, [], ["R01"]),

    ("en dash as a numeric range is correct typography",
     slide("01-a", "Three waves run 2026&ndash;2027", "<p>The base case holds 8&ndash;18 weeks.</p>"),
     {}, [], ["R01"]),

    ("diagram labels are not one enormous sentence",
     slide("01-a", "One path from strategy to work",
           "".join(f"<div class='step'><b>0{i}</b> Stage {i} the label for it</div>"
                   for i in range(1, 9))),
     {}, [], ["R05"]),

    ("9.5px uppercase eyebrow is a design element",
     slide("01-a", "The work changed",
           "<style>.tag{font-size:9.5px;letter-spacing:.08em;text-transform:uppercase}</style>"
           "<span class='tag'>Workstream one</span>"),
     {}, [], ["L26"]),

    ("a cover is allowed to be a label",
     slide("00-c", "Dealer Portal 2.0", role="cover")
     + slide("01-a", "The three workstreams only work as one machine", role="framework"),
     {}, [], ["L04", "L07"]),

    ("verbless headline ending in a full stop still reads as a claim",
     slide("01-a", "Two segments, eighty percent of category growth."),
     {}, [], ["L04"]),

    # The line that produced this rule: a counted list shipped in an appendix
    # because the whole page was exempt from the title checks.
    ("counted list in the appendix still fires",
     slide("00-c", "Cover", role="cover")
     + slide("01-a", "The outcome moved and the work changed", role="ask")
     + slide("90-div-appendix", "Appendix", role="appendix")
     + slide("91-x", "One flow, five teams, and nobody hands off.", role="appendix"),
     {}, ["R09"], []),

    ("appendix is not held to main-line rules",
     slide("00-c", "Cover", role="cover")
     + slide("01-a", "The outcome moved and the work changed", role="ask")
     + slide("90-div-appendix", "Appendix", role="appendix")
     + slide("91-x", "Market overview", role="fact-base"),
     {}, [], ["L04"]),

    # R09. The headline that produced this rule, on a workshop cover slide.
    ("counted list headline",
     slide("01-a", "Ninety minutes, two questions, four decisions."),
     {}, ["R09"], []),

    ("counted list with a verb smuggled in at the end",
     slide("01-a", "Thirty days, three owners, one number read twice."),
     {}, ["R09"], []),

    # R09 negatives. A real sentence that happens to carry commas and numbers
    # is not a counted list, and flagging it is how this rule gets switched off.
    ("a sentence with a number and a comma is not a list",
     slide("01-a", "Two releases a week, on the platform you already own"),
     {}, [], ["R09"]),

    ("a numbered subject with a verb is a claim",
     slide("01-a", "Four levers bend the cost curve, and one gateway is where they run"),
     {}, [], ["R09"]),

    ("three-part sentence carried by one verb",
     slide("01-a", "The optimizer reads price, weather and telemetry before it dispatches"),
     {}, [], ["R09"]),

    # R10 is a deck-scale rule: each of these headlines is fine alone, and six
    # of them in a row is the defect.
    ("one rhetorical shape dominates the main line",
     "".join(slide(f"0{i}-a", h) for i, h in enumerate([
         "Building got fast. Proving it did not.",
         "Output went up. The queue did not move.",
         "The phase goes away. The testers stay.",
         "Cost fell. Risk did not.",
         "The pilot worked. The rollout stalled.",
         "Revenue grew 12% on enterprise deals last quarter",
         "Clinicians abandon the workflow at the third click",
     ])),
     {}, ["R10"], []),

    ("a deck with varied headlines is silent",
     "".join(slide(f"0{i}-a", h) for i, h in enumerate([
         "Revenue grew 12% on enterprise deals last quarter",
         "Clinicians abandon the workflow at the third click",
         "The optimizer pays for itself inside two quarters",
         "Only one step in the release got faster",
         "Two releases a week, on the platform you already own",
         "Building got fast. Proving it did not.",
         "The specification is the test",
     ])),
     {}, [], ["R10"]),

    # R11. The three that shipped in one deck and were all pulled. Each one
    # scans, which is the whole problem: it feels finished and asserts nothing.
    ("a maxim in prose",
     slide("01-a", "We scope the build off what they used",
           "<p>The proof is the estimate. One statement of work covers both.</p>"),
     {}, ["R11"], []),

    ("a maxim in a headline",
     slide("01-a", "The factory is the asset"),
     {}, ["R11"], []),

    ("a maxim with no leading article",
     slide("01-a", "Governance is the product"),
     {}, ["R11"], []),

    # Two maxims inside one headline. This escaped for as long as the headline
    # was tested as a single string: aphorism() matches one copula sentence, so
    # a headline holding two of them matched neither half. Found by a human
    # labeling preference pairs, who called the line robotic while the rule
    # written for that exact shape stayed quiet.
    ("two maxims in one headline",
     slide("01-a", "The standards are the head start. The delta is the asset."),
     {}, ["R11"], []),

    ("the metaphor half of the same tic",
     slide("01-a", "Symmetry earns trust",
           "<p>Consistent layout is the language of trust in an enterprise tool.</p>"),
     {}, ["R11"], []),

    # R11 negatives. A pronoun subject means somebody is talking rather than
    # pronouncing, and a superlative object means the sentence is picking one
    # out of a set. Both of these are real lines from decks in this repo.
    ("a pronoun subject is somebody talking",
     slide("01-a", "We should own the platform we run on",
           "<p>This is the first thing we own that keeps earning after the hours stop.</p>"),
     {}, [], ["R11"]),

    ("a definition that carries a clause is a claim",
     slide("01-a", "Data and Analytics is the ground every agent stands on"),
     {}, [], ["R11"]),

    ("an ordinary copula sentence is not a maxim",
     slide("01-a", "Two releases a week on the platform you own",
           "<p>Their cloud is the only place the sensitive parts of it ever run.</p>"),
     {}, [], ["R11"]),

    # R12. Both of these were called condescending by name. The audience for
    # these decks is consultants, reading a deck.
    ("knocking the format in prose",
     slide("01-a", "We run a one-month proof",
           "<p>One pod, one month. A working web app rather than another slide.</p>"),
     {}, ["R12"], []),

    ("knocking the format in a headline",
     slide("01-a", "A demo beats a deck"),
     {}, ["R12"], []),

    # R12 negative. Naming the deliverable without the swipe is the fix, so the
    # fix must not trip the rule that produced it.
    ("naming the deliverable is silent",
     slide("01-a", "We run a one-month proof",
           "<p>We put a pod on it for a month, and their own people have used what came "
           "out.</p>"),
     {}, [], ["R12", "R19"]),

    # R19. The three shapes, all from deck 21. The reviewer quoted the second
    # one back as the perfect example of the tic.
    ("inventory headline",
     slide("01-a", "Our practice covers five capabilities."),
     {}, ["R19"], []),

    ("N of these, one of those, in a standfirst",
     slide("01-a", "We built this platform with AI at every stage",
           "<p>Six external feeds, one shape for everything downstream.</p>"),
     {}, ["R19"], []),

    ("counted opener in prose",
     slide("01-a", "We have done this before",
           "<p>Eight recent engagements, and most of them drew on more than one.</p>"),
     {}, ["R19"], []),

    ("counted opener in a headline",
     slide("01-a", "Six engagements, and what came out of each."),
     {}, ["R19"], []),

    # R19 negatives. A measured number is a finding and earns the front of the
    # sentence, and the fix for each shape above must stay silent.
    ("a measured number opening a headline is a finding",
     slide("01-a", "Seventy-six market programs, and none of them is code."),
     {}, [], ["R19"]),

    ("a count inside a real sentence is silent",
     slide("01-a", "A business user can map a new feed in an afternoon",
           "<p>One workflow you already release, measured before and after, with your "
           "engineers on the team.</p>"),
     {}, [], ["R19"]),

    ("the rewrite of the inventory headline is silent",
     slide("01-a", "Modern development is what we do for clients",
           "<p>These are recent engagements, and most drew on more than one part of the "
           "practice.</p>"),
     {}, [], ["R19"]),

    # R20. Scenery. Both of these were pulled off deck 21 in one message.
    ("an abstraction given eyes",
     slide("01-a", "The room sees three versions the same day."),
     {}, ["R20"], []),

    ("a system turned into a place",
     slide("01-a", "We made the CRM readable",
           "<p>Their CRM became a place you can look around.</p>"),
     {}, ["R20"], []),

    # R20 negative. A real team doing a real thing, and the idiom settlement
    # people actually use, both have to stay legal.
    ("naming the actor is silent",
     slide("01-a", "Product prototypes in real code with engineering",
           "<p>The business owns the mapping, and the market says what it paid.</p>"),
     {}, [], ["R20"]),

    # R21. The paraphrase where the word exists. "outside is weird, its like
    # integrations right?"
    ("folksy paraphrase in a headline",
     slide("01-a", "Every engine that talks to the outside has a twin."),
     {}, ["R21"], []),

    ("folksy paraphrase in prose",
     slide("01-a", "The pipeline holds up",
           "<p>Under the hood there are a bunch of moving parts.</p>"),
     {}, ["R21"], []),

    # R26. "We build the X that does Y." The noun is a placeholder and the
    # clause behind it is doing its job. Nobody says this out loud.
    ("we build the x that does y, in a headline",
     slide("01-a", "We build the tracker that reads adoption per use case."),
     {}, ["R26"], []),

    ("the empty noun rescued by its clause",
     slide("01-a", "Adoption is visible weekly",
           "<p>This is the layer that decides what a call costs.</p>"),
     {}, ["R26"], []),

    # R26 negatives. A relative clause after a specific noun is good English,
    # and half the deck is built out of them.
    ("relative clause after a specific noun",
     slide("01-a", "Name the use case that exposes the gap."),
     {}, [], ["R26"]),

    ("checks that decide, which is what they do",
     slide("01-a", "Every change clears the same gate",
           "<p>The checks that decide whether a change ships run on every commit.</p>"),
     {}, [], ["R26"]),

    # R27. Clauses stacked on commas in a chunk read at a glance. The line that
    # produced the rule is the first case, verbatim off deck 23.
    ("a card heading glued together with a comma",
     slide("01-a", "We write done in week one",
           '<div class="hd">What done says, written in week one and cleared at handoff</div>'),
     {}, ["R27"], []),

    ("three phrases stacked in a chip",
     slide("01-a", "Teaching happens inside delivery",
           '<span class="d">Teaching inside delivery, on the team\'s own work, per segment.</span>'),
     {}, ["R27"], []),

    ("a comma before and, inside a fragment",
     slide("01-a", "Agents read the governed tables",
           '<i>Agents query the gold tables through a tool, read only, and no copy leaves '
           'the lake</i>'),
     {}, ["R27"], []),

    # R27 negatives, and these are the half that matters. Every one is a false
    # positive the pattern produced against a real deck before it was narrowed.
    ("an enumeration is not stacking",
     slide("01-a", "Master data lands first",
           '<i>Projects, context files, permissions and the working loop.</i>'),
     {}, [], ["R27"]),

    ("an ampersand list is still a list",
     slide("01-a", "Data and analytics sit in one practice",
           '<li>AI, Machine Learning &amp; Automation</li>'),
     {}, [], ["R27"]),

    ("an attribution is a pair, not a stack",
     slide("01-a", "The platform reached real users",
           '<span class="q">CEO, Fortune 500 energy company</span>'),
     {}, [], ["R27"]),

    ("one comma and a conjunction after it is ordinary English",
     slide("01-a", "Every number traces to a run",
           '<i>Batch and table logs, so a number on a report traces to the run that wrote '
           'it.</i>'),
     {}, [], ["R27"]),

    ("a fronted subordinate clause takes its comma",
     slide("01-a", "We start where the work already runs",
           '<div class="n">Where your engineers already run this, we start at transfer.</div>'),
     {}, [], ["R27"]),

    ("running prose keeps its commas",
     slide("01-a", "The engine reached the settlement team",
           "<p>The rules lived in a workbook, the workbook was rebuilt every season, and "
           "finance settled from a different number.</p>"),
     {}, [], ["R27"]),

    # R21 negatives. Real engineering jargon is not the defect: the reader says
    # these out loud every day, and flagging them is how the rule gets ignored.
    ("real jargon stays legal",
     slide("01-a", "Every integration has a twin we run ourselves",
           "<p>The green build covers the happy path, and a job that reported success "
           "with no data still pages somebody.</p>"),
     {}, [], ["R21"]),

    # R18. US spelling. Both of these shipped: `programme` in slide copy, and
    # `artefact` and `recolour` all over the storyboard that planned the deck.
    ("British spelling in prose",
     slide("01-a", "The release waits on testing",
           "<p>Every artefact in the programme is coloured by hand.</p>"),
     {}, ["R18"], []),

    ("British spelling in a headline",
     slide("01-a", "We organise the work around one release"),
     {}, ["R18"], []),

    # R18 negative. The launch lockup is a real filename on disk, so the one
    # British spelling this repo is allowed to keep must not fail a build.
    ("the lockup filename is allowed",
     slide("01-a", "One firm, one lockup",
           '<p>We ship both marks.</p><img class="brand" src="img/lockup-colour.png">'),
     {}, [], ["R18"]),

    # R18 negative. Words that are the same in both dialects, and the US noun
    # forms that look like the pattern. Flagging these is how the rule would
    # become noise.
    ("US spelling and shared words stay silent",
     slide("01-a", "The analysis holds up",
           "<p>Our analysis of the license terms shows the practice is standard. "
           "We synthesize the dialogue into one program.</p>"),
     {}, [], ["R18"]),

    # R18 negative, and the one that was live: `analyses` after a determiner or
    # a number is the plural of `analysis`, correct US English. R18 is an error
    # and `spelling --fix` rewrites in place, so the unconditional swap was
    # silently corrupting a correct word.
    ("the plural noun analyses is left alone",
     slide("01-a", "The analyses agree",
           "<p>Three analyses of the same quarter and our analyses of the "
           "backlog land in the same place.</p>"),
     {}, [], ["R18"]),

    # R18 positive, the other half of that pair. After a pronoun it is the
    # British verb and it still has to fire.
    ("the British verb analyses still fires",
     slide("01-a", "The engine reads the repository",
           "<p>It analyses every commit before the build runs.</p>"),
     {}, ["R18"], []),
]


def run():
    failures = []
    for label, html, contract_over, must, must_not in CASES:
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as tmp:
            pass
        d = FakeDeck(html, contract_over, tmp=tmp)
        got = {kind for _, kind, _ in contentlint.check(d)}
        for rule in must:
            if rule not in got:
                failures.append(f"{label}: expected {rule}, got {sorted(got) or 'nothing'}")
        for rule in must_not:
            if rule in got:
                failures.append(f"{label}: {rule} fired and should not have")
        pathlib.Path(tmp.name).unlink(missing_ok=True)

    # A deck with no contract gets the firm rules and nothing else. Not
    # declaring a contract used to switch off the five rules no profile is
    # allowed to switch off, which is the same hole reached from the other side:
    # deck 15 shipped a live em dash through it. The standards half stays quiet,
    # which is the promise that lets every pre-existing deck keep building.
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as tmp:
        pass
    d = FakeDeck(slide("01-a", "Market overview",
                       "<p>x — y, not z. We leverage things and we organise them.</p>"),
                 tmp=tmp)
    d.config = {}
    got = {kind for _, kind, _ in contentlint.check(d)}
    for rule in ("R01", "R18"):
        if rule not in got:
            failures.append(f"no contract: firm rule {rule} did not fire")
    for rule in ("R02", "L27", "R05"):
        if rule in got:
            failures.append(f"no contract: {rule} is not a firm rule and fired anyway")
    pathlib.Path(tmp.name).unlink(missing_ok=True)

    print(f"{len(CASES) + 1} cases")
    for f in failures:
        print("  FAIL " + f)
    if not failures:
        print("  all pass")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(run())
