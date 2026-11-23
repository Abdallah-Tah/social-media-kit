"""Two historical, source-backed pilot drafts plus one stale-news control. No publishing."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import sys
import uuid
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent.editorial.claim_support import fetch_snapshot
from agent.editorial.verification import content_hash
from agent.editorial.draft_pipeline import run

def main():
    root=Path('state/draft-pilot')/uuid.uuid4().hex
    root.mkdir(parents=True,mode=0o700)
    url='https://react.dev/blog/2022/03/29/react-v18'
    snapshot=fetch_snapshot(url)
    fact='React 18 was released on March 29, 2022.'
    proposals=[
        ('A release-date check before sharing framework news','tip',[
            'Recommendation: before sharing a framework update, separate the release date from the date you discovered the article. Treat this as an editorial checklist, not a suggestion to upgrade an application to a particular version.',
            'Recommendation: open the original announcement, copy its URL into your notes, and record the event date separately from your collection date. If you are discussing an older release, label the piece as historical context. Ask what practical decision the reader can make, and remove any wording that suggests the event happened this week.'
        ],''),
        ('Keep a historical release date separate from collection time','tutorial',[
            'Recommendation: use separate fields for the historical event and the time your collector observed it. Try the small Python example below as a starting point for a release ledger, not as a complete production ingestion service.',
            'Recommendation: replace the demonstration collection value with a timestamp captured by your collector. Keep the announcement URL with the record so an editor can inspect the evidence. Before adapting this pattern, decide how your application should handle unknown dates rather than substituting the collection time. Review the output alongside the cited announcement, and do not infer that this release is current.'
        ],'import json\nrecord = {"event_at": "2022-03-29", "collected_at": None}\nprint(json.dumps(record, sort_keys=True))\n')
    ]
    summary=[]
    for index,(title,kind,advice,code) in enumerate(proposals,1):
        body='## Summary\n\n'+fact+'\n\n'+advice[0]+'\n\n## Try it\n\n'+advice[1]+'\n\n'
        if code: body+='```python\n'+code+'```\n\n'
        body+='## Sources\n\n[React 18 release announcement](%s)\n'%url
        record={'schema_version':1,'content_type':kind,'content_hash':content_hash(title,body),
                'event_at':'2022-03-29T00:00:00Z','source_published_at':'2022-03-29T00:00:00Z',
                'collected_at':snapshot['fetched_at'],'article_published_at':None,
                'sources':[{'id':'s1','url':url,'excerpt':snapshot['text'][:200],'source_published_at':'2022-03-29T00:00:00Z'}],
                'claims':[{'id':'fact','text':fact,'classification':'primary_source','source_ids':['s1']}]+
                         [{'id':'advice-'+str(i),'text':text,'classification':'editorial_analysis'} for i,text in enumerate(advice)],
                'code_examples':[]}
        if code: record['code_examples']=[{'code_sha256':hashlib.sha256(code.encode()).hexdigest(),'expected_stdout':'{"collected_at": null, "event_at": "2022-03-29"}\n'}]
        (root/f'{index}.md').write_text(body)
        (root/f'{index}.evidence.json').write_text(json.dumps(record,indent=2))
        result=run(record,title,body,root/'results')
        summary.append({'title':title,'draft':str(root/f'{index}.md'),'status':result['status'],'reasons':result['reason_codes']})
        print(json.dumps(summary[-1]),flush=True)
    # Old event cannot be promoted into current news, even with fresh collection.
    record=dict(record,content_type='news')
    result=run(record,title,body,root/'results')
    assert 'STALE_NEWS_EVENT' in result['reason_codes']
    summary.append({'title':'Stale-news negative control','status':result['status'],'reasons':result['reason_codes']})
    (root/'summary.json').write_text(json.dumps(summary,indent=2))
    print('Pilot directory:',root,flush=True)

if __name__=='__main__': main()
