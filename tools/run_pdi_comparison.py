"""Execute the preregistered PDI comparison; all performance is outer grouped OOF."""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import sys
import time

import numpy as np
import pandas as pd
from joblib import dump,load
from openpyxl import load_workbook
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score
from sklearn.model_selection import GroupKFold

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from rhdl_tier1.features import TARGETS,IDS
from rhdl_tier1.runtime import Tier1
from rhdl_tier1.pdi_models import PDIRegressor,PDIPredictor,feature_frame


def write_json(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')


def fit_predict(params,frame,y,cats,train,test,seed):
    model=PDIRegressor(params,cats,seed).fit(frame.iloc[train],y[train])
    return model.predict(frame.iloc[test])


def select_route(options,frame,y,groups,cats,seed,inner_folds=3,residual_quantile=.9):
    splits=list(GroupKFold(n_splits=inner_folds,shuffle=True,random_state=seed).split(frame,y,groups))
    candidates=[];oofs=[]
    for params in options:
        pred=np.full(len(y),np.nan)
        for train,test in splits:
            assert not set(groups[train])&set(groups[test])
            pred[test]=fit_predict(params,frame,y,cats,train,test,seed)
        candidates.append({'params':params,'inner_mae':float(mean_absolute_error(y,pred))})
        oofs.append(pred)
    index=int(np.argmin([c['inner_mae'] for c in candidates]))
    selected=candidates[index]
    residual=np.maximum(y-oofs[index],0)
    margin=float(np.quantile(residual,residual_quantile,method='higher'))
    return selected['params'],margin,candidates,splits


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    dest=args.output.resolve()
    dest.mkdir(parents=True,exist_ok=False)
    start=time.time()
    cfg=json.loads((ROOT/'experiments/pdi/config.json').read_text(encoding='utf-8'))
    write_json(dest/'config.json',cfg)
    tool=Tier1()
    # Confirm labels against the actual latest Excel, without modifying the workbook.
    wb=load_workbook(ROOT/'data/rHDL脂质组成表最新版.xlsx',read_only=True,data_only=True)
    iterator=wb['Sheet1'].iter_rows(values_only=True)
    headers=list(next(iterator))
    excel={r[headers.index('formulation_id')]:dict(zip(headers,r)) for r in iterator if r[0] is not None}
    wb.close()
    for row in tool.rows:
        assert row.get('PDI')==excel[row['formulation_id']].get('PDI')
    rows=[r for r in tool.rows if isinstance(r.get('PDI'),(int,float)) and np.isfinite(r['PDI'])]
    assert len(rows)==229
    refs=np.asarray([str(r['ref_id']).zfill(3) for r in rows]);ids=np.asarray([r['formulation_id'] for r in rows])
    y=np.asarray([r['PDI'] for r in rows],dtype=float)
    frame,cats=feature_frame(rows,tool.dictionary,tool.fields)
    poisoned=[{**r,**{k:99999 for k in TARGETS},'formulation_id':'fake','ref_id':'fake'} for r in rows]
    other,_=feature_frame(poisoned,tool.dictionary,tool.fields)
    pd.testing.assert_frame_equal(frame,other)
    assert not (set(TARGETS)|IDS)&set(frame)
    write_json(dest/'feature_schema.json',{'raw_fields':tool.fields,'columns':list(frame),'categorical':cats})
    pd.DataFrame({'formulation_id':ids,'ref_id':refs,'PDI':y,
                  'quality_flag':ids==cfg['quality_flag_id']}).to_csv(dest/'labels.csv',index=False)
    write_json(dest/'data_audit.json',{'records':len(rows),'papers':len(set(refs)),
        'missing_pdi':len(tool.rows)-len(rows),'quality_flag_id':cfg['quality_flag_id'],
        'quality_flag_value':float(y[ids==cfg['quality_flag_id']][0]),
        'no_output_or_id_features':True,'excel_label_match':True,'feature_columns':len(frame.columns),
        'missing_numeric_features':int(frame.drop(columns=cats).isna().sum().sum())})
    options={'Neighbor':[{'algorithm':'Neighbor','k':k} for k in cfg['neighbor_k']],
             'Regression':cfg['regressors']}
    predictions=[];selection=[];manifests=[];inner_manifests=[]
    for seed in cfg['seeds']:
        outer=list(GroupKFold(n_splits=cfg['outer_folds'],shuffle=True,random_state=seed).split(frame,y,refs))
        for scope in ('full_229','without_flagged_228'):
            eligible=np.ones(len(y),dtype=bool) if scope=='full_229' else ids!=cfg['quality_flag_id']
            for fold,(train0,test0) in enumerate(outer,1):
                train=train0[eligible[train0]];test=test0[eligible[test0]]
                assert not set(refs[train])&set(refs[test])
                for i in test:manifests.append({'scope':scope,'seed':seed,'outer_fold':fold,
                                               'formulation_id':ids[i],'ref_id':refs[i]})
                xtrain=frame.iloc[train].reset_index(drop=True);yt=y[train];groups=refs[train]
                median=np.full(len(test),np.median(yt))
                route_results={'Median':(median,0.,{'algorithm':'Median'}),
                               'Nearest1':(fit_predict({'algorithm':'Neighbor','k':1},frame,y,cats,train,test,seed),0.,
                                           {'algorithm':'Neighbor','k':1})}
                for route,grid in options.items():
                    params,margin,candidates,inner=select_route(grid,xtrain,yt,groups,cats,seed+fold,
                        inner_folds=cfg['inner_folds'],residual_quantile=cfg['residual_quantile'])
                    prediction=fit_predict(params,frame,y,cats,train,test,seed+fold)
                    route_results[route]=(prediction,margin,params)
                    selection.append({'scope':scope,'seed':seed,'outer_fold':fold,'route':route,
                                      'selected':params,'empirical_margin90':margin,'inner_candidates':candidates})
                    if route=='Neighbor':
                        for inner_fold,(a,b) in enumerate(inner,1):
                            assert not set(groups[a])&set(groups[b])
                            for local in b:
                                inner_manifests.append({'scope':scope,'seed':seed,'outer_fold':fold,
                                    'inner_fold':inner_fold,'formulation_id':ids[train[local]],'ref_id':groups[local]})
                for route,(pred,margin,params) in route_results.items():
                    for index,p in zip(test,pred):
                        predictions.append({'scope':scope,'seed':seed,'outer_fold':fold,'route':route,
                            'formulation_id':ids[index],'ref_id':refs[index],'observed_pdi':float(y[index]),
                            'predicted_pdi':float(p),'empirical_margin90':margin,
                            'shape_diagnostic_only':rows[index].get('Shape_Observed'),
                            'selected_params':json.dumps(params,sort_keys=True)})
                pd.DataFrame(predictions).to_csv(dest/'oof_predictions.csv',index=False)
                write_json(dest/'selection.json',selection)
                print(f'{scope} seed={seed} fold={fold} done',flush=True)
    pd.DataFrame(manifests).to_csv(dest/'outer_fold_manifest.csv',index=False)
    pd.DataFrame(inner_manifests).to_csv(dest/'inner_fold_manifest.csv',index=False)
    oof=pd.DataFrame(predictions)
    metrics=[];risk=[];shape_metrics=[]
    for (scope,seed,route),part in oof.groupby(['scope','seed','route'],sort=False):
        yy=part.observed_pdi.to_numpy();pp=part.predicted_pdi.to_numpy()
        per_paper=part.assign(ae=np.abs(yy-pp)).groupby('ref_id').ae.mean()
        metrics.append({'scope':scope,'seed':int(seed),'route':route,'n':len(part),'papers':len(per_paper),
                        'MAE':float(mean_absolute_error(yy,pp)),'RMSE':float(np.sqrt(mean_squared_error(yy,pp))),
                        'R2':float(r2_score(yy,pp)),'paper_equal_MAE':float(per_paper.mean())})
        for shape,sub in part.groupby('shape_diagnostic_only'):
            shape_metrics.append({'scope':scope,'seed':int(seed),'route':route,'shape':shape,'n':len(sub),
                                  'MAE':float(mean_absolute_error(sub.observed_pdi,sub.predicted_pdi))})
        for threshold in cfg['thresholds']:
            policies=[(f'margin_{m:.2f}',np.full(len(part),m)) for m in cfg['fixed_margins']]
            if route in options:policies.append(('inner_residual90',part.empirical_margin90.to_numpy()))
            for policy,margin in policies:
                accepted=pp+margin<=threshold
                false=accepted&(yy>threshold)
                actual_low=yy<=threshold
                risk.append({'scope':scope,'seed':int(seed),'route':route,'pdi_threshold':threshold,'policy':policy,
                    'n':len(part),'accepted':int(accepted.sum()),'false_low':int(false.sum()),
                    'coverage':float(accepted.mean()),
                    'false_low_rate':float(false.sum()/accepted.sum()) if accepted.any() else None,
                    'low_pdi_recall':float((accepted&actual_low).sum()/actual_low.sum()) if actual_low.any() else None,
                    'empirical_upper_coverage':float((yy<=pp+margin).mean())})
    pd.DataFrame(metrics).to_csv(dest/'metrics_per_seed.csv',index=False)
    pd.DataFrame(risk).to_csv(dest/'risk_coverage.csv',index=False)
    pd.DataFrame(shape_metrics).to_csv(dest/'shape_diagnostics.csv',index=False)
    summaries=[]
    for (scope,route),part in pd.DataFrame(metrics).groupby(['scope','route']):
        summaries.append({'scope':scope,'route':route,**{k+'_'+stat:float(getattr(part[k],stat)())
                          for k in ('MAE','RMSE','R2','paper_equal_MAE') for stat in ('mean','std')}})
    pd.DataFrame(summaries).to_csv(dest/'metrics_summary.csv',index=False)
    # Fit both routes on all PDI-labeled records; this fit is not validation evidence.
    for route,grid in options.items():
        params,margin,candidates,splits=select_route(grid,frame,y,refs,cats,cfg['final_model_seed'],
            inner_folds=cfg['inner_folds'],residual_quantile=cfg['residual_quantile'])
        model=PDIRegressor(params,cats,cfg['final_model_seed']).fit(frame,y)
        bundle={'version':'rhdl-pdi-exploratory-20261217','route':route,'model':model,
                'dictionary':tool.dictionary,'fields':tool.fields,'training_ids':ids.tolist(),'training_refs':refs.tolist(),
                'inner_residual_margin_90':margin,'selected_params':params,'inner_candidates':candidates,
                'training_records':len(y),'training_papers':len(set(refs)),'external_validation':False}
        path=dest/f'pdi_{route.lower()}.joblib';dump(bundle,path,compress=3)
        loaded=load(path)
        assert np.allclose(model.predict(frame.iloc[:10]),loaded['model'].predict(frame.iloc[:10]),rtol=0,atol=0)
        write_json(dest/f'final_{route.lower()}_config.json',{
            k:v for k,v in bundle.items() if k not in ('model','dictionary')})
        PDIPredictor(loaded).predict([r for r in tool.rows[:5]],.2).to_csv(dest/f'forward_example_{route.lower()}.csv',index=False)
    # Document every repeat, do not count repeated OOF rows as independent samples.
    counts=oof.groupby(['scope','seed','route']).size()
    assert all(n==(229 if scope=='full_229' else 228) for (scope,_,_),n in counts.items())
    frozen={name:hashlib.sha256((tool.assets/name).read_bytes()).hexdigest() for name in tool.manifest['files']}
    assert frozen==tool.manifest['files']
    write_json(dest/'verification.json',{'status':'PASS','source':'measured_excel_PDI_labels',
        'outer_group_disjoint':True,'inner_group_disjoint':True,'all_oof_records_present':True,
        'output_poison_feature_invariance':True,'model_serialization_exact':True,
        'frozen_assets_unchanged':True,'external_validation':False,'prospective_experiments':0,
        'distinct_primary_records':229,'distinct_primary_papers':74,'repeat_seeds':cfg['seeds']})
    versions={p:importlib.metadata.version(p) for p in ('numpy','pandas','scipy','scikit-learn','catboost','joblib','openpyxl','matplotlib')}
    write_json(dest/'environment.json',{'python':platform.python_version(),'packages':versions,'elapsed_seconds':time.time()-start})
    (dest/'requirements.txt').write_text(''.join(f'{p}=={v}\n' for p,v in versions.items()),encoding='utf-8')
    write_json(dest/'run_status.json',{'status':'DONE','elapsed_seconds':time.time()-start,
        'primary_scope':'full_229','sensitivity_scope':'without_flagged_228','metrics':summaries})
    print(json.dumps({'status':'DONE','seconds':round(time.time()-start,1),'output':str(dest)}),flush=True)


if __name__=='__main__':main()
