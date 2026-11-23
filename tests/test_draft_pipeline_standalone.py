import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent.editorial.draft_pipeline import code_plan, run

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.body='```python\nprint(42)\n```'
        self.record={'content_type':'tutorial','code_examples':[{'code_sha256':hashlib.sha256(b'print(42)\n').hexdigest(),'expected_stdout':'42\n'}]}
    def test_exact_code(self):
        self.assertEqual(code_plan(self.body,self.record),[('print(42)\n','42\n')])
    def test_changed_code(self):
        with self.assertRaisesRegex(ValueError,'CODE_REVISION_MISMATCH'):
            code_plan(self.body.replace('42','43'),self.record)
    def test_uncovered_code(self):
        with self.assertRaisesRegex(ValueError,'CODE_COVERAGE_INCOMPLETE'):
            code_plan(self.body+'\n'+self.body,self.record)
    def test_unsupported_language(self):
        with self.assertRaisesRegex(ValueError,'CODE_LANGUAGE_UNSUPPORTED'):
            code_plan(self.body.replace('python','bash'),self.record)
    def test_missing_fence(self):
        with self.assertRaisesRegex(ValueError,'CODE_FENCE_UNSUPPORTED'):
            code_plan(self.body[:-3],self.record)
    def test_tutorial_missing_code(self):
        with self.assertRaisesRegex(ValueError,'TUTORIAL_RUNNABLE_CODE_REQUIRED'):
            code_plan('No code',{'content_type':'tutorial'})
    def test_noncode(self):
        self.assertEqual(code_plan('Release information',{'content_type':'news'}),[])
    def test_bad_evidence_never_executes(self):
        with tempfile.TemporaryDirectory() as output:
            result=run({},'Title','Body',output)
            self.assertEqual(result['status'],'HELD')
            self.assertEqual(result['executions'],[])
            self.assertFalse(result['publication_allowed'])

if __name__=='__main__': unittest.main()
