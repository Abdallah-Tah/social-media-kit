"""Automatic release control. Disabled until an owner-scoped policy is installed."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent.config import load_env
from agent.editorial.automatic import automatic_release,preflight


def main():
    load_env()
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('preflight')
    release=sub.add_parser('release');release.add_argument('directory',type=Path)
    rollback=sub.add_parser('request-rollback')
    rollback.add_argument('release_id')
    rollback.add_argument('--actor',required=True)
    args=parser.parse_args()
    try:
        if args.command=='request-rollback':
            from agent.editorial.owner_receipt import request_rollback
            result=request_rollback(args.release_id,args.actor)
        else:
            result=preflight() if args.command=='preflight' else automatic_release(args.directory)
        print(json.dumps(result))
        return 0
    except (ValueError,RuntimeError) as error:
        print(json.dumps({'status':'HELD','reason':str(error)}));return 2


if __name__=='__main__': raise SystemExit(main())
