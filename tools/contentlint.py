"""
Content rules: the deterministic half of spec/rules.json.

**Every rule here is gated on the deck having a contract.** A deck with no
contract in deck.json gets exactly the structure and layout checks it always
got. That is not politeness, it is what lets fifteen decks written before this
existed keep building untouched.

The rules that need judgment (does the body prove the title, is this visual
decorative, does the storyline cohere) are deliberately absent. They live in the
skill's review.md as critic passes, because a linter that guesses at them
produces noise, and a noisy linter gets switched off.
"""
import json
import re

import contract
import deckparse
import paths
import profilelint
import profiles
import usspell
from deckparse import appendix, main_line, slides

SPEC = contract.SPEC

# --------------------------------------------------------------- language ----

# Words that read as filler, consultant boilerplate, or an AI tell. From
# craft.md section 4 and the spec's L27 dictionary.
BANNED = {
    "leverage": "use", "leveraging": "using", "leverages": "uses",
    "robust": "say what makes it hold up", "seamless": "say what stopped breaking",
    "seamlessly": "say what stopped breaking", "holistic": "name the parts",
    "empower": "say who can now do what", "empowering": "say who can now do what",
    "unlock": "say what is now possible", "unlocking": "say what is now possible",
    "delve": "go into", "utilize": "use", "utilizing": "using",
    "best-in-class": "compared with what", "world-class": "compared with what",
    "cutting-edge": "name the technology", "state-of-the-art": "name the technology",
    "synergy": "say which two things fit", "synergies": "say which two things fit",
    "paradigm": "drop it", "transformative": "say what it changes",
    "game-changing": "say what it changes", "turnkey": "say what is already done",
    "bespoke": "custom", "myriad": "many", "plethora": "many",
    "it is worth noting that": "delete it", "in order to": "to",
    "at the end of the day": "delete it", "moving forward": "delete it",
}

# R08. Procurement and sales-desk register. These are not AI tells, they are
# worse: they are words a consulting leader would never say out loud to another
# consulting leader, and they arrive when a slide is being padded to sound
# commercial. Each one produced a real line somebody wanted deleted on sight.
DESK_TALK = {
    "re-procure": "say what the client actually has to do again",
    "reprocure": "say what the client actually has to do again",
    "procurement cycle": "say who has to approve it and when",
    "one throat to choke": "never",
    "single pane of glass": "say what they can finally see",
    "land and expand": "never put the sales motion on a client slide",
    "wallet share": "never",
    "share of wallet": "never",
    "value proposition": "just state the value",
    "value prop": "just state the value",
    "trusted advisor": "show it, do not claim it",
    "end-to-end excellence": "name the two ends",
    "full spectrum": "name the parts",
    "one-stop shop": "say what they no longer have to buy separately",
    "best of breed": "name the thing",
    "win-win": "say what each side gets",
    "low-hanging fruit": "name the fix",
    "boil the ocean": "say what is out of scope",
    "north star metric": "name the number",
    "strategic imperative": "say why it cannot wait",
    "mission critical": "say what breaks without it",
    "future-proof": "say what it survives",
    "right-size": "say bigger or smaller",
    "sticky": "say what makes them stay",
}

# R11. The definitional aphorism: "The proof is the estimate." A short copula
# sentence with a definite article on both sides, which reads as a maxim and
# asserts nothing anybody can check. The firms this repo is written against say
# what the mechanism is instead: "A month of real delivery is what we price the
# rest against." The tic is seductive because it scans, so it needs a detector
# rather than a rule of thumb.
APHORISM = re.compile(
    r"^(?:the\s+)?([\w'-]+(?:\s+[\w'-]+)?)\s+(?:is|are)\s+the\s+([\w'-]+(?:\s+[\w'-]+)?)$")

# Left-hand words that make the sentence ordinary rather than a maxim. "This is
# the first thing we own" is a person talking; "The factory is the asset" is a
# fridge magnet.
APHORISM_SUBJ_STOP = {"this", "that", "it", "there", "here", "they", "we", "you", "i",
                      "he", "she", "these", "those", "what", "who", "everything",
                      "nothing", "anything", "something", "which"}

# Right-hand openers that mean the sentence is picking one out of a set rather
# than defining a thing as another thing.
APHORISM_OBJ_STOP = {"first", "second", "third", "only", "same", "best", "most", "last",
                     "next", "whole", "entire", "real", "one", "two", "other", "reason",
                     "fastest", "hardest", "biggest", "smallest", "cheapest"}

# The metaphor half of the same tic. "Symmetry is the language of trust."
APHORISM_OF = ("the language of", "the currency of", "the architecture of",
               "the engine of", "the backbone of", "the lifeblood of",
               "the heartbeat of", "the connective tissue")

# R12. Knocking the format instead of naming what the client gets. "A working
# web app rather than another slide" tells a room full of consultants that the
# thing in front of them is worthless, and it is a cheap shot nobody at MBB
# takes. Say what was delivered and let the contrast be obvious.
BELITTLE = re.compile(
    r"\b(?:rather than|instead of|not|beats?|more than|never|no|over)\s+"
    r"(?:just\s+)?(?:another\s+|yet\s+another\s+|a\s+|an\s+|the\s+)?"
    r"(?:slide|slides|slideware|deck|decks|powerpoint|report|reports|readout|readouts"
    r"|shelfware|binder|binders|deliverable)\b")

# R20. Scene-setting, and the abstraction given a pair of eyes. "The room sees
# three versions the same day." "Their CRM became a place you can look around."
# Both were called out on deck 21, in those words: stop talking about a room, no
# analogies, say who does what. The audience is engineers and their leadership,
# and they want the actor named. The verb list is deliberately about perception
# and movement: "the business owns the mapping" is a real sentence about a real
# team, and "the market says it paid" is how settlement is discussed out loud.
PERSONIFY = re.compile(
    r"\bthe\s+(?:room|floor|table|business|market|enterprise|organization|industry)\s+"
    r"(?:sees|saw|hears|heard|watches|watched|feels|felt|walks|walked|knows|knew|"
    r"wants|wanted|understands|understood|learns|learned|discovers|discovered|"
    r"experiences|experienced)\b", re.I)

# The analogy itself: a thing turned into a metaphor for another thing, or the
# reader asked to picture something instead of being told what happened.
ANALOGY = re.compile(
    r"\bbecame?\s+a\s+(?:place|space|world|home|window\s+onto)\b"
    r"|\ba\s+(?:place|space|world)\s+(?:you|we|they|anyone|somebody|someone)\s+can\b"
    r"|\bthink\s+of\s+it\s+as\b|\bimagine\s+(?:a|an|the|what|how)\b"
    r"|\bit\s+is\s+like\s+(?:a|an)\b", re.I)

