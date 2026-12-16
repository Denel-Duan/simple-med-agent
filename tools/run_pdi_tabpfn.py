"""Fixed-specification local TabPFN PDI contrast; no outer-fold hyperparameter search."""
import argparse
import gc
import importlib.metadata
import json
import os
from pathlib import Path
import sys
import time

os.environ.setdefault('TABPFN_NO_BROWSER','1')
os.environ.setdefault('HF_HUB_DISABLE_TELEMETRY','1')
os.environ.setdefault('HF_HUB_OFFLINE','1')
os.environ.setdefault('TABPFN_DISABLE_TELEMETRY','1')

import numpy as np
import pandas as pd
from sklearn.utils import _dataframe
if not hasattr(_dataframe,'is_pandas_df'):
    _dataframe.is_pandas_df=lambda value:isinstance(value,pd.DataFrame)
import torch
from tabpfn import TabPFNRegressor
from tabpfn.constants import ModelVersion
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score
from joblib import dump,load
from threadpoolctl import threadpool_limits

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from rhdl_tier1.pdi_models import feature_frame
from rhdl_tier1.pdi_optimization import OptimizedPDIRegressor


def select_columns(frame,y,groups,cats,fields):
    # Same input-only column selection as round 2; no neighbor predictions are used.
    selector=OptimizedPDIRegressor({'algorithm':'PaperNeighbor','view':'compact','k':3,'prior':0},cats,fields)
    selector.fit(frame,y,groups)
    return selector.columns


