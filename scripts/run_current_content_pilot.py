"""Three dated briefs and one Python tutorial. Produces local drafts only."""
import datetime as dt, hashlib, json, sys, uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent.editorial.claim_support import fetch_snapshot
from agent.editorial.draft_pipeline import run
from agent.editorial.verification import content_hash

ITEMS=[
 {'title':'Node.js 26.8.2 updates Undici and OpenSSL','kind':'analysis','url':'https://nodejs.org/en/blog/release/v26.8.2','date':'2026-09-09T00:00:00Z',
  'fact':'Node.js 26.8.2 was released on September 9, 2026.',
  'detail':'Its release notes list updates to Undici 8.10.2 and OpenSSL 3.5.8.',
  'action':'Recommendation: read the full release notes, test your HTTP paths and TLS connections in staging, and retain a rollback point. A dependency update does not establish that every application is compatible.'},
 {'title':'React 19.3 release brief','kind':'analysis','url':'https://react.dev/blog/2026/09/09/react-19-3','date':'2026-09-09T00:00:00Z',
  'fact':'React 19.3 became available on npm on September 9, 2026.',
  'detail':'',
  'action':'Recommendation: read the full changelog and test the upgrade in a representative application. Pay special attention to hydration, transitions, Server Components, and browser support before changing a production dependency.'},
 {'title':'GitHub Copilot adds Jira handoff and agent automations','kind':'analysis','url':'https://github.blog/changelog/2026-09-10-github-copilot-weekly-releases-september-7/','date':'2026-09-10T00:00:00Z',
  'fact':'GitHub published its Copilot weekly release update on September 10, 2026.',
  'detail':'The update describes Jira integration in the Copilot app and agent automation in Visual Studio Code.',
  'action':'Recommendation: begin with a non-destructive recurring task and inspect its permissions, logs, retry behavior, and review boundary. Confirm organization policies before connecting issue data or enabling automated code changes.'}
]

def record_for(item,title,body,snapshot,claims,code=None):
 r={'schema_version':1,'content_type':item['kind'],'content_hash':content_hash(title,body),'event_at':item['date'],'source_published_at':item['date'],'collected_at':snapshot['fetched_at'],'article_published_at':None,
    'sources':[{'id':'source-1','url':item['url'],'excerpt':snapshot['text'][:300],'source_published_at':item['date']}],
    'claims':[{'id':f'claim-{i}','text':text,'classification':classification,'source_ids':['source-1'] if classification!='editorial_analysis' else []} for i,(text,classification) in enumerate(claims,1)],'code_examples':[]}
 if code: r['code_examples']=[{'code_sha256':hashlib.sha256(code.encode()).hexdigest(),'expected_stdout':'fresh\n'}]
 return r

def main():
 root=Path('state/current-content-pilot')/uuid.uuid4().hex; root.mkdir(parents=True,mode=0o700); summary=[]; snapshots={}
 common='Recommendation: capture the installed version before making a change, reproduce one important workflow, and save the command output with the review. Check the primary announcement for limitations and preview labels. Separate what the vendor states from your own interpretation. If the change affects permissions, external data, build output, or deployment behavior, use a non-production environment and define a rollback step. Record the event date independently from the collection date so the article cannot be made to look timely merely because it was discovered later.'
 for index,item in enumerate(ITEMS,1):
  s=snapshots[item['url']]=fetch_snapshot(item['url'])
  body=f"## Summary\n\n{item['fact']} {item['detail']}\n\n## What to do\n\n{item['action']}\n\n{common}\n\n## Sources\n\n[{item['title']} source]({item['url']})\n"
  claims=[(item['fact'],'primary_source')]+([(item['detail'],'primary_source')] if item['detail'] else [])+[(item['action'],'editorial_analysis'),(common,'editorial_analysis')]
  r=record_for(item,item['title'],body,s,claims)
  (root/f'{index}.md').write_text(body); (root/f'{index}.evidence.json').write_text(json.dumps(r,indent=2))
  result=run(r,item['title'],body,root/'results'); summary.append({'title':item['title'],'status':result['status'],'reasons':result['reason_codes'],'file':str(root/f'{index}.md')}); print(summary[-1],flush=True)
 item=ITEMS[2]; s=snapshots[item['url']]; title='Python: reject stale events before labeling a brief as news'
 code="from datetime import datetime, timezone\nevent = datetime(2026, 9, 10, tzinfo=timezone.utc)\ncollected = datetime(2026, 9, 10, 12, tzinfo=timezone.utc)\nprint('fresh' if collected - event <= __import__('datetime').timedelta(hours=72) else 'stale')\n"
 fact='This week, GitHub Copilot introduces Jira integration in Copilot app.'; analysis='Recommendation: keep event time and collection time in separate timezone-aware fields. This example demonstrates one freshness decision; production policy should also handle missing dates and verify the event time against a primary source.'
 body=f"## Summary\n\n{fact} A collector can discover an old announcement long after publication, so discovery time alone cannot establish that an event is timely.\n\n## Try it\n\n{analysis}\n\n```python\n{code}```\n\nThe expected output is `fresh`. Change the event date to an older value and the result becomes `stale`. This is a local calculation and makes no network request.\n\n## Sources\n\n[GitHub Copilot weekly release update]({item['url']})\n"
 claims=[(fact,'primary_source'),('A collector can discover an old announcement long after publication, so discovery time alone cannot establish that an event is timely.','editorial_analysis'),(analysis,'editorial_analysis'),('The expected output is `fresh`.','editorial_analysis')]
 tutorial=dict(item,kind='tutorial'); r=record_for(tutorial,title,body,s,claims,code)
 (root/'4.md').write_text(body); (root/'4.evidence.json').write_text(json.dumps(r,indent=2)); result=run(r,title,body,root/'results'); summary.append({'title':title,'status':result['status'],'reasons':result['reason_codes'],'file':str(root/'4.md')}); print(summary[-1],flush=True)
 (root/'summary.json').write_text(json.dumps(summary,indent=2)); print('Pilot directory:',root)

if __name__=='__main__': main()
