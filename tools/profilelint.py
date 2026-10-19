#!/usr/bin/env python3
"""
The P-series: eighteen checks that only run when a profile asks for them.

The R-series in `contentlint.py` defends one voice, the house voice, and it is
right to be hardcoded. These are different: each one is a rule some published
standard actually states, and whether it fires depends on which standard the
deck declared. `house` runs three of them. `controlled` runs six, two at
error severity, because ASD-STE100 really does cap a sentence at twenty words.

Every check takes `(slide, profile)` and yields `(severity, id, message)`.
Severity comes from the profile, so the same defect is an error under one
profile and silent under another, which is the whole point.

Two rules of construction, both learned from the R-series:

- **Measure prose, never the whole slide.** `slide.prose` is paragraphs, the
  standfirst and the takeaway pill. Flattening a slide turns a diagram's chip
  labels into one 200-word run-on and every sentence-length check reports
  nonsense. Chips, table cells and axis labels are fragments by design.
- **A closed list beats a clever heuristic.** Morphological guessing at parts of
  speech mislabels constantly, and one false positive on a good line is how a
  linter loses the room.
"""
import re

import deckparse  # noqa: F401  (same directory, kept for symmetry with contentlint)

SEV = {"error": "HIGH", "warning": "WARN"}


def words(s):
    return [w for w in re.split(r"[\s ]+", s) if w]


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


# --------------------------------------------------------------- P01 voice ----
# Agentless passive. Two features, both from the Federal guidelines: a form of
# "to be", then a past participle. The "by ..." test is what keeps the false
# positives down: "the lake was polluted by the company" names its actor and is
# only a style preference, while "new regulations were proposed" hides who
# proposed them and is the defect every plain-language standard is aiming at.
BE = r"(?:is|are|was|were|be|been|being|has been|have been|had been|will be|can be|could be|may be|must be|should be)"
PARTICIPLE = r"[a-z]+(?:ed|en|wn|ung|ilt|ent)\b"
PASSIVE = re.compile(r"\b" + BE + r"\s+(?:" + PARTICIPLE + r")", re.I)

# Participles that are adjectives far more often than passives in this repo's
# copy. "is based on", "is designed for" and "is built on" describe a thing
# rather than hiding an actor, and flagging them produced noise on every deck.
PASSIVE_OK = {"based", "designed", "built", "aligned", "committed", "known",
              "related", "limited", "intended", "involved", "concerned",
              "interested", "used", "given", "seen", "written", "spent",
              "gone", "done", "left", "meant", "sent", "kept", "held"}


def p01_passive(slide, prof):
    for chunk in slide.prose:
        for sent in sentences(chunk):
            m = PASSIVE.search(sent)
            if not m:
                continue
            part = m.group(0).split()[-1].lower()
            if part in PASSIVE_OK:
                continue
            # An actor named in the same clause makes it a preference, not a defect.
            tail = sent[m.end():m.end() + 60]
            if re.match(r"\s+by\s+\w", tail):
                continue
            yield ("P01", f"{m.group(0)!r} is passive with no actor. Say who does it. "
                          f"...{sent[:70]}...")
            return


# ---------------------------------------------------------- P02 hidden verbs ----
# The Federal guidelines' own examples: "conduct an analysis of" for "analyze",
# "are responsible for management of" for "manage". A nominalization on its own
# is fine; a nominalization propped up by a light verb is the tic.
LIGHT = r"(?:conduct|perform|provide|achieve|effect|give|have|make|reach|take|undertake|carry out|is responsible for)"
HIDDEN = re.compile(r"\b" + LIGHT + r"\s+(?:a|an|the)?\s*\w+(?:tion|ment|sion|ance|ence|ing)\b", re.I)
# "the <nominalization> of" is the second form the guidelines name.
HIDDEN_OF = re.compile(r"\bthe\s+\w+(?:tion|ment|sion|ance|ence)\s+of\b", re.I)


def p02_hidden_verbs(slide, prof):
    for chunk in slide.prose:
        for pat in (HIDDEN, HIDDEN_OF):
            m = pat.search(chunk)
            if m:
                yield ("P02", f"{m.group(0)!r} is a verb hiding inside a noun. "
                              "Use the verb: analyze, manage, decide.")
                return


# -------------------------------------------------------- P03 sentence length ----
def p03_sentence_cap(slide, prof):
    cap = prof.param("max_sentence_words")
    if not cap:
        return
    for chunk in slide.prose:
        for sent in sentences(chunk):
            n = len(words(sent))
            if n > cap:
                yield ("P03", f"{n}-word sentence against this profile's {cap}-word cap. "
                              f"...{sent[:70]}...")
                return


