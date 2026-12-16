"""Deterministic engineering checks, not an experimental hit-rate evaluation."""
import argparse
import json
import hashlib
import tempfile
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rhdl_tier1.inverse_design import InverseDesigner, recipe_key, export_run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stage', choices=['space', 'search'])
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    engine = InverseDesigner()
    frozen_before={name:hashlib.sha256((engine.tool.assets/name).read_bytes()).hexdigest()
                   for name in engine.tool.manifest['files']}
    space = engine.describe_space()
    assert space['eligible_input_records'] == 531, space
    assert len(space['families']) > 0
    by_id = {r['formulation_id']:r for r in engine.tool.rows}
    for family in space['families']:
        assert not any(str(by_id[i]['ref_id']).zfill(3) in ('111','150') for i in family['reference_ids'])
        assert len(family['reference_ids']) >= 3
        assert all(lo < hi for lo, hi in family['bounds'].values())
    result = {'stage':'space', 'status':'PASS', 'space':space}
    if args.stage != 'space':
        query={'low':10,'high':15,'shape':'discoidal','fixed':{'apo_type':'22A_peptide'},
               'generations':2,'population':8,'limit':3}
        run=engine.generate(query)
        assert run['forward_evaluations']>0
        assert run['candidates']
        for c in run['candidates']:
            assert recipe_key(c['recipe'],engine.tool.fields) not in engine.known
            assert set(c['recipe'])==set(engine.tool.fields)
            assert c['recipe']['apo_ratio']==1
        result.update(stage='search',run=run)
        if args.stage is None:
            checks=[]
            def record(name): checks.append(name)
            assert run['status']=='computational_candidates'
            for c in run['candidates']:
                assert c['experiment_ready'] is False
                assert engine._gate(c['prediction'],run['query'])
                assert engine._constraints_hold(c['recipe'],run['query'])
                assert c['local_check']['passed']==c['local_check']['total']
                assert len(c['reference_papers'])>=2
                f=next(f for f in engine.families if f['family_id']==c['family_id'])
                for key,(low,high) in f['bounds'].items():
                    assert low<=c['recipe'][key]<=high
                reconstructed,_=engine._recipe(f,np.asarray(c['weights']))
                assert reconstructed==c['recipe']
            record('novel_54_field_recipes_constraints_provenance_and_local_checks')
            # Re-run with caches unavailable and measured labels changed.
            original=[{k:r.get(k) for k in ('Shape_Observed','Size_Mean_nm')} for r in engine.tool.rows]
            try:
                for row in engine.tool.rows:
                    row.update(Size_Mean_nm=999999, Shape_Observed='poisoned_label')
                with patch.object(engine.tool,'recommend',side_effect=AssertionError('cache used')), \
                     patch.object(engine.tool,'interval_score',side_effect=AssertionError('cache used')):
                    repeated=InverseDesigner(engine.tool).generate(query)
                assert run==repeated
            finally:
                for row,labels in zip(engine.tool.rows,original): row.update(labels)
            record('same_seed_reproducible_and_no_measured_label_or_recommendation_cache_use')
            predictions=engine._predict([c['recipe'] for c in run['candidates']])
            for c,p in zip(run['candidates'],predictions):
                assert p==c['prediction']
                mean=np.dot(engine.tool.config['weights'],[p['catboost_size_nm'],p['extra_trees_size_nm']])
                assert abs(mean-p['predicted_size_nm'])<1e-10
            record('exported_recipe_fresh_inference_and_frozen_ensemble_formula')
            alternatives={
                'unsupported_material':{**query,'fixed':{'apo_type':'not_a_known_material'}},
                'unsupported_size':{**query,'low':1000,'high':1100},
                'unsupported_shape_in_this_context':{**query,'shape':'spherical'},
                'infeasible_bounds':{**query,'bounds':{'cargo_primary_ratio':[20,30]}},
            }
            alternate_runs={name:engine.generate(q) for name,q in alternatives.items()}
            assert all(r['status']=='abstained' and not r['candidates'] for r in alternate_runs.values())
            assert alternate_runs['unsupported_material']['forward_evaluations']==0
            record('unsupported_material_size_shape_and_infeasible_bounds_abstain_without_relaxing')
            bounded=engine.generate({**query,'bounds':{'cargo_primary_ratio':[.18,.30]}})
            assert bounded['candidates']
            assert all(.18<=c['recipe']['cargo_primary_ratio']<=.30 for c in bounded['candidates'])
            record('requested_numeric_bounds_are_enforced')
            changed_target=engine.generate({**query,'high':12})
            assert changed_target['candidates']
            assert [c['recipe'] for c in run['candidates']] != [c['recipe'] for c in changed_target['candidates']]
            assert all(engine._gate(c['prediction'],changed_target['query']) for c in changed_target['candidates'])
            record('changing_target_changes_generated_recipes_and_reapplies_new_interval')
            invalid_queries=[{**query,'low':float('nan')},{**query,'high':10},
                             {**query,'shape':'unknown'},{**query,'fixed':{'Size_Mean_nm':12}},
                             {**query,'bounds':{'apo_type':[1,2]}},{**query,'population':True},
                             {**query,'unrecognized':1},{**query,'bounds':{'cargo_primary_ratio':[1,1]}}]
            for bad in invalid_queries:
                try: engine.generate(bad)
                except ValueError: pass
                else: raise AssertionError(bad)
            record('malformed_queries_unknown_keys_and_outcome_constraints_rejected')
            # Controlled values exercise half-open bounds, disagreement and shape gate.
            fake={'predicted_size_nm':12,'catboost_size_nm':11,'extra_trees_size_nm':13,'p_discoidal':.8}
            assert engine._gate(fake,run['query'])
            assert not engine._gate({**fake,'catboost_size_nm':15},run['query'])
            assert not engine._gate({**fake,'extra_trees_size_nm':9},run['query'])
            assert not engine._gate({**fake,'p_discoidal':.799},run['query'])
            record('half_open_interval_two_model_agreement_and_shape_threshold_logic')
            with tempfile.TemporaryDirectory() as temp:
                dest=Path(temp)/'run'
                export_run(run,dest)
                assert json.loads((dest/'run.json').read_text(encoding='utf-8'))==run
                csv=pd.read_csv(dest/'candidates.csv',keep_default_na=False)
                assert len(csv)==len(run['candidates'])
                assert set(engine.tool.fields)<=set(csv.columns)
                for key in run['candidates'][0]['missing_input_fields']:
                    assert csv.iloc[0][key]==''
                try: export_run(run,dest)
                except FileExistsError: pass
                else: raise AssertionError('Existing output overwritten')
                empty=Path(temp)/'empty'
                export_run(alternate_runs['unsupported_material'],empty)
                assert len(pd.read_csv(empty/'candidates.csv'))==0
            record('json_csv_roundtrip_missing_preserved_empty_export_and_overwrite_rejected')
            frozen_after={name:hashlib.sha256((engine.tool.assets/name).read_bytes()).hexdigest()
                          for name in engine.tool.manifest['files']}
            assert frozen_before==frozen_after==engine.tool.manifest['files']
            record('all_frozen_model_and_data_asset_bytes_unchanged')
            result.update(stage='full',checks=checks,alternatives=alternate_runs,bounded=bounded,changed_target=changed_target,
                          experimental_hit_rate=None,external_validation=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'stage':result['stage'], 'status':'PASS', 'families':len(space['families']),
                      'multi_paper_families':sum(len(f['reference_papers'])>=2 for f in space['families']),
                      'checks':len(result.get('checks',[]))}))


if __name__ == '__main__':
    main()
