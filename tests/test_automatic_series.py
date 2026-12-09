from pathlib import Path
from unittest.mock import MagicMock

import pytest

from agent.editorial import claim_support
from agent.editorial.draft_pipeline import code_plan
from agent.editorial.editorial_gate import evaluate_editorial
from agent.editorial.series import next_lesson
from agent.editorial.verification import content_hash
from scripts.automatic_cycle import draft_prompt


def test_first_chapter_uses_authored_copy_and_news_still_uses_current_feed(tmp_path):
    lesson = next_lesson(tmp_path)
    prompt = draft_prompt(lesson)
    assert lesson[1] in prompt
    assert 'content/series/part-01.md' in prompt
    assert 'agent.editorial.draft_pipeline.run' in prompt
    assert 'content/feed/YYYY-MM-DD.json' not in prompt
    assert 'content/feed/YYYY-MM-DD.json' in draft_prompt()
    assert 'Verify the actual event date' in draft_prompt()


def test_first_chapter_passes_editorial_and_code_checks(tmp_path):
    seed = Path(__file__).resolve().parents[1] / 'content/series/part-01.md'
    heading, _, body = seed.read_text().partition('\n')
    body = body.strip()
    title = heading.removeprefix('# ')
    assert next_lesson(tmp_path)[1] == title
    record = {
        'content_type': 'analysis',
        'sources': [{'url': url} for url in claim_support.SERIES_REFERENCE_URLS],
        'reader_value': {
            'gain_type': 'do',
            'takeaway': 'Define the first version of an app with three checks any reader can observe.',
            'beyond_announcement': 'Apply the documented testing structure to a sample equipment checkout and document a clear scope cut.',
            'section_heading': 'Try it',
            'revision_hash': content_hash(title, body),
        },
    }
    assert evaluate_editorial(record, title, body)['reason_codes'] == []
    assert code_plan(body, record) == []


def test_newsletter_snapshot_keeps_article_and_excludes_nearby_urls(monkeypatch):
    essay_text = 'This is public editorial evidence for the reader exercise. ' * 6
    html = (
        '<div class="newsletter"><article><div class="body markup">'
        f'<p>{essay_text}</p></div></article><p>Subscription boilerplate</p></div>'
    )
    session_context = MagicMock()
    client = session_context.__enter__.return_value
    response = client.get.return_value.__enter__.return_value
    response.status_code = 200
    response.headers = {'Content-Type': 'text/html'}
    response.iter_content.return_value = [html.encode()]
    monkeypatch.setattr(claim_support.requests, 'Session', lambda: session_context)
    monkeypatch.setattr(claim_support.socket, 'getaddrinfo',
                        lambda *args, **kwargs: [(0, 0, 0, '', ('93.184.215.14', 443))])

    with pytest.raises(ValueError, match='SOURCE_DOMAIN_NOT_ALLOWED'):
        claim_support.fetch_snapshot(claim_support.DAN_KOE_ESSAY + '/other')
    client.get.assert_not_called()
    assert claim_support.fetch_snapshot(claim_support.DAN_KOE_ESSAY)['text'] == essay_text.strip()
    assert client.get.call_args.kwargs['allow_redirects'] is False