# ------------------------------------------------------------ P04 avoid words ----
def p04_avoid_words(slide, prof):
    """Words the profile's standards say to avoid, with the exceptions those
    standards actually state.

    A bare word list is the bluntest thing in a linter and the first thing
    somebody switches off. GOV.UK's own entry qualifies most of its bans with an
    "unless": deploy is fine for software, leverage is fine in the financial
    sense, key is fine when it unlocks something. Those clauses live in the
    standard file as `context_exceptions` and are honored here.

    On top of that, a capitalized use mid-sentence is skipped. "Transform" is a
    practice in this firm and "transform" is a word GOV.UK bans, and a linter
    that cannot tell a name from a verb will be ignored on both.
    """
    if not prof.avoid_words:
        return
    text = slide.text
    low = text.lower()
    hits = []
    for w in prof.avoid_words:
        if not re.search(r"\b" + re.escape(w) + r"\b", low):
            continue
        exc = prof.word_exception(w)
        if exc and re.search(exc, text, re.I):
            continue
        # A name, not the word. Capitalized somewhere it does not open a sentence.
        if re.search(r"(?<![.!?]\s)(?<!^)\b" + re.escape(w).capitalize() + r"\b", text):
            continue
        hits.append(w)
    if hits:
        shown = ", ".join(repr(h) for h in sorted(hits)[:4])
        more = f" and {len(hits) - 4} more" if len(hits) > 4 else ""
        yield ("P04", f"{shown}{more}: words the standards behind this profile "
                      "tell you to avoid. Say the plain thing.")


# -------------------------------------------------------------- P05 title mode ----
# Three modes, and the check is about fit rather than quality. An imperative
# title is correct task guidance and wrong on a board slide; an assertion is
# right on a board slide and reads as editorializing in reference material.
IMPERATIVE_OPENERS = {
    "add", "allow", "apply", "build", "check", "choose", "compare", "configure",
    "connect", "create", "decide", "define", "delete", "deploy", "download",
    "edit", "enable", "enter", "explore", "find", "fix", "get", "give", "install",
    "keep", "learn", "make", "manage", "move", "open", "pick", "plan", "prepare",
    "read", "remove", "rename", "repeat", "replace", "report", "request",
    "review", "run", "save", "select", "send", "set", "share", "show", "sign",
    "start", "stop", "submit", "test", "track", "try", "turn", "update",
    "upload", "use", "verify", "view", "watch", "write",
}


def _first_token(headline):
    toks = [re.sub(r"[^\w'-]", "", w).lower() for w in words(headline)]
    toks = [t for t in toks if t]
    return toks[0] if toks else ""


def p05_title_mode(slide, prof):
    import contentlint
    head = slide.headline
    if not head:
        return
    mode = prof.param("title_mode", "assertion")
    cap = prof.param("max_title_words")
    n = len(words(head))
    if cap and n > cap:
        yield ("P05", f"{n}-word headline against this profile's {cap}-word cap: {head!r}")
        return
    if mode == "assertion":
        if not contentlint.is_claim(head):
            yield ("P05", f"this profile wants an assertion and the headline is a label: {head!r}. "
                          "Name the subject and what happened to it.")
    elif mode == "imperative":
        if _first_token(head) not in IMPERATIVE_OPENERS:
            yield ("P05", f"this profile wants a task title starting with a verb: {head!r}. "
                          "Say 'Review the lineup' rather than naming the topic.")
    elif mode == "topic":
        if contentlint.is_claim(head) and n > 6:
            yield ("P05", f"reference headings describe rather than argue: {head!r}. "
                          "Name the thing the page defines.")


# ----------------------------------------------------------- P06 negatives ----
NEGATIVE = re.compile(
    r"\b(?:not|no|never|neither|nor|none|cannot|can't|won't|don't|doesn't|didn't|"
    r"isn't|aren't|wasn't|weren't|without|unless|except|fail(?:s|ed)? to|"
    r"un\w+ly|in\w+ble)\b", re.I)


def p06_multiple_negatives(slide, prof):
    for chunk in slide.prose:
        for sent in sentences(chunk):
            hits = NEGATIVE.findall(sent)
            if len(hits) >= 2:
                yield ("P06", f"{len(hits)} negatives in one sentence, which SEC Rule 421(d) "
                              f"forbids outright. Say it positively. ...{sent[:70]}...")
                return


# --------------------------------------------------------------- P07 person ----
THIRD = re.compile(r"\b(?:the user|the reader|users should|one should|one must|"
                   r"the customer should|applicants must|the client should)\b", re.I)


def p07_person(slide, prof):
    if prof.param("person") != "second":
        return
    for chunk in slide.prose:
        m = THIRD.search(chunk)
        if m:
            yield ("P07", f"{m.group(0)!r}: this profile addresses the reader as 'you'.")
            return