# R21. The folksy paraphrase where the industry term exists. "Every engine that
# talks to the outside has a twin" was called out in exactly those terms: the
# word is integration, and groping around it is what makes us look like we do
# not do the work. The audience is engineers and their leadership. They have
# names for these things and they use them.
#
# The rule for adding to this list: only phrases where a precise term exists and
# the paraphrase is vaguer. Real engineering jargon stays legal, because the
# reader says it out loud every day: happy path, green build, blast radius,
# backpressure, a job reporting success.
VAGUE = {
    "talks to the outside": "integration, or name the system it integrates with",
    "talk to the outside": "integration, or name the system it integrates with",
    "the outside world": "name the systems: providers, market operators, gateways",
    "out there in the wild": "name where it runs",
    "under the hood": "name the component",
    "behind the scenes": "say what runs, and when",
    "the plumbing": "name it: the pipeline, the connectors, the transport",
    "the guts": "name the component",
    "moving parts": "name the parts, or say how many services",
    "green job": "a job that reported success, if the reader is not on call",
    "some sort of": "name it",
    "a bunch of": "say how many",
    "stuff": "name it",
}

# Verbs that make a headline an assertion rather than a label. Deliberately a
# closed list: morphological guessing ("ends in -s so it is a verb") mislabels
# plural nouns constantly, and a false topic-title warning on a good headline is
# how a linter loses trust.
VERBS = set("""
is are was were be been being am
has have had
do does did
will would can could may might must shall should
gets get got gives give gave takes take took makes make made
grew grow grows fell fall falls rose rise rises drops drop dropped
beat beats beaten hit hits missed miss misses
delivers deliver delivered drives drive drove drove moved move moves
needs need needed wants want wanted requires require required
builds build built runs run ran works work worked fails fail failed
starts start started stops stop stopped keeps keep kept
costs cost adds add added removes remove removed cuts cut
creates create created produces produce produced returns return returned
explains explain explained shows show showed shown proves prove proved
means mean meant leaves leave left comes come came goes go went
owns own owned holds hold held brings bring brought turns turn turned
becomes become became remains remain remained stays stay stayed sits sit sat
lands land landed carries carry carried trails trail trailed leads lead led
depends depend depended relies rely relied
compounds compound compounded protects protect protected
bends bend bent hands hand handed
approves approve approved authorize authorizes authorized confirm confirms confirmed
name names named choose chooses chose pick picks picked
scales scale scaled ships ship shipped wins win won loses lose lost
""".split())

MODALS = {"will", "would", "can", "could", "may", "might", "must", "should", "shall"}

# Number words, for the counting-list headline in R09. A headline that opens
# each clause with one of these is almost always a cadence rather than a claim.
NUMERALS = set("""
one two three four five six seven eight nine ten eleven twelve
thirteen fourteen fifteen sixteen seventeen eighteen nineteen
twenty thirty forty fifty sixty seventy eighty ninety hundred
first second third fourth fifth
""".split())

# R26. "We build the X that does Y." The noun is a placeholder and the relative
# clause is doing its job for it, which is why nobody says this out loud. Either
# the noun is specific enough to stand alone ("we build the adoption tracker") or
# the sentence should say what we do with a verb ("we instrument adoption per use
# case"). Prefer a specific object or a direct statement of the action.
#
# Two shapes, both narrow on purpose. A relative clause after a *specific* noun is
# good English and stays legal: "the use case that exposes the gap", "the checks
# that decide whether a change ships".
BUILD_THAT = re.compile(
    r"\b(?:we|our\s+(?:engineers|team|agents)|agents?|the\s+agent|it|they)\s+"
    r"(?:build|builds|built|create|creates|created|make|makes|made|deliver|delivers|"
    r"delivered|write|writes|wrote|ship|ships|shipped|stand\s+up|stood\s+up)\s+"
    r"(?:the|a|an)\s+(?:[a-z-]+\s+)?[a-z-]+\s+that\s+[a-z-]+", re.I)

# The same construction without the verb in front: a noun that names nothing,
# rescued by the clause behind it. Closed list, and only the genuinely empty ones.
EMPTY_NOUN_THAT = re.compile(
    r"\b(?:the|a|an|one)\s+(?:thing|system|layer|piece|mechanism|solution|tracker|"
    r"instrument|dashboard|tooling|capability)\s+that\s+[a-z-]+", re.I)

# R27. Clauses stacked on commas inside a short chunk. A card heading, a chip, a
# diagram caption or a table cell is read at a glance, and a comma in one is a
# clause the writer did not want to commit to: "What done says, written in week
# one and cleared at handoff" is three fragments glued together and the reader
# has to assemble it. Running prose is exempt, because a comma in a sentence is
# just punctuation; this measures the fragments, where it is a symptom.
#
# Four exemptions, all of them false positives this pattern produced on real
# decks before they were added:
#   TIGHT_LIST  an enumeration is not stacking. "Programs, regions and zones",
#               "AI, Machine Learning & Automation", "Projects, context files,
#               permissions and the working loop".
#   short segs  every segment four words or fewer with no comma before a
#               conjunction is an attribution or a pair, not a stack.
#               "CEO, Fortune 500 energy company", "Day 7, execs included".
#   JOINS_NEXT  one comma and a conjunction after it is ordinary English.
#               "Batch and table logs, so a number traces to the run".
#   FRONTED     one comma after a fronted subordinate clause, same.
#               "Where your engineers already run this, we start at transfer".
TIGHT_LIST = re.compile(
    r"\b[\w'’&-]+(?:\s+[\w'’-]+)?"
    r"(?:,\s+[\w'’&-]+(?:\s+[\w'’-]+)?)+\s+(?:and|or|&)\s+", re.I)
COMMA_CONJ = re.compile(r",\s*(?:and|or|but)\b", re.I)
JOINS_NEXT = re.compile(
    r"^(?:and|or|but|so|because|which|then|though|while|yet)\b", re.I)
FRONTED = re.compile(
    r"^(?:where|when|if|while|once|because|although|though|after|before|"
    r"unless|until|as|whenever|given)\b", re.I)
# A leaf run: an element whose content holds no further element of its own. That
# is the unit a reader takes in at a glance, and it is deliberately not the
# slide: flattening a slide welds forty labels into one comma-riddled string.
LEAF_RUN = re.compile(
    r"<(b|i|em|s|u|span|div|h[23]|li|td|th)\b[^>]*>"
    r"((?:(?!<(?:b|i|em|s|u|span|div|h[23]|li|td|th)\b)[^<]|<br\s*/?>)*?)</\1>",
    re.I | re.S)

