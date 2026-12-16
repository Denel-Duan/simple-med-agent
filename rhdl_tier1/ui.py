"""Streamlit panels integrated into the existing project, separate from legacy demos."""
import json
import os
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd
import streamlit as st

from .runtime import ASSETS, Tier1, SHAPES, clean_recipe
from .forward_fields import FIELD_LABELS, matches_template


@st.cache_resource
def load_runtime(manifest):
    return Tier1()


def runtime():
    return load_runtime((ASSETS/'manifest.json').read_text(encoding='utf-8'))


def secret(name):
    try:return str(st.secrets.get(name,os.getenv(name,'')))
    except Exception:return os.getenv(name,'')


def caption_metrics():
    st.caption('531条拟合资格、534条文献分组内部评价；形态评价610条。数据经过事后筛选且开发折被重复使用，尚无独立实验验证。')


def remote_prediction(sample):
    url=secret('RHDL_INFERENCE_URL').rstrip('/')
    token=secret('RHDL_INFERENCE_TOKEN')
    if not url.startswith('https://') or not token:raise ValueError('TabPFN推理服务需要HTTPS地址及访问令牌。')
    body=json.dumps({'recipes':[sample],'model_version':'rhdl-tier1-20261216'},allow_nan=False).encode()
    req=Request(url+'/predict',data=body,headers={'Content-Type':'application/json','Authorization':'Bearer '+token},method='POST')
    with urlopen(req,timeout=120) as response:payload=json.load(response)
    if payload.get('model_version')!='rhdl-tier1-20261216' or payload.get('model_kind')!='PFN209':
        raise ValueError('服务返回的模型版本不匹配。')
    results=pd.DataFrame(payload['predictions'])
    needed=['predicted_size_nm',*['p_'+shape for shape in SHAPES]]
    if len(results)!=1 or not set(needed)<=set(results) or not np.isfinite(results[needed].to_numpy()).all():
        raise ValueError('服务返回的预测无效。')
    if results.predicted_size_nm.iloc[0]<0 or not results[[c for c in needed if c.startswith('p_')]].iloc[0].between(0,1).all():
        raise ValueError('服务返回的预测范围无效。')
    if not np.isclose(results[[c for c in needed if c.startswith('p_')]].iloc[0].sum(),1.,atol=1e-5):
        raise ValueError('服务返回的形态分数不完整。')
    return results.iloc[0]


def render_forward():
    from .workflow_ui import render_forward as render
    render()


def render_inverse():
    from .workflow_ui import render_inverse as render
    render()
