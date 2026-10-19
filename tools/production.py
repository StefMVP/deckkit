"""Opt-in production plans and local render dependency tracking.

Plans keep factual evidence distinct from illustrations. Checks verify provenance
and exact copy anchors, not whether a source is true or an image is persuasive.
"""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urlsplit
import deckparse

PRESETS = Path(__file__).resolve().parents[1] / 'spec' / 'production-presets.json'


def dependencies(html):
    """Local HTML/CSS dependencies, including missing files and nested CSS URLs."""
    html = Path(html).resolve()
    found, pending = {html}, [html]
    while pending:
        p = pending.pop()
        if not p.is_file() or p.suffix.lower() not in {'.html', '.css'}:
            continue
        raw = p.read_text(errors='replace')
        refs = re.findall(r'''(?:src|href)\s*=\s*["']([^"']+)["']|url\(\s*["']?([^\s)'";]+)''', raw, re.I)
        for pair in refs:
            ref = next(v for v in pair if v)
            parsed = urlsplit(ref)
            if parsed.scheme or parsed.netloc or not parsed.path:
                continue
            target = (p.parent / unquote(parsed.path)).resolve()
            if target not in found:
                found.add(target)
                pending.append(target)
    return found


def stamps(html):
    result = {}
    for p in dependencies(html):
        try:
            s = p.stat(); result[p] = (s.st_mtime_ns, s.st_size)
        except FileNotFoundError:
            result[p] = None
    return result


def check(deck):
    config = deck.config
    opt = config.get('production')
    if opt is None:
        return []
    out = []
    def fail(msg): out.append(('HIGH', 'production', msg))
    if not isinstance(opt, dict) or not isinstance(opt.get('plan'), str):
        fail('production.plan must name a local JSON file'); return out
    if opt.get('authoring', 'templates') not in ('templates', 'custom'):
        fail('production.authoring must be templates or custom')
    path = (deck.dir / opt['plan']).resolve()
    if not path.is_relative_to(deck.dir.resolve()):
        fail('production.plan must stay inside the deck'); return out
    try:
        plan = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        fail(f'cannot read production plan: {exc}'); return out
    if not isinstance(plan, dict) or plan.get('version') != 1:
        fail('production plan must be a version 1 object'); return out
    presets = json.loads(PRESETS.read_text())
    preset_id = plan.get('preset')
    preset = presets.get(preset_id) if isinstance(preset_id, str) else None
    if preset is None:
        fail('unknown production preset'); return out
    if config.get('contract', {}).get('mode') != preset['mode']:
        fail('contract mode disagrees with production preset')
    for field in ('audience_question', 'visual_thesis', 'cta'):
        if not isinstance(plan.get(field), str) or not plan[field].strip():
            fail(f'missing {field}')
    slides = deckparse.slides(deck)
    by_name = {s.name:s for s in slides}
    planned = plan.get('slides')
    if not isinstance(planned, list) or not all(isinstance(x,dict) for x in planned):
        fail('slides must be a list of objects'); return out
    if not all(isinstance(x.get('name'),str) for x in planned):
        fail('each slide needs a string name'); return out
    # Advisory only: repetition is observable; quality still requires judgment.
    for field in ('question', 'visual_job'):
        counts = Counter(' '.join(x[field].split()).casefold() for x in planned
                         if isinstance(x.get(field), str) and x[field].strip())
        for value, count in counts.items():
            if count >= 3:
                out.append(('WARN', 'planning',
                            f'{field} repeats on {count} slides: {value[:100]}. '
                            'Review whether each slide has a specific communication job.'))
    names = [x.get('name') for x in planned]
    if names != [s.name for s in slides]:
        fail('plan and deck slide order differ (or duplicate/missing slide)')
    sources = plan.get('sources', {})
    assets = plan.get('assets', {})
    if not isinstance(sources, dict) or not isinstance(assets, dict):
        fail('sources and assets must be objects'); return out
    for kind, records in [('source',sources), ('asset',assets)]:
        for key, rec in records.items():
            if not isinstance(rec,dict): fail(f'{kind} {key}: expected object'); continue
            rel = rec.get('path')
            if not isinstance(rel,str): fail(f'{kind} {key}: missing path'); continue
            p = (deck.dir / rel).resolve()
            if not p.is_relative_to(deck.dir.resolve()) or not p.is_file():
                fail(f'{kind} {key}: missing or nonportable file'); continue
            if rec.get('sha256') != hashlib.sha256(p.read_bytes()).hexdigest():
                fail(f'{kind} {key}: source bytes changed; review and refresh hash')
            if not rec.get('origin'):
                fail(f'{kind} {key}: missing origin')
            if kind == 'asset' and rec.get('kind') not in {'brand','product','illustration'}:
                fail(f'asset {key}: invalid kind')
            if kind == 'asset' and rec.get('kind') == 'product':
                if rec.get('approval') != 'approved' or rec.get('pii') != 'none' or not rec.get('captured_at'):
                    fail(f'asset {key}: product evidence needs approval, PII and capture date')
    for spec in planned:
        s = by_name.get(spec.get('name'))
        if s is None: continue
        if spec.get('title') != s.headline:
            fail(f'{s.name}: title drift from plan')
        for field in ('question','visual_job','layout'):
            if not isinstance(spec.get(field),str) or not spec[field].strip():
                fail(f'{s.name}: missing {field}')
        # Notes live in data-notes and are exported to native PowerPoint notes.
        if preset['notes_required'] and not s.attrs.get('data-notes','').strip():
            fail(f'{s.name}: live presentation needs speaker notes')
        if len(s.text.split()) > preset['max_visible_words']:
            out.append(('WARN', 'density', f'{s.name}: exceeds the {preset["max_visible_words"]}-word guidance for {plan["preset"]}; review legibility without chopping sentences or removing evidence.'))
        claims = spec.get('claims', [])
        used = spec.get('assets', [])
        if not isinstance(claims,list) or not all(isinstance(c,dict) for c in claims) or not isinstance(used,list) or not all(isinstance(a,str) for a in used):
            fail(f'{s.name}: invalid claims/assets list'); continue
        registered = {assets[a].get('path') for a in used if isinstance(assets.get(a),dict)}
        for ref in re.findall(r"<img\b[^>]*\bsrc=[\"']([^\"']+)", s.raw, re.I):
            if ref not in registered:
                fail(f'{s.name}: image {ref} has no declared asset provenance')
        for aid in used:
            asset = assets.get(aid)
            if not isinstance(asset,dict): fail(f'{s.name}: unknown asset {aid}'); continue
            if asset.get('path') not in s.raw:
                fail(f'{s.name}: asset {aid} is planned but absent from slide')
            if asset.get('kind') == 'illustration' and 'illustrat' not in s.text.lower():
                fail(f'{s.name}: label the illustration visibly')
        for claim in claims:
            source_id = claim.get('source')
            source = sources.get(source_id) if isinstance(source_id,str) else None
            if not isinstance(source,dict): fail(f'{s.name}: unknown claim source'); continue
            anchor = claim.get('anchor')
            if not isinstance(anchor,str) or not anchor or anchor not in s.text:
                fail(f'{s.name}: claim anchor missing from visible text')
            if claim.get('kind') == 'metric':
                for field in ('baseline','result','window','sample'):
                    value = claim.get(field)
                    if not isinstance(value,str) or not value or value not in s.text:
                        fail(f'{s.name}: metric needs visible {field}')
            elif claim.get('kind') not in {'positioning','capability','quote'}:
                fail(f'{s.name}: invalid claim kind')
    return out
