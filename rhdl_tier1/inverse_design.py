"""Target-driven inverse design; predictions are not experimental outcomes."""
import argparse
import json
from collections import defaultdict, Counter
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import Pool
from scipy.optimize import differential_evolution

from .runtime import Tier1, clean_recipe, SHAPES
from .inverse_constraints import constrain_family, MATERIAL_FIELDS, REASONS, unavailable_materials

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
                                  'anchor_reference_ids':[[i for r,i,_ in entries if recipe_key(r,t.fields)==key]
                                                          for key in unique],
                                  'anchor_reference_papers':[[p for r,_,p in entries if recipe_key(r,t.fields)==key]
                                                             for key in unique],
                                  'reference_papers':sorted({x[2] for x in entries}),
                                  'bounds':{k:[float(matrix[:,j].min()), float(matrix[:,j].max())]
                                            for j,k in enumerate(varying)}})

    def describe_space(self):
        return {'eligible_input_records':self.eligible_count, 'invalid_reference_ids':self.invalid_reference_ids,
                'families':[{k:v for k,v in f.items() if k not in ('base','anchors')} for f in self.families]}

    def validate_query(self, query):
        if not isinstance(query,dict): raise ValueError('Query must be an object.')
        allowed = {'low', 'high', 'shape', 'limit', 'seed', 'generations', 'population',
                   'min_papers', 'fixed', 'bounds', 'available_materials'}
        if set(query) - allowed:
            raise ValueError('Unknown query keys: '+str(sorted(set(query)-allowed)))
        q = {'limit':5, 'seed':17, 'generations':8, 'population':24, 'min_papers':2,
             'fixed':{}, 'bounds':{}, 'available_materials':{}, **query}
        if not all(k in q for k in ('low','high','shape')):
            raise ValueError('low, high and shape are required.')
        for key in ('low','high'):
            if isinstance(q[key], bool) or not isinstance(q[key], (int,float)) or not np.isfinite(q[key]):
                raise ValueError('Size bounds must be finite numbers.')
        if not 0 <= q['low'] < q['high'] or not isinstance(q['shape'],str) or q['shape'] not in SHAPES:
            raise ValueError('Invalid size interval or shape.')
        for key, low, high in [('limit',1,20), ('seed',0,2**32-1), ('generations',1,100),
                               ('population',5,256), ('min_papers',1,200)]:
            if type(q[key]) is not int or not low <= q[key] <= high:
                raise ValueError(f'{key} must be an integer in [{low}, {high}].')
        if not isinstance(q['fixed'], dict) or not isinstance(q['bounds'], dict):
            raise ValueError('fixed and bounds must be objects.')
        available=q['available_materials']
        if not isinstance(available,dict) or set(available)-set(MATERIAL_FIELDS):
            raise ValueError('available_materials contains an unknown material group.')
        for group,names in available.items():
            if not isinstance(names,list) or not all(isinstance(n,str) and n.strip()==n and n and
                    n not in ('none','not_reported') for n in names):
                raise ValueError(f'{group}: use material-name lists; [] means this group is unavailable.')
        if (set(q['fixed']) | set(q['bounds'])) - set(self.tool.fields):
            raise ValueError('Constraints contain unknown, derived or outcome fields.')
        if set(q['fixed']) & set(q['bounds']):
            raise ValueError('A field cannot occur in both fixed and bounds.')
        for k,v in q['fixed'].items():
            if k in self.tool.numeric:
                if v is not None and (isinstance(v,bool) or not isinstance(v,(int,float)) or not np.isfinite(v)):
                    raise ValueError(f'{k}: fixed numeric value must be finite or null.')
            elif v is not None and not isinstance(v,str):
                raise ValueError(f'{k}: fixed category must be a string or null.')
        for k,v in q['bounds'].items():
            if k not in self.tool.numeric or not isinstance(v,list) or len(v)!=2 or not all(
                    not isinstance(x,bool) and isinstance(x,(int,float)) and np.isfinite(x) for x in v) or v[0]>=v[1]:
                raise ValueError(f'{k}: bounds must be two increasing finite numeric values.')
        return q

    def _families_for(self, q, diagnostics=False):
        selected=[]
        excluded=[]
        for f in self.families:
            if len(f['reference_papers']) < q['min_papers']:
                excluded.append({'family_id':f['family_id'],'code':'insufficient_paper_support',
                                 'paper_count':len(f['reference_papers'])})
                continue
            missing=unavailable_materials(f['base'],q['available_materials'])
            if missing:
                excluded.append({'family_id':f['family_id'],'code':'unavailable_or_unknown_material','materials':missing})
                continue
            mismatch=[k for k,v in q['fixed'].items() if k not in f['variables'] and f['base'].get(k)!=v]
            if mismatch:
                excluded.append({'family_id':f['family_id'],'code':'fixed_context_mismatch','fields':mismatch})
                continue
            valid=True
            for k,(low,high) in q['bounds'].items():
                if k in f['bounds']:
                    a,b=f['bounds'][k]
                    valid &= max(a,low) <= min(b,high)
                else:
                    value=f['base'].get(k)
                    valid &= value is not None and low <= value <= high
            if not valid:
                excluded.append({'family_id':f['family_id'],'code':'bounds_outside_supported_range'})
                continue
            constrained,reason=constrain_family(f,q,precision)
            if constrained is None:
                excluded.append({'family_id':f['family_id'],**reason})
            else:
                active=constrained['search_vertices'].max(axis=0)>1e-8
                papers=sorted({p for use,ps in zip(active,f['anchor_reference_papers']) if use for p in ps})
                refs=sorted({i for use,ids in zip(active,f['anchor_reference_ids']) if use for i in ids})
                if len(papers)<q['min_papers']:
                    excluded.append({'family_id':f['family_id'],'code':'insufficient_feasible_paper_support',
                                     'feasible_reference_papers':papers})
                else:
                    selected.append({**constrained,'feasible_reference_papers':papers,'feasible_reference_ids':refs})
        return (selected,excluded) if diagnostics else selected

    def _recipe(self, f, weights, query=None):
        weights=np.maximum(weights,0)
        weights=weights/weights.sum() if weights.sum()>0 else np.full(len(weights),1/len(weights))
        row=dict(f['base'])
        for k, value in zip(f['variables'],weights@f['anchors']):
            if query is not None and k in query['fixed']:
                row[k]=query['fixed'][k]
                continue
            # Quantize first; evaluate and export exactly this recipe.
            scale=10**precision(k)
            if 'output_bounds' in f:
                lo,hi=f['output_bounds'][k] # Already quantized; do not ceil/floor twice.
            else:
                a,b=f['bounds'][k]
                lo,hi=np.ceil(a*scale)/scale,np.floor(b*scale)/scale
            row[k]=float(np.clip(round(float(value),precision(k)),lo,hi))
        return clean_recipe(row,self.tool.numeric), weights

    def _predict(self, rows):
        """Fresh inference; never read cached candidate predictions/CDF values."""
        t=self.tool
        prediction=t.predict(rows)
        frame=t.builder.transform(rows)
        cb=np.maximum(0,t.size.predict(Pool(frame[t.config['size_columns']],
                         cat_features=t.config['size_categorical'],thread_count=1)))
        extra=np.maximum(0,t.forest_predict(frame[t.config['extra_columns']]))
        prediction['catboost_size_nm']=cb
        prediction['extra_trees_size_nm']=extra
        return prediction.to_dict('records')

    @staticmethod
    def _loss(prediction,q):
        width=q['high']-q['low']
        return (abs(prediction['predicted_size_nm']-(q['low']+q['high'])/2)/width
                +2*(1-prediction['p_'+q['shape']])
                +.5*abs(prediction['catboost_size_nm']-prediction['extra_trees_size_nm'])/width)

    @staticmethod
    def _constraints_hold(row,q):
        if unavailable_materials(row,q.get('available_materials',{})): return False
        if any(row.get(k)!=v for k,v in q['fixed'].items()): return False
        if any(row.get(k) is None or not low <= row[k] <= high for k,(low,high) in q['bounds'].items()): return False
        high,low=row.get('temp_assembly_high_c'),row.get('temp_assembly_low_c')
        if high is not None and low is not None and high<low: return False
        if row.get('ph_assembly') is not None and not 0<=row['ph_assembly']<=14: return False
        return all(v is None or not k.startswith('time_') or v>=0 for k,v in row.items())

    @staticmethod
    def _gate(prediction,q):
        return (all(q['low']<=prediction[k]<q['high'] for k in
                    ('predicted_size_nm','catboost_size_nm','extra_trees_size_nm'))
                and prediction['p_'+q['shape']]>=.8)

    @staticmethod
    def _gate_failures(prediction,q):
        keys=('predicted_size_nm','catboost_size_nm','extra_trees_size_nm','p_'+q['shape'])
        if not all(np.isfinite(prediction[k]) for k in keys): return ['non_finite_prediction']
        failures=[]
        for key,code in [('predicted_size_nm','ensemble_size_outside_target'),
                         ('catboost_size_nm','catboost_size_outside_target'),
                         ('extra_trees_size_nm','extra_trees_size_outside_target')]:
            if not q['low']<=prediction[key]<q['high']: failures.append(code)
        if prediction['p_'+q['shape']]<.8: failures.append('shape_score_below_threshold')
        return failures

    @staticmethod
    def _vector(row,f):
        bounds=np.asarray(list(f['bounds'].values()))
        return (np.asarray([row[k] for k in f['variables']])-bounds[:,0])/(bounds[:,1]-bounds[:,0])

    def generate(self, query):
        q=self.validate_query(query)
        families,excluded=self._families_for(q,diagnostics=True)
        pool={}
        evaluations=0
        for f in families:
            rng=np.random.default_rng(np.random.SeedSequence([q['seed'],int(f['family_id'][1:])]))
            def objective(x):
                nonlocal evaluations
                vectors=np.atleast_2d(x.T if x.ndim==2 else x)
                pairs=[]
                for w in vectors:
                    if f['constraint_active']:
                        w=np.maximum(w,0)
                        w=w/w.sum() if w.sum()>0 else np.full(len(w),1/len(w))
                        pairs.append(self._recipe(f,w@f['search_vertices'],q))
                    else:
                        pairs.append(self._recipe(f,w,q)) # Preserve the v1 normalization path.
                predictions=self._predict([r for r,_ in pairs])
                evaluations+=len(pairs)
                losses=[]
                for (row,w),p in zip(pairs,predictions):
                    loss=self._loss(p,q)
                    if not self._constraints_hold(row,q): loss+=1e6
                    losses.append(loss)
                    key=recipe_key(row,self.tool.fields)
                    if key not in self.known and loss<1e6:
                        pool.setdefault(key,{'recipe':row,'weights':w,'prediction':p,'loss':loss,'family':f})
                return np.asarray(losses) if x.ndim==2 else losses[0]
            if len(f['search_vertices'])==1:
                objective(np.ones((1,1)))
                continue
            initial=rng.uniform(.01,1.,size=(q['population'],len(f['search_vertices'])))
            if f['constraint_active']:
                count=min(q['population'],len(f['search_vertices']))
                initial[:count]=np.eye(len(f['search_vertices']))[:count]
            differential_evolution(objective,[(0.,1.)]*len(f['search_vertices']), init=initial,
                                   rng=rng, maxiter=q['generations'],polish=False,
                                   vectorized=True, updating='deferred',tol=0,atol=0)
        ordered=sorted(pool.values(),key=lambda x:(x['loss'],recipe_key(x['recipe'],self.tool.fields)))
        gate_counts=Counter(code for item in ordered for code in self._gate_failures(item['prediction'],q))
        candidates=[]
        checks=0
        rejected={'base_model_gate':0,'near_reference':0,'diversity':0,'local_stability':0}
        for item in ordered:
            if len(candidates)>=q['limit'] or checks>=100: break
            f=item['family'];row=item['recipe'];prediction=item['prediction']
            if not self._gate(prediction,q):
                rejected['base_model_gate']+=1
                continue
            normalized=self._vector(row,f)
            b=np.asarray(list(f['bounds'].values()))
            anchors=(f['anchors']-b[:,0])/(b[:,1]-b[:,0])
            nearest=float(np.linalg.norm(anchors-normalized,axis=1).min())
            if nearest<.05:
                rejected['near_reference']+=1
                continue
            if any(c['family_id']==f['family_id'] and
                   np.linalg.norm(self._vector(c['recipe'],f)-normalized)<.1 for c in candidates):
                rejected['diversity']+=1
                continue
            perturbations=[self._recipe(f,.98*item['weights']+.02*v,q)[0] for v in f['search_vertices']]
            local=self._predict(perturbations)
            evaluations+=len(perturbations);checks+=1
            passed=sum(self._gate(p,q) and self._constraints_hold(r,q) for r,p in zip(perturbations,local))
            if passed!=len(perturbations):
                rejected['local_stability']+=1
                continue
            risks=['unmeasured_formulation','heuristic_gates_not_calibrated','protocol_review_required']
            if len(f['feasible_reference_papers'])==1: risks.append('single_paper_support')
            candidates.append({'candidate_id':f'G{len(candidates)+1:04d}', 'recipe':item['recipe'],
                               'prediction':item['prediction'], 'search_loss':item['loss'],
                               'reference_ids':f['reference_ids'], 'reference_papers':f['reference_papers'],
                               'feasible_reference_ids':f['feasible_reference_ids'],
                               'feasible_reference_papers':f['feasible_reference_papers'],
                               'family_id':f['family_id'], 'search_bounds':f['bounds'],
                               'weights':item['weights'].tolist(), 'anchor_reference_ids':f['anchor_reference_ids'],
                               'feasible_search_vertex_count':len(f['search_vertices']),
                               'nearest_reference_distance':nearest,
                               'local_check':{'passed':int(passed),'total':len(local),
                                              'size_min_nm':min(p['predicted_size_nm'] for p in local),
                                              'size_max_nm':max(p['predicted_size_nm'] for p in local),
                                              'target_shape_score_min':min(p['p_'+q['shape']] for p in local)},
                               'missing_input_fields':[k for k,v in row.items() if v is None],
                               'risk_flags':risks, 'experiment_ready':False})
        status='computational_candidates' if candidates else 'abstained'
        reason=None if candidates else ('no_supported_context' if not families else 'no_candidate_passed_within_budget')
        exclusion_counts=Counter(x['code'] for x in excluded)
        blockers=Counter(exclusion_counts if not families else gate_counts)
        if not candidates and families:
            blockers.update({k:v for k,v in rejected.items() if k!='base_model_gate' and v})
            if not pool: blockers['no_novel_recipe_within_budget']+=1
        details=[] if candidates else [{'code':code,'count':count,'message':REASONS[code]}
                                      for code,count in blockers.items()]
        return {'schema_version':'inverse-design-v2', 'status':status, 'abstention_reason':reason, 'query':q,
                'excluded_families':excluded,
                'exclusion_reason_counts':dict(exclusion_counts),
                'prediction_gate_failure_counts':dict(gate_counts),
                'abstention_details':details,
                'diagnostic_counting':'first_blocker_per_family; prediction_failure_counts_may_overlap',
                'model_version':self.tool.manifest['version'], 'eligible_families':len(families),
                'model_files':self.tool.manifest['files'],
                'forward_evaluations':evaluations,'novel_recipes_evaluated':len(pool),
                'local_recipes_checked':checks,'local_check_budget':100,'rejected':rejected,
                'policy':{'min_shape_score':.8,'size_gate':'both_models_in_half_open_target_interval',
                          'local_weight_shift':.02,'min_reference_distance':.05,'min_output_distance':.1,
                          'uncertainty':'not_calibrated','experimental_hit_rate':None},
                'experiment_policy':{'independent_preparations_per_formulation':3,
                                     'formulation_hit_requires_all_batches':True},
                'searched_families':[{**{k:f[k] for k in ('family_id','reference_ids','reference_papers','bounds','output_bounds',
                                                         'feasible_reference_papers','feasible_reference_ids')},
                                      'feasible_weight_vertices':f['search_vertices'].tolist()} for f in families],
                'candidates':candidates}


