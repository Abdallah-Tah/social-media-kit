#!/usr/bin/env python3
"""Telegram review and one-time controlled release for verified SMKit drafts."""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

import requests

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent.editorial.delivery import locked, save_json
from agent.editorial.release_validation import validate_release

from agent.config import ROOT
STATE_DIR = ROOT / "state" / "release-approvals"
BROWSER_PYTHON = Path("/home/abdaltm86/.local/share/smkit-browser-venv/bin/python")
OWNER_ID = "7520899464"


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def iso(stamp: dt.datetime) -> str:
    return stamp.isoformat().replace("+00:00", "Z")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fail(reason: str) -> None:
    raise SystemExit(f"HELD [{reason}]")


def load_environment() -> None:
    sys.path.insert(0, str(ROOT))
    from agent.config import load_env
    load_env()


def checked_directory(raw: Path) -> Path:
    target = raw.expanduser().resolve()
    try:
        target.relative_to(ROOT.resolve())
    except ValueError:
        fail("APPROVAL_RESULT_DIRECTORY_OUTSIDE_SMKIT")
    if not (target / "draft.json").is_file() or not (target / "result.json").is_file():
        fail("APPROVAL_ARTIFACT_MISSING")
    return target


def validate_candidate(directory: Path) -> tuple[dict, dict]:
    draft = json.loads((directory / "draft.json").read_text(encoding="utf-8"))
    result = json.loads((directory / "result.json").read_text(encoding="utf-8"))
    required = {
        "status": "READY_FOR_EDITORIAL_REVIEW",
        "editorial_status": "EDITORIAL_CHECKS_PASSED",
    }
    if any(result.get(key) != value for key, value in required.items()):
        fail("APPROVAL_GATE_INCOMPLETE")
    if result.get("claim_review", {}).get("status") != "CLAIM_REVIEW_PASSED":
        fail("APPROVAL_CLAIM_REVIEW_INCOMPLETE")
    code_status = result.get("code_status")
    if code_status == "NOT_APPLICABLE":
        if not str(result.get("code_decision", "")).strip():
            fail("APPROVAL_CODE_DECISION_MISSING")
    elif code_status != "CODE_VERIFIED":
        fail("APPROVAL_CODE_GATE_INCOMPLETE")
    if result.get("reason_codes"):
        fail("APPROVAL_REASON_CODES_PRESENT")
    from agent.editorial.editorial_gate import evaluate_editorial
    evidence_path = directory / "evidence.json"
    if not evidence_path.is_file():
        fail("APPROVAL_READER_VALUE_EVIDENCE_MISSING")
    editorial = evaluate_editorial(json.loads(evidence_path.read_text()), draft['title'], draft['body'])
    if editorial['status'] != 'EDITORIAL_CHECKS_PASSED':
        fail("APPROVAL_CURRENT_EDITORIAL_GATE_FAILED")
    if not str(draft.get("title", "")).strip() or not str(draft.get("body", "")).strip():
        fail("APPROVAL_DRAFT_INVALID")
    try:
        validate_release(directory)
    except ValueError as error:
        fail(str(error))
    return draft, result


