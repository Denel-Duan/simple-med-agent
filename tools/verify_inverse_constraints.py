"""Verify experimental-input constraints, never use predictions as ground truth."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rhdl_tier1.inverse_design import InverseDesigner


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--stage',choices=['numeric','materials'])
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    engine=InverseDesigner()
    query={'low':10,'high':15,'shape':'discoidal','generations':2,'population':8,'limit':2,
           'fixed':{'apo_type':'22A_peptide','temp_assembly_low_c':24,'time_assembly_h':.6}}
    run=engine.generate(query)
    assert run['candidates'],run['excluded_families']
    f=next(f for f in engine.families if f['family_id']=='F0012')
    for candidate in run['candidates']:
        r=candidate['recipe']
        assert r['temp_assembly_low_c']==24 and r['time_assembly_h']==.6
        assert engine._constraints_hold(r,run['query'])
        assert candidate['local_check']['passed']==candidate['local_check']['total']
        reconstructed,_=engine._recipe(f,np.asarray(candidate['weights']),run['query'])
        assert reconstructed==r
    impossible=engine.generate({**query,'fixed':{**query['fixed'],'time_assembly_h':.8}})
    assert impossible['status']=='abstained' and impossible['forward_evaluations']==0
    assert any(x['code']=='joint_constraints_infeasible_in_supported_hull' for x in impossible['excluded_families'])
    checks=['exact_variable_temperature_and_time_constraints_with_fresh_predictions',
            'jointly_infeasible_conditions_rejected_before_model_inference']
    narrow=engine.generate({**query,'bounds':{'cargo_primary_ratio':[.175,.185]}})
    assert narrow['candidates']
    assert all(.175<=c['recipe']['cargo_primary_ratio']<=.185 for c in narrow['candidates'])
    checks.append('narrow_numeric_bounds_generate_feasible_weight_domain')
    lost_support=engine.generate({**query,'fixed':{'apo_type':'22A_peptide','temp_assembly_low_c':20}})
    assert lost_support['status']=='abstained' and lost_support['forward_evaluations']==0
    assert any(x['code']=='insufficient_feasible_paper_support' for x in lost_support['excluded_families'])
    checks.append('constrained_out_paper_is_not_counted_as_effective_support')
    result={'status':'PASS','checks':checks,'fixed_conditions':run,'jointly_infeasible':impossible,'narrow_bounds':narrow,
            'experimental_hit_rate':None}
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':'PASS','checks':len(checks)}))


if __name__=='__main__': main()
