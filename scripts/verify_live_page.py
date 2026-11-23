"""Verify a production URL against an exact revision; never publishes."""
import argparse, json, sys, uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent.editorial.live_verification import render_with_chromium, verify_live

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__); p.add_argument('url'); p.add_argument('--title',required=True); p.add_argument('--revision-hash',required=True); p.add_argument('--draft-path',type=Path);  p.add_argument('--output',default='state/live-verification'); p.add_argument('--skip-browser',action='store_true',help='Diagnostic only: results cannot authorize distribution'); a=p.parse_args()
 draft=json.loads(a.draft_path.read_text()) if a.draft_path else {}
 result=verify_live(a.url,a.title,a.revision_hash,renderer=None if a.skip_browser else render_with_chromium,expected_body=draft.get('body'))
 if a.skip_browser and result['status']=='LIVE_VERIFIED':
  result['status']='HELD'; result['distribution_allowed']=False; result['reason_codes'].append('LIVE_BROWSER_NOT_CHECKED')
 directory=Path(a.output); directory.mkdir(parents=True,mode=0o700,exist_ok=True)
 path=directory/(uuid.uuid4().hex+'.json'); path.write_text(json.dumps(result,indent=2))
 print(json.dumps(result,indent=2)); print('Result:',path)
 sys.exit(0 if result['status']=='LIVE_VERIFIED' else 2)
