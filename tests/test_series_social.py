import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from agent.editorial import series_social as social
from agent.editorial.delivery import DeliveryHeld


@pytest.fixture
def setup_copy(tmp_path, monkeypatch):
    reference = Path(social.ROOT) / 'content/series'
    target = tmp_path / 'content/series'
    target.mkdir(parents=True)
    for name in ('part-01.md', 'part-01.facebook.fr.txt'):
        (target / name).write_text((reference / name).read_text())
    monkeypatch.setattr(social, 'ROOT', tmp_path)
    prose = 'Explain the task and check the result with the example in this chapter. ' * 12
    text = prose + '\n1. Describe the user.\n2. Try the example.\n3. Check the result.\nWhat will you change?'
    checks = {key: True for key in ('source_supported', 'natural_language', 'concrete_example',
              'useful_steps', 'observable_check', 'professional', 'reflection', 'correct_chapter')}
    checks['issues'] = []
    complete = Mock(side_effect=[{'facebook': text, 'linkedin': text},
                                 {'facebook': checks, 'linkedin': checks}])
    monkeypatch.setattr(social, 'complete', complete)
    return complete


def test_reviewed_copy_is_frozen_for_both_platforms(setup_copy):
    title = 'Ship Your First AI-Built App, Part 2: Context'
    first = social.reviewed_copy(title, 'Verified chapter')
    assert social.reviewed_copy(title, 'Verified chapter') == first
    assert setup_copy.call_count == 2
    path = next((social.ROOT / 'state/series-social').glob('*.json'))
    record = json.loads(path.read_text())
    record['copy']['facebook'] += ' Changed'
    path.write_text(json.dumps(record))
    with pytest.raises(DeliveryHeld, match='CACHE_INVALID'):
        social.reviewed_copy(title, 'Verified chapter')


def test_editorial_rejection_prevents_freezing_copy(setup_copy):
    results = list(setup_copy.side_effect)
    results[1]['facebook']['source_supported'] = False
    setup_copy.side_effect = results
    with pytest.raises(DeliveryHeld, match='EDITORIAL_REVIEW_REQUIRED'):
        social.reviewed_copy('Ship Your First AI-Built App, Part 3: UI', 'Verified chapter')
    assert not list((social.ROOT / 'state/series-social').glob('*.json'))


def test_generic_announcement_is_held():
    with pytest.raises(DeliveryHeld):
        social.validate_copy({'facebook': 'New article!', 'linkedin': 'Read more!'})
