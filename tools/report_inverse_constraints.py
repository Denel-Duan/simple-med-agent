"""Record v2 input-constraint examples and explicit v1 compatibility checks."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rhdl_tier1.inverse_design import InverseDesigner

root=Path(__file__).resolve().parents[1]
dest=root/'docs/inverse-design/constraints-v2'
engine=InverseDesigner()
comparisons=[]
for name in ('example_10_15','example_core_shell','example_lovastatin'):
    old=json.loads((dest.parent/name/'run.json').read_text(encoding='utf-8'))
    new=engine.generate(old['query'])
    strip=lambda run:[{'recipe':c['recipe'],'prediction':c['prediction']} for c in run['candidates']]
    same=strip(old)==strip(new)
    comparisons.append({'example':name,'same_recipes_and_predictions':same,
                        'old_count':len(old['candidates']),'new_count':len(new['candidates'])})
    if not same: raise AssertionError(comparisons[-1])
(dest/'v1-example-compatibility.json').write_text(json.dumps({'status':'PASS','comparisons':comparisons},
                                                ensure_ascii=False,indent=2),encoding='utf-8')
run=json.loads((dest/'fixed_process_example/run.json').read_text(encoding='utf-8'))
negative=json.loads((dest/'conflicting_process_example/run.json').read_text(encoding='utf-8'))
summary={'status':run['status'],'fixed':run['query']['fixed'],
         'available_materials':run['query']['available_materials'],
         'candidates':[{'candidate_id':c['candidate_id'],'size_nm':c['prediction']['predicted_size_nm'],
                        'shape_score':c['prediction']['p_discoidal'],
                        'cargo_primary_ratio':c['recipe']['cargo_primary_ratio'],
                        'temperature_c':c['recipe']['temp_assembly_low_c'],
                        'assembly_time_h':c['recipe']['time_assembly_h'],
                        'feasible_reference_papers':c['feasible_reference_papers'],
                        'experiment_ready':c['experiment_ready']} for c in run['candidates']],
         'conflicting_query':{'status':negative['status'],'forward_evaluations':negative['forward_evaluations'],
                              'reasons':negative['abstention_details']},
         'experimental_hit_rate':None}
(dest/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'compatibility':'PASS','candidate_count':len(run['candidates']),
                   'sizes':[round(c['prediction']['predicted_size_nm'],3) for c in run['candidates']]}))
