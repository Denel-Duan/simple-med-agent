"""Export reviewed local models to portable, inert cloud assets; never export PFN weights."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

import numpy as np
import pandas as pd


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tier1',type=Path,required=True)
    args=parser.parse_args();src=args.tier1.resolve();sys.path.insert(0,str(src))
    import tabular_compat
    from joblib import load
    from features import read_rows,read_dictionary
    from predict import FormulationTool
    from inverse_tabpfn import load_library_asset,interval_scores
    root=Path(__file__).resolve().parents[1];pkg=root/'rhdl_tier1';dest=pkg/'assets';dest.mkdir(exist_ok=True,parents=True)
    for name in ('features.py','phospholipid_input.py'):
        shutil.copy2(src/name,pkg/name)
    labels=(src/'forward_fields.py').read_text(encoding='utf-8').replace('from phospholipid_input import','from .phospholipid_input import')
    (pkg/'forward_fields.py').write_text(labels,encoding='utf-8')
    def write(name,value):
        (dest/name).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False,
            default=lambda x:x.item() if isinstance(x,np.generic) else list(x)),encoding='utf-8')
    base=src/'frozen_baselines/size_531_excl_111_150_v1'
    bundle=load(base/'generated/size_model.joblib');tool=FormulationTool()
    assert [s['family'] for s in bundle['specs']]==['CatBoost','ExtraTrees']
    bundle['models'][0].save_model(str(dest/'size_catboost.cbm'))
    shutil.copy2(src/'results/shape.cbm',dest/'shape.cbm')
    pipeline=bundle['models'][1];pre=pipeline.steps[0][1];forest=pipeline.steps[-1][1]
    numeric=pre.named_transformers_['numeric'];imputer=numeric.steps[0][1];scale=numeric.steps[1][1]
    cat=pre.named_transformers_['category']
    numeric_cols=list(pre.transformers_[0][2]);cat_cols=list(pre.transformers_[1][2])
    cfg=dict(size_columns=bundle['features']['full'],
        size_categorical=[c for c in bundle['features']['full'] if c in bundle['categorical']],
        extra_columns=bundle['features']['compact'],weights=list(bundle['weights']),
        shape_columns=tool.features,shape_categorical=tool.categorical['shape'],
        extra_preprocess=dict(numeric_columns=numeric_cols,category_columns=cat_cols,
            imputer_statistics=imputer.statistics_.tolist(),indicator_features=imputer.indicator_.features_.tolist(),
            scale_mean=scale.mean_.tolist(),scale_scale=scale.scale_.tolist(),
            categories=[a.tolist() for a in cat.categories_]))
    write('config.json',cfg)
    starts=[];left=[];right=[];feature=[];threshold=[];values=[];offset=0
    for tree in forest.estimators_:
        t=tree.tree_;starts.append(offset)
        left.extend(np.where(t.children_left==-1,-1,t.children_left+offset))
        right.extend(np.where(t.children_right==-1,-1,t.children_right+offset))
        feature.extend(t.feature);threshold.extend(t.threshold);values.extend(t.value[:,0,0]);offset+=t.node_count
    np.savez_compressed(dest/'extra_trees.npz',starts=np.asarray(starts,dtype=np.int64),
        left=np.asarray(left,dtype=np.int64),right=np.asarray(right,dtype=np.int64),
        feature=np.asarray(feature,dtype=np.int64),threshold=np.asarray(threshold),value=np.asarray(values))
    rows=read_rows(base/'inputs/rHDL_dataset_cleaned (1206)(1).xlsx')
    dictionary=read_dictionary(base/'inputs/处方特征 (1130)(1).xlsx')
    write('recipes.json',rows);write('dictionary.json',dictionary)
    library,prediction=load_library_asset(tool);write('library.json',library)
    dist=prediction.attrs['tabpfn_distribution'];criterion=dist['criterion'];probs=dist['logits'].softmax(-1).numpy()
    np.savez_compressed(dest/'pfn_distribution.npz',borders=criterion.borders.numpy(),probabilities=probs,
        left_scale=criterion.halfnormal_with_p_weight_before(criterion.bucket_widths[0]).scale.numpy(),
        right_scale=criterion.halfnormal_with_p_weight_before(criterion.bucket_widths[-1]).scale.numpy())
    export=prediction.copy();export.attrs={};export.insert(0,'candidate_id',[r[0] for r in library]);export.to_csv(dest/'candidate_predictions.csv',index=False)
    pd.read_csv(src/'results/without_cargo_measurements/predictions.csv')[
        ['formulation_id','observed','FrozenTree','NoCargoMeasurePFN']].to_csv(dest/'size_oof.csv',index=False)
    write('metrics.json',dict(size=pd.read_csv(src/'results/without_cargo_measurements/metrics.csv').to_dict('records'),
        shape=json.loads((src/'results/experiments/shape_Full.json').read_text(encoding='utf-8'))['overall'],
        inverse=pd.read_csv(src/'results/inverse_tabpfn_534/summary.csv').to_dict('records'),
        selective=pd.read_csv(src/'results/selective_recommendation/summary.csv').to_dict('records'),
        limitations='Exploratory, outcome-selected and reused literature folds; not external experimental validation'))
    tracked=[base/'generated/size_model.joblib',src/'results/shape.cbm',
        src/'results/without_cargo_measurements/final_PFN_531.joblib',src/'results/inverse_tabpfn_534/library_distribution.joblib']
    manifest=dict(version='rhdl-tier1-20261216',training_records=531,size_evaluation_records=534,
        shape_records=610,library_historical=289,library_unmeasured=46,
        forward_size='Frozen CatBoost+ExtraTrees; R2=.725232',inverse_size='PFN209 cached distribution; R2=.735864 for its existing size OOF',
        files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(dest.iterdir()) if p.is_file() and p.name!='manifest.json'},
        provenance_sha256={str(p.relative_to(src)):hashlib.sha256(p.read_bytes()).hexdigest() for p in tracked})
    write('manifest.json',manifest)
    print('Exported assets bytes:',sum(p.stat().st_size for p in dest.iterdir()))


if __name__=='__main__':main()