# R22. The register a CEO, a CFO or a strategy lead reads as noise. None of these
# is an AI tell and none is technically wrong. They are the words a deck reaches
# for when it wants to sound important, and an executive has heard every one of
# them from a vendor. Say the number, the mechanism or the decision instead.
EXEC_FILLER = {
    "moving the needle": "name the number that moves",
    "move the needle": "name the number that moves",
    "double click": "say what you would look at",
    "table stakes": "say what the market now requires",
    "at the end of the day": "cut it and state the claim",
    "game changer": "say what changes",
    "game-changing": "say what changes",
    "best in class": "name the benchmark and where we sit",
    "best-in-class": "name the benchmark and where we sit",
    "world class": "name the benchmark",
    "world-class": "name the benchmark",
    "next generation": "say what is new about it",
    "next-generation": "say what is new about it",
    "cutting edge": "say what it does",
    "state of the art": "say what it does",
    "supercharge": "name the mechanism",
    "unlock value": "say what gets earned, and by whom",
    "unlocks value": "say what gets earned, and by whom",
    "paradigm": "say what changed",
    "synergies": "name the cost or the revenue that changes",
    "quick win": "name the thing and when it lands",
    "deep dive": "say what you will look at",
    "laser focus": "state the priority",
    "laser-focused": "state the priority",
    "secret sauce": "name the capability",
    "no brainer": "make the case",
    "no-brainer": "make the case",
    "turnkey": "say what the customer still has to do",
    "seismic shift": "say what changed",
    "bleeding edge": "say what it does",
}

# R23. Sector words that are loose where this industry has a precise one. The
# audience runs a retail energy and DER business; a vague word here reads as
# somebody who does not work in it. Real terms stay: behind the meter, load
# shed, baseline, settlement, curtailment, ancillary, nomination.
SECTOR = {
    "energy market": "wholesale market or retail market, whichever is meant",
    "energy markets": "wholesale markets or retail markets, whichever is meant",
    "power prices": "capacity, energy or ancillary prices",
    "power price": "the capacity, energy or ancillary price",
    "turn on the assets": "dispatch",
    "turn the assets on": "dispatch",
    "shut down the plant": "curtail the load",
    "smart grid": "name the capability",
    "green energy": "clean energy, or name the program",
    "power company": "utility, and say whether it is an IOU, a municipal or a co-op",
    "electric company": "utility",
    "electricity company": "utility",
    "the power grid": "the grid",
    "energy usage": "load, or consumption",
    "kilowatt hours of capacity": "capacity is measured in MW, energy in MWh",
}

# R24. Sector acronyms that have to be expanded once somewhere in the deck. A
# reader outside the product org should not have to know DERMS or ELCC, and a
# reader inside it loses nothing from seeing it spelled out on first use.
ACRONYMS = {
    "VPP": r"virtual power plant",
    "DER": r"distributed energy resource",
    "DERMS": r"distributed energy resource management",
    "BESS": r"battery energy storage",
    "ISO": r"independent system operator",
    "RTO": r"regional transmission",
    "IOU": r"investor[- ]owned utilit",
    "ELCC": r"effective load carrying",
    "MILP": r"mixed integer linear program|mixed integer program",
    "AMI": r"advanced metering",
    "MDM": r"meter data management",
    "PPA": r"power purchase agreement",
}

# R19. The counts a deck reaches for when it has not decided what the point is:
# small, round, and almost always a tally of our own parts. "Five capabilities",
# "six external feeds", "four decisions". A measured number is different, and it
# is deliberately not in this set: 76 program rule sets, 2,184 runs, forty-five
# days are findings, and a finding earns the front of a sentence. Hyphenated
# compounds ("seventy-six") are read as measurements for the same reason.
SMALL_COUNTS = set("""
one two three four five six seven eight nine ten eleven twelve
twenty thirty forty fifty sixty seventy eighty ninety hundred
""".split())
_COUNTS_RE = "|".join(sorted(SMALL_COUNTS))

# The inventory sentence: our own thing, a verb of containment, and a tally.
# "Our practice covers five capabilities." The reader now knows how many boxes
# the exhibit has and nothing about what any of them does for them.
INVENTORY = re.compile(
    r"\b(?:covers?|spans?|includes?|has|have|offers?|comprises?|contains?|consists\s+of|"
    r"is\s+made\s+up\s+of|brings?|supports?|provides?)\s+"
    r"(?:" + _COUNTS_RE + r"|\d{1,2})\s+[\w-]+s\b", re.I)

# The "N of these, one of those" formula. It scans like a finding and it is an
# inventory with a rhythm. Named for the line that got it written: "Six external
# feeds, one shape for everything downstream."
NX_ONE = re.compile(
    r"\b(?:" + _COUNTS_RE + r")\s+(?:[\w-]+\s+){0,2}[\w-]+s\b[^,.;:]{0,20},\s+"
    r"(?:and\s+|then\s+)?(?:just\s+|only\s+)?(?:" + _COUNTS_RE + r"|a\s+single)\b", re.I)

# Roles whose slides are labels by design. A cover or a divider is supposed to
# be a topic.
LABEL_ROLES = {"cover", "appendix"}

# In a new-opportunity pitch these are the seller talking about itself. The
# blueprint's named failure mode for the family is leading with them.
SELLER_ROLES = {"team", "case"}

DECISION_FAMILIES = {"board-decision", "strategy-recommendation", "commercial-diligence",
                     "value-creation"}


def words(s: str) -> list:
    return [w for w in re.split(r"[\s ]+", s) if w]


def is_claim(headline: str) -> bool:
    """Does this headline assert something, or is it a label?

    A claim carries a finite verb. Failing that, a long headline ending in a
    full stop or question mark is taken as a claim too, which covers verbless
    constructions that still make a point ("Two segments, eighty percent of
    growth.").
    """
    if not headline:
        return False
    toks = [re.sub(r"[^\w'-]", "", w).lower() for w in words(headline)]
    toks = [t for t in toks if t]
    if any(t in VERBS for t in toks):
        return True
    if len(toks) >= 6 and headline.rstrip().endswith((".", "?", "!")):
        return True
    return False


def sentences(text: str) -> list:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def _numeral_led(part: str) -> bool:
    toks = [re.sub(r"[^\w'-]", "", w).lower() for w in words(part)]
    toks = [t for t in toks if t and t not in {"and", "then", "or"}]
    if not toks:
        return False
    head = toks[0].split("-")[0]
    return head in NUMERALS or bool(re.match(r"^\d", toks[0]))


