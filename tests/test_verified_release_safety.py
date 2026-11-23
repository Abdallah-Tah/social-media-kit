"""Regression tests for verified automatic releases. No real network credentials."""
import datetime as dt
import hashlib
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from agent.editorial import automatic, delivery, live_verification
from agent.editorial.release_validation import validate_release
from agent.editorial.verification import content_hash
from scripts import controlled_release as controlled
from scripts import telegram_release_approval as approval


@pytest.fixture
def candidate(tmp_path):
    directory=tmp_path/'state'/'candidate';directory.mkdir(parents=True)
    title='A focused migration decision'
    body='## Summary\n\n'+('Use an architecture-specific migration test instead of a universal upgrade checklist. '*8)+'\n\n## What to do\n\n- For server-rendered applications, reproduce a hydration mismatch caused by a timestamp in staging and capture the browser warning before approving the upgrade.\n- For client-rendered applications, test a transition-driven search interaction with a large result list and capture input responsiveness while the list updates.\n\n## Sources\n\n[Python official documentation](https://docs.python.org/3/)\n'
    now=dt.datetime.now(dt.timezone.utc).isoformat()
    evidence={'schema_version':1,'content_type':'analysis','content_hash':content_hash(title,body),
        'event_at':None,'source_published_at':now,'collected_at':now,'article_published_at':None,
        'sources':[{'id':'source1','url':'https://docs.python.org/3/','source_published_at':now,'excerpt':'An architecture-specific migration test is useful.'}],
        'claims':[{'id':'claim1','text':'Use an architecture-specific migration test instead of a universal upgrade checklist.','classification':'primary_source','source_ids':['source1']}],
        'reader_value':{'gain_type':'decide','takeaway':'Choose a migration test based on whether your application uses server rendered hydration or client rendering.',
            'beyond_announcement':'This checklist maps two application architectures to different reproducible review tasks rather than restating release features.',
            'section_heading':'What to do','revision_hash':content_hash(title,body)}}
    result={'status':'READY_FOR_EDITORIAL_REVIEW','revision_hash':content_hash(title,body),
        'editorial_status':'EDITORIAL_CHECKS_PASSED','code_status':'NOT_APPLICABLE','code_decision':'No executable examples',
        'reason_codes':[],'claim_review':{'status':'CLAIM_REVIEW_PASSED','revision_hash':content_hash(title,body),
            'evidence_sha256':hashlib.sha256(json.dumps(evidence,sort_keys=True).encode()).hexdigest(),'reviewed_at':now}}
    for name,value in [('draft.json',{'title':title,'body':body}),('evidence.json',evidence),('result.json',result)]:
        (directory/name).write_text(json.dumps(value))
    return directory


def test_exact_gate_and_canonical_hash(candidate):
    draft,result=validate_release(candidate,fresh=True)
    assert content_hash(draft['title'],draft['body'])==result['revision_hash']
    assert content_hash(draft['title'].strip(),draft['body'].strip())!=result['revision_hash']


@pytest.mark.parametrize('file,field,value,reason',[
    ('draft.json','body','Edited after verification','REVISION_MISMATCH'),
    ('result.json','revision_hash','0'*64,'REVISION_MISMATCH'),
    ('evidence.json','content_type','tip','EVIDENCE_CHANGED'),
])
def test_changed_artifact_held(candidate,file,field,value,reason):
    path=candidate/file;data=json.loads(path.read_text());data[field]=value;path.write_text(json.dumps(data))
    with pytest.raises(ValueError,match=reason):validate_release(candidate)


def test_delivery_intent_precedes_network(tmp_path):
    path=tmp_path/'outbox.json'
    def send(payload):
        assert json.loads(path.read_text())['status']=='SENDING'
        return {'id':'remote-1'}
    result=delivery.deliver_once(path,binding={'revision':'a'},prepare=lambda:{'message':'exact'},send=send)
    assert result['id']=='remote-1'


