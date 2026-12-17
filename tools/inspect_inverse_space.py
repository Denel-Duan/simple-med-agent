"""Inspect input-only protocol coverage; not an inverse validation result."""
import json
from collections import defaultdict
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rhdl_tier1.runtime import Tier1
from rhdl_tier1.phospholipid_input import normalize_phospholipid_input

t = Tier1()
variables = [k for k in t.numeric if k.endswith('_ratio') and k != 'apo_ratio'] + [
    'temp_pre_primary_c', 'temp_pre_dispersion_c', 'time_pre_h', 'ph_assembly',
    'temp_assembly_high_c', 'temp_assembly_low_c', 'time_assembly_h']
groups = defaultdict(list)
eligible = [r for r in t.rows if r['formulation_id'] in t.oof.index and str(r['ref_id']).zfill(3) not in ('111', '150')]
for row in eligible:
    row = normalize_phospholipid_input(row)
    signature = json.dumps({k:row.get(k) for k in t.fields if k not in variables}, sort_keys=True)
    groups[signature].append(row)
summaries=[]
for rows in groups.values():
    varying = {k: [min(r[k] for r in rows), max(r[k] for r in rows)] for k in variables
               if all(r.get(k) is not None for r in rows) and len(set(r[k] for r in rows)) > 1}
    if varying and len(rows)>=3:
        summaries.append({'n':len(rows),'papers':len(set(r['ref_id'] for r in rows)),
                          'ids':[r['formulation_id'] for r in rows], 'apo':rows[0]['apo_type'],
                          'phos':rows[0]['phos_primary_type'], 'variables':varying})
print(json.dumps({'eligible':len(eligible), 'groups':len(groups),
                  'varying_groups':sorted(summaries, key=lambda s:-s['n'])}, ensure_ascii=False, indent=2))