def counting_list(headline: str) -> bool:
    """R09: is this headline a counted list wearing a full stop?

    "Ninety minutes, two questions, four decisions." asserts nothing. It is a
    cadence, and it passes is_claim only because of the escape hatch for
    verbless-but-pointed headlines. Two shapes fire:

      - three or more comma-separated parts and no finite verb anywhere
      - two or more parts, at least two of them opening with a number, and the
        first part doing nothing but naming a count

    The second catches the ones that smuggle a verb in at the end, such as
    "Thirty days, three owners, one number read twice."

    The first-part test is what separates the list from a real sentence that
    happens to count something. "Four levers bend the cost curve, and one
    gateway is where they run" opens with a subject that immediately acts, so
    it is a claim. "Four layers, and one number finance will sign" opens with a
    bare count and hands off to another one, so it is a list.
    """
    h = headline.rstrip(".!?").strip()
    parts = [p.strip() for p in h.split(",") if p.strip()]
    if len(parts) < 2:
        return False

    def verbs_in(text):
        return [t for t in (re.sub(r"[^\w'-]", "", w).lower() for w in words(text))
                if t in VERBS]

    if len(parts) >= 3 and not verbs_in(h):
        return True
    numeral_parts = sum(1 for p in parts if _numeral_led(p))
    return numeral_parts >= 2 and not verbs_in(parts[0])


def _leaf_runs(slide) -> list:
    """R27: every text run a reader takes in as one chunk.

    Leaf elements only, with the headline and the running prose taken out first.
    The headline has its own length rules and prose is allowed its commas, so
    what is left is the fragments: card headings, chips, diagram captions, table
    cells, legend items.
    """
    raw = re.sub(r"<h1[^>]*>.*?</h1>", " ", slide.raw, flags=re.S)
    raw = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    for m in deckparse.PROSE.finditer(raw):
        raw = raw.replace(m.group(0), " ")
    seen, out = set(), []
    for m in LEAF_RUN.finditer(raw):
        t = deckparse.clean(m.group(2))
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def comma_stacked(text: str) -> bool:
    """R27: does this chunk glue clauses together with commas?

    Four words to twenty, because below four there is nothing to stack and above
    twenty the run is prose that escaped the prose matcher. Then the exemptions
    in the TIGHT_LIST block above, in the order they cost the least to check.
    """
    words = text.split()
    if not 4 <= len(words) <= 20 or "," not in text:
        return False
    # Take the enumerations out first and judge what is left. Counting commas on
    # the raw string made "Fan out, pipeline and verify, and when to skip all
    # three" look like two-comma stacking when it is one list and one clause.
    stripped = TIGHT_LIST.sub(" ", text)
    if stripped.count(",") == 0:
        return False
    segments = [p.strip() for p in text.split(",") if p.strip()]
    if all(len(p.split()) <= 4 for p in segments) and not COMMA_CONJ.search(text):
        return False
    if stripped.count(",") == 1:
        head, tail = stripped.split(",", 1)
        if JOINS_NEXT.match(tail.strip()) or FRONTED.match(head.strip()):
            return False
    return True


def counted_opener(sentence: str) -> bool:
    """R19: does this line open on a bare tally and then change the subject?

    "Eight recent engagements, and most of them drew on more than one." "Six
    engagements, and what came out of each." "Four failures, ours, on our own
    platform." The count arrives before anything has been claimed, so the first
    thing the reader learns is how many items are coming.

    R09 already refuses the pure list. This is the half-list: a count, a comma,
    and then a real clause that would have been a better opening. Three guards
    keep it off ordinary prose. The opening phrase has to be short, so "One
    workflow you already release, measured before and after" survives. It has to
    be verbless, so "Three engines talk to the outside" survives. And the number
    has to be small and round, so "Seventy-six market programs, and none of them
    is code" survives, because that number is the finding.
    """
    s = sentence.strip().rstrip(".!?").strip()
    parts = [p.strip() for p in s.split(",") if p.strip()]
    if len(parts) < 2:
        return False
    toks = [re.sub(r"[^\w'-]", "", w).lower() for w in words(parts[0])]
    toks = [t for t in toks if t]
    if not toks or len(toks) > 4 or "-" in toks[0]:
        return False
    if toks[0] not in SMALL_COUNTS:
        return False
    return not any(t in VERBS for t in toks)


def aphorism(sentence: str) -> bool:
    """R11: is this sentence a maxim rather than a claim?

    "The proof is the estimate." Definite article, copula, definite article, and
    then it stops. It survives being repeated, which is exactly why it gets
    written, and it leaves the reader with nothing to agree or disagree with.

    The two stop lists are what keep it off ordinary prose. A pronoun subject
    means somebody is talking rather than pronouncing, and a superlative or
    ordinal object means the sentence is picking one out of a set. Both showed
    up in real copy the first time this ran.
    """
    s = sentence.strip().rstrip(".!?").strip().lower()
    if not 3 <= len(words(s)) <= 7:
        return False
    m = APHORISM.match(s)
    if not m:
        return False
    return (words(m.group(1))[0] not in APHORISM_SUBJ_STOP
            and words(m.group(2))[0] not in APHORISM_OBJ_STOP)


def two_beat(headline: str) -> bool:
    """The snap: two short sentences in parallel or antithesis.

    "Building got fast. Proving it did not." One of these is a good headline.
    Six of them in one deck is a jingle generator, which is what R10 counts.
    """
    sents = [s for s in sentences(headline) if s.strip(".!? ")]
    if len(sents) != 2:
        return False
    lens = [len(words(s)) for s in sents]
    return all(2 <= n <= 9 for n in lens) and sum(lens) <= 16


# Real client names never ship with the tooling. The workspace keeps its own
# list at private/client-names.json and this falls back to the shipped example,
# so a clone with no decks behind it still runs R03 against something.
#
# The tests pin it, because a suite whose result depends on which workspace it
# happens to be running beside is not a suite.
NAMES_PATH = None


def names_file():
    return NAMES_PATH or paths.private_file("client-names.json")


def client_names() -> dict:
    """{canonical: [aliases]}. Keys starting with _ are notes, not clients."""
    path = names_file()
    if not path.exists():
        return {}
    raw = json.loads(path.read_text())
    return {k: v for k, v in raw.items() if not k.startswith("_") and isinstance(v, list)}


def industry_label(canonical: str) -> str:
    path = names_file()
    if not path.exists():
        return ""
    return json.loads(path.read_text()).get("_industry_labels", {}).get(canonical, "")


# ------------------------------------------------------------------ rules ----

# The firm rules, from spec/profiles.json. `profiles.validate()` already refuses
# a profile that tries to switch one off, and `contract.lint_overrides` already
# refuses a deck that tries. Simply never declaring a contract used to switch all
# five off anyway, which is the same hole reached from the other side.
#
# Two of them need no contract to decide: an em dash is an em dash and a British
# spelling is a British spelling, whatever the deck is for. The other three all
# turn on `confidentiality`, which only a contract states, so they cannot run
# blind. They get named instead, once, so the gap is legible rather than silent.
FIRM_WITHOUT_CONTRACT = ("R01", "R18")
FIRM_NEEDING_CONTRACT = ("R03", "R13", "R16")