# ------------------------------------------------------------ P08 paragraphs ----
def p08_paragraph_cap(slide, prof):
    cap = prof.param("max_sentences_per_paragraph")
    if not cap:
        return
    for chunk in slide.prose:
        n = len(sentences(chunk))
        if n > cap:
            yield ("P08", f"{n} sentences in one paragraph against a cap of {cap}. Split it.")
            return


# ---------------------------------------------------------------- P09 tense ----
# Stacked modals and conditionals, which every plain-language standard names and
# STE bans outright. A single "will" is fine and normal; two auxiliaries in a row
# is the tell.
STACKED = re.compile(
    r"\b(?:would have been|will have been|could have been|should have been|"
    r"may have been|might have been|would be able to|will be able to|"
    r"should be able to|may be able to|would need to have|is going to be)\b", re.I)


def p09_tense(slide, prof):
    for chunk in slide.prose:
        m = STACKED.search(chunk)
        if m:
            yield ("P09", f"{m.group(0)!r} stacks auxiliaries. Say it in the simple present "
                          "or the simple future.")
            return


# --------------------------------------------------------- P10 heading case ----
SMALL = {"a", "an", "and", "as", "at", "but", "by", "for", "from", "in", "into",
         "nor", "of", "on", "or", "per", "the", "to", "up", "via", "with"}


def p10_heading_case(slide, prof):
    if prof.param("heading_case") != "sentence":
        return
    head = slide.headline
    toks = [t for t in words(head) if re.search(r"[A-Za-z]", t)]
    if len(toks) < 4:
        return
    # Title case is: most non-small words capitalized. An acronym or a product
    # name is not evidence, so a token that is all caps or has an inner capital
    # is skipped rather than counted.
    considered = [t for t in toks[1:] if t.lower() not in SMALL and not t.isupper()
                  and not re.search(r"[a-z][A-Z]", t)]
    if len(considered) < 3:
        return
    capped = [t for t in considered if t[0].isupper()]
    if len(capped) >= max(3, int(len(considered) * 0.7)):
        yield ("P10", f"title-style capitalization where this profile wants sentence case: "
                      f"{head!r}")


def p11_heading_punctuation(slide, prof):
    head = slide.headline.rstrip()
    if head.endswith((":",)) or (head.endswith(".") and not head.endswith("...")):
        yield ("P11", f"heading ends in {head[-1]!r}. This profile drops terminal "
                      "punctuation on headings.")


# --------------------------------------------------------- P12 noun clusters ----
# Three capitalized-or-lowercase nouns in a row is usually a phrase; four is a
# cluster the reader has to parse. Detecting nouns without a tagger is
# hopeless, so the proxy is a run of words that are neither function words nor
# verbs, which is exactly what STE's rule is aimed at.
FUNCTION = SMALL | {"is", "are", "was", "were", "be", "this", "that", "these",
                    "those", "it", "we", "you", "they", "our", "your", "their",
                    "not", "no", "all", "any", "each", "every", "both", "than",
                    "then", "when", "while", "after", "before", "over", "under"}


def p12_noun_cluster(slide, prof):
    cap = prof.param("max_noun_cluster")
    if not cap:
        return
    for chunk in slide.prose + [slide.headline]:
        run = []
        for tok in words(chunk):
            t = re.sub(r"[^\w-]", "", tok).lower()
            if t and t not in FUNCTION and not t.endswith(("ing", "ed", "s")) and len(t) > 2:
                run.append(tok)
                if len(run) > cap:
                    yield ("P12", f"{' '.join(run)!r} is a {len(run)}-word noun cluster "
                                  f"against a cap of {cap}. Break it with a preposition.")
                    return
            else:
                run = []


# ------------------------------------------------- P13, P14, P15: GOV.UK trio ----
NEG_CONTRACTION = re.compile(r"\b\w+n't\b|\bcan't\b|\bwon't\b|\bshan't\b", re.I)


def p13_negative_contractions(slide, prof):
    m = NEG_CONTRACTION.search(slide.text)
    if m:
        yield ("P13", f"{m.group(0)!r}: GOV.UK avoids negative contractions because readers "
                      "misread them as the opposite. Write it out.")


def p14_courtesy(slide, prof):
    m = re.search(r"\bplease\b", slide.text, re.I)
    if m:
        yield ("P14", "'please' on the page. GOV.UK drops it: state what happens next.")


def p15_block_capitals(slide, prof):
    for chunk in slide.prose:
        for m in re.finditer(r"\b[A-Z][A-Z ]{14,}\b", chunk):
            run = m.group(0).strip()
            if len(run.split()) >= 3:
                yield ("P15", f"{run[:40]!r} is a run of block capitals in prose. "
                              "It reads as shouting.")
                return


