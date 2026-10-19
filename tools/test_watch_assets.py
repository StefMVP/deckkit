"""Integration regression: an image-only edit must update a running watch render.
Run directly; needs Deckkit's normal Chromium dependencies.
"""
import hashlib,json,os,signal,subprocess,sys,tempfile,time
from pathlib import Path
KIT=Path(__file__).resolve().parents[1]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
with tempfile.TemporaryDirectory(prefix='deckkit-watch-') as temp:
 root=Path(temp);deck=root/'watch-fixture';deck.mkdir();img=deck/'visual.svg'
 def artwork(color):return f'<svg xmlns="http://www.w3.org/2000/svg" width="200" height="200"><rect width="200" height="200" fill="{color}"/></svg>'
 img.write_text(artwork('#112233'))
 (deck/'deck.html').write_text('<html><style>.slide{width:1280px;height:720px;background:white}img{width:200px;height:200px}</style><section class="slide" data-name="01-image"><h1>Asset update fixture</h1><img src="visual.svg"></section></html>')
 env={**os.environ,'SLIDES_DECKS':str(root),'SLIDES_DECK':'watch-fixture','PYTHONUNBUFFERED':'1'}
 log=root/'watch.log';started=time.monotonic()
 with log.open('w') as output:
  process=subprocess.Popen([str(KIT/'slides'),'watch','watch-fixture','--scale','1'],env=env,stdout=output,stderr=subprocess.STDOUT)
  try:
   png=deck/'renders/01-image.png';deadline=time.monotonic()+20
   while not png.exists() and time.monotonic()<deadline and process.poll() is None:time.sleep(.1)
   assert png.exists(),log.read_text()
   time.sleep(.3);before=digest(png);modified=time.monotonic();img.write_text(artwork('#ff6715'))
   deadline=time.monotonic()+12
   while digest(png)==before and time.monotonic()<deadline and process.poll() is None:time.sleep(.1)
   after=digest(png);assert before!=after,'image-only edit was not rendered\n'+log.read_text()
   result=dict(test='watch image-only edit',passed=True,update_seconds=round(time.monotonic()-modified,3),total_seconds=round(time.monotonic()-started,3),before_sha256=before,after_sha256=after)
  finally:
   process.send_signal(signal.SIGINT)
   try:process.wait(timeout=8)
   except subprocess.TimeoutExpired:process.kill();process.wait()
 print(json.dumps(result,indent=2));print(log.read_text())
