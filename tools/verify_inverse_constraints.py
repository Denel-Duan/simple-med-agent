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
    if args.stage!='numeric':
        availability={'apo':['22A_peptide'],'phos':['eSM'],'cargo':['docetaxel'],
                      'helper_lipid':[],'neutral_lipid':[],'surface_ligand':[],'solvent':['acetic_acid']}
        allowed=engine.generate({**query,'available_materials':availability})
        assert allowed['candidates']
        assert [c['recipe'] for c in run['candidates']]==[c['recipe'] for c in allowed['candidates']]
        unavailable=engine.generate({**query,'available_materials':{**availability,'cargo':[]}})
        assert unavailable['status']=='abstained' and unavailable['forward_evaluations']==0
        assert unavailable['exclusion_reason_counts']['unavailable_or_unknown_material']>0
        assert unavailable['abstention_details']
        checks.append('closed_available_material_lists_preserved_and_unavailable_cargo_abstains')
        unknown=engine.generate({**query,'available_materials':{'phos':['unknown_new_lipid']}})
        assert unknown['status']=='abstained' and unknown['forward_evaluations']==0
        from rhdl_tier1.inverse_constraints import unavailable_materials
        assert unavailable_materials({'cargo_primary_type':None,'cargo_secondary_type':'none',
                                     'cargo_tertiary_type':'none'},{'cargo':[]})
        checks.append('unknown_material_identity_cannot_be_treated_as_absent')
        unsupported=engine.generate({**query,'low':1000,'high':1100})
        assert unsupported['status']=='abstained'
        assert unsupported['prediction_gate_failure_counts']['catboost_size_outside_target']>0
        assert any(x['code']=='catboost_size_outside_target' for x in unsupported['abstention_details'])
        checks.append('prediction_rejections_explain_which_model_failed_the_target')
        for bad in [[],{**query,'shape':[]},{**query,'available_materials':{'phos':'eSM'}},
                    {**query,'available_materials':{'phos':['none']}},
                    {**query,'available_materials':{'unknown':[]}}]:
            try: engine.generate(bad)
            except ValueError: pass
            else: raise AssertionError(bad)
        checks.append('malformed_material_and_query_inputs_raise_clear_errors')
    result={'status':'PASS','checks':checks,'fixed_conditions':run,'jointly_infeasible':impossible,'narrow_bounds':narrow,
            'experimental_hit_rate':None}
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':'PASS','checks':len(checks)}))


if __name__=='__main__': main()