def state_path(request_id: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{12}", request_id):
        fail("APPROVAL_ID_INVALID")
    return STATE_DIR / f"{request_id}.json"


def save(path: Path, record: dict) -> None:
    save_json(path, record)


def links_from_body(body: str) -> list[str]:
    links = re.findall(r"https://[^\s)\]>]+", body)
    return list(dict.fromkeys(link.rstrip(".,") for link in links))[:4]


def review_text(draft: dict, result: dict, request_id: str, expires_at: str) -> str:
    title = str(draft["title"]).strip()
    body = re.sub(r"```.*?```", "", str(draft["body"]), flags=re.S)
    prose = re.sub(r"[#*`>]", "", body)
    prose = " ".join(prose.split())[:480]
    sources = links_from_body(str(draft["body"]))
    source_block = "\n".join(f"• {url}" for url in sources) or "• Recorded in the claim-review artifact"
    return (
        "SMKit release review\n\n"
        f"Title: {title}\n\n"
        f"Preview: {prose}\n\n"
        f"Reader gain: {result.get('editorial', {}).get('reader_value', {}).get('takeaway', 'Review the practical takeaway in the draft')}\n\n"
        "Gates:\n"
        f"• Claims: {result['claim_review']['status']}\n"
        f"• Code: {result['code_status']}\n"
        f"• Editorial: {result['editorial_status']}\n\n"
        f"Sources:\n{source_block}\n\n"
        f"Approval: {request_id}\nExpires: {expires_at}\n\n"
        "Approve publishes this exact revision, verifies the live page, then sends Telegram and French Facebook."
    )[:3900]


def telegram(method: str, payload: dict) -> dict:
    token = os.environ.get("TELEGRAM_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        fail("APPROVAL_TELEGRAM_TOKEN_MISSING")
    response = requests.post(
        f"https://api.telegram.org/bot{token}/{method}", json=payload, timeout=20)
    data = response.json()
    if not response.ok or not data.get("ok"):
        fail("APPROVAL_TELEGRAM_API_FAILED")
    return data


def request_review(directory: Path, hours: int, dry_run: bool) -> None:
    directory = checked_directory(directory)
    draft, result = validate_candidate(directory)
    request_id = secrets.token_hex(6)
    expiry = now() + dt.timedelta(hours=hours)
    record = {
        "version": 1,
        "request_id": request_id,
        "status": "PENDING",
        "result_directory": str(directory.relative_to(ROOT)),
        "draft_sha256": digest(directory / "draft.json"),
        "result_sha256": digest(directory / "result.json"),
        "evidence_sha256": digest(directory / "evidence.json"),
        "candidate_revision_hash": result.get("revision_hash"),
        "title": str(draft["title"]).strip(),
        "requested_at": iso(now()),
        "expires_at": iso(expiry),
        "telegram_chat_id": OWNER_ID,
    }
    text = review_text(draft, result, request_id, record["expires_at"])
    if dry_run:
        print(text)
        return
    buttons = [[
        {"text": "✅ Approve", "callback_data": f"smkit:approve:{request_id}"},
        {"text": "⏸ Hold", "callback_data": f"smkit:hold:{request_id}"},
        {"text": "❌ Reject", "callback_data": f"smkit:reject:{request_id}"},
    ]]
    with locked(STATE_DIR / 'request-index.json'):
        for candidate in STATE_DIR.glob('*.json'):
            old=json.loads(candidate.read_text())
            if old.get('candidate_revision_hash')!=record['candidate_revision_hash']:
                continue
            if old.get('status') in {'REQUESTING','REVIEW_DELIVERY_UNCERTAIN'}:
                fail('APPROVAL_DELIVERY_RECONCILIATION_REQUIRED')
            if old.get('status')=='PENDING' and now()<=dt.datetime.fromisoformat(old['expires_at'].replace('Z','+00:00')):
                print(json.dumps({'status':'ALREADY_PENDING','request_id':old['request_id']}));return
        record['status']='REQUESTING'
        save(state_path(request_id),record)
        try:
            sent=telegram('sendMessage',{'chat_id':OWNER_ID,'text':text,
                'disable_web_page_preview':True,'reply_markup':{'inline_keyboard':buttons}})
            record.update(status='PENDING',telegram_message_id=sent['result']['message_id'])
            save(state_path(request_id),record)
        except (Exception,SystemExit):
            record['status']='REVIEW_DELIVERY_UNCERTAIN'
            save(state_path(request_id),record)
            fail('APPROVAL_DELIVERY_RECONCILIATION_REQUIRED')
    print(json.dumps({'status':'PENDING','request_id':request_id},indent=2))


def load_locked(request_id: str):
    path = state_path(request_id)
    if not path.is_file():
        fail("APPROVAL_NOT_FOUND")
    lock_path = path.with_suffix(".lock")
    lock_path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    lock = lock_path.open("a+")
    fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
    return path, lock, json.loads(path.read_text(encoding="utf-8"))


def verify_unchanged(record: dict) -> Path:
    directory = checked_directory(ROOT / record["result_directory"])
    if (digest(directory / "draft.json") != record["draft_sha256"]
            or digest(directory / "result.json") != record["result_sha256"]):
        fail("APPROVAL_ARTIFACT_CHANGED")
    if record.get('evidence_sha256') and digest(directory/'evidence.json')!=record['evidence_sha256']:
        fail('APPROVAL_EVIDENCE_CHANGED')
    validate_candidate(directory)
    approved=record.get('approved_at')
    valid_prior_approval=approved and dt.datetime.fromisoformat(approved.replace('Z','+00:00'))<=dt.datetime.fromisoformat(record['expires_at'].replace('Z','+00:00'))
    if not valid_prior_approval and now() > dt.datetime.fromisoformat(record["expires_at"].replace("Z", "+00:00")):
        fail("APPROVAL_EXPIRED")
    return directory


def json_from_output(output: str) -> dict:
    start = output.find("{")
    end = output.rfind("}")
    if start < 0 or end < start:
        return {}
    try:
        return json.loads(output[start:end + 1])
    except json.JSONDecodeError:
        return {}


def run_checked(command: list[str], reason: str) -> str:
    try:
        process = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, timeout=600)
    except subprocess.TimeoutExpired:
        fail(reason+'_TIMEOUT')
    if process.returncode:
        sys.stderr.write(process.stdout + process.stderr)
        fail(reason)
    return process.stdout


def publish_and_distribute(record: dict, path: Path, directory: Path, browser_python=None) -> dict:
    from agent.editorial.series_social import is_series, reviewed_copy
    draft = json.loads((directory / 'draft.json').read_text())
    if is_series(draft['title']):
        reviewed_copy(draft['title'], draft['body'])
    if not record.get("publication"):
        output = run_checked([
            sys.executable, str(ROOT / "scripts" / "controlled_release.py"),
            str(directory), "--confirm-single-publication",
        ], "APPROVED_PUBLICATION_FAILED")
        publication = json_from_output(output)
        if publication.get("status") != "PUBLISHED_PENDING_LIVE_VERIFICATION":
            fail("APPROVED_PUBLICATION_RESULT_INVALID")
        record["publication"] = publication
        record["status"] = "PUBLISHED_PENDING_LIVE_VERIFICATION"
        save(path, record)

    publication = record["publication"]
    url = f"https://www.buildwithabdallah.com/tutorials/{publication['slug']}"
    if record.get('live_verification_path'):
        cached=json.loads((ROOT/record['live_verification_path']).read_text())
        if cached.get('rendered_body_verified') is not True:
            record.pop('live_verification_path',None)
    if not record.get("live_verification_path"):
        output = run_checked([
            str(browser_python or BROWSER_PYTHON), str(ROOT / "scripts" / "verify_live_page.py"), url,
            "--title", publication["title"], "--revision-hash", publication["content_hash"],
            "--draft-path", str(directory/"draft.json"),
        ], "APPROVED_LIVE_VERIFICATION_FAILED")
        match = re.search(r"^Result:\s*(.+)$", output, re.M)
        if not match:
            fail("APPROVED_LIVE_RESULT_MISSING")
        live_path = (ROOT / match.group(1).strip()).resolve()
        live = json.loads(live_path.read_text(encoding="utf-8"))
        if live.get("status") != "LIVE_VERIFIED" or live.get("revision_hash") != publication["content_hash"]:
            fail("APPROVED_LIVE_RESULT_INVALID")
        record["live_verification_path"] = str(live_path.relative_to(ROOT))
        record["status"] = "LIVE_VERIFIED"
        save(path, record)

    live_path = ROOT / record["live_verification_path"]
    if not record.get("telegram_distributed"):
        message = f"Published: {publication['title']}\n\n{url}"
        output = run_checked([
            sys.executable, str(ROOT / "scripts" / "telegram_poster.py"), message,
            "--live-verification", str(live_path),
        ], "APPROVED_TELEGRAM_DISTRIBUTION_FAILED")
        record["telegram_distributed"] = "Posted to Telegram" in output
        save(path, record)
    if not record.get("facebook_distributed"):
        output = run_checked([
            sys.executable, str(ROOT / "scripts" / "facebook_from_article.py"),
            str(directory), "--live-verification", str(live_path),
        ], "APPROVED_FACEBOOK_DISTRIBUTION_FAILED")
        result = json_from_output(output)
        record["facebook_distributed"] = result.get("status") in {"DISTRIBUTED", "ALREADY_DISTRIBUTED"}
        if result.get("id"): record["facebook_post_id"] = result["id"]
        save(path, record)
    if not record.get("telegram_distributed") or not record.get("facebook_distributed"):
        fail("APPROVED_DISTRIBUTION_INCOMPLETE")
    if record.get('linkedin_member_id') and not record.get('linkedin_post_id'):
        from agent.editorial.linkedin import distribute_article
        draft = json.loads((directory / 'draft.json').read_text())
        live = json.loads(live_path.read_text())
        receipt = distribute_article(draft, live, publication, record['linkedin_member_id'],
                                     ROOT / 'state/linkedin-distribution')
        record['linkedin_post_id'] = receipt['id']
        save(path, record)
    record["status"] = "DISTRIBUTED"
    record["completed_at"] = iso(now())
    save(path, record)
    return record


def decide(action: str, request_id: str, actor: str) -> None:
    if actor != f"telegram:{OWNER_ID}":
        fail("APPROVAL_ACTOR_UNAUTHORIZED")
    path, lock, record = load_locked(request_id)
    try:
        if record.get("status") == "DISTRIBUTED":
            print(json.dumps({"status": "ALREADY_DISTRIBUTED", "request_id": request_id}, indent=2))
            return
        if record.get("status") not in {"PENDING", "APPROVED", "PUBLISHED_PENDING_LIVE_VERIFICATION", "LIVE_VERIFIED"}:
            fail("APPROVAL_ALREADY_DECIDED")
        directory = verify_unchanged(record)
        if action in {"hold", "reject"}:
            record["status"] = "HELD" if action == "hold" else "REJECTED"
            record["decided_at"] = iso(now())
            record["decided_by"] = actor
            save(path, record)
            print(json.dumps({"status": record["status"], "request_id": request_id}, indent=2))
            return
        record["status"] = "APPROVED"
        record["approved_at"] = record.get("approved_at") or iso(now())
        record["approved_by"] = actor
        save(path, record)
        completed = publish_and_distribute(record, path, directory)
        print(json.dumps({
            "status": completed["status"],
            "request_id": request_id,
            "url": f"https://www.buildwithabdallah.com/tutorials/{completed['publication']['slug']}",
        }, indent=2))
    finally:
        fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        lock.close()


def show(request_id: str) -> None:
    record = json.loads(state_path(request_id).read_text(encoding="utf-8"))
    safe = {key: record.get(key) for key in (
        "request_id", "status", "title", "requested_at", "expires_at",
        "approved_at", "completed_at", "telegram_distributed", "facebook_distributed")}
    print(json.dumps(safe, indent=2))


def main() -> None:
    load_environment()
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    request_parser = sub.add_parser("request")
    request_parser.add_argument("result_directory", type=Path)
    request_parser.add_argument("--expires-hours", type=int, default=24, choices=range(1, 73))
    request_parser.add_argument("--dry-run", action="store_true")
    for action in ("approve", "hold", "reject"):
        decision = sub.add_parser(action)
        decision.add_argument("request_id")
        decision.add_argument("--actor", required=True)
    status_parser = sub.add_parser("status")
    status_parser.add_argument("request_id")
    args = parser.parse_args()
    if args.command == "request":
        request_review(args.result_directory, args.expires_hours, args.dry_run)
    elif args.command == "status":
        show(args.request_id)
    else:
        decide(args.command, args.request_id, args.actor)


if __name__ == "__main__":
    main()
