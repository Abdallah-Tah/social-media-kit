"""Stage 0: public publishing is closed until the verification contract is wired.

This is an application guard, not an OS security boundary. No environment
variable or missing configuration can open it. Research and local drafts do
not call this function. Authorized corrections use a separate audited tool.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
import uuid

REASON = "PUBLISHING_QUARANTINE"
ROOT = Path(__file__).resolve().parents[1]


class PublicationHeld(RuntimeError):
    reason_code = REASON


def require_publication(entrypoint: str) -> None:
    """Record a HELD outcome without content/credentials, then stop execution."""
    record = {
        "status": "HELD",
        "reason_code": REASON,
        "entrypoint": entrypoint,
        "at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    directory = ROOT / "state" / "quarantine"
    try:
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = directory / (uuid.uuid4().hex + ".json")
        with path.open("x", encoding="utf-8") as stream:
            json.dump(record, stream, sort_keys=True)
        path.chmod(0o600)
    except OSError:
        # An unwritable audit directory must never enable a publication.
        pass
    raise PublicationHeld(f"HELD [{REASON}]: {entrypoint}")
