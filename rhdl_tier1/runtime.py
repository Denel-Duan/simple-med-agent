"""Portable inference without Python-version-dependent estimator pickles or Torch."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, CatBoostRegressor, Pool
from scipy.special import erf

from .features import Features, TARGETS, IDS, present, number, COMPONENTS, SLOTS
from .phospholipid_input import normalize_phospholipid_input

ASSETS=Path(__file__).resolve().parent/'assets'
SHAPES={'discoidal':'盘状','spherical':'球状','core_shell_structure':'核壳'}
DERIVED={'total_phospholipid_molar_ratio','total_lipid_molar_ratio'} | {
    f'{kind}_molar_fraction_of_total_lipid' for kind in ('phos','chol','neutral_lipid','helper_lipid')}


def clean_recipe(values, numeric):
    sample={}
    for key,value in values.items():
        value=value.strip() if isinstance(value,str) else value
        if value in ('',None):sample[key]=None
        elif key in numeric:
            value=number(value)
            if not np.isfinite(value):raise ValueError(f'{key} 需要有限数值，未知请留空。')
            sample[key]=float(value)
        else:sample[key]=value
    for key,value in list(sample.items()):
        if key.endswith('_type') and value=='none':
            stem=key[:-5]
            if stem+'_ratio' in sample:
                if sample[stem+'_ratio'] not in (None,0):raise ValueError(f'{key}=none 时比例应为0。')
                sample[stem+'_ratio']=0.
            if stem+'_ratio_basis' in sample:sample[stem+'_ratio_basis']='none'
    for key in sample:
        value=sample[key]
        if key.endswith('_ratio_basis'):
            stem=key.removesuffix('_ratio_basis');amount=sample.get(stem+'_ratio')
            if present(sample.get(stem+'_type')):
                value=value or ('not_reported' if amount is None else 'molar')
                if (amount is None and value!='not_reported') or (amount is not None and value not in ('molar','weight')):
                    raise ValueError(f'{key} 与用量不一致。')
                sample[key]=value
        if key.endswith('_ratio') and value is not None and value<0:raise ValueError(f'{key} 不能为负。')
    for kind,count in COMPONENTS.items():
        names=[sample.get(f'{kind}_{slot}_type') for slot in SLOTS[:count]]
        if None not in names:
            actual=sum(present(x) for x in names)
            if sample.get(kind+'_count') not in (None,actual):raise ValueError(f'{kind}_count 与组分不一致。')
            sample[kind+'_count']=actual
    if sample.get('apo_ratio') is None and sample.get('apo_type') is not None:
        sample['apo_ratio']=float(present(sample['apo_type']))
    if present(sample.get('apo_type')) and sample.get('apo_ratio')!=1:
        raise ValueError('请先把全部配比归一化为 Apo=1。')
    if not any(present(sample.get(k)) for k in ('phos_primary_type','apo_type','cargo_primary_type')):
        raise ValueError('至少填写主磷脂、Apo或主载荷。')
    return normalize_phospholipid_input(sample)


class Tier1:
    def __init__(self, assets=ASSETS):
        self.assets=Path(assets)
        self.manifest=json.loads((self.assets/'manifest.json').read_text(encoding='utf-8'))
        for filename,expected in self.manifest['files'].items():
            if hashlib.sha256((self.assets/filename).read_bytes()).hexdigest()!=expected:
                raise ValueError('Tier1模型文件校验失败：'+filename)
        self.config=json.loads((self.assets/'config.json').read_text(encoding='utf-8'))
        self.dictionary=json.loads((self.assets/'dictionary.json').read_text(encoding='utf-8'))
        self.rows=json.loads((self.assets/'recipes.json').read_text(encoding='utf-8'))
        self.builder=Features(self.dictionary,self.rows[0])
        self.size=CatBoostRegressor().load_model(str(self.assets/'size_catboost.cbm'))
        self.shape=CatBoostClassifier().load_model(str(self.assets/'shape.cbm'))
        with np.load(self.assets/'extra_trees.npz',allow_pickle=False) as arrays:
            self.forest={k:arrays[k] for k in arrays.files}
        self.preprocess=self.config['extra_preprocess']
        self.library=json.loads((self.assets/'library.json').read_text(encoding='utf-8'))
        with np.load(self.assets/'pfn_distribution.npz',allow_pickle=False) as arrays:
            self.distribution={k:arrays[k] for k in arrays.files}
        self.candidates=pd.read_csv(self.assets/'candidate_predictions.csv')
        self.oof=pd.read_csv(self.assets/'size_oof.csv').set_index('formulation_id')
        self.builder.transform([self.rows[0]])
        self.fields=[k for k in self.builder.raw if k not in DERIVED]
        self.numeric=set(self.fields)-self.builder.categorical

    def forest_transform(self, frame):
        cfg=self.preprocess
        num=frame[cfg['numeric_columns']].to_numpy(dtype=float)
        missing=np.isnan(num)
        num=np.where(missing,np.asarray(cfg['imputer_statistics']),num)
        if cfg['indicator_features']:num=np.column_stack([num,missing[:,cfg['indicator_features']]])
        num=(num-np.asarray(cfg['scale_mean']))/np.asarray(cfg['scale_scale'])
        blocks=[num]
        for col,categories in zip(cfg['category_columns'],cfg['categories']):
            blocks.append((frame[col].to_numpy()[:,None]==np.asarray(categories)[None,:]).astype(float))
        return np.concatenate(blocks,axis=1).astype(np.float32)

    def forest_predict(self, frame):
        x=self.forest_transform(frame);f=self.forest
        values=np.zeros(len(x));indices=np.arange(len(x))
        for start in f['starts']:
            nodes=np.full(len(x),start,dtype=np.int64)
            while True:
                active=f['left'][nodes]!=-1
                if not active.any():break
                n=nodes[active];rows=indices[active]
                nodes[active]=np.where(x[rows,f['feature'][n]]<=f['threshold'][n],f['left'][n],f['right'][n])
            values+=f['value'][nodes]
        return values/len(f['starts'])

    def predict(self, recipes):
        rows=[normalize_phospholipid_input({k:v for k,v in row.items() if k not in TARGETS and k not in IDS}) for row in recipes]
        frame=self.builder.transform(rows)
        cfg=self.config
        size=np.maximum(0,self.size.predict(Pool(frame[cfg['size_columns']],cat_features=cfg['size_categorical'],thread_count=1)))
        extra=np.maximum(0,self.forest_predict(frame[cfg['extra_columns']]))
        size=np.column_stack([size,extra])@np.asarray(cfg['weights'])
        shape=self.shape.predict_proba(Pool(frame[cfg['shape_columns']],cat_features=cfg['shape_categorical'],thread_count=1))
        return pd.DataFrame({'predicted_size_nm':size,**{'p_'+label:shape[:,list(self.shape.classes_).index(label)] for label in SHAPES}})

    def interval_score(self, low, high):
        if not np.isfinite([low,high]).all() or not 0<=low<high:raise ValueError('粒径范围无效。')
        d=self.distribution;b=d['borders'];p=d['probabilities']
        # Torch's cumulative sum accumulates more accurately than NumPy's
        # default sequential float32 scan; round once to the stored logit dtype.
        cumulative=np.cumsum(p,axis=1,dtype=np.float64).astype(p.dtype)-p
        def cdf(y):
            i=int(np.clip(np.searchsorted(b,y,side='left')-1,0,p.shape[1]-1))
            out=cumulative[:,i]+p[:,i]*np.clip((y-b[i])/(b[i+1]-b[i]),0.,1.)
            if y<b[1]:out=p[:,0]*(1-erf(max(b[1]-y,0)/(float(d['left_scale'])*np.sqrt(2))))
            elif y>=b[-2]:out=1-p[:,-1]*(1-erf(max(y-b[-2],0)/(float(d['right_scale'])*np.sqrt(2))))
            return np.clip(out,0,1)
        return np.clip(cdf(high)-cdf(low),0,1)

    def recommend(self, low, high, shape, limit=5, source='interpolated', cargo=None, conservative=True):
        if shape not in SHAPES or not 1<=limit<=20:raise ValueError('目标形态或数量无效。')
        table=self.candidates.copy();size=self.interval_score(low,high)
        table['size_in_range_support']=size
        table['rank_score']=size*table['p_'+shape]
        table['size_score_method']='tabpfn_distribution'
        table['recommendation_mode']='conservative' if conservative else 'unfiltered'
        keep=np.ones(len(table),dtype=bool)
        for i,entry in enumerate(self.library):
            keep[i]=(source=='all' or entry[1]==source) and (cargo is None or entry[2].get('cargo_primary_type')==cargo)
        if conservative:
            keep&=(size>=.8)&(table['p_'+shape]>=.8)&(table.predicted_size_nm>=low)&(table.predicted_size_nm<high)
        table=table.loc[keep].copy()
        return table.sort_values(['rank_score','p_'+shape,'candidate_id'],ascending=[False,False,True]).head(limit)

    def export(self, ranked):
        lookup={entry[0]:entry for entry in self.library}
        records=[]
        for row in ranked.to_dict('records'):
            cid=row['candidate_id'];_,kind,recipe,refs=lookup[cid]
            records.append({**{k:v for k,v in recipe.items() if k not in TARGETS and k not in IDS},
                **row,'source':kind,'reference_formulations':'|'.join(r['formulation_id'] for r in refs),
                'model_version':self.manifest['version'],'min_size_score':.8 if row['recommendation_mode']=='conservative' else None,
                'min_shape_score':.8 if row['recommendation_mode']=='conservative' else None})
        return pd.DataFrame(records)
