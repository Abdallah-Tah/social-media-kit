#!/usr/bin/env python3
"""Distribute one exact, browser-verified article to the configured Facebook Page."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent.config import load_env
from agent.editorial.delivery import DeliveryHeld, deliver_once
from agent.editorial.verification import content_hash

load_env()
from scripts import fb_poster
from scripts.social_copy import make_facebook_french_copy


def fail(reason):
    raise SystemExit(f'HELD [{reason}]')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('result_directory',type=Path)
    parser.add_argument('--live-verification',required=True,type=Path)
    parser.add_argument('--dry-run',action='store_true')
    args=parser.parse_args()
    draft=json.loads((args.result_directory/'draft.json').read_text())
    live=json.loads(args.live_verification.read_text())
    title,body=draft['title'].strip(),draft['body'].strip()
    revision=content_hash(title,body)
    if live.get('revision_hash')!=revision: fail('FACEBOOK_DRAFT_REVISION_MISMATCH')
    url=live.get('url','')
    if not url.startswith('https://www.buildwithabdallah.com/tutorials/'):
        fail('FACEBOOK_VERIFIED_URL_INVALID')
    state=Path(os.environ.get('SMKIT_FACEBOOK_STATE_DIR','state/facebook-distribution'))/(revision+'.json')
    # A historical completed receipt needs no new API calls or regenerated copy.
    if state.exists():
        prior=json.loads(state.read_text())
        if prior.get('status')=='DISTRIBUTED' and prior.get('url')==url:
            print(json.dumps({'status':'ALREADY_DISTRIBUTED','url':url}));return
    if (live.get('status')!='LIVE_VERIFIED' or live.get('distribution_allowed') is not True
            or live.get('rendered_body_verified') is not True):
        fail('FACEBOOK_LIVE_VERIFICATION_REQUIRED')
    if args.dry_run:
        print(make_facebook_french_copy(title,body,url));return
    destination=fb_poster.FB_PAGE_ID
    if not destination: fail('FACEBOOK_PAGE_ID_REQUIRED')
    def send(payload):
        result=fb_poster.post_text(payload['message'],link=url,live_verification_path=str(args.live_verification))
        if not result or not result.get('id'): raise DeliveryHeld('FACEBOOK_RECEIPT_MISSING')
        fb_poster.verify_post(result['id'],payload['message'])
        return {'id':result['id'],'url':url,'revision_hash':revision}
    from agent.editorial.automatic import reserve_day
    try:
        receipt=deliver_once(state,binding={'revision_hash':revision,'url':url,'destination':destination},
            prepare=lambda:{'message':make_facebook_french_copy(title,body,url)},send=send,before_send=lambda:reserve_day(revision))
    except DeliveryHeld as error: fail(str(error))
    print(json.dumps({'status':'DISTRIBUTED','url':url,'id':receipt['id']}))


if __name__=='__main__': main()
