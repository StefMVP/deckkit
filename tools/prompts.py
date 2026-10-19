"""Mine the session transcripts, not just the diffs.

`mine.py` reads git history: `git log`, `git show`, diff both sides of every
prose edit, ask the linter which rule explains the change. It is a good mechanism
with a stated ceiling: 170 edits mined, 11 rules with evidence, 133 edits no rule
explains.

The transcripts are better evidence than a diff for three reasons. They say *why*
a line was wrong. They name the offending text verbatim. And they record how many
turns the defect cost, which a diff cannot show at all. Claude Code keeps them
in `~/.claude/projects/<workspace path>/*.jsonl`, and nothing read them until now.
`$SLIDES_SESSIONS` points at another folder.

Three things fall out, and they are rows 16, 17 and 18 of the workflow analysis:

  --prompts     what the corrections are actually about, clustered
  --by-deck     corrective turns per deck, and the share that are deletions.
                The only number that answers "did that skill change work"
  --complaints  the angriest turns, appended to private/complaints.md. They are
                more precisely targeted than any diff and they quote the line

Run it monthly. Nothing here writes to a deck.
"""
import collections
import json
import os
import pathlib
import re

import paths

# Claude Code names a project folder after its path, with every character other
# than a letter or digit turned into '-'. The workspace is the folder that holds
# this repo and decks/.
SESSIONS = (pathlib.Path(os.environ["SLIDES_SESSIONS"]).expanduser()
            if os.environ.get("SLIDES_SESSIONS") else
            pathlib.Path.home() / ".claude" / "projects"
            / re.sub(r"[^A-Za-z0-9]", "-", str(paths.KIT.parent)))
# Verbatim review quotes, deck names and all. Evidence for the rules, and the
# single least shareable file in the system.
COMPLAINTS = paths.PRIVATE / "complaints.md"

# A long pasted spec is not a correction, it is the brief. The split is about
# 160 words: above it the turn is setting up work, below it the turn is sending
# work back.
SHORT = 160

# Openers that mean this entry is machinery rather than a person talking.
MACHINE = re.compile(
    r"^\s*(?:<(?:local-command|command-name|command-message|command-args"
    r"|system-reminder|task-notification|user-prompt-submit-hook|bash-|attachment"
    r"|todo|ide_|function_results|files-)|\[Request interrupted|Caveat:"
    r"|\[SYSTEM NOTIFICATION)", re.I)

# The categories from the workflow analysis, in the order that report lists them.
# Each pattern is the shape the instruction actually takes, not a topic label.
CATEGORIES = [
    ("delete something", re.compile(
        r"\b(delete|remove|drop|get rid of|kill|cut|take (?:it |that |them )?out|"
        r"lose the|no need for)\b", re.I)),
    ("move or reorder", re.compile(
        r"\b(move|reorder|swap|switch|put .{0,20}(?:before|after|first|last)|"
        r"appendix|renumber|reorganiz|resequenc|flip)\b", re.I)),
    ("layout or visual defect", re.compile(
        # Not `render`: "21 render pdf please" is a request, not a defect.
        r"\b(overlap|overlapp|cut ?off|off ?screen|misalign|cramped|too small|"
        r"too big|spacing|padding|margin|layout|crooked|squish|mangled|"
        r"dead space|whitespace|touching|align)\b", re.I)),
    ("the copy is bad", re.compile(
        r"\b(title|headline|copy|wording|tone|voice|register|reads? (?:like|as)|"
        r"cheesy|cute|corny|slop|awkward|choppy|rewrite|reword)\b", re.I)),
    ("the linter should have caught this", re.compile(
        r"\b(linter|lint|rule|R\d\d|should have (?:fired|caught)|why did.{0,20}not "
        r"fire|didn'?t fire|humanizer|em ?dash)\b", re.I)),
    ("too much on the page", re.compile(
        r"\b(too much|too many|simplify|busy|dense|overload|cluttered|"
        r"trim|tighten|less is)\b", re.I)),
    ("invented or wrong facts", re.compile(
        r"\b(made? ?up|invent|fabricat|not true|wrong number|inaccurate|"
        r"we never|that'?s not what|hallucinat|source)\b", re.I)),
    ("you did not do what I said", re.compile(
        r"\b(i (?:said|asked|told)|you (?:did ?n'?t|didnt|failed to|ignored)|"
        r"why did you|stop (?:doing|adding)|again\b.{0,20}\?)", re.I)),
    ("things out of sync across slides", re.compile(
        r"\b(inconsistent|does ?n'?t match|out of sync|different on|"
        r"same (?:everywhere|on every)|consistency)\b", re.I)),
]

ANGRY = re.compile(r"\b(f+u+c+k\w*|fck\w*|fuk\w*|wtf|shit|damn|godd?am\w*|bullshit|"
                   r"stupid|dumb|retarded|terrible|awful|horrible|hate)\b", re.I)
