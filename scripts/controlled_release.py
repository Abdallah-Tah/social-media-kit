"""Publish one explicitly authorized, fully verified SMKit pilot revision."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.blog_publisher import load_credentials


def fail(reason: str) -> None:
    raise SystemExit(f"HELD [{reason}]")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result_directory", type=Path)
    parser.add_argument("--confirm-single-publication", action="store_true", required=True)
    args = parser.parse_args()

    result_path = args.result_directory / "result.json"
    draft_path = args.result_directory / "draft.json"
    if not result_path.is_file() or not draft_path.is_file():
        fail("CONTROLLED_ARTIFACT_MISSING")

    result = json.loads(result_path.read_text(encoding="utf-8"))
    draft = json.loads(draft_path.read_text(encoding="utf-8"))
    required = {
        "status": "READY_FOR_EDITORIAL_REVIEW",
        "editorial_status": "EDITORIAL_CHECKS_PASSED",
    }
    if any(result.get(key) != value for key, value in required.items()):
        fail("CONTROLLED_GATE_INCOMPLETE")
    if result.get("claim_review", {}).get("status") != "CLAIM_REVIEW_PASSED":
        fail("CONTROLLED_CLAIM_REVIEW_INCOMPLETE")
    code_status = result.get("code_status")
    if code_status == "NOT_APPLICABLE":
        if not str(result.get("code_decision", "")).strip():
            fail("CONTROLLED_CODE_DECISION_MISSING")
    elif code_status != "CODE_VERIFIED":
        fail("CONTROLLED_CODE_GATE_INCOMPLETE")
    if result.get("reason_codes"):
        fail("CONTROLLED_REASON_CODES_PRESENT")

    title = str(draft.get("title", "")).strip()
    body = str(draft.get("body", "")).strip()
    if not title or not body or re.search(r"^#\s+", body, re.MULTILINE):
        fail("CONTROLLED_DRAFT_INVALID")
    from agent.editorial.editorial_gate import evaluate_editorial
    evidence_path = args.result_directory / 'evidence.json'
    if not evidence_path.is_file():
        fail('CONTROLLED_READER_VALUE_EVIDENCE_MISSING')
    editorial = evaluate_editorial(json.loads(evidence_path.read_text()), str(draft['title']), str(draft['body']))
    if editorial['status'] != 'EDITORIAL_CHECKS_PASSED':
        fail('CONTROLLED_CURRENT_EDITORIAL_GATE_FAILED')

    api_url, api_token = load_credentials()
    if not api_url or not api_token:
        fail("CONTROLLED_CREDENTIALS_MISSING")
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    with requests.Session() as session:
        session.trust_env = False
        created = session.post(
            api_url.rstrip("/") + "/projects",
            headers=headers,
            json={"title": title, "slug": slug, "body": body, "status": "draft", "publish": False},
            timeout=30,
        )
        if created.status_code not in (200, 201):
            details = created.json().get("errors", {}) if "application/json" in created.headers.get("Content-Type", "") else {}
            print(json.dumps({"status_code": created.status_code, "errors": details}, indent=2))
            fail("CONTROLLED_DRAFT_API_FAILED")
        post = created.json().get("data", {})
        post_id = post.get("id")
        content_hash = post.get("content_hash")
        if not post_id or not re.fullmatch(r"[a-f0-9]{64}", str(content_hash)):
            fail("CONTROLLED_REVISION_MISSING")

        record_hash = hashlib.sha256(result_path.read_bytes()).hexdigest()
        approved = session.post(
            api_url.rstrip("/") + f"/posts/{post_id}/approve",
            headers=headers,
            json={"content_hash": content_hash, "editorial_record_hash": record_hash},
            timeout=30,
        )
        if approved.status_code != 200:
            fail("CONTROLLED_APPROVAL_FAILED")
        published = session.post(
            api_url.rstrip("/") + f"/posts/{post_id}/publish",
            headers=headers,
            json={"content_hash": content_hash},
            timeout=30,
        )
        if published.status_code != 200:
            fail("CONTROLLED_PUBLICATION_FAILED")

    print(json.dumps({
        "status": "PUBLISHED_PENDING_LIVE_VERIFICATION",
        "id": post_id,
        "title": title,
        "slug": slug,
        "content_hash": content_hash,
        "editorial_record_hash": record_hash,
    }, indent=2))


if __name__ == "__main__":
    main()
