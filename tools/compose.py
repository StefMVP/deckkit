"""Compose explicit slide plans using semantic templates. No copy generation.

python3 tools/compose.py /path/to/deck
The production JSON is the authoring source; rendered HTML, ghost deck and
storyboard are regenerated together. Deck-owned CSS and fonts remain editable.
"""
import html
import json
import math
from decimal import Decimal
from pathlib import Path
import shutil
import sys

KIT=Path(__file__).resolve().parents[1]
TEMPLATES={'hero','split','journey','comparison','products','quote','ask','case'}
def e(s): return html.escape(str(s), quote=True)
def para(s,cls=''): return f'<p class="{cls}">{e(s)}</p>' if s else ''
def exhibit(s):
    layout=s['layout']; c=s.get('content',{})
    if layout in {'hero','ask'}:
        return para(c.get('body'))+(f'<div class="cta">{e(c["cta"])}</div>' if c.get('cta') else '')
    if layout=='split':
        handoff = '<div class="handoff">'+'<span aria-hidden="true">→</span>'.join(f'<span>{e(label)}</span>' for label in c.get('handoff',[]))+'</div>' if c.get('handoff') else ''
        return '<div class="split"><div>'+para(c.get('body'))+'</div>'+f'<img class="scene" src="{e(c["image"])}" alt="{e(c.get("alt","Illustrative scene"))}"></div>'+handoff
    if layout=='journey':
        return '<div class="flow">'+''.join(f'<div class="step"><span class="number">0{i+1}</span><strong>{e(x["title"])}</strong>{para(x.get("body"))}</div>' for i,x in enumerate(c['steps']))+'</div>'
    if layout=='comparison':
        values=[float(c['before']),float(c['after'])]
        if not all(math.isfinite(v) for v in values): raise ValueError('comparison values must be finite')
        maximum=max(values)
        if maximum<=0 or min(float(c['before']),float(c['after']))<0: raise ValueError('comparison requires nonnegative values and positive maximum')
        declared=Decimal(str(c['delta']).replace('−','-'))
        difference=Decimal(str(c['after']))-Decimal(str(c['before']))
        if not declared.is_finite() or difference.quantize(declared)!=declared:
            raise ValueError('comparison delta disagrees with before/after values')
        bars=''.join(f'<div class="bar-row"><div class="label"><span>{e(label)}</span><span>{e(value)} {e(c["unit"])}</span></div><div class="bar {style}" style="width:{float(value)/maximum*100:.3f}%"></div></div>' for label,value,style in [(c['before_label'],c['before'],''),(c['after_label'],c['after'],'after')])
        return '<div class="comparison"><div class="bars">'+bars+'</div><div><div class="delta">'+e(c['delta'])+'</div><div class="delta-label">'+e(c['delta_label'])+'</div></div></div>'+para(c['window'],'window')+para(c.get('context'),'context')
    if layout=='products': return '<div class="products">'+''.join(f'<div class="product"><h2>{e(x["title"])}</h2>{para(x["body"])}</div>' for x in c['products'])+'</div>'
    if layout=='quote':return f'<blockquote class="quote-text">“{e(c["quote"])}”</blockquote><div class="byline">{e(c["byline"])}</div>'+para(c.get('body'))
    if layout=='case':return '<div class="casegrid">'+''.join(f'<div class="metric"><h2>{e(x["title"])}</h2><div class="pair">{e(x["pair"])}</div>{para(x["body"])}</div>' for x in c['metrics'])+'</div>'+para(c['window'],'window')+para(c.get('note'),'case-note')+(f'<div class="cta">{e(c["cta"])}</div>' if c.get('cta') else '')
    raise ValueError(f'unknown layout: {layout}')

