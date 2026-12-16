"""Recompute stored PDI metrics and verify group boundaries from primary files."""
import argparse
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from rhdl_tier1.runtime import Tier1
from rhdl_tier1.pdi_models import PDIPredictor


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--results',type=Path,required=True)
    args=parser.parse_args()
    dest=args.results
    labels=pd.read_csv(dest/'labels.csv',dtype={'ref_id':str})
    outer=pd.read_csv(dest/'outer_fold_manifest.csv',dtype={'ref_id':str})
    inner=pd.read_csv(dest/'inner_fold_manifest.csv',dtype={'ref_id':str})
    oof=pd.read_csv(dest/'oof_predictions.csv',dtype={'ref_id':str})
    metrics=pd.read_csv(dest/'metrics_per_seed.csv')
    risk=pd.read_csv(dest/'risk_coverage.csv')
    truth=labels.set_index('formulation_id').PDI
    checks=[]
    assert len(labels)==229 and labels.ref_id.nunique()==74
    for row in oof.itertuples(): assert truth[row.formulation_id]==row.observed_pdi
    checks.append('every_oof_target_equals_original_label_not_model_output')
    for (_,seed),p in outer.groupby(['scope','seed']):
        assert p.groupby('ref_id').outer_fold.nunique().max()==1
        assert p.formulation_id.is_unique
    for keys,p in inner.groupby(['scope','seed','outer_fold']):
        scope,seed,fold=keys
        assert p.groupby('ref_id').inner_fold.nunique().max()==1
        forbidden=set(outer[(outer.scope==scope)&(outer.seed==seed)&(outer.outer_fold==fold)].ref_id)
        assert not set(p.ref_id)&forbidden
    checks.append('stored_outer_and_inner_splits_keep_validation_papers_out_of_training')
    assert not oof.duplicated(['scope','seed','route','formulation_id']).any()
    for keys,p in oof.groupby(['scope','seed','route']):
        scope,seed,route=keys
        expected=229 if scope=='full_229' else 228
        assert len(p)==expected
        expected_ids=set(labels.formulation_id)-(set() if scope=='full_229' else {'F0312'})
        assert set(p.formulation_id)==expected_ids
        recorded=metrics[(metrics.scope==scope)&(metrics.seed==seed)&(metrics.route==route)].iloc[0]
        assert abs(recorded.MAE-mean_absolute_error(p.observed_pdi,p.predicted_pdi))<1e-12
        assert abs(recorded.RMSE-np.sqrt(mean_squared_error(p.observed_pdi,p.predicted_pdi)))<1e-12
        assert abs(recorded.R2-r2_score(p.observed_pdi,p.predicted_pdi))<1e-12
    checks.append('all_229_or_228_records_per_repeat_and_metrics_recompute_exactly')
    for row in risk.itertuples():
        p=oof[(oof.scope==row.scope)&(oof.seed==row.seed)&(oof.route==row.route)]
        margin=p.empirical_margin90.to_numpy() if row.policy=='inner_residual90' else float(row.policy.removeprefix('margin_'))
        accepted=p.predicted_pdi.to_numpy()+margin<=row.pdi_threshold
        false=accepted&(p.observed_pdi.to_numpy()>row.pdi_threshold)
        assert row.accepted==accepted.sum() and row.false_low==false.sum()
        if accepted.any(): assert abs(row.false_low_rate-false.sum()/accepted.sum())<1e-12
        else: assert pd.isna(row.false_low_rate)
    checks.append('risk_counts_and_empty_acceptance_denominators_recompute')
    tool=Tier1()
    # Saved route ignores supplied target/ID contamination at prediction time.
    rows=[tool.rows[0]]
    contaminated=[{**rows[0],'PDI':999,'Size_Mean_nm':999,'Shape_Observed':'poison','formulation_id':'poison'}]
    for name in ('neighbor','regression'):
        predictor=PDIPredictor.load(dest/f'pdi_{name}.joblib')
        pd.testing.assert_frame_equal(predictor.predict(rows),predictor.predict(contaminated))
    checks.append('both_saved_models_ignore_final_measured_outputs_and_ids_at_inference')
    # Verify the internal all-missing-column fallback is explicit and remains input-only.
    neighbor=PDIPredictor.load(dest/'pdi_neighbor.joblib').bundle['model']
    numeric=neighbor.preprocessor.named_transformers_['numeric']
    imputer=numeric.named_steps['impute']
    numeric_columns=neighbor.preprocessor.transformers_[0][2]
    from rhdl_tier1.pdi_models import feature_frame
    full_frame,_=feature_frame([r for r in tool.rows if r.get('PDI') is not None],tool.dictionary,tool.fields)
    empty=full_frame[numeric_columns].isna().all().to_numpy()
    assert empty.sum()==8
    assert np.all(imputer.statistics_[empty]==0)
    assert set(np.flatnonzero(empty))<=set(imputer.indicator_.features_)
    checks.append('eight_all_missing_numeric_inputs_have_zero_encoding_and_missing_indicators_not_zero_labels')
    from run_pdi_comparison import select_route
    tiny=pd.DataFrame({'x':np.arange(12,dtype=float)})
    yy=np.asarray([.1,.2,.4,.3,.5,.2,.1,.6,.5,.7,.4,.3]);gg=np.repeat(np.arange(4),3)
    def median_prediction(params,frame,y,cats,train,test,seed):return np.full(len(test),np.median(y[train]))
    with patch('run_pdi_comparison.fit_predict',side_effect=median_prediction) as mock:
        _,margin,_,splits=select_route([{'algorithm':'test'}],tiny,yy,gg,[],17,inner_folds=2,residual_quantile=0.)
        assert len(splits)==2 and mock.call_count==2
        pred=np.empty(len(yy))
        for a,b in splits:pred[b]=np.median(yy[a])
        assert margin==float(np.maximum(yy-pred,0).min())
    # These are the exact values recorded for the completed experiment.
    cfg=json.loads((dest/'config.json').read_text(encoding='utf-8'))
    assert cfg['inner_folds']==3 and cfg['residual_quantile']==.9
    import ast
    tree=ast.parse((ROOT/'tools/run_pdi_comparison.py').read_text(encoding='utf-8'))
    calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='select_route']
    assert len(calls)==2 and all({'inner_folds','residual_quantile'}<=set(k.arg for k in n.keywords) for n in calls)
    checks.append('inner_fold_and_residual_quantile_configurations_reach_both_selection_calls')
    result={'status':'PASS','checks':checks,'primary_distinct_records':229,'repeats_are_not_independent_samples':True,
            'external_validation':False,'experimental_hit_rate':None,
            'all_missing_numeric_features':[c for c,flag in zip(numeric_columns,empty) if flag]}
    (dest/'independent_recompute.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))


if __name__=='__main__':main()
