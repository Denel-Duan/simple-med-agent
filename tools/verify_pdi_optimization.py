"""Recompute PDI optimization evidence; no new efficacy or external-validation claim."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from joblib import load
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from rhdl_tier1.runtime import Tier1
from rhdl_tier1.pdi_models import feature_frame,PDIPredictor
from rhdl_tier1.pdi_optimization import OptimizedPDIRegressor


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--results',type=Path,required=True)
    args=parser.parse_args()
    dest=args.results
    assert json.loads((dest/'run_status.json').read_text(encoding='utf-8'))['status']=='DONE'
    tool=Tier1();rows=[r for r in tool.rows if r.get('PDI') is not None]
    truth={r['formulation_id']:r['PDI'] for r in rows}
    ref={r['formulation_id']:str(r['ref_id']).zfill(3) for r in rows}
    oof=pd.read_csv(dest/'oof_predictions.csv',dtype={'ref_id':str})
    outer=pd.read_csv(dest/'outer_fold_manifest.csv',dtype={'ref_id':str})
    inner=pd.read_csv(dest/'inner_fold_manifest.csv',dtype={'ref_id':str})
    metrics=pd.read_csv(dest/'metrics_per_seed.csv')
    risk=pd.read_csv(dest/'risk_coverage.csv')
    selected_inner=pd.read_csv(dest/'selected_inner_oof.csv',dtype={'ref_id':str})
    checks=[]
    assert not oof.duplicated(['seed','route','formulation_id']).any()
    for (seed,route),part in oof.groupby(['seed','route']):
        assert len(part)==229 and set(part.formulation_id)==set(truth)
        assert all(truth[r.formulation_id]==r.observed_pdi and ref[r.formulation_id]==r.ref_id for r in part.itertuples())
        row=metrics[(metrics.seed==seed)&(metrics.route==route)].iloc[0]
        assert abs(row.MAE-mean_absolute_error(part.observed_pdi,part.predicted_pdi))<1e-12
        assert abs(row.RMSE-np.sqrt(mean_squared_error(part.observed_pdi,part.predicted_pdi)))<1e-12
        assert abs(row.R2-r2_score(part.observed_pdi,part.predicted_pdi))<1e-12
    checks.append('all_229_measured_labels_retained_and_metrics_recomputed')
    prior=pd.read_csv(ROOT/'docs/pdi-study/evidence/outer_fold_manifest.csv',dtype={'ref_id':str})
    pd.testing.assert_frame_equal(outer.reset_index(drop=True),prior[prior.scope=='full_229'].reset_index(drop=True))
    for seed,part in outer.groupby('seed'):assert part.groupby('ref_id').outer_fold.nunique().max()==1
    for (seed,fold),part in inner.groupby(['seed','outer_fold']):
        assert part.groupby('ref_id').inner_fold.nunique().max()==1
        forbidden=set(outer[(outer.seed==seed)&(outer.outer_fold==fold)].ref_id)
        assert not set(part.ref_id)&forbidden
    checks.append('identical_v1_outer_groups_and_disjoint_inner_paper_partitions')
    selections=json.loads((dest/'selection.json').read_text(encoding='utf-8'))
    for fold in selections:
        for route,chosen in fold['selected'].items():
            candidates=fold['candidates'] if route=='OverallSelection' else [r for r in fold['candidates'] if r['family']==route]
            assert chosen['inner_RMSE']==min(r['inner_RMSE'] for r in candidates)
            p=selected_inner[(selected_inner.seed==fold['seed'])&(selected_inner.outer_fold==fold['outer_fold'])&
                             (selected_inner.route==route)]
            assert abs(np.sqrt(mean_squared_error(p.observed_pdi,p.predicted_pdi))-chosen['inner_RMSE'])<1e-12
            residual=np.maximum(p.observed_pdi-p.predicted_pdi,0)
            assert abs(np.quantile(residual,.9,method='higher')-chosen['margin90'])<1e-12
    checks.append('inner_rmse_selection_and_empirical_margin_recomputed')
    for row in risk.itertuples():
        p=oof[(oof.seed==row.seed)&(oof.route==row.route)]
        margin=p.empirical_margin90 if row.policy=='inner_residual90' else float(row.policy.removeprefix('margin_'))
        accepted=p.predicted_pdi+margin<=row.threshold;false=accepted&(p.observed_pdi>row.threshold)
        assert accepted.sum()==row.accepted and false.sum()==row.false_low
        if accepted.any():assert abs(row.false_low_rate-false.sum()/accepted.sum())<1e-12
        else:assert pd.isna(row.false_low_rate)
    checks.append('risk_counts_and_empty_acceptance_denominators_recomputed')
    x,cats=feature_frame(rows,tool.dictionary,tool.fields)
    from rhdl_tier1.features import TARGETS
    poison=[{**r,**{k:99999 for k in TARGETS},'ref_id':'fake','formulation_id':'fake'} for r in rows]
    px,_=feature_frame(poison,tool.dictionary,tool.fields)
    pd.testing.assert_frame_equal(x,px)
    checks.append('all_final_outputs_and_ids_ignored_by_feature_extraction')
    groups=np.asarray([ref[r['formulation_id']] for r in rows]);y=np.asarray([r['PDI'] for r in rows])
    model=OptimizedPDIRegressor({'algorithm':'PaperNeighbor','view':'compact','k':7,'prior':3},cats,tool.fields)
    model.fit(x,y,groups)
    distances,indices=model.neighbors(x.iloc[:10])
    assert np.isfinite(distances).all() and ((distances>=0)&(distances<=1)).all()
    assert all(len(set(groups[ix]))==7 for ix in indices)
    assert all(x[k].notna().mean()>=.2 for k in model.columns if k not in cats)
    checks.append('neighbor_distance_finite_and_seven_distinct_papers_per_query')
    bundle=load(dest/'pdi_optimized.joblib');final=bundle['model']
    cfg=json.loads((dest/'final_config.json').read_text(encoding='utf-8'))
    assert final.params==cfg['selected']['params']
    assert cfg['selected']['inner_RMSE']==min(r['inner_RMSE'] for r in cfg['candidates'])
    assert final.columns==cfg['columns']
    query=json.loads((ROOT/'examples/pdi/generated_candidates.json').read_text(encoding='utf-8'))
    example=PDIPredictor(bundle).predict(query,.2)
    pd.testing.assert_frame_equal(example,pd.read_csv(dest/'generated_candidate_predictions.csv'),check_exact=False,rtol=1e-12,atol=1e-12)
    checks.append('saved_final_model_and_generated_candidate_output_reproduce')
    assert {name:hashlib.sha256((tool.assets/name).read_bytes()).hexdigest() for name in tool.manifest['files']}==tool.manifest['files']
    checks.append('frozen_size_shape_and_data_asset_bytes_unchanged')
    result={'status':'PASS','checks':checks,'distinct_records':229,'distinct_papers':74,
            'development_reused_validation':True,'external_validation':False,'prospective_experiments':0}
    (dest/'verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))


if __name__=='__main__':main()
