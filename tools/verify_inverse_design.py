"""Deterministic engineering checks, not an experimental hit-rate evaluation."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rhdl_tier1.inverse_design import InverseDesigner


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stage', choices=['space', 'search'])
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    engine = InverseDesigner()
    space = engine.describe_space()
    assert space['eligible_input_records'] == 531, space
    assert len(space['families']) > 0
    by_id = {r['formulation_id']:r for r in engine.tool.rows}
    for family in space['families']:
        assert not any(str(by_id[i]['ref_id']).zfill(3) in ('111','150') for i in family['reference_ids'])
        assert len(family['reference_ids']) >= 3
        assert all(lo < hi for lo, hi in family['bounds'].values())
    result = {'stage':'space', 'status':'PASS', 'space':space}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'stage':result['stage'], 'status':'PASS', 'families':len(space['families']),
                      'multi_paper_families':sum(len(f['reference_papers'])>=2 for f in space['families'])}))


if __name__ == '__main__':
    main()