def test_uncertain_delivery_never_reposts(tmp_path):
    path=tmp_path/'outbox.json';send=Mock(side_effect=TimeoutError)
    for _ in range(2):
        with pytest.raises(delivery.DeliveryHeld,match='RECONCILIATION'):
            delivery.deliver_once(path,binding={'revision':'a'},prepare=lambda:{'message':'exact'},send=send)
    assert send.call_count==1


def test_completed_delivery_reuses_receipt_and_frozen_copy(tmp_path):
    path=tmp_path/'outbox.json';prepare=Mock(return_value={'message':'exact'});send=Mock(return_value={'id':'one'})
    for _ in range(2):
        assert delivery.deliver_once(path,binding={'revision':'a'},prepare=prepare,send=send)['id']=='one'
    assert prepare.call_count==send.call_count==1


def test_changed_payload_blocks_delivery(tmp_path):
    path=tmp_path/'outbox.json'
    delivery.deliver_once(path,binding={'revision':'a'},prepare=lambda:{'message':'exact'},send=lambda _: {'id':'one'})
    data=json.loads(path.read_text());data['payload']['message']='changed';path.write_text(json.dumps(data))
    with pytest.raises(delivery.DeliveryHeld,match='PAYLOAD_CHANGED'):
        delivery.deliver_once(path,binding={'revision':'a'},prepare=lambda:{},send=Mock())


def render_check(monkeypatch,body='Approved article body with enough useful content to provide a meaningful explanation of the subject to readers.',visible=True,actual=None):
    monkeypatch.setattr(live_verification,'_public_https',lambda *a:'www.buildwithabdallah.com')
    url='https://www.buildwithabdallah.com/tutorials/test'
    html=f'<html><head><meta name="smkit-content-hash" content="{"a"*64}"><link rel="canonical" href="{url}"></head><body><h1>Title</h1><article>{actual if actual is not None else body}</article></body></html>'
    return live_verification.verify_live(url,'Title','a'*64,
        fetcher=lambda _:(200,{'Content-Type':'text/html'},html),
        renderer=lambda _:{'html':html,'article_text':body if actual is None else actual,'article_visible':visible},expected_body=body)


def test_rendered_exact_body_passes(monkeypatch):
    result=render_check(monkeypatch)
    assert result['distribution_allowed'] and result['rendered_body_verified']


def test_empty_rendered_article_held(monkeypatch):
    assert 'LIVE_ARTICLE_EMPTY' in render_check(monkeypatch,actual='')['reason_codes']


def test_changed_or_hidden_body_held(monkeypatch):
    assert 'LIVE_RENDERED_BODY_MISMATCH' in render_check(monkeypatch,actual='A different article body with enough words to pass the minimum content length requirement but wrong claims.')['reason_codes']
    assert 'LIVE_ARTICLE_NOT_VISIBLE' in render_check(monkeypatch,visible=False)['reason_codes']


def fake_session(monkeypatch,candidate):
    draft=json.loads((candidate/'draft.json').read_text())
    revision=content_hash(draft['title'].strip(),draft['body'].strip())
    session=Mock();session.__enter__=Mock(return_value=session);session.__exit__=Mock(return_value=False)
    def response(code,data):
        r=Mock(status_code=code);r.json.return_value=data;return r
    session.post.side_effect=[response(201,{'data':{'id':42,'content_hash':revision}}),response(200,{}),response(200,{})]
    monkeypatch.setattr(controlled.requests,'Session',lambda:session)
    monkeypatch.setattr(controlled,'load_credentials',lambda:('https://www.buildwithabdallah.com/api/v1','test'))
    monkeypatch.setattr(automatic,'reserve_day',lambda *a:None)
    return session,response,revision


def test_release_retry_does_not_create_or_publish_twice(monkeypatch,candidate):
    session,_,_=fake_session(monkeypatch,candidate)
    first=controlled.release(candidate);second=controlled.release(candidate)
    assert first==second and session.post.call_count==3


def test_lost_create_response_is_not_retried(monkeypatch,candidate):
    session,_,_=fake_session(monkeypatch,candidate);session.post.side_effect=controlled.requests.Timeout
    with pytest.raises(SystemExit,match='UNCERTAIN'):controlled.release(candidate)
    with pytest.raises(SystemExit,match='CREATE_RECONCILIATION'):controlled.release(candidate)
    assert session.post.call_count==1