# Shouting, not acronyms. A deck brief is full of LMO, PRD and AIDLC, so the
# floor is five letters and three of them in one turn. "CHOPPY CHOPPY CHOPPY" and
# "WAYYY ToO MUCH FCKING CONTENT" clear it; "UIUX and AIDLC" does not.
SHOUT = re.compile(r"\b[A-Z]{5,}\b")


def _text(entry) -> str:
    """The user's own words in one transcript entry, or ''."""
    if entry.get("type") != "user" or entry.get("isMeta"):
        return ""
    msg = entry.get("message")
    if not isinstance(msg, dict):
        return ""
    content = msg.get("content")
    if isinstance(content, str):
        raw = content
    elif isinstance(content, list):
        # A list with any tool_result in it is the harness replying to itself.
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return ""
        raw = " ".join(b.get("text", "") for b in content
                       if isinstance(b, dict) and b.get("type") == "text")
    else:
        return ""
    raw = re.sub(r"<system-reminder>.*?</system-reminder>", " ", raw, flags=re.S)
    raw = raw.strip()
    return "" if MACHINE.match(raw) else raw


def decks() -> list:
    return sorted(p.parent.name for p in paths.DECKS.glob("[0-9][0-9]-*/deck.html"))


def turns(since=None) -> list:
    """[{text, words, when, session, deck, categories, angry}] for every turn
    where a person gave direction or sent something back."""
    known = decks()
    out = []
    for f in sorted(SESSIONS.glob("*.jsonl")):
        if since and f.stat().st_mtime < since:
            continue
        entries = []
        try:
            for line in f.open():
                try:
                    entries.append(json.loads(line))
                except ValueError:
                    continue
        except OSError:
            continue
        # Attribute the whole session to a deck: `cwd` is the repo root for every
        # entry, so the only signal is which deck this session kept naming, tool
        # calls included.
        raw_session = json.dumps(entries)[:2_000_000]
        counts = collections.Counter()
        for d in known:
            n = raw_session.count(d)
            if n:
                counts[d] = n
        deck = counts.most_common(1)[0][0] if counts else None

        for e in entries:
            text = _text(e)
            if not text:
                continue
            n = len(text.split())
            if n > SHORT:
                continue                      # a pasted brief, not a correction
            cats = [name for name, pat in CATEGORIES if pat.search(text)]
            out.append({
                "text": text,
                "words": n,
                "when": e.get("timestamp", ""),
                "session": f.stem,
                "deck": deck,
                "categories": cats,
                "angry": bool(ANGRY.search(text)) or len(SHOUT.findall(text)) >= 3,
            })
    return out


def cluster(rows) -> list:
    """[(category, count, [examples])], commonest first."""
    counts = collections.Counter()
    ex = collections.defaultdict(list)
    for r in rows:
        for c in r["categories"] or ["uncategorized"]:
            counts[c] += 1
            if len(ex[c]) < 4 and 4 <= r["words"] <= 40:
                ex[c].append(r["text"].replace("\n", " ")[:150])
    return [(c, n, ex[c]) for c, n in counts.most_common()]


def by_deck(rows) -> list:
    """[(deck, corrective_turns, deletions, share)] worst first.

    The number that says whether a change to the skill worked. "Did adding R27
    reduce choppy copy" is currently unanswerable; corrective turns per deck, and
    the share of them that are deletions, needs no rubric and no judgment call.
    """
    tot = collections.Counter()
    dels = collections.Counter()
    for r in rows:
        d = r["deck"] or "(unattributed)"
        if not r["categories"]:
            continue
        tot[d] += 1
        if "delete something" in r["categories"]:
            dels[d] += 1
    return [(d, n, dels[d], dels[d] / n) for d, n in tot.most_common()]


def write_complaints(rows) -> tuple:
    """Append the angry turns to system/complaints.md. Returns (added, total).

    They mark a real defect class every time, they quote the offending line, and
    they are the raw material for the mechanism that makes the skill files work:
    a rule that names the incident that produced it, in the words it was reported
    in.
    """
    COMPLAINTS.parent.mkdir(parents=True, exist_ok=True)
    if COMPLAINTS.exists():
        have = COMPLAINTS.read_text()
    else:
        have = ("# Complaints\n\n"
                "Every turn that came back angry, verbatim, typing included. Appended by\n"
                "`./slides mine --complaints`. They are the most precisely targeted evidence\n"
                "in the repo: each one names the line that was wrong and says why, which is\n"
                "what a diff cannot do. Read this before changing a rule.\n")
    added = 0
    lines = []
    for r in sorted(rows, key=lambda r: r["when"]):
        if not r["angry"]:
            continue
        key = r["text"].replace("\n", " ").strip()
        if key[:70] in have:
            continue
        when = (r["when"] or "")[:10]
        cats = ", ".join(r["categories"]) or "uncategorized"
        lines.append(f"\n### {when}  {r['deck'] or 'unattributed'}  ({cats})\n\n> {key}\n")
        added += 1
    if added:
        COMPLAINTS.write_text(have + "".join(lines))
    return added, sum(1 for r in rows if r["angry"])
