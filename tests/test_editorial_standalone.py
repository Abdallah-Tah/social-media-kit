import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent.editorial.editorial_gate import evaluate_editorial
from agent.editorial.verification import content_hash

class EditorialTests(unittest.TestCase):
    def setUp(self):
        self.record={'content_type':'tip','sources':[{'url':'https://react.dev/blog/2022/03/29/react-v18'}]}
        self.body='## Summary\n\n'+('Consider checking the source before planning a migration. '*10)+'\n\n## What to do\n\nRead the [React release announcement](https://react.dev/blog/2022/03/29/react-v18).'
        self.body += '\n\n## Decision checklist\n\n- If your app hydrates server-rendered HTML, reproduce a mismatched timestamp in staging and record whether hydration reports a mismatch before approving the upgrade.\n- If your app is client-rendered only, prioritize testing your transition-driven search interaction instead; record whether input stays responsive while the result list updates.'
        self.record['reader_value']={'gain_type':'decide','takeaway':'Choose a migration test based on whether your application uses server rendered hydration or client rendering.', 'beyond_announcement':'This checklist maps two application architectures to different reproducible review tasks rather than restating release features.', 'section_heading':'Decision checklist'}
    def check(self,body):
        self.record['reader_value']['revision_hash']=content_hash('Release planning',body)
        return evaluate_editorial(self.record,'Release planning',body)
    def test_generic_summary_held(self):
        del self.record['reader_value']
        result=evaluate_editorial(self.record,'Release planning',self.body)
        self.assertEqual(result['status'],'HELD')
        self.assertIn('READER_GAIN_TYPE_REQUIRED',result['reason_codes'])
    def test_missing_artifact_held(self):
        self.assertIn('READER_VALUE_ARTIFACT_REQUIRED',self.check(self.body.replace('- If','If'))['reason_codes'])
    def test_stale_reader_value_held(self):
        self.check(self.body)
        self.assertIn('READER_VALUE_REVISION_MISMATCH',evaluate_editorial(self.record,'Release planning',self.body+' Changed.')['reason_codes'])
    def test_good(self): self.assertEqual(self.check(self.body)['status'],'EDITORIAL_CHECKS_PASSED')
    def test_h1(self): self.assertIn('BODY_H1_DUPLICATES_PAGE_TITLE',self.check('# Heading\n'+self.body)['reason_codes'])
    def test_placeholder(self): self.assertIn('PLACEHOLDER_CONTENT',self.check(self.body+' TODO')['reason_codes'])
    def test_recency(self): self.assertIn('RECENCY_LANGUAGE_REQUIRES_NEWS_REVIEW',self.check(self.body+' Latest release.')['reason_codes'])
    def test_superlative(self): self.assertIn('SUPERLATIVE_REQUIRES_EDITOR',self.check(self.body+' The fastest.')['reason_codes'])
    def test_source(self): self.assertIn('DESCRIPTIVE_SOURCE_LINK_REQUIRED',self.check(self.body.replace('React release announcement','source'))['reason_codes'])
    def test_summary(self): self.assertIn('SUMMARY_REQUIRED',self.check(self.body.replace('## Summary','## Intro'))['reason_codes'])
    def test_fence(self): self.assertIn('BROKEN_OR_UNSUPPORTED_FENCE',self.check(self.body+'\n```python\nprint(1)')['reason_codes'])
    def test_code_excluded(self): self.assertEqual(self.check(self.body)['prose_words'],self.check(self.body+'\n```python\nprint(1)\n```')['prose_words'])
    def test_no_publish(self): self.assertFalse(self.check(self.body)['publication_allowed'])

if __name__=='__main__': unittest.main()
