"""Verify experimental-input constraints, never use predictions as ground truth."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import tempfile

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
    exact=engine.validate_query({**query,'fixed':{'apo_type':'22A_peptide',
                                'temp_assembly_low_c':24.85,'time_assembly_h':.515}})
    exact_family=engine._families_for(exact)[0]
    row,_=engine._recipe(exact_family,exact_family['search_vertices'].mean(axis=0),exact)
    assert row['temp_assembly_low_c']==24.85 and row['time_assembly_h']==.515
    checks.append('explicit_fixed_values_are_not_rounded_to_the_search_grid')
    no_grid=engine.generate({**query,'bounds':{'cargo_primary_ratio':[.18000001,.18000002]}})
    assert no_grid['status']=='abstained' and no_grid['forward_evaluations']==0
    assert any(x['code']=='no_representable_value' for x in no_grid['excluded_families'])
    checks.append('ranges_with_no_representable_search_value_abstain')
    for fid,key in [('F0381','surface_ligand_ratio'),('F0384','helper_lipid_primary_ratio'),
                    ('F0384','surface_ligand_ratio')]:
        f=next(f for f in engine.families if f['family_id']==fid)
        q=engine.validate_query({'low':10,'high':15,'shape':'discoidal','min_papers':1})
        prepared=next(f for f in engine._families_for(q) if f['family_id']==fid)
        index=f['variables'].index(key)
        w=np.eye(len(f['anchors']))[f['anchors'][:,index].argmin()]
        old,_=engine._recipe(f,w)
        current,_=engine._recipe(prepared,w,q)
        assert current==old and current[key]==.254238
    checks.append('historical_ligand_and_helper_boundaries_are_quantized_only_once')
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
    if args.stage is None:
        from rhdl_tier1.inverse_experiments import experiment_template, score_experiments
        from rhdl_tier1.inverse_design import export_run
        template=experiment_template(run)
        pending=score_experiments(run,template)
        assert len(template)==3*len(run['candidates'])
        assert not pending['complete'] and pending['formulation_joint_hit_rate'] is None
        assert template.observed_size_nm.eq('').all() and template.observed_shape.eq('').all()
        checks.append('experiment_template_has_only_pending_batches_and_no_imputed_measurements')
        # Synthetic TEST annotations exercise the scorer; these are NOT experimental data.
        measured=template.copy()
        measured['status']='completed'
        measured['observed_size_nm']=12.
        measured['observed_size_nm']=measured['observed_size_nm'].astype(object)
        measured['observed_shape']='盘状'
        scored=score_experiments(run,measured)
        assert scored['complete'] and scored['formulation_joint_hit_rate']==1
        assert scored['distinct_formulation_count']==len(run['candidates'])
        checks.append('joint_measurement_scoring_uses_independent_formulations_not_measurement_count')
        measured.loc[0,['status','observed_size_nm','observed_shape','failure_reason']]=['preparation_failed','','','TEST precipitated']
        scored=score_experiments(run,measured)
        assert scored['preparation_failure_batches']==1
        assert scored['confirmed_failed_formulations']==1
        assert scored['formulation_joint_hit_rate']==(len(run['candidates'])-1)/len(run['candidates'])
        checks.append('failed_preparation_stays_in_the_denominator_and_breaks_reproducible_hit')
        measured.loc[0,['status','observed_size_nm','observed_shape','failure_reason']]=['completed',15.,'discoidal','']
        scored=score_experiments(run,measured)
        assert scored['confirmed_failed_formulations']==1 # half-open high boundary
        measured.loc[0,['observed_size_nm','observed_shape']]=[12.,'mixed']
        assert score_experiments(run,measured)['confirmed_failed_formulations']==1
        measured.loc[0,'observed_shape']='uncertain'
        assert score_experiments(run,measured)['confirmed_failed_formulations']==1
        checks.append('size_boundary_mixed_and_uncertain_shape_do_not_count_as_joint_hits')
        for bad in (measured.iloc[:-1],pd.concat([measured,measured.iloc[:1]],ignore_index=True)):
            try: score_experiments(run,bad)
            except ValueError: pass
            else: raise AssertionError('Incomplete/duplicated plan accepted')
        checks.append('missing_and_duplicate_experiment_rows_cannot_inflate_hit_rate')
        partial=measured.copy()
        partial.loc[0,['status','observed_size_nm','observed_shape','failure_reason']]=['pending','','','']
        assert score_experiments(run,partial)['formulation_joint_hit_rate'] is None
        # Poisoning model predictions must not alter the experimental score.
        import copy
        poisoned=copy.deepcopy(run)
        for c in poisoned['candidates']: c['prediction']={k:999999 for k in c['prediction']}
        assert score_experiments(poisoned,measured)==score_experiments(run,measured)
        checks.append('pending_prevents_final_rate_and_model_predictions_are_not_experimental_truth')
        with tempfile.TemporaryDirectory() as temp:
            dest=Path(temp)/'export'
            export_run(run,dest)
            actual=pd.read_csv(dest/'experiment_log.csv',keep_default_na=False)
            assert score_experiments(run,actual)==pending
            empty=experiment_template(impossible)
            assert score_experiments(impossible,empty)['formulation_joint_hit_rate'] is None
        checks.append('experiment_csv_roundtrip_and_empty_recommendation_remain_unscored')
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':'PASS','checks':len(checks)}))


if __name__=='__main__': main()
