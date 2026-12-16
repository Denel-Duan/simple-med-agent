"""Target-driven inverse design; predictions are not experimental outcomes."""
import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from .runtime import Tier1, clean_recipe, SHAPES

PROCESS = {'temp_pre_primary_c', 'temp_pre_dispersion_c', 'time_pre_h',
           'ph_assembly', 'temp_assembly_high_c', 'temp_assembly_low_c', 'time_assembly_h'}


def precision(key):
    if key.startswith('temp_'): return 1
    if key == 'ph_assembly': return 2
    if key.startswith('time_'): return 3
    return 6


def recipe_key(row, fields):
    return json.dumps({k:round(float(row[k]), precision(k)) if isinstance(row.get(k), (int, float))
                       else row.get(k) for k in fields}, sort_keys=True)


class InverseDesigner:
    """Reuse frozen forward models without looking at measured target labels."""

    def __init__(self, tool=None):
        self.tool = tool or Tier1()
        t = self.tool
        self.variables = sorted({k for k in t.numeric if k.endswith('_ratio') and k != 'apo_ratio'} | PROCESS)
        self.known = set()
        groups = defaultdict(list)
        self.eligible_count = 0
        self.invalid_reference_ids = []
        for source in t.rows:
            raw = {k:source.get(k) for k in t.fields}
            try:
                row = clean_recipe(raw, t.numeric)
            except ValueError:
                self.invalid_reference_ids.append(source['formulation_id'])
                continue
            self.known.add(recipe_key(row, t.fields))
            if source['formulation_id'] not in t.oof.index or str(source['ref_id']).zfill(3) in ('111', '150'):
                continue
            self.eligible_count += 1
            # Missing continuous values are a separate context, never invented.
            context = {k:row.get(k) for k in t.fields if k not in self.variables}
            context['missing_variables'] = [k for k in self.variables if row.get(k) is None]
            groups[json.dumps(context, sort_keys=True)].append((row, source['formulation_id'], str(source['ref_id'])))
        for _, _, row, _ in t.library:
            self.known.add(recipe_key(clean_recipe({k:row.get(k) for k in t.fields}, t.numeric), t.fields))
        self.families = []
        for entries in groups.values():
            unique = {recipe_key(row, t.fields):row for row, _, _ in entries}
            rows = list(unique.values())
            varying = [k for k in self.variables if rows[0].get(k) is not None and
                       max(r[k] for r in rows) > min(r[k] for r in rows)]
            if len(rows) < 3 or not varying or rows[0].get('apo_ratio') != 1:
                continue
            # A present ingredient cannot be interpolated down to zero.
            if any(k.endswith('_ratio') and k != 'chol_ratio' and min(r[k] for r in rows) <= 0 for k in varying):
                continue
            matrix = np.asarray([[r[k] for k in varying] for r in rows], dtype=float)
            self.families.append({'family_id':entries[0][1], 'base':rows[0], 'variables':varying,
                                  'anchors':matrix, 'reference_ids':[x[1] for x in entries],
                                  'reference_papers':sorted({x[2] for x in entries}),
                                  'bounds':{k:[float(matrix[:,j].min()), float(matrix[:,j].max())]
                                            for j,k in enumerate(varying)}})

    def describe_space(self):
        return {'eligible_input_records':self.eligible_count, 'invalid_reference_ids':self.invalid_reference_ids,
                'families':[{k:v for k,v in f.items() if k not in ('base','anchors')} for f in self.families]}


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
