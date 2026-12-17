"""Evaluate all input-defined covered PDI cohorts; no outcome-based subgroup choice."""
import argparse
import gc
import json
from pathlib import Path
import time

from run_pdi_tabpfn import ROOT,np,pd,torch,feature_frame,select_columns,make_model
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score
from threadpoolctl import threadpool_limits


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();dest=args.output.resolve();dest.mkdir(parents=True,exist_ok=False)
    start=time.time();torch.set_num_threads(4)
    assets=ROOT/'rhdl_tier1/assets'
    rows=[r for r in json.loads((assets/'recipes.json').read_text(encoding='utf-8')) if r.get('PDI') is not None]
    dictionary=json.loads((assets/'dictionary.json').read_text(encoding='utf-8'))
    fields=json.loads((ROOT/'docs/pdi-study/evidence/feature_schema.json').read_text(encoding='utf-8'))['raw_fields']
    raw=pd.DataFrame(rows);raw['ref_id']=raw.ref_id.astype(str).str.zfill(3)
    keys=['apo_type','phos_primary_type','method_assembly']
    groups=raw.groupby(keys,dropna=False).agg(n=('PDI','size'),papers=('ref_id','nunique')).reset_index()
    known=groups[keys].notna().all(axis=1)&~groups[keys].isin(['','not_reported']).any(axis=1)
    eligible=groups[known&(groups.n>=15)&(groups.papers>=5)].sort_values(keys).reset_index(drop=True)
    assert len(eligible)==5
    cohorts=[]
    for index,group in eligible.iterrows():
        mask=np.ones(len(raw),dtype=bool)
        for key in keys:mask &= raw[key].eq(group[key]).to_numpy()
        ids=raw.loc[mask,'formulation_id'].tolist()
        cohorts.append({'cohort_id':f'C{index+1:02d}',**{k:group[k] for k in keys},
            'records':int(group.n),'papers':int(group.papers),'formulation_ids':ids})
    (dest/'cohorts.json').write_text(json.dumps(cohorts,indent=2),encoding='utf-8')
    assert sum(c['records'] for c in cohorts)==107
    prior=pd.read_csv(ROOT/'docs/pdi-optimization/evidence/tabpfn/oof_predictions.csv',dtype={'ref_id':str})
    x,cats=feature_frame(rows,dictionary,fields)
    for key in x:
        if key not in cats:x[key]=x[key].astype(float)
    outputs=[];manifests=[];columns=[]
    with threadpool_limits(limits=4):
        for cohort in cohorts:
            indices=np.flatnonzero(raw.formulation_id.isin(cohort['formulation_ids']))
            for seed in (17,42,83):
                baseline=prior[prior.seed==seed].set_index('formulation_id')
                fold_ids=baseline.loc[raw.formulation_id.iloc[indices],'outer_fold'].to_numpy()
                for fold in range(1,6):
                    test=indices[fold_ids==fold];train=indices[fold_ids!=fold]
                    if not len(test):continue
                    train_papers=set(raw.ref_id.iloc[train]);test_papers=set(raw.ref_id.iloc[test])
                    assert train_papers.isdisjoint(test_papers)
                    assert len(train)>=3 and len(train_papers)>=2
                    y=raw.PDI.to_numpy(dtype=float)
                    cols=select_columns(x.iloc[train],y[train],raw.ref_id.to_numpy()[train],cats,fields)
                    model=make_model(cols,cats);model.fit(x.iloc[train][cols],y[train])
                    local=np.maximum(0,model.predict(x.iloc[test][cols]))
                    global_pred=baseline.loc[raw.formulation_id.iloc[test],'predicted_pdi'].to_numpy()
                    result={'GlobalPFN':global_pred,'LocalPFN':local,
                            'BlendHalf':.5*(global_pred+local),'LocalMedian':np.full(len(test),np.median(y[train]))}
                    manifests.append({'cohort_id':cohort['cohort_id'],'seed':seed,'fold':fold,
                        'train_ids':raw.formulation_id.iloc[train].tolist(),'test_ids':raw.formulation_id.iloc[test].tolist(),
                        'train_papers':sorted(train_papers),'test_papers':sorted(test_papers)})
                    columns.append({'cohort_id':cohort['cohort_id'],'seed':seed,'fold':fold,'columns':cols})
                    for route,pred in result.items():
                        for i,p in zip(test,pred):outputs.append({'cohort_id':cohort['cohort_id'],'seed':seed,
                            'fold':fold,'route':route,'formulation_id':raw.formulation_id.iloc[i],
                            'ref_id':raw.ref_id.iloc[i],'observed_pdi':float(y[i]),'predicted_pdi':float(p)})
                    del model;gc.collect()
                pd.DataFrame(outputs).to_csv(dest/'oof.csv',index=False)
                print(f'{cohort["cohort_id"]} seed={seed} records={cohort["records"]} done',flush=True)
    frame=pd.DataFrame(outputs);metrics=[];risk=[]
    for (cid,seed,route),part in frame.groupby(['cohort_id','seed','route']):
        yy=part.observed_pdi.to_numpy();pp=part.predicted_pdi.to_numpy()
        metrics.append({'cohort_id':cid,'seed':int(seed),'route':route,'n':len(part),
            'MAE':float(mean_absolute_error(yy,pp)),'RMSE':float(np.sqrt(mean_squared_error(yy,pp))),
            'R2':float(r2_score(yy,pp)),'paper_equal_MAE':float(part.assign(ae=np.abs(yy-pp)).groupby('ref_id').ae.mean().mean())})
        for threshold in (.2,.3):
            accepted=pp<=threshold;false=accepted&(yy>threshold)
            risk.append({'cohort_id':cid,'seed':int(seed),'route':route,'threshold':threshold,'n':len(part),
                'accepted':int(accepted.sum()),'false_low':int(false.sum()),'coverage':float(accepted.mean()),
                'false_low_rate':float(false.sum()/accepted.sum()) if accepted.any() else None})
    mt=pd.DataFrame(metrics);mt.to_csv(dest/'metrics.csv',index=False)
    pd.DataFrame(risk).to_csv(dest/'risk.csv',index=False)
    summary=[]
    for (cid,route),part in mt.groupby(['cohort_id','route']):
        summary.append({'cohort_id':cid,'route':route,'n':int(part.n.iloc[0]),
            **{key+'_'+stat:float(getattr(part[key],stat)()) for key in ('MAE','R2') for stat in ('mean','std')}})
    pd.DataFrame(summary).to_csv(dest/'summary.csv',index=False)
    (dest/'folds.json').write_text(json.dumps(manifests,indent=2),encoding='utf-8')
    (dest/'columns.json').write_text(json.dumps(columns,indent=2),encoding='utf-8')
    (dest/'status.json').write_text(json.dumps({'status':'DONE','cohorts':5,'records':107,'training_scope':'local_only',
        'selection_rule':'known_input_group_n>=15_and_papers>=5','external_validation':False,'reused_development':True,
        'prospective_experiments':0,'seconds':time.time()-start},indent=2),encoding='utf-8')
    print(pd.DataFrame(summary).to_string(index=False))


if __name__=='__main__':main()
