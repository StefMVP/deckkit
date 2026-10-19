#!/usr/bin/env python3
"""
The writing-standards library: fetch the published standards, record what came
back, and serve the distilled rule files to the linter.

Two halves, and the split is the point.

**`refs/standards/<id>/`** is the downloaded source. Raw bytes, a text
extraction for grepping, and a `fetch.json` recording the URL, the HTTP status,
the sha256 and the date. It is evidence: it says what the standard actually said
on the day we read it, so a rule can be traced to a sentence somebody published
rather than to a memory of one.

**`spec/standards/<id>.json`** is the distilled rule set, in our schema, written
by hand from that source. It is what `contentlint` reads. Keeping the two apart
means a re-fetch can never silently change how a deck lints, and `standards diff`
can tell us the upstream moved.

Not every standard may be copied into this repo. `mode` decides:

  vendor  Public domain or an open license. The bytes land in refs/ and stay.
  link    Proprietary or registration-gated. We record the URL, the date and the
          status, and delete the body. The distilled rules are ours; the source
          is theirs.
  local   Originates here. `house-creative` is craft.md.

Stdlib only, on purpose: the deck toolchain runs on a bare python3 and this file
must not be the thing that changes that.
"""
import hashlib
import json
import pathlib
import re
import sys
import urllib.error
import urllib.request
from datetime import date

import paths

SPEC = paths.KIT / "spec" / "standards"
REFS = paths.KIT / "refs" / "standards"

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0.0.0 Safari/537.36")

# Where each standard's rules actually come from. Checked 22 August 2026: every
# redirect below is one this list already follows, because the old URLs are the
# ones printed in the literature (plainlanguage.gov and gov.uk/guidance both
# 301 now).
SOURCES = {
    "federal-plain-language": {
        "name": "Federal Plain Language Guidelines",
        "mode": "vendor",
        "license": "US Government work, public domain",
        "urls": [
            "https://digital.gov/guides/plain-language/",
            "https://digital.gov/guides/plain-language/principles",
            "https://digital.gov/guides/plain-language/writing",
            "https://digital.gov/guides/plain-language/design",
            "https://digital.gov/guides/plain-language/test",
        ],
    },
    "sec-plain-english": {
        "name": "SEC Plain English (Rule 421(d) and the handbook)",
        "mode": "vendor",
        "license": "US Government work, public domain",
        "urls": [
            "https://www.sec.gov/pdf/handbook.pdf",
            "https://www.ecfr.gov/current/title-17/chapter-II/part-230/section-230.421",
        ],
    },
    "microsoft-style": {
        "name": "Microsoft Writing Style Guide",
        "mode": "link",
        "license": "Proprietary, all rights reserved. Not redistributable.",
        "urls": [
            "https://learn.microsoft.com/en-us/style-guide/welcome/",
            "https://learn.microsoft.com/en-us/style-guide/top-10-tips-style-voice",
            "https://learn.microsoft.com/en-us/style-guide/brand-voice-above-all-simple-human",
        ],
    },
    "google-devdocs": {
        "name": "Google developer documentation style guide",
        "mode": "vendor",
        "license": "CC BY 4.0 (attribution: Google LLC)",
        "urls": [
            "https://developers.google.com/style/highlights",
            "https://developers.google.com/style/tone",
            "https://developers.google.com/style/voice",
            "https://developers.google.com/style/word-list",
        ],
    },
    "govuk-content-design": {
        "name": "GOV.UK content design",
        "mode": "vendor",
        "license": "Open Government Licence v3.0 (attribution: Crown copyright)",  # spelling-ok: the license's own name
        "urls": [
            "https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/",
            "https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/",
            "https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/clear-language/",
            "https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/right-tone/",
            "https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/clear-structure/",
            "https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/clear-titles/",
            "https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/style-guides/a-to-z-style-guide/",
            "https://www.gov.uk/guidance/style-guide/a-to-z-of-gov-uk-style",
        ],
    },
    "ste-inspired": {
        "name": "ASD-STE100 Simplified Technical English (inspired by)",
        "mode": "link",
        "license": ("Specification is free to download but copyright ASD and an EU "
                    "trademark, and the download is registration-gated. Distilled only."),
        "urls": [
            "https://www.asd-ste100.org/about_STE.html",
            "https://www.asd-ste100.org/request.html",
            "https://en.wikipedia.org/wiki/Simplified_Technical_English",
        ],
    },
    "minto": {
        "name": "Minto Pyramid Principle",
        "mode": "link",
        "license": "The Pyramid Principle, Barbara Minto. Copyrighted book. Distilled only.",
        "urls": [
            "https://www.barbaraminto.com/",
        ],
    },
    "assertion-evidence": {
        "name": "Assertion-Evidence slide design",
        "mode": "link",
        "license": "Free educational materials, Michael Alley / Penn State. Distilled only.",
        "urls": [
            "https://www.assertion-evidence.com/",
            "https://www.craftofscientificpresentations.com/",
        ],
    },
    "bluf": {
        "name": "BLUF, bottom line up front",
        "mode": "vendor",
        "license": "US Government work, public domain (USAF AFH 33-337, The Tongue and Quill)",
        # AFH 33-337 is the canonical source and every .mil host serves it only to
        # a real browser: static.e-publishing, media.defense.gov, airuniversity and
        # med.navy.mil all return 403 to an automated fetch. The principle is one
        # sentence long and these two sources state it, so the fetcher records the
        # block rather than pretending the handbook is unavailable.
        "urls": [
            "https://en.wikipedia.org/wiki/BLUF_(communication)",
            "https://www.archives.gov/open/plain-writing/10-principles.html",
            "https://static.e-publishing.af.mil/production/1/saf_cn/publication/afh33-337/afh33-337.pdf",
        ],
    },
    "diataxis": {
        "name": "Diataxis documentation framework",
        "mode": "vendor",
        "license": "CC BY-SA 4.0 (attribution: Daniele Procida), confirmed from LICENSE.rst",
        "urls": [
            "https://diataxis.fr/",
            "https://diataxis.fr/reference/",
            "https://raw.githubusercontent.com/evildmp/diataxis-documentation-framework/main/LICENSE.rst",
        ],
    },
    "imrad": {
        "name": "IMRaD technical report structure",
        "mode": "vendor",
        "license": "Scholarly convention, no single rights holder",
        "urls": [
            "https://en.wikipedia.org/wiki/IMRAD",
        ],
    },
    "news-brief": {
        "name": "News brief, Reuters Handbook of Journalism",
        "mode": "vendor",
        "license": "Published openly by Reuters. AP Stylebook is proprietary and is not used.",
        "urls": [
            "https://www.reutersagency.com/en/about/standards-values/",
            "https://en.wikipedia.org/wiki/Inverted_pyramid_(journalism)",
        ],
    },
    "house-creative": {
        "name": "firm house creative voice",
        "mode": "local",
        "license": "Ours",
        "urls": [],
        "local_source": ".claude/skills/slides/craft.md",
    },
}


