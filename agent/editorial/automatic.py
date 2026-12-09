"""Owner-scoped automatic releases with a shared one-per-day reservation."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo

from agent.config import ROOT
from .delivery import locked, save_json
from .release_validation import validate_release
from .verification import content_hash, timestamp

DEFAULT_POLICY=Path.home()/'.config/social-media-kit/automatic.json'


def policy_path():
    return Path(os.environ.get('SMKIT_AUTOMATIC_POLICY',str(DEFAULT_POLICY))).expanduser()


def load_policy():
    path=policy_path()
    if not path.exists(): return {'enabled':False}
    if path.stat().st_mode & 0o077: raise ValueError('AUTOMATIC_POLICY_PERMISSIONS_UNSAFE')
    policy=json.loads(path.read_text())
    if policy.get('enabled') is not True: return policy
    if (policy.get('authorization')!='owner_verified_daily_release_v1'
            or policy.get('max_posts_per_day')!=1
            or policy.get('timezone')!='America/New_York'
            or policy.get('website_host')!='www.buildwithabdallah.com'
            or policy.get('facebook_page_id')!='1101440786392389'
            or not policy.get('telegram_destination')):
        raise ValueError('AUTOMATIC_POLICY_SCOPE_INVALID')
    if 'linkedin_member_id' in policy:
        member_id = policy['linkedin_member_id']
        if not isinstance(member_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', member_id):
            raise ValueError('AUTOMATIC_LINKEDIN_MEMBER_INVALID')
    if 'beginner_series' in policy and not isinstance(policy['beginner_series'], bool):
        raise ValueError('AUTOMATIC_SERIES_SETTING_INVALID')
    return policy


def state_root():
    return Path(ROOT)/'state/automatic-releases'


def historical_records():
    for path in (Path(ROOT)/'state/release-approvals').glob('*.json'):
        yield path.stem,json.loads(path.read_text())


def historical_daily_revision(day,policy):
    revisions=set()
    for _,record in historical_records():
        completed=timestamp(record.get('completed_at'))
        if completed and completed.astimezone(ZoneInfo(policy['timezone'])).date().isoformat()==day:
            revision=record.get('publication',{}).get('content_hash')
            if not revision: raise ValueError('AUTOMATIC_HISTORICAL_RECEIPT_INCOMPLETE')
            revisions.add(revision)
    return revisions


def reserve_day(revision, policy=None, now=None):
    """Called by the shared release path, including legacy human approvals.

    A reservation remains consumed after any uncertain outcome. Recovery of the
    same revision is allowed; releasing another article must wait or reconcile.
    """
    policy=load_policy() if policy is None else policy
    if policy.get('enabled') is not True: return
    if (state_root()/'control/rollback-hold.json').exists():
        raise ValueError('AUTOMATIC_ROLLBACK_HOLD')
    day=(now or dt.datetime.now(dt.timezone.utc)).astimezone(ZoneInfo(policy['timezone'])).date().isoformat()
    path=state_root()/'budget'/f'{day}.json'
    with locked(path):
        if historical_daily_revision(day,policy)-{revision}:
            raise ValueError('AUTOMATIC_DAILY_LIMIT')
        if path.exists():
            old=json.loads(path.read_text())
            if old['revision_hash']!=revision: raise ValueError('AUTOMATIC_DAILY_LIMIT')
            return
        save_json(path,{'revision_hash':revision,'editorial_day':day,'status':'RESERVED'})


def preflight(policy=None,now=None):
    policy=load_policy() if policy is None else policy
    if policy.get('enabled') is not True: return {'status':'DISABLED'}
    if (state_root()/'control/rollback-hold.json').exists():
        return {'status':'ROLLBACK_REQUESTED','automatic_posting':'PAUSED_FOR_REVIEW'}
    day=(now or dt.datetime.now(dt.timezone.utc)).astimezone(ZoneInfo(policy['timezone'])).date().isoformat()
    for path in state_root().glob('*.json'):
        record=json.loads(path.read_text())
        if record.get('status')!='DISTRIBUTED' or record.get('owner_notified') is not True:
            return {'status':'RECOVERY_REQUIRED','revision_hash':record['revision_hash']}
    for request_id,record in historical_records():
        if record.get('status') in {'APPROVED','PUBLISHED_PENDING_LIVE_VERIFICATION','LIVE_VERIFIED'}:
            return {'status':'LEGACY_RELEASE_RECONCILIATION_REQUIRED','request_id':request_id}
    if historical_daily_revision(day,policy) or (state_root()/'budget'/f'{day}.json').exists(): return {'status':'DAILY_LIMIT','editorial_day':day}
    status = {'status':'READY','editorial_day':day}
    if policy.get('beginner_series'):
        from .series import next_lesson
        lesson = next_lesson(state_root())
        if lesson is not None:
            status['series_lesson'] = lesson
    return status


def check_destinations(policy):
    from urllib.parse import urlsplit
    from scripts.blog_publisher import load_credentials
    from scripts.telegram_poster import _chat_id
    api_url,_=load_credentials()
    if urlsplit(api_url).hostname!=policy['website_host']:
        raise ValueError('AUTOMATIC_WEBSITE_MISMATCH')
    if os.environ.get('FB_PAGE_ID')!=policy['facebook_page_id']:
        raise ValueError('AUTOMATIC_FACEBOOK_PAGE_MISMATCH')
    if str(_chat_id())!=str(policy['telegram_destination']):
        raise ValueError('AUTOMATIC_TELEGRAM_DESTINATION_MISMATCH')
    if policy.get('linkedin_member_id'):
        from .linkedin import member_credentials
        member_credentials(policy['linkedin_member_id'])


def automatic_release(directory):
    policy=load_policy()
    if policy.get('enabled') is not True: raise ValueError('AUTOMATIC_NOT_ENABLED')
    if (state_root()/'control/rollback-hold.json').exists():
        raise ValueError('AUTOMATIC_ROLLBACK_HOLD')
    directory=Path(directory).resolve()
    try: directory.relative_to((Path(ROOT)/'state').resolve())
    except ValueError: raise ValueError('AUTOMATIC_CANDIDATE_OUTSIDE_STATE') from None
    draft,result=validate_release(directory)
    revision=content_hash(draft['title'].strip(),draft['body'].strip())
    path=state_root()/(revision+'.json')
    with locked(state_root()/'index.json'):
        record=json.loads(path.read_text()) if path.exists() else None
        if record and record.get('status')=='DISTRIBUTED':
            from .owner_receipt import notify_owner
            notify_owner(record,path)
            return {'status':'ALREADY_DISTRIBUTED','revision_hash':revision}
        check_destinations(policy)
        if record is None:
            available=preflight(policy)
            if available['status']!='READY': return available
            lesson = available.get('series_lesson')
            if lesson and draft['title'].strip() != lesson[1]:
                raise ValueError('AUTOMATIC_SERIES_CHAPTER_MISMATCH')
            validate_release(directory,fresh=True)
            reviewed=timestamp(result['claim_review'].get('reviewed_at'))
            age=dt.datetime.now(dt.timezone.utc)-reviewed if reviewed else None
            if age is None or age<dt.timedelta() or age>dt.timedelta(hours=24):
                raise ValueError('AUTOMATIC_FRESH_CLAIM_REVIEW_REQUIRED')
            record={'status':'AUTHORIZED_AUTOMATIC','revision_hash':revision,
                'authorization':{'mode':'owner_policy','policy_sha256':hashlib.sha256(policy_path().read_bytes()).hexdigest()},
                'result_directory':str(directory.relative_to(Path(ROOT).resolve())),
                'artifact_hashes':{name:hashlib.sha256((directory/name).read_bytes()).hexdigest()
                    for name in ('draft.json','result.json','evidence.json')}}
            if lesson:
                record['series_chapter'] = lesson[0]
            if policy.get('linkedin_member_id'):
                record['linkedin_member_id'] = policy['linkedin_member_id']
            # Journal before any public action; no forged Telegram approval.
            save_json(path,record)
        if record['result_directory']!=str(directory.relative_to(Path(ROOT).resolve())):
            raise ValueError('AUTOMATIC_CANDIDATE_CHANGED')
        if record['authorization']['policy_sha256']!=hashlib.sha256(policy_path().read_bytes()).hexdigest():
            raise ValueError('AUTOMATIC_POLICY_CHANGED')
        for name,digest in record['artifact_hashes'].items():
            if hashlib.sha256((directory/name).read_bytes()).hexdigest()!=digest:
                raise ValueError('AUTOMATIC_ARTIFACT_CHANGED')
        from scripts.telegram_release_approval import publish_and_distribute
        from .owner_receipt import notify_owner
        try:
            completed=publish_and_distribute(record,path,directory,browser_python=policy.get('browser_python'))
        except (Exception,SystemExit):
            # Save partial publication visibility for the owner before holding.
            notify_owner(record,path)
            raise
        notify_owner(completed,path)
        return {'status':completed['status'],'revision_hash':revision,
            'url':'https://www.buildwithabdallah.com/tutorials/'+completed['publication']['slug']}
