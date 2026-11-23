"""Read-only 45-day content audit. Findings are review flags, not verdicts."""
import datetime as dt
import json
import os
from pathlib import Path
import re
import sys
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent.config import load_env


def main():
    load_env()
    base = os.environ['BLOG_API_URL'].rstrip('/')
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=45)
    headers = {'Authorization': 'Bearer ' + os.environ['BLOG_API_TOKEN'], 'Accept': 'application/json'}
    posts = []
    for page in range(1, 101):
        response = requests.get(base + '/posts', params={'page': page}, headers=headers, timeout=30)
        response.raise_for_status()
        payload = response.json()
        for post in payload['data']:
            stamp = post.get('published_at') or post.get('created_at')
            if stamp and dt.datetime.fromisoformat(stamp.replace('Z', '+00:00')) >= cutoff:
                posts.append(post)
        if page >= payload['meta']['last_page']:
            break
    directory = ROOT / 'state' / 'quarantine-audit'
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    snapshot = directory / 'posts-before-review.json'
    if not snapshot.exists():
        snapshot.write_text(json.dumps(posts, indent=2))
        snapshot.chmod(0o600)
    findings = []
    for p in posts:
        body = p.get('body') or ''
        flags = []
        if re.search(r'https?://[^\s)]*(?:yourusername|your-repo|example\.com)', body, re.I):
            flags.append('PLACEHOLDER_URL')
        if re.search(r'\bI (?:tested|measured|benchmarked|ran|set up)\b', body, re.I):
            flags.append('EXECUTION_EVIDENCE_REVIEW_REQUIRED')
        if re.search(r'^#\s+', body, re.M):
            flags.append('BODY_H1_DUPLICATES_PAGE_TITLE')
        if not re.search(r'https?://', body):
            flags.append('SOURCE_URLS_MISSING')
        if body.count('```') % 2:
            flags.append('UNBALANCED_CODE_FENCES')
        findings.append({'id': p['id'], 'slug': p['slug'], 'title': p['title'],
                         'published_at': p.get('published_at'), 'status': p.get('status'),
                         'review_flags': flags})
    result = {'audit_at': dt.datetime.now(dt.timezone.utc).isoformat(),
              'window_days': 45, 'count': len(posts), 'findings': findings,
              'note': 'Heuristic flags require review. No articles modified by this audit.'}
    (directory / 'audit.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
