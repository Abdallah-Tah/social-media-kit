import datetime as dt
import tempfile
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent.editorial.verification import content_hash, evaluate, intake

NOW = dt.datetime(2026, 9, 12, 12, tzinfo=dt.timezone.utc)
STAMP = '2026-09-12T10:00:00+00:00'


class EvidenceTests(unittest.TestCase):
    def record(self):
        return {'schema_version': 1, 'content_type': 'news', 'content_hash': content_hash('Title','Release happened.'),
                'event_at': STAMP, 'source_published_at': STAMP, 'collected_at': STAMP, 'article_published_at': None,
                'sources': [{'id': 's', 'url': 'https://react.dev/blog/release', 'excerpt': 'Release happened.', 'source_published_at': STAMP}],
                'claims': [{'id': 'c', 'text': 'Release happened.', 'classification': 'primary_source', 'source_ids': ['s']}]}

    def codes(self, r):
        return {x['code'] for x in evaluate(r,'Title','Release happened.',NOW)['reasons']}

    def test_complete_is_review_not_publication(self):
        r=evaluate(self.record(),'Title','Release happened.',NOW)
        self.assertEqual(r['status'],'READY_FOR_REVIEW')
        self.assertFalse(r['publication_allowed'])

    def test_old_event_new_article(self):
        r=self.record(); r['event_at']='2022-03-29T00:00:00+00:00'
        self.assertIn('STALE_NEWS_EVENT',self.codes(r))

    def test_unknown_event_never_uses_collection(self):
        r=self.record(); r['event_at']=None
        self.assertIn('NEWS_DATE_REQUIRED',self.codes(r))

    def test_naive_dates_held(self):
        r=self.record(); r['event_at']='2026-09-12'
        self.assertIn('TIMESTAMP_INVALID_OR_TIMEZONE_MISSING',self.codes(r))

    def test_future(self):
        r=self.record(); r['event_at']='2027-01-01T00:00:00Z'
        self.assertIn('FUTURE_TIMESTAMP',self.codes(r))

    def test_revision_change(self):
        r=self.record(); r['content_hash']='old'
        self.assertIn('REVISION_MISMATCH',self.codes(r))

    def test_placeholder(self):
        r=self.record(); r['sources'][0]['url']='https://github.com/yourusername/repo'
        self.assertIn('SOURCE_URL_INVALID',self.codes(r))

    def test_missing_claim_mapping(self):
        r=self.record(); r['claims'][0]['source_ids']=['missing']
        self.assertIn('CLAIM_SOURCE_MAPPING_REQUIRED',self.codes(r))

    def test_execution_cannot_self_attest(self):
        r=self.record(); r['claims'][0]['classification']='executed_test'
        self.assertIn('EXECUTION_VERIFIER_REQUIRED',self.codes(r))

    def test_missing_claims(self):
        r=self.record(); r['claims']=[]
        self.assertIn('CLAIMS_REQUIRED',self.codes(r))

    def test_malformed_source(self):
        r=self.record(); r['sources'][0]['excerpt']=42
        self.assertIn('SOURCE_EXCERPT_REQUIRED',self.codes(r))

    def test_intake_revision_sidecars(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'draft.md'; p.write_text('First')
            self.assertEqual(intake(p,'Title')['status'],'HELD')
            p.write_text('Second'); intake(p,'Title')
            self.assertEqual(len(list(Path(d).glob('*.evidence.json'))),2)


if __name__=='__main__': unittest.main()
