"""Evaluate a draft and evidence sidecar; performs no publishing or network IO."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent.editorial.verification import evaluate, intake


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('draft',type=Path)
    p.add_argument('--title',required=True)
    p.add_argument('--type',choices=['news','tutorial','analysis','tip'],default='tutorial')
    p.add_argument('--evidence',type=Path)
    args=p.parse_args()
    if args.evidence:
        result=evaluate(json.loads(args.evidence.read_text()),args.title,args.draft.read_text())
    else:
        result=intake(args.draft,args.title,args.type)
    print(json.dumps(result,indent=2))
    return 2 if result['status']=='HELD' else 0


if __name__=='__main__': sys.exit(main())
