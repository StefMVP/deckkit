import json
import tempfile
import unittest
from pathlib import Path
import compose
import storyline

class ComposeTests(unittest.TestCase):
 def test_custom_authoring_preserves_all_files(self):
  for mode in ['custom','unknown']:
   with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    (root/'deck.json').write_text(json.dumps({'production':{'plan':'missing.json','authoring':mode}}))
    for name in ['deck.html','storyboard.html','storyline.md','slides.css']:
     (root/name).write_text('bespoke '+name)
    before={p.name:p.read_bytes() for p in root.iterdir()}
    with self.assertRaisesRegex(ValueError,'No files were changed'):compose.compose(root)
    self.assertEqual(before,{p.name:p.read_bytes() for p in root.iterdir()})
 def test_escaping_and_shared_titles(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'deck.json').write_text(json.dumps({'production':{'plan':'production.json'}}))
   title='A < B & customers win'
   plan=dict(title='Example',preset='conference',logo='img/logo.svg',audience_question='What happens?',slides=[dict(name='01-claim',title=title,role='cover',layout='hero',question='Why?',visual_job='Explain',content={'body':'Use <literal> language'},notes='Say "hello"')])
   (root/'production.json').write_text(json.dumps(plan));compose.compose(root)
   html=(root/'deck.html').read_text();self.assertIn('A &lt; B &amp; customers win',html);self.assertIn('data-notes="Say &quot;hello&quot;"',html);self.assertIn(title,(root/'storyline.md').read_text());self.assertIn('A &lt; B &amp; customers win',(root/'storyboard.html').read_text())
   entries=storyline.parse((root/'storyline.md').read_text())
   self.assertEqual([(x.name,x.role,x.title) for x in entries],[('01-claim','cover',title)])
   (root/'slides.css').write_text('/* owned by deck */');compose.compose(root);self.assertEqual((root/'slides.css').read_text(),'/* owned by deck */')
 def test_logo_accessibility_uses_deck_metadata(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   (root/'deck.json').write_text(json.dumps({'production':{'plan':'production.json','authoring':'templates'}}))
   plan=dict(title='Example',preset='customer',logo='img/logo.svg',logo_alt='Acme & Co',audience_question='Why?',slides=[dict(name='01-cover',title='A useful claim',role='cover',layout='hero',question='Why?',visual_job='Orient',content={})])
   for expected in ['Acme &amp; Co','Brand logo']:
    (root/'production.json').write_text(json.dumps(plan));compose.compose(root)
    self.assertIn('alt="'+expected+'"',(root/'deck.html').read_text())
    plan.pop('logo_alt',None)
 def test_comparison_zero_baseline_geometry(self):
  result=compose.exhibit(dict(layout='comparison',content=dict(before='25.0',after='20.0',before_label='Before',after_label='After',unit='min',delta='-5.0',delta_label='minutes',window='Defined period')))
  self.assertIn('width:100.000%',result);self.assertIn('width:80.000%',result)
 def test_negative_measurement_rejected(self):
  with self.assertRaises(ValueError):compose.exhibit(dict(layout='comparison',content=dict(before=-1,after=5)))
 def test_invented_delta_rejected(self):
  with self.assertRaises(ValueError):compose.exhibit(dict(layout='comparison',content=dict(before='25.0',after='20.0',delta='-8')))
 def test_nonfinite_measurement_rejected(self):
  with self.assertRaises(ValueError):compose.exhibit(dict(layout='comparison',content=dict(before='nan',after='20.0')))
if __name__=='__main__':unittest.main()
