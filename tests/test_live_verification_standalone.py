import sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent.editorial.live_verification import verify_live

class LiveTests(unittest.TestCase):
 def setUp(self):
  self.body='A verified article with enough useful detail to explain the change and help readers make a practical implementation decision safely.'
  self.h='a'*64; self.u='https://www.buildwithabdallah.com/tutorials/test'
  self.html=f'<html><head><meta name="smkit-content-hash" content="{self.h}"><link rel="canonical" href="{self.u}"></head><body><h1>Test title</h1><article>{self.body}</article></body></html>'
  self.public=patch('agent.editorial.live_verification.socket.getaddrinfo',return_value=[(2,1,6,'',('93.184.216.34',443))])
 def check(self,html=None,status=200):
  with self.public: return verify_live(self.u,'Test title',self.h,fetcher=lambda u:(status,{'Content-Type':'text/html'},self.html if html is None else html),renderer=lambda u:{'html':self.html if html is None else html,'article_text':self.body,'article_visible':True},expected_body=self.body)
 def test_pass(self): self.assertEqual(self.check()['status'],'LIVE_VERIFIED')
 def test_hash(self): self.assertIn('LIVE_REVISION_MISMATCH',self.check(self.html.replace(self.h,'b'*64))['reason_codes'])
 def test_h1(self): self.assertIn('LIVE_H1_COUNT_INVALID',self.check(self.html+'<h1>Again</h1>')['reason_codes'])
 def test_title(self): self.assertIn('LIVE_TITLE_MISMATCH',self.check(self.html.replace('Test title','Wrong'))['reason_codes'])
 def test_canonical(self): self.assertIn('LIVE_CANONICAL_MISMATCH',self.check(self.html.replace(self.u,self.u+'-wrong'))['reason_codes'])
 def test_noindex(self): self.assertIn('LIVE_NOINDEX',self.check(self.html.replace('</head>','<meta name="robots" content="noindex"></head>'))['reason_codes'])
 def test_404(self): self.assertIn('LIVE_HTTP_404',self.check(status=404)['reason_codes'])
 def test_never_publish(self): self.assertFalse(self.check()['publication_allowed'])
 def test_rendered_dom_is_checked(self):
  with self.public:
   result=verify_live(self.u,'Test title',self.h,fetcher=lambda u:(200,{'Content-Type':'text/html'},self.html),renderer=lambda u:self.html.replace('<h1>Test title</h1>','<h1>Wrong after JavaScript</h1>'))
  self.assertIn('LIVE_TITLE_MISMATCH',result['reason_codes'])
  self.assertTrue(result['browser_rendered'])
 def test_browser_failure_holds(self):
  with self.public:
   result=verify_live(self.u,'Test title',self.h,fetcher=lambda u:(200,{'Content-Type':'text/html'},self.html),renderer=lambda u:(_ for _ in ()).throw(ValueError('LIVE_BROWSER_RENDER_FAILED')))
  self.assertIn('LIVE_BROWSER_RENDER_FAILED',result['reason_codes'])
 def test_broken_article_link_holds_distribution(self):
  html=self.html.replace('</article>','<a href="https://docs.python.org/broken">source</a></article>')
  with self.public:
   result=verify_live(self.u,'Test title',self.h,fetcher=lambda u:(200,{'Content-Type':'text/html'},html),link_checker=lambda u:False)
  self.assertIn('LIVE_OUTBOUND_LINK_BROKEN',result['reason_codes'])
  self.assertEqual(['https://docs.python.org/broken'],result['broken_outbound_links'])

if __name__=='__main__': unittest.main()
