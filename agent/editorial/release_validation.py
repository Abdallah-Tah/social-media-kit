"""Revision checks shared by human approval and the owner-authorized autopilot."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .editorial_gate import evaluate_editorial
from .verification import content_hash, evaluate


def validate_release(directory: Path, *, fresh: bool = False) -> tuple[dict, dict]:
    draft = json.loads((directory / 'draft.json').read_text())
    result = json.loads((directory / 'result.json').read_text())
    evidence = json.loads((directory / 'evidence.json').read_text())
    revision = content_hash(draft['title'], draft['body'])
    if result.get('revision_hash') != revision:
        raise ValueError('RELEASE_REVISION_MISMATCH')
    claims = result.get('claim_review', {})
    if claims.get('revision_hash') != revision:
        raise ValueError('RELEASE_CLAIM_REVISION_MISMATCH')
    evidence_hash = hashlib.sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest()
    if claims.get('evidence_sha256') != evidence_hash:
        raise ValueError('RELEASE_EVIDENCE_CHANGED')
    if (result.get('status') != 'READY_FOR_EDITORIAL_REVIEW'
            or result.get('editorial_status') != 'EDITORIAL_CHECKS_PASSED'
            or claims.get('status') != 'CLAIM_REVIEW_PASSED' or result.get('reason_codes')):
        raise ValueError('RELEASE_GATE_INCOMPLETE')
    from .draft_pipeline import code_plan
    plan = code_plan(draft['body'], evidence)
    if result.get('code_status') == 'NOT_APPLICABLE':
        if plan:
            raise ValueError('RELEASE_CODE_COVERAGE_INCOMPLETE')
        if not result.get('code_decision'):
            raise ValueError('RELEASE_CODE_DECISION_MISSING')
    elif result.get('code_status') == 'CODE_VERIFIED':
        executions = result.get('executions', [])
        if len(plan) != len(executions) or not plan:
            raise ValueError('RELEASE_CODE_COVERAGE_INCOMPLETE')
        for (code, expected), execution in zip(plan, executions):
            if (execution.get('status') != 'EXECUTION_PASSED'
                    or execution.get('revision_hash') != revision
                    or execution.get('code_sha256') != hashlib.sha256(code.encode()).hexdigest()
                    or execution.get('expected_sha256') != hashlib.sha256(expected.encode()).hexdigest()):
                raise ValueError('RELEASE_CODE_REVISION_MISMATCH')
    else:
        raise ValueError('RELEASE_CODE_UNVERIFIED')
    editorial = evaluate_editorial(evidence, draft['title'], draft['body'])
    if editorial['status'] != 'EDITORIAL_CHECKS_PASSED':
        raise ValueError('RELEASE_CURRENT_EDITORIAL_GATE_FAILED')
    if fresh and evaluate(evidence, draft['title'], draft['body'])['status'] != 'READY_FOR_REVIEW':
        raise ValueError('RELEASE_EVIDENCE_STALE_OR_INVALID')
    return draft, result