def slug(url: str) -> str:
    s = re.sub(r"^https?://", "", url)
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", s).strip("-")
    return s[:120]


def text_of(body: bytes, url: str) -> str:
    """Rough text extraction, good enough to grep a rule out of a page.

    PDFs are stored but not extracted: pulling text out of a PDF needs a
    dependency and the raw file is the evidence either way.
    """
    if url.lower().endswith(".pdf") or body[:4] == b"%PDF":
        return ""
    s = body.decode("utf-8", "replace")
    s = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", "\n", s)
    s = re.sub(r"&nbsp;?", " ", s)
    s = re.sub(r"&amp;?", "&", s)
    s = re.sub(r"&lt;?", "<", s)
    s = re.sub(r"&gt;?", ">", s)
    s = re.sub(r"&#39;|&rsquo;|&lsquo;", "'", s)
    s = re.sub(r"&quot;|&rdquo;|&ldquo;", '"', s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n\s*\n\s*", "\n", s)
    return s.strip()


def get(url: str, timeout: int = 30) -> tuple:
    """(status, final_url, body). status is an int, or a string for a failure."""
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.geturl(), r.read()
    except urllib.error.HTTPError as e:
        return e.code, url, b""
    except Exception as e:  # DNS, TLS, timeout, redirect loop
        return type(e).__name__, url, b""


def fetch(sid: str) -> dict:
    src = SOURCES[sid]
    out = REFS / sid
    out.mkdir(parents=True, exist_ok=True)
    record = {"id": sid, "name": src["name"], "mode": src["mode"],
              "license": src["license"], "retrieved": date.today().isoformat(),
              "documents": []}

    if src["mode"] == "local":
        p = paths.KIT / src["local_source"]
        body = p.read_bytes()
        record["documents"].append({
            "url": src["local_source"], "status": "local", "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest(), "stored": None})
        (out / "fetch.json").write_text(json.dumps(record, indent=2) + "\n")
        return record

    for url in src["urls"]:
        status, final, body = get(url)
        doc = {"url": url, "status": status, "final_url": final,
               "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest() if body else None,
               "stored": None}
        if body and src["mode"] == "vendor":
            name = slug(final)
            ext = ".pdf" if (final.lower().endswith(".pdf") or body[:4] == b"%PDF") else ".html"
            (out / (name + ext)).write_bytes(body)
            doc["stored"] = name + ext
            txt = text_of(body, final)
            if txt:
                (out / (name + ".txt")).write_text(txt)
                doc["text"] = name + ".txt"
        elif body:
            # link mode: the fetch is proof the source is live and unchanged.
            # The bytes do not stay.
            doc["stored"] = None
            doc["note"] = "body discarded, mode=link"
        record["documents"].append(doc)

    (out / "fetch.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


def distilled(sid: str) -> dict:
    p = SPEC / f"{sid}.json"
    return json.loads(p.read_text()) if p.exists() else {}


def index() -> dict:
    p = paths.KIT / "spec" / "standards.json"
    return json.loads(p.read_text()) if p.exists() else {"standards": {}}


def all_ids() -> list:
    return list(SOURCES)


# ------------------------------------------------------------------ cli ----
def cmd_list(args):
    print(f"{'id':<26} {'mode':<7} {'rules':>5}  {'cached':>6}  license")
    for sid, src in SOURCES.items():
        d = distilled(sid)
        n = len(d.get("hard_rules", [])) + len(d.get("structural_rules", [])) + \
            len(d.get("soft_preferences", []))
        f = REFS / sid / "fetch.json"
        cached = "-"
        if f.exists():
            rec = json.loads(f.read_text())
            ok = sum(1 for x in rec["documents"] if x["status"] in (200, "local"))
            cached = f"{ok}/{len(rec['documents'])}"
        print(f"{sid:<26} {src['mode']:<7} {n:>5}  {cached:>6}  {src['license'][:52]}")


def cmd_fetch(args):
    ids = [args.id] if args.id else all_ids()
    for sid in ids:
        if sid not in SOURCES:
            print(f"unknown standard {sid!r}. known: {', '.join(all_ids())}")
            return 1
        rec = fetch(sid)
        ok = sum(1 for d in rec["documents"] if d["status"] in (200, "local"))
        print(f"{sid:<26} {ok}/{len(rec['documents'])} ok   mode={rec['mode']}")
        for d in rec["documents"]:
            if d["status"] not in (200, "local"):
                print(f"    {d['status']}  {d['url']}")
    return 0


def cmd_show(args):
    d = distilled(args.id)
    if not d:
        print(f"no distilled rules at spec/standards/{args.id}.json")
        return 1
    print(f"{d['name']}  [{d['id']}]")
    print(f"  optimizes : {', '.join(d.get('optimizes', []))}")
    print(f"  license   : {d['source']['license']}")
    print(f"  retrieved : {d['source'].get('retrieved', '-')}")
    print(f"\n  {d['voice_card']}\n")
    for bucket in ("hard_rules", "structural_rules", "soft_preferences"):
        rules = d.get(bucket, [])
        if not rules:
            continue
        print(f"  {bucket.replace('_', ' ')}:")
        for r in rules:
            by = f"  [{r['enforced_by']}]" if r.get("enforced_by") else "  [judgment]"
            print(f"    {r['id']:<8} {r['rule']:<44}{by}")
        print()
    if d.get("exceptions"):
        print(f"  exceptions: {', '.join(d['exceptions'])}")
    return 0


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="slides standards",
                                 description="the writing-standards library")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="every standard, its mode, rule count and cache state"
                   ).set_defaults(fn=cmd_list)
    p = sub.add_parser("fetch", help="download or refresh the source material")
    p.add_argument("id", nargs="?")
    p.set_defaults(fn=cmd_fetch)
    p = sub.add_parser("show", help="the voice card and rule table for one standard")
    p.add_argument("id")
    p.set_defaults(fn=cmd_show)
    args = ap.parse_args(argv)
    return args.fn(args) or 0


if __name__ == "__main__":
    sys.exit(main())