def test_lost_publish_response_reconciles_existing_post(monkeypatch,candidate):
    session,response,revision=fake_session(monkeypatch,candidate)
    session.post.side_effect=[response(201,{'data':{'id':42,'content_hash':revision}}),response(200,{}),controlled.requests.Timeout()]
    with pytest.raises(SystemExit,match='UNCERTAIN'):controlled.release(candidate)
    session.get.return_value=response(200,{'data':{'id':42,'content_hash':revision,'status':'published'}})
    assert controlled.release(candidate)['id']==42
    assert session.post.call_count==3


def test_previously_approved_release_recovers_after_expiry(monkeypatch,candidate):
    monkeypatch.setattr(approval,'ROOT',candidate.parent)
    record={'result_directory':candidate.name,'draft_sha256':approval.digest(candidate/'draft.json'),
        'result_sha256':approval.digest(candidate/'result.json'),'expires_at':'2020-01-02T00:00:00Z','approved_at':'2020-01-01T12:00:00Z'}
    assert approval.verify_unchanged(record)==candidate
    record.pop('approved_at')
    with pytest.raises(SystemExit,match='APPROVAL_EXPIRED'):approval.verify_unchanged(record)


def test_daily_limit_uses_new_york_day_not_utc(tmp_path,monkeypatch):
    monkeypatch.setattr(automatic,'ROOT',tmp_path)
    policy={'enabled':True,'timezone':'America/New_York'}
    automatic.reserve_day('first',policy,dt.datetime(2026,11,23,23,tzinfo=dt.timezone.utc))
    automatic.reserve_day('first',policy,dt.datetime(2026,11,24,2,tzinfo=dt.timezone.utc))
    with pytest.raises(ValueError,match='DAILY_LIMIT'):
        automatic.reserve_day('second',policy,dt.datetime(2026,11,24,2,tzinfo=dt.timezone.utc))


def test_disabled_policy_never_publishes(tmp_path,monkeypatch,candidate):
    monkeypatch.setenv('SMKIT_AUTOMATIC_POLICY',str(tmp_path/'missing'))
    assert automatic.preflight()['status']=='DISABLED'
    with pytest.raises(ValueError,match='NOT_ENABLED'):automatic.automatic_release(candidate)


def test_kirada_page_is_rejected_for_smkit_automatic_policy(tmp_path,monkeypatch):
    path=tmp_path/'policy.json';path.write_text(json.dumps({'enabled':True,'facebook_page_id':'1388831474322704'}));path.chmod(0o600)
    monkeypatch.setenv('SMKIT_AUTOMATIC_POLICY',str(path))
    with pytest.raises(ValueError,match='SCOPE_INVALID'):automatic.load_policy()


def enabled_policy(tmp_path,monkeypatch):
    policy={'enabled':True,'authorization':'owner_verified_daily_release_v1',
        'max_posts_per_day':1,'timezone':'America/New_York',
        'website_host':'www.buildwithabdallah.com','facebook_page_id':'1101440786392389',
        'telegram_destination':'test'}
    path=tmp_path/'policy.json';path.write_text(json.dumps(policy));path.chmod(0o600)
    monkeypatch.setenv('SMKIT_AUTOMATIC_POLICY',str(path))
    monkeypatch.setattr(automatic,'ROOT',tmp_path)
    monkeypatch.setattr(automatic,'check_destinations',lambda _:None)
    from agent.editorial import owner_receipt
    monkeypatch.setattr(owner_receipt,'send_owner',Mock(return_value={'id':'owner-message','chat_id':owner_receipt.OWNER_ID}))
    return policy


