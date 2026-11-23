import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent.editorial.claim_support import validate_verdicts

class SupportTests(unittest.TestCase):
    def setUp(self):
        self.record = {'claims':[{'id':'c1','classification':'primary_source','source_ids':['s1']}]}
        self.sources = {'s1':{'text':'React 18 was released on March 29, 2022.'}}
        self.verdict = {'coverage_complete':True,'unmapped_factual_claims':[],
                        'claims':[{'id':'c1','verdict':'supported','source_id':'s1',
                                   'quote':self.sources['s1']['text'],'reason':'Release date stated.'}]}
    def test_supported(self):
        self.assertEqual(validate_verdicts(self.record,self.sources,self.verdict), [])
    def test_invented_quote(self):
        self.verdict['claims'][0]['quote']='React 18 was released in August 2026.'
        self.assertIn('REVIEW_QUOTE_NOT_IN_SOURCE',validate_verdicts(self.record,self.sources,self.verdict))
    def test_contradiction(self):
        self.verdict['claims'][0]['verdict']='contradicted'
        self.assertIn('CLAIM_CONTRADICTED',validate_verdicts(self.record,self.sources,self.verdict))
    def test_missing_claim(self):
        self.verdict['claims']=[]
        self.assertIn('CLAIM_COVERAGE_INCOMPLETE',validate_verdicts(self.record,self.sources,self.verdict))
    def test_unmapped_fact(self):
        self.verdict['unmapped_factual_claims']=['another fact']
        self.assertIn('DRAFT_FACT_COVERAGE_INCOMPLETE',validate_verdicts(self.record,self.sources,self.verdict))
    def test_date(self):
        self.record['event_at']='2022-03-29T00:00:00Z'
        self.assertIn('EVENT_DATE_UNSUPPORTED',validate_verdicts(self.record,self.sources,self.verdict))
    def test_invalid_json_shape(self):
        self.assertEqual(validate_verdicts(self.record,self.sources,[]),['REVIEW_FORMAT_INVALID'])

if __name__ == '__main__': unittest.main()
