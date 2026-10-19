#!/usr/bin/env python3
"""
Resolve the writing profile a deck is linted against.

A **standard** is a published document, distilled in `spec/standards/`. A
**profile** is what a deck declares: a named composition of standards plus this
repo's own overrides, in `spec/profiles.json`.

The resolution rule is deliberately boring. A deck's contract may carry
`writing_profile`. If it does not, the profile is the default, which is
`house`, which is a name for the rules `craft.md` already enforced. So no
existing deck changes behavior by having this file exist.

Two guarantees this module is responsible for:

1. **Firm rules cannot be silenced.** Em dashes, client names on a deck that is
   not client-named, the client in the third person, a client deck with no
   client mark, and British spelling are rules of this firm rather than
   preferences of a standard. `spec/profiles.json` lists them and `validate()`
   fails a profile that tries to turn one off.
2. **A profile only ever adds warnings by default.** The `checks` a profile
   switches on are new findings; `rule_severity` is the only way an existing
   rule changes, and every one of those is written down with a reason in the
   spec next to it.
"""
import json
import pathlib

import paths

SPEC = paths.KIT / "spec"

_CACHE = {}


def spec() -> dict:
    if "profiles" not in _CACHE:
        _CACHE["profiles"] = json.loads((SPEC / "profiles.json").read_text())
    return _CACHE["profiles"]


def standard(sid: str) -> dict:
    p = SPEC / "standards" / f"{sid}.json"
    return json.loads(p.read_text()) if p.exists() else {}


def names() -> list:
    return list(spec()["profiles"])


def canonical_id(pid: str) -> str:
    aliases = paths.workspace_config().get("profile_aliases", {})
    return aliases.get(pid, pid)


class Profile:
    """The resolved, merged view the linter reads.

    Merging order for `params` and `avoid_words`: each composed standard in the
    order the profile lists them, then the profile's own `params` last, so the
    profile always wins over the document it composes. Numeric caps take the
    profile's value if it sets one, otherwise the tightest of the standards',
    because the point of composing STE with Diataxis is to get STE's 20 words
    rather than an average of the two.
    """

    def __init__(self, pid: str):
        sp = spec()
        pid = canonical_id(pid)
        if pid not in sp["profiles"]:
            raise KeyError(pid)
        self.id = pid
        cfg = sp["profiles"][pid]
        self.name = cfg["name"]
        self.composes = cfg.get("composes", [])
        self.for_ = cfg.get("for", "")
        self.why = cfg.get("why", "")
        self.checks = dict(cfg.get("checks", {}))
        self.rule_severity = dict(cfg.get("rule_severity", {}))
        self.rule_severity_why = dict(cfg.get("rule_severity_why", {}))
        self.exceptions = list(cfg.get("exceptions", []))
        self.firm_rules = list(sp.get("firm_rules", []))
        self.check_descriptions = sp.get("checks", {})

        self.standards = [standard(s) for s in self.composes]
        self.standards = [s for s in self.standards if s]

        self.params = {}
        for s in self.standards:
            for k, v in s.get("prefers", {}).items():
                if k.startswith("max_") and k in self.params:
                    self.params[k] = min(self.params[k], v) if isinstance(v, int) else v
                else:
                    self.params[k] = v
        self.params.update(cfg.get("params", {}))

        # {word: the plain alternative or None}. GOV.UK ships alternatives, the
        # others mostly do not, so the value is optional and the message adapts.
        self.avoid_words = {}
        # The "unless" clause each standard states beside its own ban. Without
        # these the list is too blunt to keep: GOV.UK bans "deploy" and then says
        # "unless it's military or software", and this is a software firm.
        self.word_exceptions = {}
        for s in self.standards:
            forbids = s.get("forbids", {})
            for w in forbids.get("avoid_words", []):
                self.avoid_words.setdefault(w.lower(), None)
            for w, pat in (forbids.get("context_exceptions") or {}).items():
                self.word_exceptions.setdefault(w.lower(), pat)

        self.voice_cards = [(s["id"], s["voice_card"]) for s in self.standards]

    # ------------------------------------------------------------------ api --
    def check_severity(self, cid: str):
        """'error', 'warning', or None when this profile does not run the check."""
        sev = self.checks.get(cid)
        return sev if sev in ("error", "warning") else None

    def rule_off(self, rid: str) -> bool:
        if rid in self.firm_rules:
            return False
        return self.rule_severity.get(rid) == "off"

    # The spec speaks in error/warning/off; contentlint speaks in HIGH/WARN/INFO.
    # Translate here rather than making the spec learn the linter's vocabulary.
    _SEV = {"error": "HIGH", "warning": "WARN", "info": "INFO"}

    def rule_sev(self, rid: str, default: str) -> str:
        if rid in self.firm_rules:
            return default
        want = self.rule_severity.get(rid)
        return self._SEV.get(want, default)

    def param(self, key, default=None):
        return self.params.get(key, default)

    def word_exception(self, word: str):
        """The regex that makes this word legitimate, or None."""
        return self.word_exceptions.get(word.lower())

    def exempt(self, role: str) -> bool:
        return bool(role) and role in self.exceptions

    def __str__(self):
        return f"{self.id} ({', '.join(self.composes)})"


def for_contract(c: dict) -> Profile:
    """The profile a contract declares, or the default. Never raises: an unknown
    profile name falls back to the default rather than failing a build, because a
    typo in a contract should not stop a deck rendering."""
    pid = (c or {}).get("writing_profile") or spec()["default"]
    try:
        return Profile(pid)
    except KeyError:
        return Profile(spec()["default"])


def validate() -> list:
    """Spec-level problems. `slides doctor` prints these."""
    out = []
    sp = spec()
    firm = set(sp.get("firm_rules", []))
    known_checks = set(sp.get("checks", {}))
    if sp["default"] not in sp["profiles"]:
        out.append(f"default profile {sp['default']!r} is not defined")
    for pid, cfg in sp["profiles"].items():
        for rid, sev in cfg.get("rule_severity", {}).items():
            if rid in firm and sev == "off":
                out.append(f"{pid}: tries to silence firm rule {rid}")
            if sev == "off" and rid not in cfg.get("rule_severity_why", {}):
                out.append(f"{pid}: silences {rid} with no reason recorded")
        for cid in cfg.get("checks", {}):
            if cid not in known_checks:
                out.append(f"{pid}: unknown check {cid}")
        for sid in cfg.get("composes", []):
            if not standard(sid):
                out.append(f"{pid}: composes missing standard {sid}")
    return out