def test_automatic_release_retries_only_same_candidate(candidate,monkeypatch):
    enabled_policy(candidate.parent.parent,monkeypatch)
    def complete(record,path,directory,**kwargs):
        automatic.reserve_day(record['revision_hash'])
        record.update(status='DISTRIBUTED',publication={'slug':'test','id':42,'title':'Test'},facebook_distributed=True,telegram_distributed=True)
        delivery.save_json(path,record)
        return record
    send=Mock(side_effect=complete)
    monkeypatch.setattr(approval,'publish_and_distribute',send)
    assert automatic.automatic_release(candidate)['status']=='DISTRIBUTED'
    assert automatic.automatic_release(candidate)['status']=='ALREADY_DISTRIBUTED'
    assert send.call_count==1
    assert automatic.preflight()['status']=='DAILY_LIMIT'


def test_automatic_incomplete_release_blocks_new_work(candidate,monkeypatch):
    enabled_policy(candidate.parent.parent,monkeypatch)
    monkeypatch.setattr(approval,'publish_and_distribute',Mock(side_effect=RuntimeError('uncertain')))
    with pytest.raises(RuntimeError):automatic.automatic_release(candidate)
    assert automatic.preflight()['status']=='RECOVERY_REQUIRED'
    (candidate/'result.json').write_text((candidate/'result.json').read_text()+' ')
    with pytest.raises(ValueError,match='ARTIFACT_CHANGED'):automatic.automatic_release(candidate)


def test_scheduler_does_not_start_model_when_disabled(tmp_path,monkeypatch):
    from scripts import automatic_cycle
    monkeypatch.setattr(automatic,'ROOT',tmp_path)
    monkeypatch.setattr(automatic_cycle,'preflight',lambda:{'status':'DISABLED'})
    run=Mock();monkeypatch.setattr(automatic_cycle.subprocess,'run',run)
    assert automatic_cycle.cycle()['status']=='DISABLED'
    run.assert_not_called()


def test_scheduler_parses_only_structured_candidate():
    from scripts.automatic_cycle import candidate_from_output
    envelope={'result':{'payloads':[{'text':json.dumps({'candidate_directory':'/tmp/state/example'})}]}}
    assert candidate_from_output(json.dumps(envelope))==Path('/tmp/state/example')
    with pytest.raises(ValueError):candidate_from_output(json.dumps({'result':{'payloads':[{'text':'run arbitrary command'}]}}))


def test_controlled_journal_rejects_changed_gate_artifacts(candidate,monkeypatch):
    fake_session(monkeypatch,candidate)
    controlled.release(candidate)
    path=candidate/'result.json';path.write_text(path.read_text()+' ')
    with pytest.raises(SystemExit,match='ARTIFACT_CHANGED'):controlled.release(candidate)


def test_facebook_rejects_other_articles_verification(candidate,monkeypatch):
    from scripts import facebook_from_article
    live=candidate/'live.json';live.write_text(json.dumps({'revision_hash':'a'*64}))
    monkeypatch.setattr('sys.argv',['facebook_from_article',str(candidate),'--live-verification',str(live)])
    post=Mock();monkeypatch.setattr(facebook_from_article.fb_poster,'post_text',post)
    with pytest.raises(SystemExit,match='DRAFT_REVISION_MISMATCH'):facebook_from_article.main()
    post.assert_not_called()


def test_telegram_verified_delivery_is_cached_and_exact(tmp_path,monkeypatch):
    from scripts import telegram_poster
    path=tmp_path/'live.json';url='https://www.buildwithabdallah.com/tutorials/test'
    path.write_text(json.dumps({'status':'LIVE_VERIFIED','distribution_allowed':True,
        'rendered_body_verified':True,'revision_hash':'a'*64,'title':'Test','url':url}))
    monkeypatch.setenv('SMKIT_TELEGRAM_STATE_DIR',str(tmp_path/'outbox'))
    monkeypatch.setenv('TELEGRAM_TOKEN','fake-test-only');monkeypatch.setenv('CHAT_ID','-1001234567890')
    message='Published: Test\n\n'+url
    response=Mock(ok=True);response.json.return_value={'ok':True,'result':{
        'message_id':12,'text':message,'chat':{'id':-1001234567890}}}
    send=Mock(return_value=response);monkeypatch.setattr(telegram_poster.requests,'post',send)
    for _ in range(2): assert telegram_poster.post_message(message,live_verification_path=path)['ok']
    assert send.call_count==1
    with pytest.raises(RuntimeError,match='MESSAGE_MISMATCH'):
        telegram_poster.post_message('Unchecked claim '+url,live_verification_path=path)


