#!/usr/bin/env python3
"""Distribute one browser-verified SMKit article to Facebook in French."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent.config import load_env

load_env()
from scripts.fb_poster import post_text
from scripts.social_copy import make_facebook_french_copy


def fail(reason: str) -> None:
    raise SystemExit(f"HELD [{reason}]")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result_directory", type=Path)
    parser.add_argument("--live-verification", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    draft_path = args.result_directory / "draft.json"
    if not draft_path.is_file() or not args.live_verification.is_file():
        fail("FACEBOOK_ARTIFACT_MISSING")
    draft = json.loads(draft_path.read_text(encoding="utf-8"))
    live = json.loads(args.live_verification.read_text(encoding="utf-8"))
    if live.get("status") != "LIVE_VERIFIED" or live.get("distribution_allowed") is not True:
        fail("FACEBOOK_LIVE_VERIFICATION_REQUIRED")

    title = str(draft.get("title", "")).strip()
    body = str(draft.get("body", "")).strip()
    url = str(live.get("url", "")).strip()
    revision_hash = str(live.get("revision_hash", "")).strip()
    if not title or not body or not url or len(revision_hash) != 64:
        fail("FACEBOOK_ARTIFACT_INVALID")

    state_dir = Path(os.environ.get("SMKIT_FACEBOOK_STATE_DIR", "state/facebook-distribution"))
    state_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
    state_path = state_dir / f"{revision_hash}.json"
    if state_path.is_file():
        previous = json.loads(state_path.read_text(encoding="utf-8"))
        if previous.get("status") == "DISTRIBUTED":
            print(json.dumps({"status": "ALREADY_DISTRIBUTED", "url": url}, indent=2))
            return

    message = make_facebook_french_copy(title, body, url)
    if args.dry_run:
        print(message)
        return
    result = post_text(message, link=url, live_verification_path=str(args.live_verification))
    if not result or not result.get("id"):
        fail("FACEBOOK_API_FAILED")
    state_path.write_text(json.dumps({
        "status": "DISTRIBUTED",
        "platform": "facebook_page",
        "language": "fr",
        "revision_hash": revision_hash,
        "url": url,
        "remote_id": result["id"],
    }, indent=2), encoding="utf-8")
    print(json.dumps({"status": "DISTRIBUTED", "url": url, "id": result["id"]}, indent=2))


if __name__ == "__main__":
    main()
