"""Publish only the article revision already verified on the public website."""
from __future__ import annotations

import datetime as dt
import os
import re

import requests
from bs4 import BeautifulSoup
from markdown_it import MarkdownIt

from .delivery import DeliveryHeld, deliver_once
from .verification import content_hash, timestamp


def member_credentials(member_id):
    token = os.environ.get('LINKEDIN_ACCESS_TOKEN', '')
    expires = timestamp(os.environ.get('LINKEDIN_ACCESS_TOKEN_EXPIRES_AT'))
    if not token or not expires or expires <= dt.datetime.now(dt.timezone.utc):
        raise DeliveryHeld('LINKEDIN_REAUTHORIZATION_REQUIRED')
    headers = {'Authorization': f'Bearer {token}'}
    try:
        response = requests.get('https://api.linkedin.com/v2/userinfo', headers=headers, timeout=(5, 15))
        profile = response.json() if response.ok else None
        if not isinstance(profile, dict) or profile.get('sub') != member_id:
            raise DeliveryHeld('LINKEDIN_MEMBER_VERIFICATION_FAILED')
    except (requests.RequestException, ValueError):
        raise DeliveryHeld('LINKEDIN_MEMBER_VERIFICATION_FAILED') from None
    return headers


def article_commentary(title, body, url):
    """Give readers the verified takeaway and a next step in the feed itself."""
    from .series_social import is_series, social_post
    if is_series(title):
        return social_post(title, body, url, 'linkedin')
    article = BeautifulSoup(MarkdownIt().render(body), 'html.parser')
    paragraphs = [title]
    included = set()
    for heading in article.find_all('h2'):
        label = heading.get_text(strip=True)
        if label not in {'Summary', 'Try it', 'What to do', 'Next step'}:
            continue
        section = 'Summary' if label == 'Summary' else 'Next step'
        if section in included:
            continue
        following = heading.find_next_sibling()
        if following is None:
            continue
        if following.name == 'p':
            text = ' '.join(following.get_text().split())
        elif following.name in {'ul', 'ol'}:
            items = following.find_all('li', limit=3, recursive=False)
            text = '\n'.join(f'{number}. ' + ' '.join(item.get_text().split())
                             for number, item in enumerate(items, 1))
        else:
            continue
        if text and len(text) <= 650:
            paragraphs.append(text)
            included.add(section)
    paragraphs.append(f'Read the full article on Build With Abdallah.\n{url}')
    return '\n\n'.join(dict.fromkeys(paragraphs))


def distribute_article(draft, live, publication, member_id, state_directory):
    title, body = draft['title'].strip(), draft['body'].strip()
    revision = content_hash(title, body)
    slug = publication['slug']
    url = f'https://www.buildwithabdallah.com/tutorials/{slug}'
    if (not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug)
            or publication['content_hash'] != revision or live.get('revision_hash') != revision
            or live.get('url') != url or live.get('status') != 'LIVE_VERIFIED'
            or live.get('distribution_allowed') is not True
            or live.get('rendered_body_verified') is not True):
        raise DeliveryHeld('LINKEDIN_LIVE_VERIFICATION_REQUIRED')

    author = f'urn:li:person:{member_id}'
    if not re.fullmatch(r'urn:li:person:[A-Za-z0-9_-]+', author):
        raise DeliveryHeld('LINKEDIN_MEMBER_INVALID')

    def prepare():
        return {
            'author': author,
            'lifecycleState': 'PUBLISHED',
            'specificContent': {'com.linkedin.ugc.ShareContent': {
                'shareCommentary': {'text': article_commentary(title, body, url)},
                'shareMediaCategory': 'ARTICLE',
                'media': [{'status': 'READY', 'originalUrl': url, 'title': {'text': title}}],
            }},
            'visibility': {'com.linkedin.ugc.MemberNetworkVisibility': 'PUBLIC'},
        }

    headers = {'X-Restli-Protocol-Version': '2.0.0'}

    def before_send():
        from .automatic import reserve_day
        headers.update(member_credentials(member_id))
        reserve_day(revision)

    def send(payload):
        response = requests.post('https://api.linkedin.com/v2/ugcPosts',
                                 json=payload, headers=headers, timeout=(5, 25))
        post_id = response.headers.get('X-RestLi-Id', '')
        if response.status_code != 201 or not re.fullmatch(r'urn:li:(?:ugcPost|share):[0-9]+', post_id):
            raise DeliveryHeld('LINKEDIN_RECEIPT_MISSING')
        return {'id': post_id}

    return deliver_once(state_directory / f'{revision}.json',
                        binding={'revision_hash': revision, 'url': url, 'destination': author},
                        prepare=prepare, send=send, before_send=before_send)
