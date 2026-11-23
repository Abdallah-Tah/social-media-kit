"""Conservative draft lint. Passing is not live-render or human approval."""
import math
import re
from .verification import content_hash


def evaluate_reader_value(record, title, body):
    """Revision-bound usefulness checks, not a semantic proof of originality."""
    value = record.get('reader_value', {})
    reasons = []
    if not isinstance(value, dict): value = {}
    if value.get('gain_type') not in ('understand', 'decide', 'do', 'save_time'):
        reasons.append('READER_GAIN_TYPE_REQUIRED')
    if value.get('revision_hash') != content_hash(title, body):
        reasons.append('READER_VALUE_REVISION_MISMATCH')
    for field in ('takeaway', 'beyond_announcement'):
        text = str(value.get(field, '')).strip()
        if len(text.split()) < 12:
            reasons.append('READER_VALUE_' + field.upper() + '_REQUIRED')
    heading = value.get('section_heading', '')
    section = ''
    if isinstance(heading, str) and heading:
        match = re.search(r'^## ' + re.escape(heading) + r'\s*\n(.*?)(?=^## |\Z)', body, re.M | re.S)
        if match: section = match.group(1).strip()
    if len(section.split()) < 40:
        reasons.append('CONCRETE_READER_VALUE_SECTION_REQUIRED')
    # A generic recommendation paragraph is not a usable artifact.
    items = re.findall(r'^\s*(?:[-*]|\d+[.)])\s+\S', section, re.M)
    if len(items) < 2 and '```' not in section:
        reasons.append('READER_VALUE_ARTIFACT_REQUIRED')
    return {'status': 'HELD' if reasons else 'READER_VALUE_CHECKS_PASSED',
            'reason_codes': reasons, 'revision_hash': content_hash(title, body),
            'gain_type': value.get('gain_type'), 'takeaway': value.get('takeaway'),
            'beyond_announcement': value.get('beyond_announcement'),
            'human_usefulness_review_required': True}


def evaluate_editorial(record, title, body):
    reasons=[]
    reader_value = evaluate_reader_value(record, title, body)
    reasons.extend(reader_value['reason_codes'])
    blocks=re.findall(r'^```[^\n]*\n.*?^```[ \t]*$',body,re.M|re.S)
    prose=re.sub(r'^```[^\n]*\n.*?^```[ \t]*$','',body,flags=re.M|re.S)
    if body.count('```') != len(blocks)*2 or '~~~' in body:
        reasons.append('BROKEN_OR_UNSUPPORTED_FENCE')
    if re.search(r'^(?: {4}|\t)\S',prose,re.M):
        reasons.append('INDENTED_CODE_REQUIRES_REVIEW')
    if re.search(r'^#\s',prose,re.M) or re.search(r'^.+\n={3,}\s*$',prose,re.M):
        reasons.append('BODY_H1_DUPLICATES_PAGE_TITLE')
    if any(line.strip().casefold()==title.strip().casefold() for line in prose.splitlines()):
        reasons.append('DUPLICATED_TITLE')
    if re.search(r'\b(TODO|TBD|FIXME|lorem ipsum|insert here|yourusername|your-repo)\b|example\.com',body,re.I):
        reasons.append('PLACEHOLDER_CONTENT')
    if re.search(r'<(?:script|iframe)|javascript:',body,re.I):
        reasons.append('UNSAFE_MARKUP')
    if re.search(r'\b(best|fastest|revolutionary|game.chang(?:er|ing)|guaranteed)\b',title+'\n'+prose,re.I):
        reasons.append('SUPERLATIVE_REQUIRES_EDITOR')
    if re.search(r'\b(new|latest|recent|just released|today)\b',title+'\n'+prose,re.I) and record.get('content_type')!='news':
        reasons.append('RECENCY_LANGUAGE_REQUIRES_NEWS_REVIEW')
    if not re.search(r'^## Summary\s*$',prose,re.M):
        reasons.append('SUMMARY_REQUIRED')
    if not re.search(r'^## (?:Try it|What to do|Next step)\s*$',prose,re.M):
        reasons.append('READER_ACTION_REQUIRED')
    links=re.findall(r'\[([^\]]+)\]\((https://[^\s)]+)\)',prose)
    cited={url for label,url in links if len(label.strip())>=8 and label.casefold() not in ('click here','source','read more')}
    for source in record.get('sources',[]):
        if source.get('url') not in cited:
            reasons.append('DESCRIPTIVE_SOURCE_LINK_REQUIRED')
    without_links=re.sub(r'\[([^\]]+)\]\([^)]*\)',r'\1',prose)
    words=len(re.findall(r"\b[\w]+(?:['’-][\w]+)*\b",without_links))
    maximum={'news':400,'tip':300,'tutorial':800,'analysis':600}.get(record.get('content_type'),600)
    if words<80: reasons.append('DRAFT_TOO_THIN')
    if words>maximum: reasons.append('PROSE_TOO_LONG')
    if any(len(re.findall(r'\S+',p))>120 for p in prose.split('\n\n')):
        reasons.append('PARAGRAPH_TOO_LONG')
    return {'status':'HELD' if reasons else 'EDITORIAL_CHECKS_PASSED',
            'reader_value': reader_value,
            'reason_codes':sorted(set(reasons)), 'revision_hash':content_hash(title,body),
            'prose_words':words,'estimated_reading_minutes':max(1,math.ceil(words/220)),
            'reading_time_basis':'draft prose estimate; excludes fenced code; final-render calculation still required',
            'publication_allowed':False,'human_review_required':True}
