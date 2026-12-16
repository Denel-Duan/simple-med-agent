"""Summarize saved computational examples without inventing measured outcomes."""
import importlib.metadata
import json
import platform
from pathlib import Path

root=Path(__file__).resolve().parents[1]
dest=root/'docs/inverse-design'
records=[]
for name in ('example_10_15','example_core_shell','example_lovastatin'):
    run=json.loads((dest/name/'run.json').read_text(encoding='utf-8'))
    records.append({'example':name,'query':run['query'],'status':run['status'],
                    'forward_evaluations':run['forward_evaluations'],
                    'candidates':[{'candidate_id':c['candidate_id'],**c['prediction'],
                                   'reference_papers':c['reference_papers'],
                                   'local_check':c['local_check'],
                                   'missing_input_fields':c['missing_input_fields']} for c in run['candidates']]})
(dest/'summary.json').write_text(json.dumps({'computational_examples':records,
    'experimental_hit_rate':None,'external_validation':False},ensure_ascii=False,indent=2),encoding='utf-8')
versions={p:importlib.metadata.version(p) for p in ('numpy','pandas','scipy','catboost','openpyxl')}
(dest/'environment.json').write_text(json.dumps({'python':platform.python_version(),
    'packages':versions},indent=2),encoding='utf-8')
(dest/'requirements.txt').write_text(''.join(f'{p}=={v}\n' for p,v in versions.items()),encoding='utf-8')
for r in records:
    print(r['example'],r['status'],[(c['candidate_id'],round(c['predicted_size_nm'],3)) for c in r['candidates']])
