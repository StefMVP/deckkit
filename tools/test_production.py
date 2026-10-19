import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock
import cssaudit
import production
import slides

class ProductionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.html = self.root/'deck.html'
        self.html.write_text('<section class="slide" data-name="01-proof" data-page="1" data-notes="Explain the comparison"><h1>Waits fell from 18.0 to 9.0 minutes</h1><p>Jan–Mar 2024 versus Apr–Jun 2024; 20 and 30 reviewed days.</p></section>')
        self.deck=slides.Deck(self.html)
        (self.root/'evidence.md').write_text('Evidence snapshot')
        self.plan=dict(version=1,preset='customer',audience_question='Why wait?',visual_thesis='A paired comparison',cta='Book a demo',sources={'proof':dict(path='evidence.md',origin='approved source',sha256=hashlib.sha256(b'Evidence snapshot').hexdigest())},assets={},slides=[dict(name='01-proof',title='Waits fell from 18.0 to 9.0 minutes',question='What happened?',visual_job='Compare the periods',layout='paired-bars',claims=[dict(kind='metric',source='proof',anchor='Waits fell',baseline='18.0',result='9.0',window='Jan–Mar 2024 versus Apr–Jun 2024',sample='20 and 30 reviewed days')],assets=[])])
        self.write()
    def write(self):
        (self.root/'deck.json').write_text(json.dumps(dict(contract=dict(mode='read_alone'),production=dict(plan='production.json'))))
        (self.root/'production.json').write_text(json.dumps(self.plan))
    def errors(self):
        self.write(); return '\n'.join(f[2] for f in production.check(self.deck))
    def test_valid(self): self.assertEqual(self.errors(),'')
    def test_legacy(self):
        (self.root/'deck.json').write_text('{}'); self.assertEqual(production.check(self.deck),[])
    def test_custom_authoring_keeps_evidence_checks(self):
        cfg=json.loads((self.root/'deck.json').read_text());cfg['production']['authoring']='custom'
        (self.root/'deck.json').write_text(json.dumps(cfg))
        self.assertEqual(production.check(self.deck),[])
        (self.root/'evidence.md').write_text('changed')
        self.assertTrue(any('bytes changed' in msg for _,_,msg in production.check(self.deck)))
    def test_repeated_planning_is_advisory(self):
        import copy
        raw=self.html.read_text();pages=[];spec=self.plan['slides'][0]
        self.plan['slides']=[]
        for i in range(3):
            name=f'{i+1:02}-proof';pages.append(raw.replace('01-proof',name))
            page=copy.deepcopy(spec);page['name']=name;self.plan['slides'].append(page)
        self.html.write_text(''.join(pages));self.write()
        findings=production.check(self.deck)
        self.assertEqual(2,len([f for f in findings if f[0:2]==('WARN','planning')]))
        self.assertFalse(any(sev=='HIGH' for sev,_,_ in findings))
        for i,page in enumerate(self.plan['slides']):
            page['question']=f'What happened in period {i}?';page['visual_job']=f'Compare period {i}'
        self.write();self.assertFalse(any(kind=='planning' for _,kind,_ in production.check(self.deck)))
    def test_unknown_authoring_rejected(self):
        cfg=json.loads((self.root/'deck.json').read_text());cfg['production']['authoring']='typo'
        (self.root/'deck.json').write_text(json.dumps(cfg))
        self.assertTrue(any('production.authoring' in msg for _,_,msg in production.check(self.deck)))
    def test_density_advisory_preserves_evidence_checks(self):
        self.html.write_text(self.html.read_text().replace('</section>','<p>'+('Additional context. '*100)+'</p></section>'))
        findings=production.check(self.deck)
        self.assertTrue(any(sev=='WARN' and kind=='density' for sev,kind,_ in findings))
        self.assertFalse(any(sev=='HIGH' for sev,_,_ in findings))
        (self.root/'evidence.md').write_text('changed')
        self.assertTrue(any(sev=='HIGH' and 'bytes changed' in msg for sev,_,msg in production.check(self.deck)))
    def test_title_drift(self):
        self.plan['slides'][0]['title']='Wrong';self.assertIn('title drift',self.errors())
    def test_missing_window(self):
        self.plan['slides'][0]['claims'][0]['window']='unknown';self.assertIn('visible window',self.errors())
    def test_missing_sample(self):
        del self.plan['slides'][0]['claims'][0]['sample'];self.assertIn('visible sample',self.errors())
    def test_source_changed(self):
        (self.root/'evidence.md').write_text('revised');self.assertIn('bytes changed',self.errors())
    def test_invalid_shape(self):
        self.plan['slides']=None;self.assertIn('list of objects',self.errors())
    def test_wrong_mode(self):
        self.plan['preset']='conference';self.assertIn('mode disagrees',self.errors())
    def test_missing_notes(self):
        self.plan['preset']='conference';self.html.write_text(self.html.read_text().replace('data-notes="Explain the comparison"',''));self.assertIn('speaker notes',self.errors())
    def test_illustration_disclosure(self):
        self.plan['assets']['scene']=dict(self.plan['sources']['proof'],kind='illustration')
        self.plan['slides'][0]['assets']=['scene'];self.assertIn('label the illustration',self.errors())
    def test_product_approval(self):
        self.plan['assets']['ui']=dict(self.plan['sources']['proof'],kind='product');self.assertIn('needs approval',self.errors())
    def test_source_escape(self):
        self.plan['sources']['proof']['path']='../missing';self.assertIn('nonportable',self.errors())
    def test_duplicate_slide(self):
        self.plan['slides']*=2;self.assertIn('slide order',self.errors())
    def test_dependencies_recursive_and_missing(self):
        self.html.write_text('<link href="styles.css"><img src="img/a.png?v=2"><img src="https://example.com/x.png">')
        (self.root/'styles.css').write_text('@import url("more.css"); .x{background:url(img/b.png)}')
        (self.root/'more.css').write_text('@font-face{src:url(font.woff2)}')
        found=production.dependencies(self.html)
        self.assertIn(self.root/'font.woff2',found);self.assertIn(self.root/'img/a.png',found)
        self.assertEqual(len(found),6)
        before=production.stamps(self.html)
        (self.root/'img').mkdir();(self.root/'img/a.png').write_bytes(b'new')
        self.assertNotEqual(before,production.stamps(self.html))
        (self.root/'styles.css').unlink();self.assertNotEqual(production.stamps(self.html),before)
    def test_short_case_study_requires_reason(self):
        cfg={'contract':{'family':'case-study','mode':'read_alone','length_exception':{'why':'Single-page marketing case study'}}}
        (self.root/'deck.json').write_text(json.dumps(cfg))
        findings=cssaudit.audit_deck(self.deck)
        self.assertTrue(any(sev=='INFO' and kind=='length' and 'declared exception' in msg for sev,kind,msg in findings))
        del cfg['contract']['length_exception'];(self.root/'deck.json').write_text(json.dumps(cfg))
        self.assertTrue(any(sev=='WARN' and kind=='length' for sev,kind,msg in cssaudit.audit_deck(self.deck)))
    def test_undeclared_image_rejected(self):
        self.html.write_text(self.html.read_text().replace('</section>','<img src="fake-screen.png"></section>'))
        self.assertIn('no declared asset provenance',self.errors())
    def test_build_does_not_export_on_failure(self):
        args=argparse.Namespace(deck='test',only=['01-proof'],verbose=False,scale=1)
        with patch('slides.resolve_deck',return_value=self.deck),patch('slides.Session'),patch('slides.render_deck'),patch('slides.cmd_check',return_value=1) as check,patch('slides.pdf_deck') as pdf,patch('slides.pptx_warn'):
            self.assertEqual(slides.cmd_build(args),1);pdf.assert_not_called();self.assertEqual(check.call_args.args[0].only,[])

if __name__=='__main__': unittest.main()