def _firm_only(deck, items) -> list:
    """The firm rules on a deck that never declared a contract.

    Nothing else runs. A deck written before any of this keeps building exactly
    as it did, which is the property that let fifteen of them survive.
    """
    out = []
    _language(items, out)
    out = [f for f in out if f[1] in FIRM_WITHOUT_CONTRACT]
    out.append(("INFO", "contract",
                "no contract, so only the firm rules ran. "
                + ", ".join(FIRM_NEEDING_CONTRACT)
                + " need the declared confidentiality and stayed off. "
                  "`./slides contract <deck> --init` turns the rest on."))
    return out


def check(deck) -> list:
    """[(severity, kind, message)].

    On a deck with no contract this is the firm rules and nothing else.
    """
    c = contract.get(deck)
    items = slides(deck)
    if not c:
        return _firm_only(deck, items)

    main = main_line(items)
    app = appendix(items)
    fam = c.get("family", "")
    arche = contract.archetypes()
    out = []

    _titles(main, fam, out)
    _appendix_titles(app, out)
    _roles(main, app, arche, fam, out)
    lint_local = contract.lint_overrides(deck)
    _language(items, out, lint_local["allow"], lint_local["ban"])
    _confidentiality(main, c, out)
    _acronyms(items, out)
    _third_person(items, c, out)
    _cover(items, out)
    _footers(deck, main, out)
    _lockup(deck, c, out)
    _density(main, c, out)

    # The writing profile, last. It does two things and only two: re-severities
    # or silences an R- or L-rule the declared standard genuinely disagrees with,
    # and adds the P-series checks that standard asks for.
    #
    # Every deck resolves to `house` unless its contract says otherwise, and
    # `house` silences nothing, so a deck that predates this file lints
    # exactly as it did plus three new warnings. Firm rules (em dash, client
    # names, third person, the client mark, US spelling) cannot be silenced by
    # any profile; `profiles.validate()` fails the spec that tries.
    prof = profiles.for_contract(c)
    for msg in lint_local["problems"]:
        out.append(("WARN", "lint", msg))
    out = [f for f in out if not prof.rule_off(f[1])]
    out = [(prof.rule_sev(rid, sev), rid, msg) for sev, rid, msg in out]
    out += profilelint.run(items, prof, main=main)
    # The deck's own switches go last, so they can also silence a P-series check
    # the profile switched on. A firm rule was already refused in
    # lint_overrides, so anything surviving to here is fair game.
    out = [f for f in out if f[1] not in lint_local["off"]]
    return out


def _appendix_titles(app, out):
    """R09 and L08 on appendix pages that carry a real headline.

    An appendix page is allowed to be a topic label, so L04 and L07 stay out of
    here. It is not allowed to be a counted list: "One flow, five teams, and
    nobody hands off" shipped in an appendix precisely because the whole page
    was exempt, and it is the same bad shape wherever it appears.
    """
    for s in app:
        h = s.headline
        if not h:
            continue
        n = len(words(h))
        if n > 18:
            out.append(("WARN", "L08",
                        f"{s.name}: headline is {n} words. The ceiling is 18."))
        if counting_list(h):
            out.append(("WARN", "R09",
                        f"{s.name}: {h!r} is a counted list rather than a claim. Appendix pages "
                        "may be topic labels, but not this shape."))


def _titles(main, fam, out):
    """L04, L07, L08, R09, R10: the titles must carry the argument, and they
    must not all carry it the same way."""
    run = []
    shapes = {"count": [], "beat": []}
    for s in main:
        if s.role in LABEL_ROLES:
            run = []
            continue
        h = s.headline
        if not h:
            out.append(("WARN", "L07", f"{s.name}: no headline. Every main-line slide needs one."))
            continue

        n = len(words(h))
        if n > 18:
            out.append(("WARN", "L08",
                        f"{s.name}: headline is {n} words. The ceiling is 18, and over it the "
                        "line wraps into the body."))

        if counting_list(h):
            shapes["count"].append(s.name)
            out.append(("WARN", "R09",
                        f"{s.name}: {h!r} is a counted list rather than a claim. Say what is "
                        "true about the parts, in a sentence you would say standing up."))
        elif two_beat(h):
            shapes["beat"].append(s.name)

        if is_claim(h):
            run = []
        else:
            run.append(s.name)
            if len(run) == 2:
                out.append(("WARN", "L04",
                            f"{', '.join(run)}: two consecutive titles are labels rather than "
                            "claims. Read them alone and the argument stops."))
            elif len(run) > 2:
                out.append(("WARN", "L04", f"{s.name}: still a label, {len(run)} in a row now."))
            else:
                out.append(("INFO", "L07",
                            f"{s.name}: {h!r} is a topic label. An assertion would state what "
                            "is true about it."))

    # R10. Any single headline below can be the right headline. The deck is
    # what goes wrong: when a third of the main line runs the same rhetorical
    # move, a reader stops hearing an argument and starts hearing a cadence.
    substantive = [s for s in main if s.role not in LABEL_ROLES and s.headline]
    formulaic = shapes["count"] + shapes["beat"]
    if len(substantive) >= 6 and len(formulaic) * 3 > len(substantive):
        parts = []
        if shapes["count"]:
            parts.append(f"{len(shapes['count'])} counted lists")
        if shapes["beat"]:
            parts.append(f"{len(shapes['beat'])} two-beat antitheses")
        out.append(("WARN", "R10",
                    f"{len(formulaic)} of {len(substantive)} main-line headlines run the same "
                    f"two rhetorical moves ({' and '.join(parts)}): "
                    f"{', '.join(formulaic[:6])}{'...' if len(formulaic) > 6 else ''}. "
                    "Any one of them can be the right headline. A third of the deck is a tic, "
                    "and it reads as machine-written. Vary the shape."))


