"""Run source-support and code gates; no publication or approval reuse."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent.editorial.draft_pipeline import run

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('draft',type=Path)
    parser.add_argument('--title',required=True)
    parser.add_argument('--evidence',type=Path,required=True)
    args=parser.parse_args()
    result=run(json.loads(args.evidence.read_text()),args.title,args.draft.read_text())
    print(json.dumps(result,indent=2))
    sys.exit(0 if result['status']=='READY_FOR_EDITORIAL_REVIEW' else 2)
