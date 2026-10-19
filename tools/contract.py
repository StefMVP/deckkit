"""
The deck contract: the classification and decision fields a deck must declare
before any content rule will look at it.

It lives under the `contract` key of the deck's `deck.json`, beside `pdf`:

    {
      "pdf": "Acme-x-firm-Mobilizing.pdf",
      "contract": {
        "family": "sales-new-opportunity",
        "mode": "read_alone",
        "audience": "Dealer systems sponsor and the affiliate leads",
        "outcome": "Earn a mobilization decision for Dealer Portal 2.0",
        "ask": "Confirm a sponsor and name the three workstream owners",
        "confidentiality": "client-named"
      }
    }

**A deck with no contract is not an error.** It renders, lints for layout and
structure, and builds exactly as it did before any of this existed. The contract
is what opts a deck in to the content rules, which is the whole reason nothing in
this repo needed converting.
"""
import json
import pathlib

import paths

SPEC = paths.KIT / "spec"


def deck_schema() -> dict:
    """The one machine-readable authority for deck.json fields."""
    return json.loads((SPEC / "deck.schema.json").read_text())

# Blocking. Without these the content rules have nothing to key off.
_CONTRACT_SCHEMA = deck_schema()["properties"]["contract"]
REQUIRED = _CONTRACT_SCHEMA["required"]

# Not blocking, but every one of them is a rule that stays switched off while
# it is missing, so `contract` reports them.
RECOMMENDED = ["governing_question", "governing_answer", "openness", "evidence", "objections"]

MODES = _CONTRACT_SCHEMA["properties"]["mode"]["enum"]

# Decides whether client proper nouns are allowed in the main line (rule R03).
_CONFIDENTIALITY_HELP = {
    "public": "Published or publishable. No client detail beyond what is already public.",
    "internal": "firm-internal. Client names allowed, do not circulate.",
    "client-named": "Written for this client, who is named throughout. Proposals and SOWs.",
    "thought-leadership": "Perspective piece. Industry labels only, never a client name.",
    "restricted": "Need-to-know. Not indexed in the example library.",
}
CONFIDENTIALITY = {
    name: _CONFIDENTIALITY_HELP[name]
    for name in _CONTRACT_SCHEMA["properties"]["confidentiality"]["enum"]
}


def load_spec(name: str) -> dict:
    return json.loads((SPEC / f"{name}.json").read_text())


_FAMILIES = None


def _decks_by_family() -> dict:
    """{family_id: [deck path]} read off the workspace.

    Which decks exist, and which family each one declared, is a property of the
    workspace and not of this repo. It used to be a hand-maintained list of deck
    slugs in families.json, which both went stale and named clients in the one
    file that has to be shareable."""
    out = {}
    for cfg in sorted(paths.DECKS.glob("**/deck.json")):
        if ".git" in cfg.parts:
            continue
        try:
            fam = (json.loads(cfg.read_text()).get("contract") or {}).get("family")
        except (ValueError, OSError):
            continue
        if fam:
            out.setdefault(fam, []).append(paths.disp(cfg.parent))
    return out


def families() -> dict:
    global _FAMILIES
    if _FAMILIES is None:
        here = _decks_by_family()
        fams = {f["id"]: f for f in load_spec("families")["families"]}
        for fid, f in fams.items():
            f["decks_here"] = here.get(fid, [])
            f["validated"] = bool(f["decks_here"])
        _FAMILIES = fams
    return _FAMILIES


def archetypes() -> dict:
    return {a["id"]: a for a in load_spec("archetypes")["archetypes"]}


def rules() -> list:
    return load_spec("rules")["rules"]


def get(deck) -> dict:
    """The deck's contract, or {} if it has none."""
    return deck.config.get("contract") or {}


# The third tier of linting. Above it: the firm rules, always on. Below it: the
# profile, which loads the rules of whichever standard the deck declared. This
# tier is the deck itself, and it exists because a word ban is the bluntest
# instrument in the linter.
#
# "Pod" is a real example. It is the right word on most decks here and the wrong
# one on a deck for a client who calls them squads. A global list cannot hold
# both, and adding the exception globally means the next deck loses the warning.
#
#   "lint": {
#     "allow": [{"word": "bespoke", "why": "the client's own RFP says it"}],
#     "ban":   [{"word": "pod",     "why": "they call them squads"}],
#     "off":   [{"rule": "R19",     "why": "the requirements matrix counts on purpose"}]
#   }
#
# Every entry needs a reason. An override with no reason is indistinguishable
# from somebody silencing a warning they did not want to read, and six months
# later nobody can tell which it was.
LINT_TIERS = ("allow", "ban", "off")