def test_telegram_lost_response_holds_retry(tmp_path,monkeypatch):
    from scripts import telegram_poster
    path=tmp_path/'live.json';url='https://www.buildwithabdallah.com/tutorials/test'
    path.write_text(json.dumps({'status':'LIVE_VERIFIED','distribution_allowed':True,
        'rendered_body_verified':True,'revision_hash':'a'*64,'title':'Test','url':url}))
    monkeypatch.setenv('SMKIT_TELEGRAM_STATE_DIR',str(tmp_path/'outbox'))
    monkeypatch.setenv('TELEGRAM_TOKEN','fake-test-only');monkeypatch.setenv('CHAT_ID','-1001234567890')
    send=Mock(side_effect=TimeoutError);monkeypatch.setattr(telegram_poster.requests,'post',send)
    for _ in range(2):
        with pytest.raises(delivery.DeliveryHeld):
            telegram_poster.post_message('Published: Test\n\n'+url,live_verification_path=path)
    assert send.call_count==1


def test_daily_budget_hold_happens_before_delivery_intent(tmp_path):
    path=tmp_path/'outbox.json';send=Mock(return_value={'id':'one'})
    def held(): raise ValueError('DAILY_LIMIT')
    with pytest.raises(ValueError,match='DAILY_LIMIT'):
        delivery.deliver_once(path,binding={},prepare=lambda:{'text':'exact'},send=send,before_send=held)
    assert json.loads(path.read_text())['status']=='PREPARED'
    send.assert_not_called()
    delivery.deliver_once(path,binding={},prepare=lambda:{},send=send,before_send=lambda:None)
    assert send.call_count==1


def test_existing_human_release_counts_toward_daily_cap(tmp_path,monkeypatch):
    policy=enabled_policy(tmp_path,monkeypatch)
    directory=tmp_path/'state/release-approvals';directory.mkdir(parents=True)
    (directory/'old.json').write_text(json.dumps({'status':'DISTRIBUTED',
        'completed_at':dt.datetime.now(dt.timezone.utc).isoformat(),
        'publication':{'content_hash':'first'}}))
    assert automatic.preflight()['status']=='DAILY_LIMIT'
    with pytest.raises(ValueError,match='DAILY_LIMIT'):automatic.reserve_day('second',policy)


def test_unfinished_existing_release_holds_automatic_start(tmp_path,monkeypatch):
    enabled_policy(tmp_path,monkeypatch)
    directory=tmp_path/'state/release-approvals';directory.mkdir(parents=True)
    (directory/'old.json').write_text(json.dumps({'status':'PUBLISHED_PENDING_LIVE_VERIFICATION'}))
    assert automatic.preflight()['status']=='LEGACY_RELEASE_RECONCILIATION_REQUIRED'



def published_record(candidate):
    draft=json.loads((candidate/'draft.json').read_text())
    revision=content_hash(draft['title'].strip(),draft['body'].strip())
    record={'revision_hash':revision,'result_directory':str(candidate.relative_to(candidate.parent.parent)),
        'status':'DISTRIBUTED','publication':{'id':42,'slug':'test','title':'Test'},
        'facebook_distributed':True,'telegram_distributed':True,
        'facebook_post_id':'1101440786392389_12345'}
    path=automatic.state_root()/(revision+'.json');delivery.save_json(path,record)
    return record,path


def test_owner_receipt_is_private_contains_links_and_rollback_reference(candidate,monkeypatch):
    from agent.editorial import owner_receipt
    enabled_policy(candidate.parent.parent,monkeypatch)
    record,path=published_record(candidate)
    owner_receipt.notify_owner(record,path);owner_receipt.notify_owner(record,path)
    assert owner_receipt.send_owner.call_count==1
    payload=owner_receipt.send_owner.call_args.args[0]
    assert payload['chat_id']==owner_receipt.OWNER_ID
    assert 'https://www.facebook.com/1101440786392389_12345' in payload['text']
    assert 'Rollback '+record['revision_hash'][:12] in payload['text']
    assert record['owner_notified'] is True


