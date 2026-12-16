"""Plan and score prospective experiments; never substitute model predictions."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .runtime import SHAPES

BATCHES=3
COLUMNS=['candidate_id','batch_number','status','observed_size_nm','observed_shape','failure_reason','notes']


def experiment_template(run):
    return pd.DataFrame([{'candidate_id':c['candidate_id'],'batch_number':b,'status':'pending',
                          'observed_size_nm':'','observed_shape':'','failure_reason':'','notes':''}
                         for c in run['candidates'] for b in range(1,BATCHES+1)],columns=COLUMNS)


def _blank(value):
    return value is None or (isinstance(value,str) and not value.strip()) or bool(pd.isna(value))


def score_experiments(run, measurements):
    """Strict pilot rule: all three independent batches must hit size AND shape."""
    missing=set(COLUMNS)-set(measurements.columns)
    if missing: raise ValueError('Missing experiment columns: '+str(sorted(missing)))
    ids=[c['candidate_id'] for c in run['candidates']]
    expected={(cid,b) for cid in ids for b in range(1,BATCHES+1)}
    observed={}
    aliases={v:k for k,v in SHAPES.items()}
    for row in measurements.to_dict('records'):
        cid=row['candidate_id']
        try: batch=float(row['batch_number'])
        except (TypeError,ValueError): raise ValueError('batch_number must be 1, 2 or 3.') from None
        if not np.isfinite(batch) or batch!=int(batch): raise ValueError('batch_number must be an integer.')
        key=(cid,int(batch))
        if key not in expected or key in observed: raise ValueError('Unexpected or duplicate planned experiment: '+str(key))
        status=row['status']
        if status not in ('pending','completed','preparation_failed'): raise ValueError('Invalid experiment status.')
        size,shape=row['observed_size_nm'],row['observed_shape']
        size_hit=shape_hit=joint=None
        if status=='pending':
            if not _blank(size) or not _blank(shape) or not _blank(row['failure_reason']):
                raise ValueError('Pending rows must have empty measured results and failure reason.')
        elif status=='preparation_failed':
            if _blank(row['failure_reason']): raise ValueError('Preparation failure requires a reason.')
            if not _blank(size) or not _blank(shape): raise ValueError('Failed preparation must not contain fabricated measurements.')
            joint=False
        else:
            if _blank(size) or _blank(shape): raise ValueError('Completed batches require measured size and shape.')
            try: size=float(size)
            except (TypeError,ValueError): raise ValueError('Measured size must be numeric.') from None
            if not np.isfinite(size) or size<0: raise ValueError('Measured size must be finite and nonnegative.')
            shape=aliases.get(shape,shape)
            if shape not in set(SHAPES)|{'mixed','uncertain'}: raise ValueError('Unknown measured shape; use mixed or uncertain when appropriate.')
            if not _blank(row['failure_reason']): raise ValueError('Completed rows must not carry preparation failure status.')
            size_hit=bool(run['query']['low']<=size<run['query']['high'])
            shape_hit=shape==run['query']['shape']
            joint=size_hit and shape_hit
        observed[key]={'candidate_id':cid,'batch_number':int(batch),'status':status,
                       'observed_size_nm':size if status=='completed' else None,
                       'observed_shape':shape if status=='completed' else None,
                       'size_hit':size_hit,'shape_hit':shape_hit,'joint_hit':joint}
    if set(observed)!=expected:
        raise ValueError('Experiment rows do not match the full frozen plan; restore missing pending/failed rows.')
    outcomes=[]
    for cid in ids:
        rows=[observed[(cid,b)] for b in range(1,BATCHES+1)]
        hits=[r['joint_hit'] for r in rows]
        outcome='hit' if all(h is True for h in hits) else ('failed' if any(h is False for h in hits) else 'pending')
        outcomes.append({'candidate_id':cid,'outcome':outcome,'batches':rows})
    n=len(ids);total=len(expected)
    complete=sum(r['status']!='pending' for r in observed.values())
    hits=sum(o['outcome']=='hit' for o in outcomes)
    failed=sum(o['outcome']=='failed' for o in outcomes)
    finished=total>0 and complete==total
    return {'source':'operator_supplied_measurements','target':{k:run['query'][k] for k in ('low','high','shape')},
            'planned_formulations':n,'planned_batches':total,'completed_or_failed_batches':complete,
            'preparation_failure_batches':sum(r['status']=='preparation_failed' for r in observed.values()),
            'complete':finished,'confirmed_hit_formulations':hits,'confirmed_failed_formulations':failed,
            'pending_formulations':n-hits-failed,
            'formulation_joint_hit_rate':hits/n if finished else None,
            'batch_joint_hit_rate':sum(r['joint_hit'] is True for r in observed.values())/total if finished else None,
            'target_has_stable_hit':True if hits else (False if finished else None),
            'rule':'all_3_independent_preparations_hit_size_and_shape; preparation_failure_counts_as_failure',
            'distinct_formulation_count':n,'outcomes':outcomes}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--measurements',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    run=json.loads(args.run.read_text(encoding='utf-8-sig'))
    result=score_experiments(run,pd.read_csv(args.measurements,keep_default_na=False))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as out:
        json.dump(result,out,ensure_ascii=False,indent=2,allow_nan=False)
    print(json.dumps({k:result[k] for k in ('complete','planned_formulations','formulation_joint_hit_rate')}))


if __name__=='__main__': main()
