"""Where things live, now that the tooling and the decks are separate repos.

There used to be one root. `tools/` sat next to the deck folders, so
`__file__/../..` answered every question: where is spec/, where is the starter,
where are the decks. Splitting the repos broke that, because the answer is now
two different directories:

  KIT     this repo. Everything a person needs to build a deck and nothing
          that names a client: tools, spec, the starter, the pattern deck,
          the skills. Shareable.
  DECKS   the workspace the decks live in. Somebody else's decks, not ours.
          Found at runtime, never assumed.

`PRIVATE` is the third category and the reason the split exists. The linters
learn from real copy, real client names and real review quotes, and that
material cannot travel with a shared tool. It lives in the deck workspace under
`private/`, and `private_file()` falls back to a shipped example so a fresh
clone still runs.

Resolution order for DECKS, first hit wins:

  1. $SLIDES_DECKS, for a layout that is not the one below
  2. a `decks/` directory beside this repo, which is the normal layout:
         workspace/
           deckkit/   <- KIT
           decks/     <- DECKS
  3. the nearest ancestor of the working directory holding `NN-name/deck.html`,
     for a clone whose decks are laid out some other way
  4. the working directory, so the CLI still starts and `doctor` can say why
     it found nothing. Inside this repo that is `decks/` beside it instead, so
     a fresh clone never gets a deck written into the toolkit
"""
import os
import pathlib

KIT = pathlib.Path(__file__).resolve().parent.parent


def _decks_root() -> pathlib.Path:
    env = os.environ.get("SLIDES_DECKS")
    if env:
        return pathlib.Path(env).expanduser().resolve()

    sibling = KIT.parent / "decks"
    if sibling.is_dir():
        return sibling

    cwd = pathlib.Path.cwd().resolve()
    for d in [cwd, *cwd.parents]:
        if any(d.glob("[0-9][0-9]-*/deck.html")):
            return d
    if cwd == KIT or KIT in cwd.parents:
        return sibling
    return cwd


DECKS = _decks_root()
PRIVATE = DECKS / "private"

# Shipped stand-ins for the private files, so a clone with no workspace behind
# it still lints, still runs its tests, and shows what the real file looks like.
EXAMPLES = KIT / "spec" / "examples"


def private_file(name: str) -> pathlib.Path:
    """The workspace's copy if it has one, else the example this repo ships."""
    real = PRIVATE / name
    return real if real.exists() else EXAMPLES / name


def private_write(name: str) -> pathlib.Path:
    """Where a generated private file goes. Always the workspace, never the
    examples, and the directory is made on the way."""
    p = PRIVATE / name
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def disp(path) -> str:
    """A path as it should read in output: relative to whichever root contains
    it, absolute if neither does."""
    p = pathlib.Path(path)
    for root in (DECKS, KIT):
        try:
            return str(p.relative_to(root))
        except ValueError:
            continue
    return str(p)


def workspace_config() -> dict:
    """Optional workspace-owned names and defaults; never shipped client identity."""
    import json
    path = PRIVATE / "workspace.json"
    if not path.is_file():
        return {}
    data = json.loads(path.read_text())
    if not isinstance(data, dict):
        raise ValueError("workspace.json must contain an object")
    return data