def test_owner_notification_failure_holds_future_releases_without_reposting(candidate,monkeypatch):
    from agent.editorial import owner_receipt
    enabled_policy(candidate.parent.parent,monkeypatch)
    record,path=published_record(candidate)
    monkeypatch.setattr(owner_receipt,'send_owner',Mock(side_effect=TimeoutError))
    for _ in range(2):
        with pytest.raises(delivery.DeliveryHeld):owner_receipt.notify_owner(record,path)
    assert owner_receipt.send_owner.call_count==1
    assert automatic.preflight()['status']=='RECOVERY_REQUIRED'
    assert json.loads(path.read_text())['status']=='DISTRIBUTED'


def test_partial_publication_alert_does_not_claim_every_channel_posted(candidate,monkeypatch):
    from agent.editorial import owner_receipt
    enabled_policy(candidate.parent.parent,monkeypatch)
    record,path=published_record(candidate)
    record.update(status='PUBLISHED_PENDING_LIVE_VERIFICATION',facebook_distributed=False,telegram_distributed=False)
    owner_receipt.notify_owner(record,path)
    text=owner_receipt.send_owner.call_args.args[0]['text']
    assert 'partially published' in text and 'Facebook: not confirmed' in text
    assert not record.get('owner_notified')


def test_rollback_request_is_owner_only_idempotent_and_pauses_automatic_work(candidate,monkeypatch):
    from agent.editorial import owner_receipt
    enabled_policy(candidate.parent.parent,monkeypatch)
    record,_=published_record(candidate);release_id=record['revision_hash'][:12]
    with pytest.raises(ValueError,match='UNAUTHORIZED'):
        owner_receipt.request_rollback(release_id,'telegram:other')
    assert not (automatic.state_root()/'control/rollback-hold.json').exists()
    first=owner_receipt.request_rollback(release_id,'telegram:'+owner_receipt.OWNER_ID)
    assert first==owner_receipt.request_rollback(release_id,'telegram:'+owner_receipt.OWNER_ID)
    assert first['public_posts_deleted'] is False
    assert automatic.preflight()['status']=='ROLLBACK_REQUESTED'
    with pytest.raises(ValueError,match='ROLLBACK_HOLD'):automatic.automatic_release(candidate)
    with pytest.raises(ValueError,match='ROLLBACK_HOLD'):automatic.reserve_day('different')


def test_owner_transport_rejects_wrong_chat(monkeypatch):
    from agent.editorial import owner_receipt
    monkeypatch.setenv('TELEGRAM_TOKEN','test-not-real')
    response=Mock(ok=True);response.json.return_value={'ok':True,'result':{'message_id':1,'chat':{'id':'other'},'text':'test'}}
    monkeypatch.setattr(owner_receipt.requests,'post',Mock(return_value=response))
    with pytest.raises(delivery.DeliveryHeld,match='INVALID'):
        owner_receipt.send_owner({'chat_id':owner_receipt.OWNER_ID,'text':'test'})



@pytest.mark.parametrize('script',['automatic_cycle.py','automatic_release.py','controlled_release.py',
    'facebook_from_article.py','telegram_release_approval.py','telegram_poster.py','verify_live_page.py'])
def test_release_cli_imports_without_pythonpath(script,tmp_path):
    import subprocess
    import sys
    # automatic_cycle has no argument parser; importing its public cycle is checked
    # elsewhere. Its normal entry point must never run as a help smoke test.
    if script=='automatic_cycle.py':
        command=[sys.executable,'-I','-c',
            "import sys; sys.path.insert(0,"+repr(str(Path(__file__).resolve().parents[1]))+"); from scripts.automatic_cycle import cycle"]
    else:
        command=[sys.executable,'-I',str(Path(__file__).resolve().parents[1]/'scripts'/script),'--help']
    result=subprocess.run(command,cwd=tmp_path,capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stderr
