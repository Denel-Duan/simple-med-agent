"""Fold-local compact features, cross-paper neighbors and small-data regressors."""
from collections import Counter

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor,Pool
from sklearn.linear_model import Ridge
from sklearn.svm import SVR

from .pdi_models import preprocess,signed_log


COMPACT_NAMES={
    'phos_primary_type','apo_type','helper_lipid_primary_type','neutral_lipid_primary_type',
    'cargo_primary_desc_cargo_class','cargo_primary_desc_logp_approx','cargo_primary_desc_mw_g_mol',
    'apo_desc_structural_class','apo_desc_approx_mw_da','apo_desc_pi_theoretical',
    'phos_count','neutral_lipid_count','helper_lipid_count','cargo_count','solvent_count',
    'has_detergent','has_particulate_cargo','apo_ratio','chol_ratio','surface_ligand_ratio',
    'phos_primary_ratio','phos_secondary_ratio','phos_tertiary_ratio',
    'helper_lipid_primary_ratio','helper_lipid_primary_ratio_basis',
    'cargo_primary_ratio','cargo_primary_ratio_basis','neutral_lipid_primary_ratio',
    'apo_to_total_lipid','chol_to_phos','neutral_to_phos','ligand_to_total_lipid',
    'detergent_to_total_lipid','cargo_to_lipid_molar','phos_anionic','phos_saturated',
    'phos_headgroup_PC','phos_headgroup_PE','phos_headgroup_PG','phos_headgroup_PS',
    'phos_has_approximate_material','particulate_count','max_core_size_nm','delta_pH_pI',
    'temp_span','delta_T_high','delta_T_low','crosses_Tm','thermal_cycle_flag',
}


def feature_block(column):
    if column.startswith(('method_','time_','temp_','buffer_','solvent_','ph_','num_','delta_T')) or column in (
            'crosses_Tm','thermal_cycle_flag','delta_pH_pI','has_detergent'):
        return 'process'
    if '_desc_' in column or '_weighted_' in column or column.startswith('phos_headgroup_') or column in (
            'phos_anionic','phos_saturated','phos_has_approximate_material','max_core_size_nm'):
        return 'descriptor'
    if column.endswith(('_type','_basis')):return 'material'
    return 'ratio'


class OptimizedPDIRegressor:
    def __init__(self,params,categorical,raw_fields,seed=17,minimum_coverage=.2):
        self.params=dict(params)
        self.categorical=list(categorical)
        self.raw_fields=list(raw_fields)
        self.seed=seed
        self.minimum_coverage=minimum_coverage

    def fit(self,frame,target,groups):
        cfg=self.params
        candidates=(set(self.raw_fields) if cfg['view']=='raw' else COMPACT_NAMES |
                    {k for k in self.raw_fields if feature_block(k)=='process'} |
                    {k for k in frame if '_weighted_' in k and not k.endswith('_weight')})
        self.columns=[]
        for key in frame:
            if key not in candidates:continue
            valid=frame[key].notna()
            if key in self.categorical:valid &= ~frame[key].isin(['not_reported',''])
            if valid.mean()>=self.minimum_coverage and frame[key].nunique(dropna=False)>1:
                self.columns.append(key)
        if not self.columns:raise ValueError('No supported input features in this training fold.')
        self.cats=[k for k in self.categorical if k in self.columns]
        self.algorithm=cfg['algorithm']
        x=frame[self.columns]
        target=np.asarray(target,dtype=float)
        groups=np.asarray(groups)
        if self.algorithm=='PaperNeighbor':
            self.training=x.reset_index(drop=True).copy()
            self.target=target.copy();self.groups=groups.copy();self.prior=float(np.median(target))
            self.numeric=[k for k in self.columns if k not in self.cats]
            self.numeric_train=signed_log(self.training[self.numeric].to_numpy(dtype=float))
            lo=np.nanquantile(self.numeric_train,.05,axis=0);hi=np.nanquantile(self.numeric_train,.95,axis=0)
            self.numeric_span=np.where(hi>lo,hi-lo,1.)
            self.paper_indices={p:np.flatnonzero(groups==p) for p in dict.fromkeys(groups)}
            return self
        if self.algorithm=='CatBoost':
            weights=None
            if cfg.get('paper_weighted'):
                counts=Counter(groups)
                weights=np.asarray([1/counts[p] for p in groups]);weights*=len(weights)/weights.sum()
            self.model=CatBoostRegressor(depth=3,iterations=300,learning_rate=.035,l2_leaf_reg=15,
                loss_function=cfg['loss'],thread_count=1,random_seed=self.seed,verbose=False,
                allow_writing_files=False,one_hot_max_size=128)
            self.model.fit(Pool(x,target,cat_features=self.cats,weight=weights,thread_count=1))
        else:
            self.preprocessor=preprocess(x,self.cats)
            transformed=self.preprocessor.fit_transform(x)
            self.model=(SVR(C=cfg['C'],gamma=cfg['gamma'],epsilon=cfg['epsilon'],kernel='rbf')
                        if self.algorithm=='SVR' else Ridge(alpha=cfg['alpha']))
            self.model.fit(transformed,target)
        return self

    def neighbors(self,frame):
        if self.algorithm!='PaperNeighbor':raise ValueError('Not a neighbor model.')
        query=frame[self.columns].reset_index(drop=True)
        per_block={}
        for k in self.columns:per_block.setdefault(feature_block(k),[]).append(k)
        difference=np.empty((len(query),len(self.training),len(self.columns)))
        for j,k in enumerate(self.columns):
            a=query[k].to_numpy();b=self.training[k].to_numpy()
            if k in self.cats:
                am=(pd.isna(a)|(a=='not_reported'));bm=(pd.isna(b)|(b=='not_reported'))
                d=(a[:,None]!=b[None,:]).astype(float)
            else:
                a=signed_log(a.astype(float));b=signed_log(b.astype(float))
                am=~np.isfinite(a);bm=~np.isfinite(b)
                scale=self.numeric_span[self.numeric.index(k)]
                d=np.minimum(np.abs(a[:,None]-b[None,:])/scale,1.)
            d=np.where(am[:,None]&bm[None,:],0.,d)
            d=np.where(am[:,None]^bm[None,:],1.,d)
            difference[:,:,j]=d
        distance=np.mean([difference[:,:,[self.columns.index(k) for k in keys]].mean(axis=2)
                          for keys in per_block.values()],axis=0)
        selected=[];distances=[]
        for row in distance:
            closest=np.asarray([ix[np.argmin(row[ix])] for ix in self.paper_indices.values()])
            order=np.argsort(row[closest],kind='stable')[:self.params['k']]
            indices=closest[order]
            assert len(set(self.groups[indices]))==len(indices)
            selected.append(indices);distances.append(row[indices])
        return np.asarray(distances),np.asarray(selected)

    def predict(self,frame):
        if self.algorithm=='PaperNeighbor':
            distances,indices=self.neighbors(frame)
            weights=1/(distances+.05);weights=weights/weights.sum(axis=1,keepdims=True)*len(indices[0])
            n=self.params['prior']
            out=((weights*self.target[indices]).sum(axis=1)+n*self.prior)/(weights.sum(axis=1)+n)
        elif self.algorithm=='CatBoost':
            out=self.model.predict(Pool(frame[self.columns],cat_features=self.cats,thread_count=1))
        else:out=self.model.predict(self.preprocessor.transform(frame[self.columns]))
        return np.maximum(0,np.asarray(out,dtype=float))
