import datetime as dt
from unittest.mock import Mock

import pytest

from agent.editorial import automatic, linkedin
from agent.editorial.delivery import DeliveryHeld
from agent.editorial.verification import content_hash


@pytest.fixture
def verified_linkedin(monkeypatch):
    draft = {'title': 'Review one change at a time', 'body': 'Read the diff before merging.'}
    revision = content_hash(draft['title'], draft['body'])
    slug = 'review-one-change-at-a-time'
    publication = {'slug': slug, 'content_hash': revision}
    live = {'status': 'LIVE_VERIFIED', 'distribution_allowed': True, 'rendered_body_verified': True,
            'revision_hash': revision, 'url': f'https://www.buildwithabdallah.com/tutorials/{slug}'}
    monkeypatch.setenv('LINKEDIN_ACCESS_TOKEN', 'test-token')
    expiry = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)
    monkeypatch.setenv('LINKEDIN_ACCESS_TOKEN_EXPIRES_AT', expiry.isoformat())
    monkeypatch.setattr(automatic, 'reserve_day', Mock())
    get = Mock(return_value=Mock(ok=True, json=Mock(return_value={'sub': 'member-id'})))
    post = Mock(return_value=Mock(status_code=201, headers={'X-RestLi-Id': 'urn:li:share:123'}))
    monkeypatch.setattr(linkedin.requests, 'get', get)
    monkeypatch.setattr(linkedin.requests, 'post', post)
    return draft, live, publication, get, post


def test_linkedin_posts_verified_article_once(verified_linkedin, tmp_path):
    draft, live, publication, get, post = verified_linkedin
    for _ in range(2):
        receipt = linkedin.distribute_article(draft, live, publication, 'member-id', tmp_path)
        assert receipt['id'] == 'urn:li:share:123'

    post.assert_called_once()
    get.assert_called_once()
    automatic.reserve_day.assert_called_once_with(publication['content_hash'])
    payload = post.call_args.kwargs['json']
    assert payload['author'] == 'urn:li:person:member-id'
    share = payload['specificContent']['com.linkedin.ugc.ShareContent']
    assert share['media'][0]['originalUrl'] == live['url']
    assert 'test-token' not in (tmp_path / (publication['content_hash'] + '.json')).read_text()


@pytest.mark.parametrize(('field', 'value'), [
    ('url', 'https://www.buildwithabdallah.com/tutorials/other-article'),
    ('revision_hash', 'unverified'),
    ('rendered_body_verified', False),
    ('distribution_allowed', False),
])
def test_linkedin_requires_exact_browser_verification(verified_linkedin, tmp_path, field, value):
    draft, live, publication, get, post = verified_linkedin
    live[field] = value
    with pytest.raises(DeliveryHeld, match='LINKEDIN_LIVE_VERIFICATION_REQUIRED'):
        linkedin.distribute_article(draft, live, publication, 'member-id', tmp_path)
    get.assert_not_called()
    post.assert_not_called()


def test_linkedin_refuses_another_member_before_sending(verified_linkedin, tmp_path):
    draft, live, publication, _, post = verified_linkedin
    with pytest.raises(DeliveryHeld, match='LINKEDIN_MEMBER_VERIFICATION_FAILED'):
        linkedin.distribute_article(draft, live, publication, 'another-member', tmp_path)
    post.assert_not_called()


def test_unconfirmed_linkedin_post_cannot_send_twice(verified_linkedin, tmp_path):
    draft, live, publication, _, post = verified_linkedin
    post.return_value.headers = {}
    for _ in range(2):
        with pytest.raises(DeliveryHeld, match='DELIVERY_RECONCILIATION_REQUIRED'):
            linkedin.distribute_article(draft, live, publication, 'member-id', tmp_path)
    post.assert_called_once()


def test_linkedin_copy_has_article_takeaway_and_action():
    body = ('## Summary\n\nPick **one user** and one task.\n\n'
            '## Try it\n\n1. Write three checks before opening the coding agent.\n'
            '2. Show a teammate what success looks like.\n\n'
            '## Sources\n\nResearch notes.')
    copy = linkedin.article_commentary('Plan a small app', body, 'https://www.buildwithabdallah.com/tutorials/plan')
    assert 'Pick one user and one task.' in copy
    assert '1. Write three checks before opening the coding agent.' in copy
    assert '2. Show a teammate what success looks like.' in copy
    assert 'Research notes.' not in copy
