"""Target-driven inverse design; predictions are not experimental outcomes."""
import argparse
import json
from pathlib import Path

from .runtime import Tier1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--query', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not args.smoke:
        parser.error('Search is not implemented in the F0 spine yet.')
    tool = Tier1()
    result = {'kind':'forward_smoke_only', 'model_version':tool.manifest['version'],
              'prediction':tool.predict([tool.rows[57]]).to_dict('records')[0]}
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output/'smoke.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
