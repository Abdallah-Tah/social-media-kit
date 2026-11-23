"""Explicit, non-publishing review of a revision-bound evidence record."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent.editorial.claim_support import review

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('draft', type=Path)
    parser.add_argument('--title', required=True)
    parser.add_argument('--evidence', required=True, type=Path)
    parser.add_argument('--output', default='state/claim-reviews')
    args = parser.parse_args()
    result = review(json.loads(args.evidence.read_text()), args.title,
                    args.draft.read_text(), args.output)
    print(json.dumps(result, indent=2))
    sys.exit(0 if result['status'] == 'CLAIM_REVIEW_PASSED' else 2)
