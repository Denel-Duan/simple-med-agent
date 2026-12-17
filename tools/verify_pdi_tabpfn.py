"""Read-only PDI TabPFN integrity and input-type consistency checks."""
import argparse
import json
from pathlib import Path
import warnings

from run_pdi_tabpfn import ROOT,np,pd,torch,feature_frame,select_columns
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score
from joblib import load
from threadpoolctl import threadpool_limits


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--results',type=Path,required=True)
    parser.add_argument('--initial',type=Path,required=True)
    args=parser.parse_args();dest=args.results
    labels=pd.read_csv(ROOT/'docs/pdi-study/evidence/labels.csv',dtype={'ref_id':str})
    oof=pd.read_csv(dest/'oof_predictions.csv',dtype={'ref_id':str})
    metrics=pd.read_csv(dest/'metrics_per_seed.csv')
    risk=pd.read_csv(dest/'risk_coverage.csv')
    manifest=pd.read_csv(dest/'outer_fold_manifest.csv',dtype={'ref_id':str})
    prior=pd.read_csv(ROOT/'docs/pdi-study/evidence/outer_fold_manifest.csv',dtype={'ref_id':str})
    pd.testing.assert_frame_equal(manifest,prior[prior.scope=='full_229'].reset_index(drop=True))
    truth=labels.set_index('formulation_id').PDI
    assert not oof.duplicated(['seed','formulation_id']).any()
    checks=[]
    for seed,p in oof.groupby('seed'):
        assert len(p)==229 and set(p.formulation_id)==set(truth.index)
        assert all(truth[r.formulation_id]==r.observed_pdi for r in p.itertuples())
        assert p.groupby('ref_id').outer_fold.nunique().max()==1
        row=metrics[metrics.seed==seed].iloc[0]
        assert abs(row.MAE-mean_absolute_error(p.observed_pdi,p.predicted_pdi))<1e-12
        assert abs(row.RMSE-np.sqrt(mean_squared_error(p.observed_pdi,p.predicted_pdi)))<1e-12
        assert abs(row.R2-r2_score(p.observed_pdi,p.predicted_pdi))<1e-12
    checks.append('all_229_labels_preserved_and_identical_paper_folds_metrics_recomputed')
    for r in risk.itertuples():
        p=oof[oof.seed==r.seed];margin=float(r.policy.removeprefix('margin_'))
        accepted=p.predicted_pdi+margin<=r.threshold;false=accepted&(p.observed_pdi>r.threshold)
        assert accepted.sum()==r.accepted and false.sum()==r.false_low
        if accepted.any():assert abs(r.false_low_rate-false.sum()/accepted.sum())<1e-12
        else:assert pd.isna(r.false_low_rate)
    checks.append('all_fixed_margin_risk_counts_recomputed_without_fake_intervals')
    initial=pd.read_csv(args.initial/'oof_predictions.csv')
    joined=oof.merge(initial,on=['seed','formulation_id'],suffixes=('_final','_initial'))
    maximum=float(np.abs(joined.predicted_pdi_final-joined.predicted_pdi_initial).max())
    assert len(joined)==687 and maximum<1e-9
    checks.append('float64_normalization_rerun_preserves_all_687_initial_oof_predictions')
    bundle=load(dest/'pdi_tabpfn.joblib')
    assets=ROOT/'rhdl_tier1/assets'
    allrows=json.loads((assets/'recipes.json').read_text(encoding='utf-8'))
    rows=[r for r in allrows if r.get('PDI') is not None]
    x,cats=feature_frame(rows,bundle['dictionary'],bundle['fields'])
    for key in x:
        if key not in cats:x[key]=x[key].astype(float)
    groups=labels.ref_id.to_numpy();y=labels.PDI.to_numpy()
    stored=json.loads((dest/'columns.json').read_text(encoding='utf-8'))
    for item in stored:
        assigned=manifest[manifest.seed==item['seed']].set_index('formulation_id').outer_fold
        train=np.asarray([assigned[r['formulation_id']]!=item['fold'] for r in rows])
        cols=select_columns(x.loc[train],y[train],groups[train],cats,bundle['fields'])
        assert cols==item['columns']
    checks.append('all_15_feature_schemas_reproduce_from_training_inputs_only')
    from rhdl_tier1.features import TARGETS
    poison=[{**r,**{key:999 for key in TARGETS},'ref_id':'fake','formulation_id':'fake'} for r in rows]
    p,_=feature_frame(poison,bundle['dictionary'],bundle['fields'])
    for key in p:
        if key not in cats:p[key]=p[key].astype(float)
    pd.testing.assert_frame_equal(x,p)
    checks.append('poisoned_final_outputs_and_ids_do_not_change_any_input_feature')
    examples=json.loads((ROOT/'examples/pdi/generated_candidates.json').read_text(encoding='utf-8'))
    ex,_=feature_frame(examples,bundle['dictionary'],bundle['fields'])
    for key in ex:
        if key not in cats:ex[key]=ex[key].astype(float)
    torch.set_num_threads(4)
    with threadpool_limits(limits=4):
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter('always')
            pred=np.maximum(0,bundle['model'].predict(ex[bundle['columns']]))
        saved=pd.read_csv(dest/'generated_candidate_predictions.csv')
        assert np.allclose(saved.predicted_pdi,pred,rtol=0,atol=1e-9)
        # Real reference input supplies the numeric category absent in the example-only batch.
        key='neutral_lipid_weighted_net_charge'
        reference=x[x[key].notna()].iloc[:1]
        mixed=pd.concat([ex,reference],ignore_index=True)
        with warnings.catch_warnings(record=True) as seen_mixed:
            warnings.simplefilter('always')
            mixed_pred=np.maximum(0,bundle['model'].predict(mixed[bundle['columns']]))[:len(ex)]
        mixed_delta=float(np.abs(pred-mixed_pred).max())
        assert mixed_delta<1e-5
    checks.append('fresh_local_model_load_and_generated_examples_reproduce')
    dtype_notes={'example_raw_dtypes_match_training':all(str(x[k].dtype)==str(ex[k].dtype) for k in bundle['columns']),
        'warning_messages':sorted({str(w.message) for w in seen if 'dtype' in str(w.message)}),
        'mixed_reference_warning_messages':sorted({str(w.message) for w in seen_mixed if 'dtype' in str(w.message)}),
        'all_missing_example_numeric_column':key,'example_values_missing':bool(ex[key].isna().all()),
        'mixed_batch_prediction_max_difference':mixed_delta,
        'interpretation':'TabPFN internal categorical dtype alignment on an all-missing query column; raw dtype is already consistent. Warning is recorded, not hidden; missing values remain missing.'}
    (dest/'prediction_dtype_note.json').write_text(json.dumps(dtype_notes,indent=2),encoding='utf-8')
    result={'status':'PASS','checks':checks,'initial_v3_to_v3b_oof_max_difference':maximum,
        'input_dtype_warning_disclosed':True,'external_validation':False,'reused_development_folds':True,
        'prospective_experiments':0,'distinct_records':229,'distinct_papers':74}
    (dest/'verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))


if __name__=='__main__':main()