def compose(root):
    root=Path(root); cfg=json.loads((root/'deck.json').read_text())
    authoring=cfg['production'].get('authoring','templates')
    if authoring == 'custom':
        raise ValueError('custom authoring: edit deck.html directly; audit/check retain production evidence checks. No files were changed.')
    if authoring != 'templates':
        raise ValueError('production.authoring must be templates or custom. No files were changed.')
    plan=json.loads((root/cfg['production']['plan']).read_text())
    for s in plan['slides']:
        if s['layout'] not in TEMPLATES: raise ValueError(f'unknown layout: {s["layout"]}')
    if not (root/'slides.css').exists(): shutil.copy(KIT/'system/production/slides.css',root/'slides.css')
    pages=[];ghost=[];boards=[]
    for i,s in enumerate(plan['slides'],1):
        c=s.get('content',{});layout=s['layout'];notes=s.get('notes','');live=' live' if plan['preset']=='conference' else ''
        title=e(s['title'])
        if s.get('title_break_after'):
            prefix=s['title_break_after']
            if not s['title'].startswith(prefix+' '): raise ValueError('title break must be a complete prefix')
            title=e(prefix)+'<br>'+e(s['title'][len(prefix)+1:])
        art=''
        if layout in {'hero','ask'} and c.get('image'):
            art=f'<img class="{"mascot" if layout=="ask" else "hero-art"}" src="{e(c["image"])}" alt="{e(c.get("alt","Illustrative scene"))}">'
        pages.append(f'<section class="slide layout-{layout}{live}" data-name="{e(s["name"])}" data-page="{i}" data-section="{e(s.get("section",""))}" data-role="{e(s["role"])}" data-notes="{e(notes)}"><img class="brand" src="{e(plan["logo"])}" alt="{e(plan.get("logo_alt", "Brand logo"))}"><div class="kicker">{e(s.get("section",""))}</div><div class="pageno">{i:02}</div>{art}<div class="body"><h1>{title}</h1>{exhibit(s)}</div><div class="source">{e(s.get("source_note",""))}</div></section>')
        ghost.append(f'- {s["name"]} | {s["role"]} | {s["title"]}')
        boards.append(f'<section class="page" data-slide="{e(s["name"])}"><h3>{e(s["name"])}</h3><div class="grid"><div class="sk"><div class="skh">{e(s["title"])}</div><div class="panel">{e(s["layout"])}: {e(s["visual_job"])}</div></div><dl class="copy"><dt>Headline</dt><dd class="said">{e(s["title"])}</dd><dt>Audience question</dt><dd>{e(s["question"])}</dd><dt>Proof</dt><dd class="said">{e(s.get("source_note",""))}</dd><dt>Speaker</dt><dd>{e(notes)}</dd></dl></div></section>')
    (root/'storyline.md').write_text('\n'.join(ghost)+'\n')
    # Plan artifacts are written before the slide artifact.
    template=(KIT/'skills/storyboard/template.html').read_text();css=template.split('<style>',1)[1].split('</style>',1)[0]
    rows=''.join(f'<tr data-slide="{e(s["name"])}"><td>{e(s["name"])}</td><td>{e(s["role"])}</td><td class="ti">{e(s["title"])}</td></tr>' for s in plan['slides'])
    (root/'storyboard.html').write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><title>{e(plan["title"])} storyboard</title><style>{css}</style><body><div class="wrap"><h1>{e(plan["title"])}</h1><p class="meta">{e(plan["preset"])} · {e(plan["audience_question"])}</p><section id="ghost"><h2>Ghost deck</h2><table>{rows}</table></section><section id="slides"><h2>Slides</h2>'+''.join(boards)+'</section></div></body></html>')
    (root/'deck.html').write_text(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{e(plan["title"])}</title><link rel="stylesheet" href="fonts.css"><link rel="stylesheet" href="slides.css"></head><body><div class="deck">'+''.join(pages)+'</div></body></html>')
    print(f'composed {len(pages)} slides, storyline and storyboard: {root}')
if __name__=='__main__': compose(sys.argv[1])
