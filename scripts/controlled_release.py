"""Release an exact verified revision through a durable, resumable journal."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent.editorial.delivery import locked, save_json
from agent.editorial.release_validation import validate_release
from agent.editorial.verification import content_hash
from scripts.blog_publisher import load_credentials


def fail(reason):
    raise SystemExit(f'HELD [{reason}]')


def release(directory):
    directory=Path(directory).resolve()
    try:
        draft,result=validate_release(directory)
    except (ValueError,FileNotFoundError,KeyError) as error:
        fail(str(error) if isinstance(error,ValueError) else 'CONTROLLED_ARTIFACT_MISSING')
    title,body=draft['title'].strip(),draft['body'].strip()
    revision=content_hash(title,body)
    journal=directory/'release-journal.json'
    with locked(journal):
        artifacts={name:hashlib.sha256((directory/name).read_bytes()).hexdigest() for name in ('draft.json','result.json','evidence.json')}
        state=json.loads(journal.read_text()) if journal.exists() else {'status':'NEW','revision_hash':revision,'artifact_hashes':artifacts}
        if state.get('artifact_hashes')!=artifacts: fail('CONTROLLED_ARTIFACT_CHANGED')
        if state.get('revision_hash')!=revision: fail('CONTROLLED_JOURNAL_REVISION_CHANGED')
        if state['status']=='PUBLISHED': return state['publication']
        if state['status']=='CREATING': fail('CONTROLLED_CREATE_RECONCILIATION_REQUIRED')
        if state['status']=='NEW':
            try: validate_release(directory,fresh=True)
            except ValueError as error: fail(str(error))
        api_url,api_token=load_credentials()
        if not api_url or not api_token: fail('CONTROLLED_CREDENTIALS_MISSING')
        headers={'Authorization':'Bearer '+api_token,'Accept':'application/json'}
        slug=re.sub(r'[^a-z0-9]+','-',title.lower()).strip('-')
        record_hash=hashlib.sha256((directory/'result.json').read_bytes()).hexdigest()
        with requests.Session() as session:
            session.trust_env=False
            try:
                if state['status']=='NEW':
                    from agent.editorial.automatic import reserve_day
                    reserve_day(revision)
                    state['status']='CREATING';save_json(journal,state)
                    response=session.post(api_url.rstrip('/')+'/projects',headers=headers,
                        json={'title':title,'slug':slug,'body':body,'status':'draft','publish':False},timeout=(5,30))
                    if response.status_code not in (200,201): fail('CONTROLLED_CREATE_RECONCILIATION_REQUIRED')
                    post=response.json().get('data',{})
                    if not post.get('id'): fail('CONTROLLED_CREATE_RECONCILIATION_REQUIRED')
                    state.update(status='DRAFT_CREATED',post_id=post['id'],api_hash=post.get('content_hash'))
                    save_json(journal,state)
                if state.get('api_hash')!=revision: fail('CONTROLLED_API_REVISION_MISMATCH')
                post_id=state['post_id']
                if state['status']=='PUBLISHING':
                    response=session.get(api_url.rstrip('/')+f'/posts/{post_id}',headers=headers,timeout=(5,20))
                    post=response.json().get('data',{}) if response.status_code==200 else {}
                    if post.get('content_hash')!=revision or not (post.get('status')=='published' or post.get('published') is True):
                        fail('CONTROLLED_PUBLISH_RECONCILIATION_REQUIRED')
                else:
                    approved=session.post(api_url.rstrip('/')+f'/posts/{post_id}/approve',headers=headers,
                        json={'content_hash':revision,'editorial_record_hash':record_hash},timeout=(5,30))
                    if approved.status_code!=200: fail('CONTROLLED_APPROVAL_FAILED')
                    from agent.editorial.automatic import reserve_day
                    reserve_day(revision)
                    state['status']='PUBLISHING';save_json(journal,state)
                    published=session.post(api_url.rstrip('/')+f'/posts/{post_id}/publish',headers=headers,
                        json={'content_hash':revision},timeout=(5,30))
                    if published.status_code!=200: fail('CONTROLLED_PUBLISH_RECONCILIATION_REQUIRED')
            except requests.RequestException:
                fail('CONTROLLED_REMOTE_OUTCOME_UNCERTAIN')
        publication={'status':'PUBLISHED_PENDING_LIVE_VERIFICATION','id':post_id,'title':title,
            'slug':slug,'content_hash':revision,'draft_revision_hash':result['revision_hash'],
            'editorial_record_hash':record_hash}
        state.update(status='PUBLISHED',publication=publication);save_json(journal,state)
        return publication


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('result_directory',type=Path)
    parser.add_argument('--confirm-single-publication',action='store_true',required=True)
    args=parser.parse_args()
    print(json.dumps(release(args.result_directory),indent=2))


if __name__=='__main__': main()
