import ast
import importlib
from pathlib import Path

import pytest
from scripts import publication_guard as guard


def test_quarantine_records_hold(tmp_path, monkeypatch):
    monkeypatch.setattr(guard, "ROOT", tmp_path)
    with pytest.raises(guard.PublicationHeld):
        guard.require_publication("test")
    import json
    record = json.loads(next((tmp_path / "state/quarantine").glob("*.json")).read_text())
    assert record["status"] == "HELD"
    assert record["reason_code"] == "PUBLISHING_QUARANTINE"


def test_quarantine_fails_closed_without_logging(tmp_path, monkeypatch):
    file = tmp_path / "not_a_directory"
    file.touch()
    monkeypatch.setattr(guard, "ROOT", file)
    with pytest.raises(guard.PublicationHeld):
        guard.require_publication("test")


@pytest.mark.parametrize("module,function,args", [
    ("blog_publisher", "publish_article", ("Title", "slug", "Body")),
    ("fb_poster", "post_text", ("Body",)),
    ("fb_poster", "post_photo", ("missing-image.png",)),
    ("linkedin_org_poster", "post_org", ("Body",)),
    ("x_poster", "post_tweet", ("Body",)),
])
def test_publishers_stop_before_network(module, function, args, monkeypatch, tmp_path):
    import sys
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    monkeypatch.setattr(guard, "ROOT", tmp_path)
    import requests
    def forbidden(*args, **kwargs):
        pytest.fail("Quarantined publisher attempted network access")
    monkeypatch.setattr(requests.sessions.Session, "request", forbidden)
    target = importlib.import_module("scripts." + module)
    with pytest.raises(guard.PublicationHeld):
        getattr(target, function)(*args)


def test_all_legacy_public_entrypoints_have_guard():
    root = Path(__file__).resolve().parents[1]
    count = 0
    for path in (root / "scripts").glob("*.py"):
        if not path.name.endswith(("_poster.py", "_publisher.py")):
            continue
        for node in ast.parse(path.read_text()).body:
            if isinstance(node, ast.FunctionDef) and (node.name.startswith(("post_", "publish_")) or node.name in ("post", "upload")):
                assert "require_publication(" in ast.get_source_segment(path.read_text(), node)
                count += 1
    assert count >= 20
