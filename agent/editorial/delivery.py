"""Durable delivery receipts. Unknown remote outcomes never trigger blind retries."""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path


class DeliveryHeld(RuntimeError):
    pass


def save_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_suffix('.new')
    with temporary.open('w', encoding='utf-8') as stream:
        os.chmod(temporary, 0o600)
        json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    descriptor = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


@contextmanager
def locked(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.with_suffix('.lock').open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def deliver_once(path: Path, *, binding: dict, prepare, send, before_send=None) -> dict:
    """Freeze payload and journal BEFORE sending; persist only non-secret results.

    A timeout or process crash can mean the platform accepted the post. SENDING
    and UNCERTAIN therefore require explicit reconciliation, never another POST.
    """
    with locked(path):
        record = json.loads(path.read_text()) if path.exists() else None
        if record:
            if record.get('payload_sha256') != hashlib.sha256(json.dumps(record['payload'],sort_keys=True).encode()).hexdigest():
                raise DeliveryHeld('DELIVERY_PAYLOAD_CHANGED')
            if record.get('binding') != binding:
                raise DeliveryHeld('DELIVERY_BINDING_CHANGED')
            if record['status'] == 'DISTRIBUTED':
                return record['response']
            if record['status'] != 'PREPARED':
                raise DeliveryHeld('DELIVERY_RECONCILIATION_REQUIRED')
        else:
            payload = prepare()
            record = {'status': 'PREPARED', 'binding': binding, 'payload': payload,
                      'payload_sha256': hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()}
            save_json(path, record)
        if before_send is not None:
            before_send()
        record['status'] = 'SENDING'
        save_json(path, record)
        try:
            response = send(record['payload'])
            if not isinstance(response, dict) or not response.get('id'):
                raise DeliveryHeld('DELIVERY_RECEIPT_MISSING')
            record.update(status='DISTRIBUTED', response=response)
            save_json(path, record)
            return response
        except Exception:
            record['status'] = 'UNCERTAIN'
            save_json(path, record)
            raise DeliveryHeld('DELIVERY_RECONCILIATION_REQUIRED') from None