def make_model(cols,cats):
    return TabPFNRegressor.create_default_for_version(ModelVersion.V3_5_FAST,device='cpu',n_estimators=4,
        random_state=17,categorical_features_indices=[i for i,k in enumerate(cols) if k in cats],
        n_preprocessing_jobs=1,fit_mode='fit_preprocessors',show_progress_bar=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();dest=args.output.resolve();dest.mkdir(parents=True,exist_ok=False)
    start=time.time();torch.set_num_threads(4)
    assets=ROOT/'rhdl_tier1/assets'
    raw=json.loads((assets/'recipes.json').read_text(encoding='utf-8'))
    dictionary=json.loads((assets/'dictionary.json').read_text(encoding='utf-8'))
    fields=json.loads((ROOT/'docs/pdi-study/evidence/feature_schema.json').read_text(encoding='utf-8'))['raw_fields']
    rows=[r for r in raw if r.get('PDI') is not None]
    ids=np.asarray([r['formulation_id'] for r in rows]);groups=np.asarray([str(r['ref_id']).zfill(3) for r in rows])
    y=np.asarray([r['PDI'] for r in rows],dtype=float);assert len(y)==229
    x,cats=feature_frame(rows,dictionary,fields)
    for key in x:
        if key not in cats:x[key]=pd.to_numeric(x[key],errors='raise').astype(float)
    manifest=pd.read_csv(ROOT/'docs/pdi-study/evidence/outer_fold_manifest.csv',dtype={'ref_id':str})
    manifest=manifest[manifest.scope=='full_229']
    manifest.to_csv(dest/'outer_fold_manifest.csv',index=False)
    spec={'checkpoint':'tabpfn-v3.5-fast-20260909.safetensors','model_version':'V3_5_FAST',
          'n_estimators':4,'random_state':17,'device':'cpu','threads':4,
          'feature_view':'compact','min_coverage':.2,'hyperparameter_selection':False,
          'empirical_margin90':None,'development_reused_validation':True,'external_validation':False,
          'numeric_dtype':'float64_for_all_declared_numeric_features'}
    (dest/'spec.json').write_text(json.dumps(spec,indent=2),encoding='utf-8')
    output=[];features=[]
    with threadpool_limits(limits=4):
        for seed in (17,42,83):
            assignment=manifest[manifest.seed==seed].set_index('formulation_id').outer_fold
            for fold in range(1,6):
                test=np.flatnonzero([assignment[i]==fold for i in ids]);train=np.flatnonzero([assignment[i]!=fold for i in ids])
                assert not set(groups[train])&set(groups[test])
                cols=select_columns(x.iloc[train],y[train],groups[train],cats,fields)
                features.append({'seed':seed,'fold':fold,'columns':cols})
                tick=time.time();model=make_model(cols,cats)
                model.fit(x.iloc[train][cols],y[train]);prediction=np.maximum(0,model.predict(x.iloc[test][cols]))
                assert np.isfinite(prediction).all()
                for i,p in zip(test,prediction):
                    output.append({'seed':seed,'outer_fold':fold,'route':'TabPFNFast','formulation_id':ids[i],
                        'ref_id':groups[i],'observed_pdi':float(y[i]),'predicted_pdi':float(p)})
                pd.DataFrame(output).to_csv(dest/'oof_predictions.csv',index=False)
                (dest/'columns.json').write_text(json.dumps(features,indent=2),encoding='utf-8')
                del model;gc.collect()
                print(f'TabPFN seed={seed} fold={fold} columns={len(cols)} seconds={time.time()-tick:.1f}',flush=True)
        cols=select_columns(x,y,groups,cats,fields)
        model=make_model(cols,cats);model.fit(x[cols],y)
        bundle={'model':model,'columns':cols,'dictionary':dictionary,'fields':fields,
                'version':'rhdl-pdi-tabpfn-fast-exploratory-20261217','spec':spec,
                'training_ids':ids.tolist(),'training_refs':groups.tolist()}
        example=json.loads((ROOT/'examples/pdi/generated_candidates.json').read_text(encoding='utf-8'))
        ex,_=feature_frame(example,dictionary,fields)
        for key in ex:
            if key not in cats:ex[key]=pd.to_numeric(ex[key],errors='raise').astype(float)
        prediction=np.maximum(0,model.predict(ex[cols]))
        dump(bundle,dest/'pdi_tabpfn.joblib',compress=0)
        del bundle,model;gc.collect()
        loaded=load(dest/'pdi_tabpfn.joblib')
        reloaded=np.maximum(0,loaded['model'].predict(ex[cols]))
        assert np.allclose(prediction,reloaded,rtol=0,atol=1e-9)
        pd.DataFrame({'predicted_pdi':prediction,'status':'unmeasured_computational_example'}).to_csv(
            dest/'generated_candidate_predictions.csv',index=False)
    oof=pd.DataFrame(output);metrics=[];risk=[]
    for seed,part in oof.groupby('seed'):
        assert len(part)==229
        yy=part.observed_pdi.to_numpy();pp=part.predicted_pdi.to_numpy()
        metrics.append({'seed':int(seed),'route':'TabPFNFast','n':len(part),
            'MAE':float(mean_absolute_error(yy,pp)),'RMSE':float(np.sqrt(mean_squared_error(yy,pp))),
            'R2':float(r2_score(yy,pp)),
            'paper_equal_MAE':float(part.assign(ae=np.abs(yy-pp)).groupby('ref_id').ae.mean().mean())})
        for threshold in (.2,.3):
            for margin in (0.,.03,.05):
                accepted=pp+margin<=threshold;false=accepted&(yy>threshold)
                risk.append({'seed':int(seed),'route':'TabPFNFast','threshold':threshold,'policy':f'margin_{margin:.2f}',
                    'n':len(part),'accepted':int(accepted.sum()),'false_low':int(false.sum()),
                    'coverage':float(accepted.mean()),'false_low_rate':float(false.sum()/accepted.sum()) if accepted.any() else None})
    pd.DataFrame(metrics).to_csv(dest/'metrics_per_seed.csv',index=False)
    pd.DataFrame(risk).to_csv(dest/'risk_coverage.csv',index=False)
    environment={'packages':{k:importlib.metadata.version(k) for k in ('torch','tabpfn','numpy','pandas','scikit-learn','catboost')},
                 'elapsed_seconds':time.time()-start,'python':sys.version}
    (dest/'environment.json').write_text(json.dumps(environment,indent=2),encoding='utf-8')
    import shutil
    for rel in ('tools/run_pdi_tabpfn.py','rhdl_tier1/pdi_optimization.py','rhdl_tier1/pdi_models.py',
                'rhdl_tier1/features.py','experiments/pdi_optimization/TABPFN_EXTENSION.md'):
        target=dest/'source'/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,target)
    (dest/'run_status.json').write_text(json.dumps({'status':'DONE','records':229,'papers':74,
        'reused_development_folds':True,'external_validation':False,'prospective_experiments':0,
        'model_roundtrip_atol':1e-9,'elapsed_seconds':time.time()-start},indent=2),encoding='utf-8')
    print(pd.DataFrame(metrics).to_string(index=False),flush=True)


if __name__=='__main__':main()
