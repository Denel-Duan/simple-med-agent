"""Research PDI predictors with fold-local preprocessing and input-only features."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor, Pool
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.impute import SimpleImputer
from sklearn.neighbors import KNeighborsRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from .features import Features, TARGETS, IDS
from .phospholipid_input import normalize_phospholipid_input


def signed_log(values):
    return np.sign(values)*np.log1p(np.abs(values))


def feature_frame(recipes,dictionary,fields):
    rows=[normalize_phospholipid_input({k:r.get(k) for k in fields if k not in TARGETS and k not in IDS})
          for r in recipes]
    builder=Features(dictionary,fields)
    frame=builder.transform(rows)
    return frame,sorted(set(frame.columns)&builder.categorical)


def preprocess(frame,cats):
    nums=[k for k in frame if k not in cats]
    return ColumnTransformer([
        ('numeric',Pipeline([('impute',SimpleImputer(strategy='median',keep_empty_features=True,add_indicator=True)),
                             ('log',FunctionTransformer(signed_log)),('scale',StandardScaler())]),nums),
        ('category',OneHotEncoder(handle_unknown='ignore',sparse_output=False),cats)
    ],transformer_weights={'numeric':1/np.sqrt(max(1,len(nums))),
                           'category':1/np.sqrt(max(1,len(cats)))},sparse_threshold=0)


class PDIRegressor:
    def __init__(self,params,categorical,seed=17):
        self.params=dict(params)
        self.categorical=list(categorical)
        self.seed=seed

    def fit(self,frame,target):
        self.columns=list(frame)
        cfg=dict(self.params)
        algorithm=cfg.pop('algorithm')
        self.algorithm=algorithm
        if algorithm=='CatBoost':
            self.model=CatBoostRegressor(**cfg,loss_function='RMSE',random_seed=self.seed,
                thread_count=1,verbose=False,allow_writing_files=False,one_hot_max_size=128)
            self.model.fit(Pool(frame, target,cat_features=self.categorical,thread_count=1))
        else:
            self.preprocessor=preprocess(frame,self.categorical)
            x=self.preprocessor.fit_transform(frame)
            self.model=(KNeighborsRegressor(n_neighbors=cfg['k'],weights='distance',algorithm='brute',n_jobs=1)
                        if algorithm=='Neighbor' else
                        ExtraTreesRegressor(**cfg,random_state=self.seed,n_jobs=1))
            self.model.fit(x,target)
        return self

    def predict(self,frame):
        frame=frame[self.columns]
        if self.algorithm=='CatBoost':
            out=self.model.predict(Pool(frame,cat_features=self.categorical,thread_count=1))
        else: out=self.model.predict(self.preprocessor.transform(frame))
        return np.maximum(0,np.asarray(out,dtype=float))

    def neighbors(self,frame):
        if self.algorithm!='Neighbor': raise ValueError('Neighbors are available only for the neighbor route.')
        return self.model.kneighbors(self.preprocessor.transform(frame[self.columns]))


class PDIPredictor:
    """Load only locally produced, trusted joblib artifacts from this study."""
    def __init__(self,bundle):
        self.bundle=bundle

    @classmethod
    def load(cls,path):
        from joblib import load
        return cls(load(path))

    def predict(self,recipes,threshold=None):
        b=self.bundle
        frame,_=feature_frame(recipes,b['dictionary'],b['fields'])
        values=b['model'].predict(frame)
        margin=b['inner_residual_margin_90']
        result=pd.DataFrame({'predicted_pdi':values,'empirical_screening_upper':values+margin,
                             'route':b['route'],'model_version':b['version'],
                             'status':'research_only_not_experimentally_validated'})
        if threshold is not None:
            if isinstance(threshold,bool) or not isinstance(threshold,(int,float)) or not np.isfinite(threshold) or threshold<0:
                raise ValueError('PDI threshold must be finite and nonnegative.')
            result['requested_pdi_max']=threshold
            result['passes_empirical_screen']=values+margin<=threshold
        if b['route']=='Neighbor':
            distances,indices=b['model'].neighbors(frame)
            result['neighbor_formulations']=['|'.join(b['training_ids'][i] for i in ids) for ids in indices]
            result['neighbor_papers']=['|'.join(b['training_refs'][i] for i in ids) for ids in indices]
            result['nearest_input_distance']=distances[:,0]
        return result


def main():
    import argparse
    parser=argparse.ArgumentParser(description='Research-only PDI prediction from recipe JSON.')
    parser.add_argument('--model',type=Path,required=True)
    parser.add_argument('--recipes',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--pdi-max',type=float)
    args=parser.parse_args()
    recipes=json.loads(args.recipes.read_text(encoding='utf-8-sig'))
    if isinstance(recipes,dict):recipes=[recipes]
    prediction=PDIPredictor.load(args.model).predict(recipes,args.pdi_max)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8-sig',newline='') as out:
        prediction.to_csv(out,index=False)
    print(prediction.to_json(orient='records',force_ascii=False))


if __name__=='__main__':main()
