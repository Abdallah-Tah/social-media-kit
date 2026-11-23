"""Dependency-light checks: python3 scripts/test_quarantine_standalone.py."""
import ast
import importlib
import inspect
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import publication_guard as guard
import requests


def main():
    count = 0
    with tempfile.TemporaryDirectory() as directory:
        with patch.object(guard, 'ROOT', Path(directory)), patch.object(
            requests.sessions.Session, 'request', side_effect=AssertionError('NETWORK ATTEMPT')
        ):
            for module in ('blog_publisher', 'fb_poster', 'linkedin_poster', 'linkedin_org_poster',
                           'x_poster', 'threads_poster', 'bluesky_poster', 'mastodon_poster',
                           'telegram_poster', 'slack_poster', 'discord_poster', 'webhook_poster',
                           'reddit_poster', 'pinterest_poster', 'fb_reels_publisher',
                           'instagram_reels_publisher', 'youtube_shorts_publisher'):
                loaded = importlib.import_module('scripts.' + module)
                for node in ast.parse((ROOT / 'scripts' / (module+'.py')).read_text()).body:
                    if not isinstance(node, ast.FunctionDef) or not (node.name.startswith(('post_', 'publish_')) or node.name in ('post', 'upload')):
                        continue
                    fn = getattr(loaded, node.name)
                    kwargs = {name: None for name, p in inspect.signature(fn).parameters.items()
                              if p.default is inspect.Parameter.empty}
                    try:
                        fn(**kwargs)
                    except guard.PublicationHeld:
                        count += 1
                    else:
                        raise AssertionError(module + ':' + node.name + ' did not stop')
            records = list((Path(directory)/'state/quarantine').glob('*.json'))
            assert len(records) == count
            assert all(json.loads(p.read_text())['reason_code']=='PUBLISHING_QUARANTINE' for p in records)
        blocker = Path(directory)/'file'
        blocker.touch()
        with patch.object(guard, 'ROOT', blocker):
            try:
                guard.require_publication('unwritable log')
            except guard.PublicationHeld:
                count += 1
            else:
                raise AssertionError('Logging failure opened quarantine')
    print(f'PASS: {count} quarantine checks; no publisher network calls')


if __name__ == '__main__':
    main()