# --------------------------------------------------------- P16 bullet bodies ----
def p16_bullet_body(slide, prof):
    """Assertion-Evidence's second rule: the body is an exhibit, not a bulleted
    restatement of the title.

    The proxy is structural rather than semantic: a page whose body is mostly
    `<li>` text and which paints no exhibit. A diagram, a chart, an image or a
    table means the page has evidence and the list is supporting it.
    """
    raw = slide.raw
    lis = re.findall(r"<li[\s>].*?</li>", raw, re.S)
    if len(lis) < 4:
        return
    if re.search(r"<svg|<img|<table|<canvas", raw, re.I):
        return
    li_words = sum(len(words(deckparse.clean(x))) for x in lis)
    body_words = len(words(slide.body)) or 1
    if li_words / body_words > 0.6:
        yield ("P16", f"{len(lis)} bullets and no exhibit: {int(100 * li_words / body_words)}% "
                      "of the body is list text. Assertion-Evidence wants the proof drawn, "
                      "not restated.")


# ----------------------------------------------- P17 instruction in reference ----
INSTRUCTION = re.compile(
    r"\b(?:you should|you must|you need to|next step|follow these|to do this|"
    r"start by|first,? (?:open|select|click|run)|make sure you)\b", re.I)


def p17_instruction_in_reference(slide, prof):
    for chunk in slide.prose:
        m = INSTRUCTION.search(chunk)
        if m:
            yield ("P17", f"{m.group(0)!r} instructs, and reference describes. Diataxis calls "
                          "this the mix that makes documentation unusable. Move it to a "
                          "how-to page.")
            return


# ------------------------------------------------------------- P18 causation ----
# The rule the Falcons packet exists to test: the system shows that two things
# moved together, and the copy says one caused the other.
CAUSAL = re.compile(
    r"\b(?:because of|caused by|caused|drove|driven by|led to|resulted in|"
    r"as a result of|due to|thanks to|which is why|therefore)\b", re.I)
EVIDENCE = re.compile(
    r"\b(?:test|tested|trial|control group|controlled|regression|holdout|"
    r"experiment|a/b|baseline|measured|instrumented|attribution)\b", re.I)
HEDGE = re.compile(
    r"\b(?:coincid\w+|correlat\w+|associated with|alongside|at the same time|"
    r"may|might|appears|suggests|consistent with|we have not established)\b", re.I)


def p18_causal_claim(slide, prof):
    text = slide.text
    for chunk in slide.prose:
        for sent in sentences(chunk):
            m = CAUSAL.search(sent)
            if not m:
                continue
            if HEDGE.search(sent) or EVIDENCE.search(text):
                continue
            yield ("P18", f"{m.group(0)!r} claims a cause. Nothing on this page tests one, so "
                          "say what moved together and leave the cause to the room. "
                          f"...{sent[:70]}...")
            return


CHECKS = {
    "P01": p01_passive, "P02": p02_hidden_verbs, "P03": p03_sentence_cap,
    "P04": p04_avoid_words, "P05": p05_title_mode, "P06": p06_multiple_negatives,
    "P07": p07_person, "P08": p08_paragraph_cap, "P09": p09_tense,
    "P10": p10_heading_case, "P11": p11_heading_punctuation, "P12": p12_noun_cluster,
    "P13": p13_negative_contractions, "P14": p14_courtesy, "P15": p15_block_capitals,
    "P16": p16_bullet_body, "P17": p17_instruction_in_reference, "P18": p18_causal_claim,
}


# Checks that judge the *shape of the argument* and so belong to the main line
# only. This repo already holds that an appendix page may be a topic label, and
# `contentlint._appendix_titles` keeps L04 and L07 out of the appendix for
# exactly that reason. P05 shipped without the same exemption and reported five
# appendix pages, including 'Case studies by capability' and 'The closed loop',
# as failures for being labels. They are labels, correctly: nobody reads an
# appendix front to back, they look one page up.
MAIN_LINE_ONLY = {"P05", "P16"}


def run(items, prof, main=None) -> list:
    """Every check this profile asks for, over every slide it does not exempt.

    `main` is the main line. When it is given, the argument-shape checks run
    only there. When it is not, everything runs everywhere, which is what the
    fixtures want: a one-slide fixture deck has no appendix.
    """
    main_names = {s.name for s in main} if main is not None else None
    out = []
    for cid, fn in CHECKS.items():
        sev = prof.check_severity(cid)
        if not sev:
            continue
        for s in items:
            if prof.exempt(s.role) or s.nofoot:
                continue
            if main_names is not None and cid in MAIN_LINE_ONLY and s.name not in main_names:
                continue
            for _cid, msg in fn(s, prof):
                out.append((SEV[sev], _cid, f"{s.name}: {msg}"))
    return out