def _roles(main, app, arche, fam, out):
    """R07, L14, L16, L29, L30: slide jobs and the shape of the deck."""
    # Roles gate L29, L30 and the archetype membership checks, so a deck that
    # never declared them is running eleven rules decoratively. One slide missing
    # a role is a slip and reads fine as INFO. A deck where nothing has one was
    # scaffolded differently and the audit still ends on "no structural
    # problems", which is the last line anybody reads. Deck 28 shipped that way:
    # nine identical INFO lines and a clean verdict.
    roleless = [s for s in main if not s.role]
    if roleless and len(roleless) == len(main):
        out.append(("WARN", "R07",
                    f"no slide in the main line declares data-role, so R07, L29, L30 and the "
                    f"archetype membership checks are all off on {len(main)} slides. "
                    f"Add `data-role` to each <section>; `./slides archetypes` lists them."))
    else:
        for s in roleless:
            out.append(("INFO", "R07", f"{s.name}: no data-role, so its archetype rules are off."))
    for s in main:
        if s.role and s.role not in arche:
            out.append(("WARN", "R07",
                        f"{s.name}: data-role {s.role!r} is not a known archetype."))

    substantive = [s for s in main if s.role not in LABEL_ROLES]

    if fam == "sales-new-opportunity" and substantive:
        first = substantive[0]
        if first.role in SELLER_ROLES:
            out.append(("WARN", "L14",
                        f"{first.name} is the first substantive slide and its job is "
                        f"{first.role!r}, which is us talking about us. A pitch earns that by "
                        "first showing what we heard."))

    roles = {s.role for s in main}
    if fam in DECISION_FAMILIES and "ask" not in roles:
        out.append(("HIGH", "L16",
                    f"a {fam} deck with no slide whose role is 'ask'. The audience cannot act "
                    "on a decision that was never requested."))

    if substantive:
        last = substantive[-1]
        if last.role != "ask":
            out.append(("WARN", "L29",
                        f"the main line ends on {last.name} ({last.role or 'no role'}) rather "
                        "than an ask. Nothing converts the argument into an action."))
        # The "Questions?" closer, and only that. The word inside a real
        # headline is not the defect: "An agent answers the questions an
        # engineer asks first" is a claim, and it tripped this the first time it
        # was written. A courtesy closing page is four words at most.
        if (len(words(last.headline)) <= 4
                and re.search(r"\b(questions|thank you|q ?& ?a)\b", last.headline, re.I)):
            out.append(("HIGH", "L29",
                        f"{last.name} closes on {last.headline!r}. That is a slide that asks "
                        "for nothing."))

    for s in app:
        if not s.section and not s.nofoot:
            out.append(("INFO", "L30",
                        f"{s.name}: appendix slide with no data-section, so a reader who lands "
                        "on it has no idea what it answers."))


def _language(items, out, allow=frozenset(), ban=()):
    """Word and phrase rules, with the deck's own exceptions honored.

    `allow` is the deck saying a word on one of these lists is the right word
    here. `ban` is the deck adding a word of its own. Both come from the `lint`
    block in deck.json and both require a stated reason. See
    contract.lint_overrides: this is the tier that exists because a global word
    list cannot know that 'pod' is right on eight decks and wrong on the ninth.
    """
    """R01, R02, R04, R05, R19, L27: how the copy reads."""
    counted = []
    for s in items:
        text = s.text
        low = text.lower()

        # Em dash is never right in copy here, so the whole slide is fair game.
        # En dash is: it marks a range (2026-2027) and, in the capability
        # matrices, an empty cell. So it is only checked inside running prose,
        # where a spaced en dash really is a clause break wearing a disguise.
        if "—" in text:
            snippet = re.search(r".{0,40}—.{0,40}", text)
            out.append(("HIGH", "R01",
                        f"{s.name}: em dash in slide copy. "
                        + (f"...{snippet.group(0).strip()}..." if snippet else "")))
        for chunk in [s.headline] + s.prose:
            m = re.search(r"\w\s+–\s+\w", chunk)
            if m:
                out.append(("WARN", "R01",
                            f"{s.name}: spaced en dash in prose, which is an em dash in "
                            f"disguise. ...{m.group(0)}..."))
                break

        for m in re.finditer(r"\w+,\s+not\s+\w+", text):
            out.append(("WARN", "R02",
                        f"{s.name}: \"X, not Y\" in {m.group(0)!r}. Use \"rather than\", or "
                        "split the sentence."))

        for word, fix in BANNED.items():
            if word in allow:
                continue
            if re.search(r"\b" + re.escape(word) + r"\b", low):
                out.append(("WARN", "R04", f"{s.name}: {word!r}. {fix.capitalize()}."))

        for phrase, fix in EXEC_FILLER.items():
            if phrase in allow:
                continue
            if re.search(r"\b" + re.escape(phrase) + r"\b", low):
                out.append(("WARN", "R22",
                            f"{s.name}: {phrase!r} is filler an executive has heard from "
                            f"every vendor. {fix.capitalize()}."))

        for phrase, fix in SECTOR.items():
            if phrase in allow:
                continue
            if re.search(r"\b" + re.escape(phrase) + r"\b", low):
                out.append(("WARN", "R23",
                            f"{s.name}: {phrase!r} is loose for this sector. "
                            f"Write {fix}."))

        for phrase, fix in DESK_TALK.items():
            if phrase in allow:
                continue
            if re.search(r"\b" + re.escape(phrase) + r"\b", low):
                out.append(("HIGH", "R08",
                            f"{s.name}: {phrase!r} is sales-desk register. {fix.capitalize()}."))

        for m in BELITTLE.finditer(low):
            out.append(("WARN", "R12",
                        f"{s.name}: {m.group(0)!r} knocks the format instead of naming "
                        "what the client gets. Say what was delivered."))
            break

        # R26. "We build the X that does Y." Name the thing, or use a verb.
        for pat, why in ((BUILD_THAT, "is the shape nobody says out loud"),
                         (EMPTY_NOUN_THAT, "leans on the clause to name the noun")):
            m = pat.search(text)
            if m:
                out.append(("WARN", "R26",
                            f"{s.name}: {m.group(0)!r} {why}. Either name it, or say "
                            "what you do with a verb."))
                break

        # R21. Say the industry term.
        for phrase, fix in VAGUE.items():
            if phrase in allow:
                continue
            if re.search(r"\b" + re.escape(phrase) + r"\b", low):
                out.append(("WARN", "R21",
                            f"{s.name}: {phrase!r} is a paraphrase where the term exists. "
                            f"Write {fix}."))
                break

        # R25. Words this deck bans, from its own `lint.ban` block. A word can
        # be perfectly good everywhere else and wrong in this room.
        for word, why in ban:
            if re.search(r"\b" + re.escape(word) + r"\b", low):
                out.append(("WARN", "R25",
                            f"{s.name}: {word!r} is banned on this deck. {why}"))

        # R20. Say who does what.
        for pat, why in ((PERSONIFY, "gives an abstraction eyes"),
                         (ANALOGY, "asks the reader to picture something")):
            m = pat.search(text)
            if m:
                out.append(("WARN", "R20",
                            f"{s.name}: {m.group(0)!r} {why}. Name the people and say what "
                            "they did."))
                break

        for phrase in APHORISM_OF:
            if phrase in low:
                out.append(("WARN", "R11",
                            f"{s.name}: {phrase!r} is an aphorism formula. State the "
                            "claim it is gesturing at."))
                break

        # R18. US spelling, no exceptions. HIGH because it is the one copy rule
        # with a single correct answer: the reader is a US client, and a British
        # spelling on the page reads as somebody else's document. Text nodes
        # only, so `lockup-colour.png` in an img src is out of scope anyway.
        for _, british, us in usspell.find(text):
            out.append(("HIGH", "R18",
                        f"{s.name}: {british!r} is British spelling. Write {us!r}. "
                        "Sweep the deck with `./slides spelling --fix`."))

        # Sentence rules read `prose` only. See deckparse.Slide.prose for why
        # measuring the whole flattened slide is meaningless.
        sents = [x for chunk in s.prose for x in sentences(chunk)]

        # The headline is split into sentences like everything else. Passing it
        # whole meant a two-sentence headline escaped: `aphorism()` matches one
        # copula sentence, so "The standards are the head start. The delta is
        # the asset." fired on neither half because it was tested as one string.
        # A human labeling preference pairs called that line robotic AI writing
        # while the rule written for exactly that shape sat quiet on it.
        for x in sentences(s.headline or "") + sents:
            if x and aphorism(x):
                out.append(("WARN", "R11",
                            f"{s.name}: {x.strip()!r} is a maxim, not a claim. Say what "
                            "the thing actually does."))
                break

        if sents:
            longest = max(sents, key=lambda x: len(words(x)))
            if len(words(longest)) > 30:
                out.append(("WARN", "R05",
                            f"{s.name}: a {len(words(longest))}-word sentence. Nothing over 30. "
                            f"{' '.join(words(longest)[:12])}..."))
            else:
                total = sum(len(words(x)) for x in sents)
                if len(sents) >= 3 and total / len(sents) > 22:
                    out.append(("INFO", "R05",
                                f"{s.name}: sentences average {total / len(sents):.0f} words "
                                "across the prose. The target is 18, and the way there is "
                                "cutting a clause, never splitting one on a comma."))

        # R19. Counting where a claim belongs. Three shapes, all of them the
        # page telling the reader how many items it holds before telling them
        # why any of it matters. The whole slide is in scope, not just the
        # prose: the formula lands on chips and panel headings as often as it
        # lands on a standfirst.
        m = INVENTORY.search(text)
        if m:
            counted.append(s.name)
            out.append(("WARN", "R19",
                        f"{s.name}: {m.group(0)!r} tallies our own parts. The count is on the "
                        "exhibit already. Say what the parts do for the reader."))
        m = NX_ONE.search(text)
        if m:
            counted.append(s.name)
            out.append(("WARN", "R19",
                        f"{s.name}: {m.group(0).strip()!r} runs the \"N of these, one of those\" "
                        "formula. It scans like a finding and it is an inventory. State the "
                        "mechanism in a sentence."))
        for x in [s.headline] + sents:
            if x and counted_opener(x):
                counted.append(s.name)
                out.append(("WARN", "R19",
                            f"{s.name}: {x.strip()!r} opens on a bare count. Lead on what is "
                            "true and let the exhibit carry the tally."))
                break

        # R27. Clauses stacked on commas inside a chunk read at a glance. Cap
        # the report per slide: a diagram with the habit has it in every caption
        # and twelve identical findings on one page is how a rule gets ignored.
        stacked = [f for f in _leaf_runs(s) if comma_stacked(f)]
        for f in stacked[:3]:
            out.append(("WARN", "R27",
                        f"{s.name}: {f!r} stacks clauses on commas in a chunk that gets read "
                        "at a glance. Commit to one clause, or make it two elements."))
        if len(stacked) > 3:
            out.append(("WARN", "R27",
                        f"{s.name}: {len(stacked)} chunks on this page stack clauses on commas. "
                        "The page reads choppy end to end, so fix the habit rather than the line."))

    if len(set(counted)) >= 3:
        pages = sorted(set(counted))
        out.append(("WARN", "R19",
                    f"{len(pages)} pages count things where they could claim something: "
                    f"{', '.join(pages[:6])}{'...' if len(pages) > 6 else ''}. At that rate the "
                    "deck reads as an inventory. Numbers on a page should be findings."))


