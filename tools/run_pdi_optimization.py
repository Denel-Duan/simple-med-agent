"""Second-round exploratory PDI optimization on unchanged paper-group partitions."""
import argparse
import importlib.metadata
import json
from pathlib import Path
import shutil
import sys
import time

import numpy as np
import pandas as pd
from joblib import dump,load
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score
from sklearn.model_selection import GroupKFold

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from rhdl_tier1.runtime import Tier1
from rhdl_tier1.pdi_models import feature_frame,PDIPredictor
from rhdl_tier1.pdi_optimization import OptimizedPDIRegressor


def write_json(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')


def select(options,x,y,groups,cats,fields,seed,cfg):
    splits=list(GroupKFold(n_splits=cfg['inner_folds'],shuffle=True,random_state=seed).split(x,y,groups))
    records=[]
    for family,params in options:
        pred=np.full(len(y),np.nan)
        for train,test in splits:
            assert not set(groups[train])&set(groups[test])
            model=OptimizedPDIRegressor(params,cats,fields,seed,cfg['minimum_feature_coverage'])
            model.fit(x.iloc[train],y[train],groups[train])
            pred[test]=model.predict(x.iloc[test])
        records.append({'family':family,'params':params,
            'inner_RMSE':float(np.sqrt(mean_squared_error(y,pred))),
            'inner_MAE':float(mean_absolute_error(y,pred)),
            'margin90':float(np.quantile(np.maximum(y-pred,0),cfg['residual_quantile'],method='higher')),
            'predictions':pred})
    return records,splits


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    dest=args.output.resolve();dest.mkdir(parents=True,exist_ok=False)
    start=time.time()
    cfg=json.loads((ROOT/'experiments/pdi_optimization/config.json').read_text(encoding='utf-8'))
    write_json(dest/'config.json',cfg)
    tool=Tier1()
    rows=[r for r in tool.rows if r.get('PDI') is not None]
    ids=np.asarray([r['formulation_id'] for r in rows]);groups=np.asarray([str(r['ref_id']).zfill(3) for r in rows])
    y=np.asarray([r['PDI'] for r in rows],dtype=float)
    assert len(y)==229 and len(set(groups))==74
    x,cats=feature_frame(rows,tool.dictionary,tool.fields)
    olddir=ROOT/'docs/pdi-study/evidence'
    labels=pd.read_csv(olddir/'labels.csv',dtype={'ref_id':str})
    assert labels.formulation_id.tolist()==ids.tolist() and np.array_equal(labels.PDI,y)
    prior=pd.read_csv(olddir/'oof_predictions.csv',dtype={'ref_id':str})
    manifest=pd.read_csv(olddir/'outer_fold_manifest.csv',dtype={'ref_id':str})
    manifest=manifest[manifest.scope=='full_229']
    options=[(family,p) for family,ps in cfg['families'].items() for p in ps]
    assert len(options)==19
    outputs=[];selections=[];inner_manifests=[];selected_inner=[];column_records=[]
    for seed in cfg['seeds']:
        assignment=manifest[manifest.seed==seed].set_index('formulation_id').outer_fold
        for fold in range(1,cfg['outer_folds']+1):
            mask=np.asarray([assignment[i]==fold for i in ids]);train=np.flatnonzero(~mask);test=np.flatnonzero(mask)
            assert not set(groups[train])&set(groups[test])
            tx=x.iloc[train].reset_index(drop=True);ty=y[train];tg=groups[train]
            records,splits=select(options,tx,ty,tg,cats,tool.fields,seed+fold,cfg)
            chosen={family:min((r for r in records if r['family']==family),key=lambda r:r['inner_RMSE'])
                    for family in cfg['families']}
            chosen['OverallSelection']=min(records,key=lambda r:r['inner_RMSE'])
            for inner_fold,(a,b) in enumerate(splits,1):
                for local in b:inner_manifests.append({'seed':seed,'outer_fold':fold,'inner_fold':inner_fold,
                                                      'formulation_id':ids[train[local]],'ref_id':tg[local]})
            fitted={};result={}
            for route,record in chosen.items():
                key=json.dumps(record['params'],sort_keys=True)
                if key not in fitted:
                    model=OptimizedPDIRegressor(record['params'],cats,tool.fields,seed+fold,cfg['minimum_feature_coverage'])
                    model.fit(tx,ty,tg)
                    fitted[key]=(model,model.predict(x.iloc[test]))
                model,pred=fitted[key]
                result[route]=(pred,record['margin90'],record['params'])
                column_records.append({'seed':seed,'outer_fold':fold,'route':route,'columns':model.columns})
                for local,p in enumerate(record['predictions']):
                    selected_inner.append({'seed':seed,'outer_fold':fold,'route':route,
                        'formulation_id':ids[train[local]],'ref_id':tg[local],
                        'observed_pdi':float(ty[local]),'predicted_pdi':float(p)})
            selections.append({'seed':seed,'outer_fold':fold,
                'candidates':[{k:v for k,v in r.items() if k!='predictions'} for r in records],
                'selected':{k:{a:b for a,b in r.items() if a!='predictions'} for k,r in chosen.items()}})
            result['Mean']=(np.full(len(test),np.mean(ty)),0.,{'algorithm':'Mean'})
            result['Median']=(np.full(len(test),np.median(ty)),0.,{'algorithm':'Median'})
            for oldroute in ('Neighbor','Regression'):
                old=prior[(prior.scope=='full_229')&(prior.seed==seed)&(prior.route==oldroute)].set_index('formulation_id')
                part=old.loc[ids[test]]
                assert np.array_equal(part.observed_pdi,y[test]) and (part.outer_fold==fold).all()
                result['V1'+oldroute]=(part.predicted_pdi.to_numpy(),part.empirical_margin90.to_numpy(),{'algorithm':'saved_v1_oof'})
            for route,(pred,margin,params) in result.items():
                margins=np.broadcast_to(np.asarray(margin),len(test))
                for i,p,m in zip(test,pred,margins):
                    outputs.append({'seed':seed,'outer_fold':fold,'route':route,'formulation_id':ids[i],
                        'ref_id':groups[i],'observed_pdi':float(y[i]),'predicted_pdi':float(p),
                        'empirical_margin90':float(m),'selected_params':json.dumps(params,sort_keys=True)})
            pd.DataFrame(outputs).to_csv(dest/'oof_predictions.csv',index=False)
            write_json(dest/'selection.json',selections)
            print(f'seed={seed} fold={fold} done; overall={chosen["OverallSelection"]["family"]}',flush=True)
    pd.DataFrame(inner_manifests).to_csv(dest/'inner_fold_manifest.csv',index=False)
    manifest.to_csv(dest/'outer_fold_manifest.csv',index=False)
    pd.DataFrame(selected_inner).to_csv(dest/'selected_inner_oof.csv',index=False)
    write_json(dest/'selected_columns.json',column_records)
    frame=pd.DataFrame(outputs);metrics=[];risk=[]
    for (seed,route),part in frame.groupby(['seed','route'],sort=False):
        yy=part.observed_pdi.to_numpy();pp=part.predicted_pdi.to_numpy()
        assert len(part)==229
        metrics.append({'seed':int(seed),'route':route,'n':len(part),
            'MAE':float(mean_absolute_error(yy,pp)),'RMSE':float(np.sqrt(mean_squared_error(yy,pp))),
            'R2':float(r2_score(yy,pp)),
            'paper_equal_MAE':float(part.assign(ae=np.abs(yy-pp)).groupby('ref_id').ae.mean().mean())})
        for threshold in cfg['thresholds']:
            policies=[(f'margin_{m:.2f}',np.full(len(part),m)) for m in cfg['fixed_margins']]
            if route not in ('Mean','Median'):policies.append(('inner_residual90',part.empirical_margin90.to_numpy()))
            for policy,margin in policies:
                accepted=pp+margin<=threshold;false=accepted&(yy>threshold)
                risk.append({'seed':int(seed),'route':route,'threshold':threshold,'policy':policy,'n':len(part),
                    'accepted':int(accepted.sum()),'false_low':int(false.sum()),'coverage':float(accepted.mean()),
                    'false_low_rate':float(false.sum()/accepted.sum()) if accepted.any() else None,
                    'low_pdi_recall':float((accepted&(yy<=threshold)).sum()/(yy<=threshold).sum())})
    mt=pd.DataFrame(metrics);mt.to_csv(dest/'metrics_per_seed.csv',index=False)
    pd.DataFrame(risk).to_csv(dest/'risk_coverage.csv',index=False)
    summary=[{'route':route,**{k+'_'+stat:float(getattr(p[k],stat)()) for k in
               ('MAE','RMSE','R2','paper_equal_MAE') for stat in ('mean','std')}} for route,p in mt.groupby('route')]
    pd.DataFrame(summary).to_csv(dest/'metrics_summary.csv',index=False)
    final_records,_=select(options,x,y,groups,cats,tool.fields,cfg['final_seed'],cfg)
    best=min(final_records,key=lambda r:r['inner_RMSE'])
    final=OptimizedPDIRegressor(best['params'],cats,tool.fields,cfg['final_seed'],cfg['minimum_feature_coverage'])
    final.fit(x,y,groups)
    bundle={'version':'rhdl-pdi-optimization-20261217','route':'OptimizedPDI','model':final,
        'fields':tool.fields,'dictionary':tool.dictionary,'training_ids':ids.tolist(),'training_refs':groups.tolist(),
        'inner_residual_margin_90':best['margin90'],'selected_params':best['params'],'training_records':229,
        'external_validation':False,'development_reused_outer_folds':True}
    dump(bundle,dest/'pdi_optimized.joblib',compress=3)
    reloaded=load(dest/'pdi_optimized.joblib')
    assert np.array_equal(final.predict(x.iloc[:5]),reloaded['model'].predict(x.iloc[:5]))
    write_json(dest/'final_config.json',{'selected':{k:v for k,v in best.items() if k!='predictions'},
        'candidates':[{k:v for k,v in r.items() if k!='predictions'} for r in final_records],
        'columns':final.columns,'training_ids':ids.tolist(),'training_refs':groups.tolist()})
    recipes=json.loads((ROOT/'examples/pdi/generated_candidates.json').read_text(encoding='utf-8'))
    PDIPredictor(reloaded).predict(recipes,.2).to_csv(dest/'generated_candidate_predictions.csv',index=False)
    for rel in ('tools/run_pdi_optimization.py','rhdl_tier1/pdi_optimization.py',
                'experiments/pdi_optimization/config.json','experiments/pdi_optimization/PLAN.md'):
        target=dest/'source'/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,target)
    write_json(dest/'environment.json',{'packages':{p:importlib.metadata.version(p) for p in (
        'numpy','pandas','scikit-learn','catboost','joblib')},'elapsed_seconds':time.time()-start})
    write_json(dest/'run_status.json',{'status':'DONE','seeds':cfg['seeds'],'distinct_records':229,
        'distinct_papers':74,'candidate_configs':len(options),'prospective_experiments':0,
        'external_validation':False,'reused_development_folds':True,'elapsed_seconds':time.time()-start})
    print(pd.DataFrame(summary).to_string(index=False),flush=True)


if __name__=='__main__':main()