def lint_overrides(deck) -> dict:
    """{'allow': {word}, 'ban': [(word, why)], 'off': {rule}, 'problems': [...]}"""
    raw = (deck.config or {}).get("lint") or {}
    import profiles
    firm = set(profiles.spec().get("firm_rules", []))

    out = {"allow": set(), "ban": [], "off": set(), "problems": [], "raw": raw}
    for tier in LINT_TIERS:
        for entry in raw.get(tier, []):
            if isinstance(entry, str):
                out["problems"].append(
                    f"lint.{tier} entry {entry!r} has no reason. Write "
                    f'{{"{"rule" if tier == "off" else "word"}": "{entry}", "why": "..."}}.')
                key, why = entry, ""
            else:
                key = entry.get("rule") if tier == "off" else entry.get("word")
                why = entry.get("why", "")
                if not key:
                    out["problems"].append(f"lint.{tier} entry is missing its "
                                           f"{'rule' if tier == 'off' else 'word'}.")
                    continue
                if not why:
                    out["problems"].append(f"lint.{tier} {key!r} has no reason.")
            if tier == "off":
                if key in firm:
                    out["problems"].append(
                        f"lint.off {key} is a firm rule and cannot be switched off "
                        "by a deck. Fix the copy.")
                    continue
                out["off"].add(key)
            elif tier == "allow":
                out["allow"].add(key.lower())
            else:
                out["ban"].append((key.lower(), why))
    return out


def has(deck) -> bool:
    return bool(get(deck))


def family_of(deck) -> dict | None:
    """The family definition this deck declares, or None."""
    return families().get(get(deck).get("family"))


def length_budget(deck) -> tuple | None:
    """(min, max) main-line slides for this deck's family, or None when the deck
    has no contract. This is what replaced the hardcoded 15."""
    fam = family_of(deck)
    if not fam or not fam.get("length_slides"):
        return None
    L = fam["length_slides"]
    return L["main_min"], L["main_max"]


def length_exception(deck) -> str | None:
    """The reason this deck is allowed to run past its family's page budget, or
    None. Same shape as lint.off: a deck may waive the rule, but it has to say
    why, so the next person reads a decision rather than a deck that drifted.

        "length_exception": {"why": "..."}
    """
    ex = (get(deck) or {}).get("length_exception")
    if not ex:
        return None
    why = ex.get("why", "") if isinstance(ex, dict) else str(ex)
    return why or "no reason given, so this waiver should be written out or removed."


def validate(deck) -> list:
    """[(severity, kind, message)] in the same shape audit_deck returns."""
    c = get(deck)
    if not c:
        return [("INFO", "contract",
                 "no contract in deck.json, so content rules are off. "
                 "`slides contract --init` writes one.")]

    out, fams = [], families()

    for f in REQUIRED:
        if not c.get(f):
            out.append(("HIGH", "contract", f"required field {f!r} is missing or empty."))

    fam = c.get("family")
    if fam and fam not in fams:
        out.append(("HIGH", "contract",
                    f"family {fam!r} is not in spec/families.json. Known: "
                    + ", ".join(sorted(fams))))
    mode = c.get("mode")
    if mode and mode not in MODES:
        out.append(("HIGH", "contract", f"mode {mode!r} is not one of {', '.join(MODES)}."))
    conf = c.get("confidentiality")
    if conf and conf not in CONFIDENTIALITY:
        out.append(("HIGH", "contract",
                    f"confidentiality {conf!r} is not one of {', '.join(CONFIDENTIALITY)}."))

    # The writing profile is optional and falls back to the default rather than
    # failing, so a typo here is a warning: the deck still builds, it is just
    # not being linted against the standard somebody thought they picked.
    wp = c.get("writing_profile")
    if wp:
        import profiles
        if profiles.canonical_id(wp) not in profiles.names():
            out.append(("WARN", "contract",
                        f"writing_profile {wp!r} is unknown, so the default is being used. "
                        "Known: " + ", ".join(profiles.names())))

    missing = [f for f in RECOMMENDED if not c.get(f)]
    if missing:
        out.append(("INFO", "contract", "not set: " + ", ".join(missing)
                    + ". Each one leaves a rule switched off."))

    if fam in fams and not fams[fam]["validated"]:
        out.append(("INFO", "contract",
                    f"{fam} has no other deck in this repo, so its family page is written "
                    "from the blueprint rather than checked against real output. "
                    "Treat its guidance as a starting point."))
    return out


def stub(family_id: str, mode: str = "read_alone") -> dict:
    """A contract skeleton, with the family's own routing questions inlined as
    the prompts for the fields only a human can fill in."""
    fam = families().get(family_id, {})
    return {
        "family": family_id,
        "mode": mode,
        "audience": fam.get("audience", ""),
        "outcome": fam.get("primary_outcome", ""),
        "ask": "",
        "confidentiality": "",
        "governing_question": "",
        "governing_answer": "",
        "openness": "",
        "evidence": [],
        "objections": [],
        "_routing_questions": fam.get("routing_questions", []),
        "_must_have": fam.get("must_have", []),
        "_common_failure": fam.get("common_failure", ""),
    }