def _confidentiality(main, c, out):
    """R03: client names where the deck promised not to use them."""
    level = c.get("confidentiality", "")
    if level not in {"public", "thought-leadership"}:
        return
    names = client_names()
    for s in main:
        text = s.text
        for canonical, aliases in names.items():
            for alias in aliases:
                if re.search(r"\b" + re.escape(alias) + r"\b", text):
                    label = industry_label(canonical)
                    out.append(("HIGH", "R03",
                                f"{s.name}: {alias!r} on a {level} deck. "
                                + (f"Use {label!r}. " if label else "Use an industry label. ")
                                + "If the slide only works with the name in it, it belongs in "
                                  "the appendix."))
                    break


# R13. Talking about the client in the third person on a slide the client is
# going to read. "Their ask", "their plan", "the PRD", "their own numbers",
# "the prospect". It happens when an internal read gets promoted to a client
# deck and nobody swept the pronouns, and it lands as though the room is being
# discussed rather than addressed. Only the possessive plus a client-artifact
# noun is flagged: "each market swaps its own vendors" is fine, and so is a
# brand partner owning "their" store hours.
CLIENT_NOUNS = (
    r"ask|plan|prd|brief|rfp|requirements?|spec|schedule|timeline|roadmap|date|"
    r"numbers?|figures?|budget|register|risks?|gap|side|team|engineers?|people|"
    # spelling-ok: the British forms stay, because this matches what a client wrote.
    r"document|deck|slides?|scope|estimate|program|program|stack|platform|"
    r"business|organisation|organization|org"  # spelling-ok
)
THIRD_PERSON = [
    (re.compile(r"\btheir\s+(?:own\s+)?(?:" + CLIENT_NOUNS + r")\b", re.I),
     "possessive about the client"),
    (re.compile(r"\bthe\s+(?:prd|rfp|brief)\b", re.I), "the client's document, named as a document"),
    (re.compile(r"\bthe\s+(?:prospect|buyer|account)\b", re.I), "sales-room word for the client"),
    (re.compile(r"\bthey\s+(?:want|need|ask|asked|are asking|expect)\b", re.I),
     "the client discussed rather than addressed"),
]


def _acronyms(items, out):
    """R24: a sector acronym used on a slide but never expanded in the deck."""
    whole = " ".join(x.text for x in items)
    low = whole.lower()
    missing = []
    for acr, expansion in ACRONYMS.items():
        if not re.search(r"\b" + acr + r"\b", whole):
            continue
        if re.search(expansion, low):
            continue
        missing.append(acr)
    if missing:
        out.append(("WARN", "R24",
                    f"{', '.join(missing)} appear in the copy and are never spelled out. "
                    "Expand a sector acronym once, on the first page that uses it, so the "
                    "deck reads outside the product org."))


