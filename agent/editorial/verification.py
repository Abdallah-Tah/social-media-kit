"""Evidence intake and freshness checks; never permission to publish.

READY_FOR_REVIEW means structurally traceable, not fact-checked. A human or
independent evidence reviewer must establish that citations support claims.
The Stage 0 publication guard remains authoritative.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

CLASSIFICATIONS = {'primary_source', 'independent_source', 'editorial_analysis', 'executed_test'}


def content_hash(title, body):
    return hashlib.sha256(json.dumps([title, body], ensure_ascii=False).encode()).hexdigest()


def timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        result = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
        return result.astimezone(dt.timezone.utc) if result.tzinfo else None
    except ValueError:
        return None


def valid_url(value):
    try:
        u = urlsplit(value)
        return u.scheme == 'https' and bool(u.hostname) and not u.username and not u.password and not any(
            placeholder in value.lower() for placeholder in ('yourusername', 'your-repo', 'example.com', 'localhost'))
    except (ValueError, TypeError):
        return False


def evaluate(record, title, body, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    reasons = []
    def fail(code, field):
        reasons.append({'code': code, 'field': field})
    if not isinstance(record, dict):
        return {'status': 'HELD', 'reasons': [{'code': 'INVALID_RECORD', 'field': '$'}]}
    if record.get('schema_version') != 1:
        fail('SCHEMA_VERSION_UNSUPPORTED', 'schema_version')
    if record.get('content_hash') != content_hash(title, body):
        fail('REVISION_MISMATCH', 'content_hash')
    kind = record.get('content_type')
    if kind not in ('news', 'tutorial', 'analysis', 'tip'):
        fail('CONTENT_TYPE_REQUIRED', 'content_type')
    dates = {}
    for field in ('event_at', 'source_published_at', 'collected_at', 'article_published_at'):
        raw = record.get(field)
        dates[field] = timestamp(raw)
        if raw is not None and dates[field] is None:
            fail('TIMESTAMP_INVALID_OR_TIMEZONE_MISSING', field)
        if dates[field] and dates[field] > now:
            fail('FUTURE_TIMESTAMP', field)
    if not dates['collected_at']:
        fail('COLLECTION_TIME_REQUIRED', 'collected_at')
    if dates['article_published_at']:
        fail('UNEXPECTED_PUBLICATION_TIME_FOR_DRAFT', 'article_published_at')
    if kind == 'news':
        for field in ('event_at', 'source_published_at'):
            if not dates[field]:
                fail('NEWS_DATE_REQUIRED', field)
        if dates['event_at'] and now - dates['event_at'] > dt.timedelta(hours=72):
            fail('STALE_NEWS_EVENT', 'event_at')
    elif dates['event_at'] and now - dates['event_at'] > dt.timedelta(hours=72):
        if re.search(r'\b(new|latest|recent|just released)\b', title, re.I):
            fail('RECENCY_CLAIM_REQUIRES_REVIEW', 'title')
    sources = record.get('sources')
    if not isinstance(sources, list) or not sources:
        fail('SOURCES_REQUIRED', 'sources'); sources = []
    source_map = {}
    for i, source in enumerate(sources):
        field = f'sources[{i}]'
        if not isinstance(source, dict):
            fail('SOURCE_INVALID', field); continue
        sid = source.get('id')
        if not isinstance(sid, str) or not sid or sid in source_map:
            fail('SOURCE_ID_INVALID_OR_DUPLICATE', field); continue
        source_map[sid] = source
        if not valid_url(source.get('url')):
            fail('SOURCE_URL_INVALID', field)
        if not isinstance(source.get('excerpt'), str) or not source['excerpt'].strip():
            fail('SOURCE_EXCERPT_REQUIRED', field)
        source_date = timestamp(source.get('source_published_at'))
        if not source_date:
            fail('SOURCE_DATE_REQUIRED', field)
        elif source_date > now:
            fail('FUTURE_TIMESTAMP', field)
    claims = record.get('claims')
    if not isinstance(claims, list) or not claims:
        fail('CLAIMS_REQUIRED', 'claims'); claims = []
    ids = set()
    for i, claim in enumerate(claims):
        field = f'claims[{i}]'
        if not isinstance(claim, dict):
            fail('CLAIM_INVALID', field); continue
        cid = claim.get('id')
        if not isinstance(cid, str) or not cid or cid in ids:
            fail('CLAIM_ID_INVALID_OR_DUPLICATE', field)
        else:
            ids.add(cid)
        text = claim.get('text')
        if not isinstance(text, str) or not text.strip() or text not in (title + '\n' + body):
            fail('CLAIM_NOT_IN_REVISION', field)
        classification = claim.get('classification')
        if classification not in CLASSIFICATIONS:
            fail('CLAIM_CLASSIFICATION_REQUIRED', field)
        if classification in ('primary_source', 'independent_source'):
            refs = claim.get('source_ids')
            if not isinstance(refs, list) or not refs or any(not isinstance(x, str) or x not in source_map for x in refs):
                fail('CLAIM_SOURCE_MAPPING_REQUIRED', field)
        if classification == 'executed_test':
            # A path or claimed result is not evidence of trusted execution.
            fail('EXECUTION_VERIFIER_REQUIRED', field)
    if re.search(r'\b(?:I|we)\s+(?:tested|measured|benchmarked|ran benchmarks)\b', title+'\n'+body, re.I):
        fail('PERSONAL_EXECUTION_REQUIRES_ARTIFACT_VERIFICATION', 'body')
    return {'status': 'HELD' if reasons else 'READY_FOR_REVIEW', 'reasons': reasons,
            'content_hash': content_hash(title, body), 'checked_at': now.isoformat(),
            'publication_allowed': False,
            'next_gate': 'INDEPENDENT_CLAIM_AND_COVERAGE_REVIEW'}


def intake(path, title, content_type='tutorial', source_urls=()):
    """Create a revision-bound sidecar without inventing dates or evidence."""
    path = Path(path)
    body = path.read_text(encoding='utf-8')
    record = {'schema_version': 1, 'title': title, 'content_type': content_type,
              'content_hash': content_hash(title, body), 'event_at': None,
              'source_published_at': None, 'collected_at': None,
              'drafted_at': dt.datetime.now(dt.timezone.utc).isoformat(),
              'article_published_at': None,
              'sources': [{'id': f'source-{i}', 'url': url, 'source_published_at': None,
                           'excerpt': ''} for i, url in enumerate(source_urls)],
              'claims': []}
    # Each revision has its own evidence; never reuse approval from an old body.
    evidence = path.with_name(path.name+'.'+record['content_hash'][:16]+'.evidence.json')
    if evidence.exists():
        record = json.loads(evidence.read_text())
    else:
        evidence.write_text(json.dumps(record, indent=2), encoding='utf-8')
    result = evaluate(record, title, body)
    if result['status'] == 'READY_FOR_REVIEW':
        from .draft_pipeline import run
        result = run(record, title, body)
        result['gate_status'] = result['status']
        if result['status'] == 'READY_FOR_EDITORIAL_REVIEW':
            result['reason_codes'] = ['EDITORIAL_REVIEW_REQUIRED']
        result['status'] = 'HELD'
        result['reasons'] = [{'code':code, 'field':'pipeline'} for code in result['reason_codes']]
    evidence.with_suffix('.result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    return result
