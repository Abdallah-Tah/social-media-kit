"""Private, durable post-publication receipts for the owner, separate from promotion."""
from __future__ import annotations

import hashlib
import json
import os
import re

import requests

from .delivery import DeliveryHeld, deliver_once, save_json

OWNER_ID = '7520899464'


def send_owner(payload):
    token=os.environ.get('TELEGRAM_TOKEN') or os.environ.get('TELEGRAM_BOT_TOKEN')
    if not token: raise DeliveryHeld('OWNER_TELEGRAM_TOKEN_MISSING')
    try:
        response=requests.post(f'https://api.telegram.org/bot{token}/sendMessage',
            json=payload,timeout=(5,20))
        data=response.json();message=data.get('result',{})
        if (not response.ok or not data.get('ok') or not message.get('message_id')
                or str(message.get('chat',{}).get('id'))!=OWNER_ID
                or message.get('text')!=payload['text']):
            raise DeliveryHeld('OWNER_TELEGRAM_RECEIPT_INVALID')
        return {'id':str(message['message_id']),'chat_id':OWNER_ID}
    except requests.RequestException:
        raise DeliveryHeld('OWNER_TELEGRAM_OUTCOME_UNCERTAIN') from None


def notify_owner(record,path):
    """Notify on completed or partially published releases; never repeat publication."""
    from .automatic import state_root
    publication=record.get('publication')
    if not publication: return
    revision=record['revision_hash']
    if not re.fullmatch('[a-f0-9]{64}',revision): raise ValueError('OWNER_RELEASE_ID_INVALID')
    slug=publication['slug']
    if not re.fullmatch('[a-z0-9-]+',slug): raise ValueError('OWNER_PUBLICATION_SLUG_INVALID')
    complete=record.get('status')=='DISTRIBUTED'
    progress={'complete':complete,'website':publication['id'],
        'telegram':record.get('telegram_distributed') is True,
        'facebook':record.get('facebook_distributed') is True}
    linkedin_line = ''
    if record.get('linkedin_member_id'):
        linkedin_id = record.get('linkedin_post_id', '')
        progress['linkedin'] = linkedin_id
        linkedin_line = '\nLinkedIn: not confirmed'
        if re.fullmatch(r'urn:li:(?:ugcPost|share):[0-9]+', linkedin_id):
            linkedin_line = '\nLinkedIn: published\nhttps://www.linkedin.com/feed/update/' + linkedin_id
    phase=hashlib.sha256(json.dumps(progress,sort_keys=True).encode()).hexdigest()[:16]
    title=str(publication['title']).replace('\n',' ')[:500]
    facebook_id=record.get('facebook_post_id','')
    facebook_link=''
    if re.fullmatch(r'1101440786392389_[0-9]+',str(facebook_id)):
        facebook_link='\nhttps://www.facebook.com/'+str(facebook_id)
    text=(('SMKit posted automatically' if complete else 'SMKit partially published — held')
        +f'\n\n{title}\n\nWebsite: https://www.buildwithabdallah.com/tutorials/{slug}'
        +'\nFacebook: '+('published'+facebook_link if progress['facebook'] else 'not confirmed')
        +linkedin_line
        +'\nTelegram channel: '+('posted' if progress['telegram'] else 'not confirmed')
        +'\nVerification: '+('all publication gates passed' if complete else 'incomplete; no new release until resolved')
        +f'\n\nRelease: {revision[:12]}'
        +f'\nTo request rollback, reply: Rollback {revision[:12]}'
        +'\nA rollback request pauses automatic posting for review. It does not delete posts immediately.')
    receipt=deliver_once(state_root()/'owner-receipts'/f'{revision}-{phase}.json',
        binding={'release':revision,'owner':OWNER_ID,'progress':progress},
        prepare=lambda:{'chat_id':OWNER_ID,'text':text,'disable_web_page_preview':True},send=send_owner)
    if complete: record['owner_notified']=True
    record['owner_notification_message_id']=receipt['id']
    save_json(path,record)


def request_rollback(release_id,actor):
    """Owner request only: pause new work and preserve all receipts for review."""
    from .automatic import state_root
    from .delivery import locked
    if actor!='telegram:'+OWNER_ID: raise ValueError('ROLLBACK_ACTOR_UNAUTHORIZED')
    if not re.fullmatch(r'(?:[a-f0-9]{12}|[a-f0-9]{64})',release_id):
        raise ValueError('ROLLBACK_RELEASE_ID_INVALID')
    with locked(state_root()/'index.json'):
        matches=list(state_root().glob(release_id+'*.json'))
        if len(matches)!=1: raise ValueError('ROLLBACK_RELEASE_NOT_UNIQUE_OR_MISSING')
        record=json.loads(matches[0].read_text())
        if not record.get('publication'): raise ValueError('ROLLBACK_RELEASE_NOT_PUBLISHED')
        request={'status':'ROLLBACK_REQUESTED','revision_hash':record['revision_hash'],
            'requested_by':actor,'publication':record['publication']}
        destination=state_root()/'rollback-requests'/(record['revision_hash']+'.json')
        if not destination.exists(): save_json(destination,request)
        save_json(state_root()/'control/rollback-hold.json',request)
        return {'status':'ROLLBACK_REQUESTED','release_id':record['revision_hash'][:12],
            'automatic_posting':'PAUSED_FOR_REVIEW','public_posts_deleted':False}