def _third_person(items, c, out):
    """R13: on a client-named deck, nothing on a slide talks about the client in
    the third person."""
    if c.get("confidentiality") != "client-named":
        return
    for s in items:
        for hay in (s.text, s.section):
            if not hay:
                continue
            for pat, why in THIRD_PERSON:
                m = pat.search(hay)
                if m:
                    out.append(("HIGH", "R13",
                                f"{s.name}: {m.group(0)!r} is {why}. The client reads this deck. "
                                "Name the thing, or use \"we\" and \"you\"."))
                    break


def _cover(items, out):
    """R14: the cover carries a claim and almost nothing else.

    A stat rail on the cover is the specific failure: four numbers with four
    captions reads as a dashboard, and it spends the one page whose whole job is
    to make a reader want the next one.
    """
    for s in items:
        if s.role != "cover":
            continue
        n = len(words(s.text))
        if n > 30:
            out.append(("WARN", "R14",
                        f"{s.name}: {n} words on the cover. The budget is about 30: a kicker, a "
                        "claim, and a date. Numbers and proof belong on the pages that argue them."))
        blocks = len(re.findall(r"<b[\s>]|<div class=\"n\"", s.raw))
        if blocks >= 3 and re.search(r"\d", s.text):
            out.append(("WARN", "R14",
                        f"{s.name}: the cover looks like it carries a stat rail ({blocks} bold "
                        "blocks). Move the numbers onto the slides that prove them."))


# R15. Words that mean the takeaway pill is asking for something rather than
# reciting the page back. Without one of these a pill full of figures is a
# caption, and captions belong in the body.
DECISION = re.compile(
    r"\b(approve|approves|approved|decide|decides|decision|name|names|choose|choos\w+|"
    r"pick|picks|confirm|confirms|settle|settles|sign|signs|book|books|start|starts|"
    r"next step|we recommend|recommend|recommends|ask|asks|bring|brings|take|takes|"
    r"protect|protects|needs?|need|must|should|so that|which is why)\b", re.I)


def _footers(deck, main, out):
    """R15: the takeaway pill is not automatic, and it never restates the slide.

    Two failures, both real. A pill that repeats a number already on the page
    tells the reader nothing and reads as padding. A pill on every page stops
    being a takeaway and becomes furniture.
    """
    withfoot = []
    for s in main:
        m = re.search(r'<div[^>]*class="[^"]*\bfoot\b[^"]*"[^>]*>(.*?)</div>', s.raw, re.S)
        if not m:
            continue
        withfoot.append(s.name)
        pill = deckparse.clean(m.group(1))
        rest = deckparse.clean(s.raw.replace(m.group(0), " "))
        nums = set(re.findall(r"\$?\d[\d,.]*[KkMm%]?", pill))
        echoed = [n for n in nums if n in rest]
        if echoed:
            out.append(("WARN", "R15",
                        f"{s.name}: the takeaway pill repeats {', '.join(sorted(echoed)[:3])}, "
                        "already on the slide. A pill that restates the page is padding. Put a "
                        "decision in it or delete it."))
        elif len(nums) >= 2 and not DECISION.search(pill):
            out.append(("WARN", "R15",
                        f"{s.name}: the takeaway pill is {len(nums)} numbers and nothing to "
                        "decide. Recite the figures in the body. The pill is for the one thing "
                        "you want the reader to do or believe."))
    if len(main) >= 6 and len(withfoot) * 2 > len(main):
        out.append(("INFO", "R15",
                    f"{len(withfoot)} of {len(main)} main-line pages carry a takeaway pill. "
                    "At that rate it is furniture rather than a takeaway. Keep it for the pages "
                    "that end in a decision."))


def _lockup(deck, c, out):
    """R16: a client-named deck wears the client's mark next to ours.

    The convention is an `img.clogo` (and `img.clogo-w` for dark pages) inside
    `.brand`, so the header reads as one lockup. Shipping a client deck in firm
    chrome alone was called out as the biggest miss in a review, and it is not
    something a reader has to be told twice.
    """
    if c.get("confidentiality") != "client-named":
        return
    path = getattr(deck, "html", deck)
    try:
        raw = path.read_text()
    except Exception:
        return
    if "clogo" not in raw:
        out.append(("WARN", "R16",
                    "no client mark in the chrome. A client-named deck carries the client logo "
                    "beside the firm mark in `.brand`, as `img.clogo` plus `img.clogo-w` for dark "
                    "pages. Put the files in the deck's own `img/`, never a symlink."))


def _density(main, c, out):
    """L24, L26: is the page carrying its own weight, and did type get shrunk
    to make content fit."""
    if c.get("mode") == "read_alone":
        for s in main:
            # Covers and dividers are supposed to be thin. Skipping them by role
            # alone was not enough: a slide that has not declared `data-role` yet
            # still got told it was underweight, and the fix people reach for is
            # padding the page with a claim nobody asked for. `data-nofoot` is
            # the reliable structural signal that a page is chrome, not argument.
            if s.role in LABEL_ROLES or s.nofoot:
                continue
            n = len(words(s.body))
            if 0 < n < 12:
                out.append(("INFO", "L24",
                            f"{s.name}: {n} words of body on a read-alone deck. A reader with no "
                            "presenter has to infer the point. Say the missing thing, and never "
                            "pad the page to clear this warning."))

    # Sub-11px type usually means content that did not fit was made to fit. The
    # exception is the uppercase micro-label: a 9.5px eyebrow with tracking and
    # text-transform is a deliberate design element, not a squeezed paragraph.
    # So only flag a small size whose own rule shows no sign of being a label.
    #
    # The second exception took a lint audit to find. This rule fired twelve
    # times across one deck and nowhere else, and no edit in the history ever
    # confirmed it. That deck sets 10 and 10.5px on eight of its pages, which is
    # a type scale somebody chose, not eight separate squeezes. A size that
    # recurs on three or more pages is a decision; a one-off small size on a
    # single page is the defect this rule is for.
    small_by_size = {}
    for s in main:
        for m in re.finditer(r"font-size:\s*(\d+(?:\.\d+)?)px", s.raw):
            size = float(m.group(1))
            if size >= 11:
                continue
            rule_start = s.raw.rfind("{", 0, m.start())
            rule = s.raw[rule_start:m.end() + 120] if rule_start != -1 else ""
            if "uppercase" in rule or "letter-spacing" in rule:
                continue
            small_by_size.setdefault(size, []).append(s.name)

    for size, names in sorted(small_by_size.items()):
        pages = sorted(set(names))
        if len(pages) >= 3:
            out.append(("INFO", "L26",
                        f"{size}px type on {len(pages)} pages. That is a type scale rather "
                        "than a squeeze, so it reads as deliberate. Check it in print."))
            continue
        for name in pages:
            out.append(("WARN", "L26",
                        f"{name}: {size}px type that is not an uppercase label, and no other "
                        "page uses that size. Below 11px on one page is usually content "
                        "that did not fit being made to fit."))
