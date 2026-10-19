# Options

Command working directories and inline paths follow the skill/project root unless stated otherwise.

## When the uncertainty is visual taste

A ghost deck can clarify the argument; a wireframe cannot establish visual
appeal. When the user asks for stronger art direction, or a prior technically
valid deck disappointed them, record a concise intent brief from the existing
conversation and render a few representative pages early: the opening, the
hardest explanation and the evidence exhibit. Put those actual images beside
the relevant baseline so the direction is concrete and easy to steer.

Write a distinct audience question and visual job for each page. A repeated
sentence such as "make the question and evidence visible" does not plan the
exhibit. Name what the viewer should see and understand.

Use the user's existing authorization. Do not add an approval stop when they
asked for autonomous work, and never label a candidate human-approved without
their response. Track technical completion, critic assessment and human
acceptance separately. Faster alignment is a hypothesis until observed.

**It is about the slides and nothing else.** A build order, a list of what has to
be drawn, a risk register: those are things to say in the message, not sections in
the file. Options belong on the page they change, as tabs, rather than collected
into a questionnaire at the end.

Read `slides/craft.md` first. The storyboard is where the horizontal-logic read
happens, so every rule about action titles applies to the ghost deck in it.

## Deck options: whole storylines, picked before any page is argued

Some rooms are not a page choice, they are a story choice. When the same material
could be told two or three ways and nobody knows yet which one the room needs,
the storyboard carries **deck options**: each one a complete storyline with its
own ghost deck, its own pages and its own appendix. The reader picks the story
first, then reads the pages of the one they picked.

```html
<div class="deckopts">
  <div class="dtabs" role="tablist" aria-label="deck options">
    <span class="tl">deck option</span>
    <button role="tab" aria-selected="true">A. One loop, walked once</button>
    <button role="tab" aria-selected="false">B. Everything we do, then three that shipped</button>
  </div>

  <div class="deck" data-label="A. One loop, walked once" data-on>
    <p class="dsum">One sentence on what this storyline argues.</p>
    <section data-sec="ghost"> ... </section>
    <section data-sec="slides"> ... </section>
    <section data-sec="appendix"> ... </section>
  </div>
  <div class="deck" data-label="B. Everything we do, then three that shipped"> ... </div>
</div>
```

- **Every option is whole.** A ghost deck that reads end to end, a page block per
  slide, an appendix. An option that is a list of themes cannot be chosen.
- **`dsum` is one sentence.** It says what the storyline argues and it is the only
  prose in the option. The argument is the ghost deck underneath it.
- **Differentiate the shape, not the wording.** Three orders of the same eight
  pages is one option with a shuffle. A mechanism-led deck, a
  credentials-led deck and a lessons-led deck are three options.
- **The tracker is part of the choice.** If each storyline runs a rail across its
  pages, that rail is different per option, because the rail is the spine.
- Sections use `data-sec="ghost|slides|appendix"` rather than ids, because ids
  would collide across options. The script assigns unique ones.
- The rail across the top switches storylines from anywhere, and rebuilds itself
  for the option on screen. `--shot` renders every option, prefixed `a-`, `b-`,
  `c-`.

The linter runs the ghost deck, length, title, drift, skeleton and copy checks
once per option and names the option in every finding, so
`B. Everything we do: 12 main-line pages` tells you which storyline is too long.

**A single deck option is a paragraph in a costume**, same as a single slide
option, and the linter says so. Write the deck rather than wrapping it.

## Options hang on the page they change

An option is a choice where two answers produce different pages. It goes inside
that page's block as a tab set, first tab is what gets built, and each tab carries
its own skeleton and copy so the two are compared in place. The rail at the top of
the document marks every page that has one, so the reader can see where the
choices are without scrolling for them.

```html
<div class="opts">
  <div class="tabs" role="tablist" aria-label="options for 01-heard">
    <span class="tl">option</span>
    <button role="tab" aria-selected="true">A. Five tiles, one lit</button>
    <button role="tab" aria-selected="false">B. Testing only</button>
    <span class="dflt">A builds</span>
  </div>
  <div class="opt" data-label="A. Five tiles, one lit" data-on>  grid: skeleton + dl.copy  </div>
  <div class="opt" data-label="B. Testing only">  grid: skeleton + what changes  </div>
</div>
```

Option B carries what differs: its own skeleton, then a `Changes` line and a
`Careful` line. The linter fails an option that shows neither. Say once at the top
of section 02 that the first tab is the default, and then stop asking.
**Writing the line that holds every constraint beats offering a menu**, so if one
option is clearly right, it is not an option, it is the plan.

A single-option tab set is a paragraph in a costume, and the linter says so.

### A page you are proposing is a candidate, not an edit

When the thought is "the deck needs a page it does not have", do not renumber the
ghost deck to make room. Draw the page as its own block at the end of section 02,
marked `data-candidate`, with a name outside the current numbering:

```html
<section class="page" data-slide="11-learned" data-candidate>
```

It stays out of the ghost deck, because putting it in would mean the decision was
already made, and the linter allows exactly that. Two extra copy lines carry the
argument for it: **`Why add it`** and **`Cost`**, where the cost names what it does
to the length and the numbering. Same for an appendix page.

This is what to do when the user says keep the plan and show me the alternative.
Reshaping the ghost deck around your own idea takes the decision away from them,
and they have to reverse it by hand.
