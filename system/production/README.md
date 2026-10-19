# Plan, compose, preview, prove

This optional layer connects Deckkit’s existing contracts, stories and checks.
The production plan is authored copy, not an automatic writing engine. It keeps
facts, audience questions and visual choices in one reviewable file.

## Choose the authoring route

`production.authoring` defaults to `templates`. Use this for routine repeatable
layouts. For bespoke explanatory graphics or a flagship presentation, set it to
`custom`: author `deck.html`, `slides.css`, `storyline.md` and `storyboard.html`
directly. `compose` refuses custom mode before touching any file. `audit`,
`check`, `watch`, `build` and PowerPoint export still work, including the
production plan's source, asset, metric-context and title-drift checks.

The eight templates are starting points, not a visual ceiling. Do not fit a
communication job into one merely because it exists. Custom slide `layout`
names describe the authored composition and need not be template identifiers.

Repeated audience questions or visual jobs on three or more pages produce a
planning warning. This checks exact repetition only; an intentional throughline
can repeat. Unique strings do not establish quality. Review whether each exhibit
actually explains or substantiates its title.

## Authoring and delivery

1. For bespoke work, set `production: {"plan": "production.json", "authoring": "custom"}`
   in `deck.json`. Select `authoring: templates` only when choosing the composer.
2. Write the audience question, visual thesis, CTA, sources, assets and slides.
   Select `customer`, `conference` or `case-study` from
   `spec/production-presets.json`. The preset must match the contract mode.
3. In template mode, run `python3 deckkit/tools/compose.py decks/<name>` from the workspace.
   It writes a storyline, storyboard and HTML from the same titles. For subsequent
   edits, `slides compose <name>` composes and runs the audit in one command. It copies
   `slides.css` only on first use; the deck then owns its styling. Supply local
   `fonts.css`, a logo asset and source snapshots.
4. Read the ghost deck and storyboard. Does each page answer its named question?
   Does the evidence actually substantiate its title? Edit the plan and compose.
5. Run `slides audit <name>`, then use `slides watch <name> --scale 1`.
   The persistent browser watches recursive local HTML/CSS asset dependencies,
   including image replacement, missing files and nested CSS.
6. Inspect the PNGs. Change one composition at a time and render just its name.
   Use the existing `slides improve` blind comparison for promotion decisions
   when configured; this production layer does not replace it.
7. Run a full `slides build <name>` and `slides pptx <name>`. Failed checks stop
   PDF writing, including builds requested with a selected-slide preview.

## Plan fields

Top level: `version: 1`, `preset`, `title`, `audience_question`, `visual_thesis`,
`cta`, `logo`, optional `logo_alt`, `sources`, `assets`, `slides`.

Visible-word budgets produce density advisories, not build failures. Inspect
prose and exhibit labels separately; retain complete sentences and source context.

Sources: id → `{path, origin, sha256}`. Copy source snapshots beside the deck;
source changes invalidate the hash and require an explicit evidence review.
Hashes prove byte identity, not truth or publication permission.

Assets: id → `{path, origin, sha256, kind}`. Kind is `brand`, `product` or
`illustration`. Product assets require `approval: approved`, `pii: none` and
`captured_at`. Illustrations require a visible illustration label. Keep original
approval sidecars; a builder must not grant itself external publication rights.

Slides: `{name, role, section, title, question, visual_job, layout, content,
claims, assets, notes, source_note}`. Use `data-notes` for live speaker content.
Metric claims name `source`, `anchor`, `baseline`, `result`, `window`, `sample`;
the latter five must occur visibly on the slide. Name both date periods and both
samples in the claim strings when the comparison uses independent samples.
All claims declare `kind`: `metric`, `capability`, `positioning`, `quote`.
The checker validates declared claims only; undeclared or false claims still
require editorial review.

## Semantic templates

| Layout | Visual job | Content |
|---|---|---|
| hero | Orient the audience | body, image, alt |
| split | Explain mechanism with one scene | body, image, alt |
| journey | Show sequence | steps: title, body |
| comparison | Compare two measurements from zero | before, after, unit, labels, delta, delta_label, window |
| products | Map customer questions to products | products: title, body |
| quote | Let an attributed customer speak | quote, byline, body |
| ask | State next action | body, cta, image, alt |
| case | Compact case-study leave-behind | metrics: title, pair, body; window, note |

The supplied theme is a neutral, system-font scaffold, not finished art direction. Its semantic tokens
are `--canvas`, `--ink`, `--accent`, `--panel`, `--muted`, `--display`, `--body`.
Copy approved brand files; do not redraw wordmarks. Brand-specific sources and
fonts belong to the private deck repository, not the shared kit.

## Workspace-owned domain tools

Reusable subject-specific scene builders and client assets belong in the deck
workspace, not in this shared toolkit. Before inventing a new tool, read
`REUSE.md` in the resolved deck workspace (`SLIDES_DECKS`, or the sibling
`decks/` directory). Follow its matching client/domain guide when present.

A useful workspace convention is `domains/<domain>/tools/` for subject-specific
builders, `clients/<client>/` for client guidance and source references, and each
deck folder for its own composition and frozen assets. The shared toolkit only
knows this discovery convention; domain names, geometry and business assumptions
stay outside it. Missing guides do not block normal deck authoring.

Copy selected rendered assets into each deck and record their source. Keep
editable scene source with its owning domain or deck. A reference makes a tool
discoverable; it does not require that tool or an earlier deck’s visual treatment.
