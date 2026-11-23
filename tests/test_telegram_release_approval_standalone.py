#!/usr/bin/env python3
import json
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import scripts.telegram_release_approval as approval
import scripts.controlled_release as controlled
from agent.editorial.verification import content_hash


class ApprovalValidationTests(unittest.TestCase):
    def candidate(self, code_status="NOT_APPLICABLE", code_decision="No runnable code"):
        temp = tempfile.TemporaryDirectory()
        directory = Path(temp.name)
        body='## Summary\n\n'+('Use an architecture-specific migration test instead of a universal upgrade checklist. '*8)+'\n\n## What to do\n\n- For server-rendered applications, reproduce a hydration mismatch caused by a timestamp in staging and capture the browser warning before approving the upgrade.\n- For client-rendered applications, test a transition-driven search interaction with a large result list and capture input responsiveness while the list updates.'
        (directory / "draft.json").write_text(json.dumps({"title": "Verified brief", "body": body}))
        (directory / "evidence.json").write_text(json.dumps({'content_type':'analysis','sources':[], 'reader_value':{'gain_type':'decide','takeaway':'Choose a migration test based on whether your application uses server rendered hydration or client rendering.', 'beyond_announcement':'This checklist maps two application architectures to different reproducible review tasks rather than restating release features.', 'section_heading':'What to do','revision_hash':content_hash('Verified brief',body)}}))
        (directory / "result.json").write_text(json.dumps({
            "status": "READY_FOR_EDITORIAL_REVIEW",
            "editorial_status": "EDITORIAL_CHECKS_PASSED",
            "code_status": code_status,
            "code_decision": code_decision,
            "reason_codes": [],
            "claim_review": {"status": "CLAIM_REVIEW_PASSED"},
        }))
        evidence=json.loads((directory/'evidence.json').read_text())
        result=json.loads((directory/'result.json').read_text())
        result['revision_hash']=content_hash('Verified brief',body)
        result['claim_review'].update(revision_hash=result['revision_hash'],
            evidence_sha256=hashlib.sha256(json.dumps(evidence,sort_keys=True).encode()).hexdigest())
        (directory/'result.json').write_text(json.dumps(result))
        self.addCleanup(temp.cleanup)
        return directory

    def test_verified_non_code_brief_is_accepted(self):
        draft, result = approval.validate_candidate(self.candidate())
        self.assertEqual(draft["title"], "Verified brief")
        self.assertEqual(result["code_status"], "NOT_APPLICABLE")

    def test_non_code_brief_requires_recorded_decision(self):
        with self.assertRaises(SystemExit) as raised:
            approval.validate_candidate(self.candidate(code_decision=""))
        self.assertIn("APPROVAL_CODE_DECISION_MISSING", str(raised.exception))

    def test_unverified_code_is_rejected(self):
        with self.assertRaises(SystemExit) as raised:
            approval.validate_candidate(self.candidate(code_status="HELD"))
        self.assertIn("APPROVAL_CODE_GATE_INCOMPLETE", str(raised.exception))
    def test_old_pass_without_reader_value_is_rejected(self):
        directory=self.candidate()
        (directory/'evidence.json').write_text(json.dumps({'content_type':'analysis'}))
        with self.assertRaises(SystemExit) as raised:
            approval.validate_candidate(directory)
        self.assertIn('APPROVAL_CURRENT_EDITORIAL_GATE_FAILED',str(raised.exception))
    def test_controlled_release_blocks_legacy_pass_before_credentials(self):
        directory=self.candidate()
        (directory/'evidence.json').unlink()
        with patch('sys.argv',['controlled_release',str(directory),'--confirm-single-publication']), patch.object(controlled,'load_credentials') as credentials:
            with self.assertRaises(SystemExit) as raised: controlled.main()
            self.assertIn('CONTROLLED_ARTIFACT_MISSING',str(raised.exception))
            credentials.assert_not_called()
    def test_controlled_gate_accepts_exact_revision_with_trailing_newline(self):
        directory=self.candidate()
        draft=json.loads((directory/'draft.json').read_text()); draft['body']+='\n'
        (directory/'draft.json').write_text(json.dumps(draft))
        evidence=json.loads((directory/'evidence.json').read_text())
        evidence['reader_value']['revision_hash']=content_hash(draft['title'],draft['body'])
        (directory/'evidence.json').write_text(json.dumps(evidence))
        result=json.loads((directory/'result.json').read_text())
        result['revision_hash']=content_hash(draft['title'],draft['body'])
        result['claim_review'].update(revision_hash=result['revision_hash'],evidence_sha256=hashlib.sha256(json.dumps(evidence,sort_keys=True).encode()).hexdigest())
        (directory/'result.json').write_text(json.dumps(result))
        with patch('sys.argv',['controlled_release',str(directory),'--confirm-single-publication']), patch('scripts.controlled_release.validate_release',return_value=(draft,result)), patch.object(controlled,'load_credentials',return_value=('','')):
            with self.assertRaises(SystemExit) as raised: controlled.main()
            self.assertIn('CONTROLLED_CREDENTIALS_MISSING',str(raised.exception))


if __name__ == "__main__":
    unittest.main()
