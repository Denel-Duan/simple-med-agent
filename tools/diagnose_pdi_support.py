"""Describe measured PDI support in current inverse families; no filtering or tuning."""
import argparse
from pathlib import Path
import sys

import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from rhdl_tier1.inverse_design import InverseDesigner


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    engine=InverseDesigner()
    lookup={r['formulation_id']:r for r in engine.tool.rows}
    rows=[]
    for f in engine.families:
        labeled=[lookup[i] for i in f['reference_ids'] if lookup[i].get('PDI') is not None]
        papers=sorted({str(r['ref_id']).zfill(3) for r in labeled})
        rows.append({'family_id':f['family_id'],'size_reference_records':len(f['reference_ids']),
                     'size_reference_papers':len(f['reference_papers']),
                     'default_multi_paper_size_family':len(f['reference_papers'])>=2,
                     'pdi_labeled_reference_records':len(labeled),'pdi_reference_papers':len(papers),
                     'pdi_reference_paper_ids':'|'.join(papers),
                     'diagnostic_only':True})
    args.output.parent.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(rows).to_csv(args.output,index=False)
    print(pd.DataFrame(rows).query('default_multi_paper_size_family').to_string(index=False))


if __name__=='__main__':main()