def export_run(result, output):
    """Write an immutable run directory; missing numeric inputs remain empty in CSV."""
    output=Path(output)
    output.mkdir(parents=True,exist_ok=False)
    (output/'run.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    records=[]
    for c in result['candidates']:
        records.append({**c['recipe'],**c['prediction'],
                        'candidate_id':c['candidate_id'],'family_id':c['family_id'],
                        'target_low_nm':result['query']['low'],'target_high_nm':result['query']['high'],
                        'target_shape':result['query']['shape'],'seed':result['query']['seed'],
                        'model_version':result['model_version'],'measured':False,'experiment_ready':False,
                        'reference_ids':'|'.join(c['reference_ids']),
                        'reference_papers':'|'.join(c['reference_papers']),
                        'feasible_reference_papers':'|'.join(c.get('feasible_reference_papers',c['reference_papers'])),
                        'risk_flags':'|'.join(c['risk_flags'])})
    columns=None if records else ['candidate_id','predicted_size_nm','target_shape','experiment_ready']
    pd.DataFrame(records,columns=columns).to_csv(output/'candidates.csv',index=False,encoding='utf-8-sig')
    from .inverse_experiments import experiment_template
    experiment_template(result).to_csv(output/'experiment_log.csv',index=False,encoding='utf-8-sig')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--query', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    tool = Tier1()
    if args.smoke:
        result = {'kind':'forward_smoke_only', 'model_version':tool.manifest['version'],
                  'prediction':tool.predict([tool.rows[57]]).to_dict('records')[0]}
    else:
        if args.query is None: parser.error('--query is required unless --smoke is set.')
        result=InverseDesigner(tool).generate(json.loads(args.query.read_text(encoding='utf-8-sig')))
    if args.smoke:
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output/'smoke.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    else:
        export_run(result,args.output)
    print(json.dumps({k:result[k] for k in ('status','eligible_families','forward_evaluations') if k in result},ensure_ascii=False))


if __name__ == '__main__':
    main()
