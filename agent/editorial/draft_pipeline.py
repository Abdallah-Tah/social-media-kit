"""Draft-only orchestration. Never load old approvals or grant publication."""
import hashlib
import json
from pathlib import Path
import re
import uuid
from .verification import content_hash, evaluate
from .claim_support import review
from .code_execution import execute_python
from .editorial_gate import evaluate_editorial


def code_plan(body, record):
    # Deliberately narrow grammar: unsupported/ambiguous fences are held.
    blocks = re.findall(r'^```([^\n]*)\n(.*?)^```[ \t]*$', body, re.M | re.S)
    if body.count('```') != len(blocks)*2 or '~~~' in body:
        raise ValueError('CODE_FENCE_UNSUPPORTED')
    if any(language.strip() != 'python' for language, _ in blocks):
        raise ValueError('CODE_LANGUAGE_UNSUPPORTED')
    examples = record.get('code_examples', [])
    if not isinstance(examples, list) or len(examples) != len(blocks) or len(blocks)>5:
        raise ValueError('CODE_COVERAGE_INCOMPLETE')
    if not blocks:
        if record.get('content_type') == 'tutorial':
            raise ValueError('TUTORIAL_RUNNABLE_CODE_REQUIRED')
        return []
    plan = []
    for (_, code), example in zip(blocks, examples):
        if not isinstance(example, dict) or example.get('code_sha256') != hashlib.sha256(code.encode()).hexdigest():
            raise ValueError('CODE_REVISION_MISMATCH')
        if not isinstance(example.get('expected_stdout'), str):
            raise ValueError('EXPECTED_OUTPUT_REQUIRED')
        plan.append((code, example['expected_stdout']))
    return plan


def run(record, title, body, output_dir='state/draft-verification'):
    directory = Path(output_dir)/('draft-'+uuid.uuid4().hex)
    directory.mkdir(parents=True, mode=0o700)
    result = {'status':'HELD', 'revision_hash':content_hash(title,body),
              'publication_allowed':False, 'reason_codes':[], 'executions':[]}
    (directory/'draft.json').write_text(json.dumps({'title':title,'body':body}))
    (directory/'evidence.json').write_text(json.dumps(record))
    structural = evaluate(record,title,body)
    if structural['status']=='HELD':
        result['reason_codes']=[r['code'] for r in structural['reasons']]
    else:
        try:
            editorial = evaluate_editorial(record,title,body)
            result['editorial'] = editorial
            if editorial['status'] == 'HELD':
                result['reason_codes'] = editorial['reason_codes']
                (directory/'result.json').write_text(json.dumps(result,indent=2))
                return result
            plan = code_plan(body, record)
            support = review(record,title,body,directory/'claims')
            result['claim_review'] = support
            if support['status'] != 'CLAIM_REVIEW_PASSED':
                result['reason_codes'] = support['reason_codes']
            else:
                for code, expected in plan:
                    execution=execute_python(code,expected,result['revision_hash'],directory/'code')
                    result['executions'].append(execution)
                    if execution['status'] != 'EXECUTION_PASSED':
                        result['reason_codes'].append(execution['reason_code'])
                if not result['reason_codes']:
                    result.update(status='READY_FOR_EDITORIAL_REVIEW',
                                  editorial_status='EDITORIAL_CHECKS_PASSED',
                                  code_status='CODE_VERIFIED' if plan else 'NOT_APPLICABLE',
                                  code_decision='All fenced Python blocks executed' if plan else 'Non-tutorial with no fenced code')
        except ValueError as error:
            result['reason_codes']=[str(error)]
        except Exception as error:
            result['reason_codes']=['PIPELINE_FAILED',type(error).__name__]
    (directory/'result.json').write_text(json.dumps(result,indent=2))
    return result
