# Evidence and confidentiality

Two things a slide can quietly get wrong that no layout check will ever catch:
a number nobody can trace, and a name that was not ours to print.

## Every material claim needs a lineage

A claim is material if the argument changes when it turns out to be wrong. For
each one, know these before it goes on a slide:

| | |
| --- | --- |
| **Type** | data, analysis, interview, assumption, case, external |
| **Statement** | the claim, in one sentence |
| **Source or owner** | the system, the document, or the person who stands behind it |
| **Confidence** | high, medium, low |
| **As of** | the date the number was true |

You do not need a schema file for this. You need to be able to answer it when
someone asks in the room, and the slide needs to carry enough that a reader
alone with the PDF can too.

## Numbers

- **No number without unit, period and scope.** "Cycle time fell 40%" is not a
  claim yet. "Median intake-to-decision time fell 40%, from 12 days to 7, across
  the two pilot affiliates, March to July 2026" is.
- **A range beats a point** for anything forecast. A single figure to two decimal
  places is false precision, and an executive reads it as one.
- **Say when it is illustrative.** A shaped number that shows the mechanism is
  fine. A shaped number presented as measured is not.
- **Source line on every quantitative exhibit.** Bottom left, 11px, `var(--muted)`.
  The `.pxsrc` class in `system/patterns/deck.html` is the pattern.
- **Baseline before impact.** A value bridge with no baseline is a wish. This is
  the single most common way a proof slide fails to prove anything.

## Calibrated language

Distinguish what you know from what you think. The words carry real information
and using the strong ones everywhere destroys it.

| You have | Say |
| --- | --- |
| Measured it | "is", "fell", "delivered" |
| Analyzed it | "indicates", "explains most of" |
| Inferred it | "is likely to", "points to" |
| Assumed it | "under the base case", "assuming [x]" |
| Not tested it | "subject to validation", and put it in the appendix |

## Confidentiality

The contract's `confidentiality` field decides what may appear in the main line.
Rule R03 enforces the two strict levels against `private/client-names.json` in
the deck workspace.

| Level | Client names in the main line |
| --- | --- |
| `client-named` | Yes. Proposals, SOWs, decks written for that client. |
| `internal` | Yes, but it does not leave firm. |
| `thought-leadership` | **No.** Industry labels only. |
| `public` | **No.** Nothing beyond what is already public. |
| `restricted` | No, and it stays out of the example library. |

The industry labels we use are in `private/client-names.json` under
`_industry_labels`: "Fortune 500 Energy", "Major US Airline", "Global Automotive
Manufacturer", "Large US Health System", "Global Equipment Manufacturer",
"Regional Bank". Add a client there the first time a deck names one.

**Why this is a rule and not a preference.** A perspective deck that reads a
client's own document back at them is a hard close wearing a soft jacket, and it
reads as one. Their gate names, their org bodies, their seat counts: each one is
a small claim that you have already been hired. The health-system deck did exactly this in
August 2026 on a brief that explicitly said perspective rather than sell.

The hard-fit detail still earns its place. It goes in the appendix, where a
drill-down question lands on it and it proves you did the reading.

## The example library

`library/manifest.csv` holds public sources as link-and-analyze: URL, pages of
interest, the observed pattern, and a rights column. Never store copied decks,
firm templates, or brand assets. Borrow the logic, not the identity.

`private/ours.csv` indexes our own slides by archetype. Anything from a
`restricted` deck stays out of it.
