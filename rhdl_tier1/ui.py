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
    tool=runtime()
    st.markdown('### Tier 1：粒径与形态预测')
    caption_metrics()
    st.caption('冻结组合：R² 0.7252，MAE 15.54nm。形态Macro-F1 0.921。本模块不预测EE/PDI/DL。')
    models=['冻结CatBoost＋ExtraTrees']
    if secret('RHDL_INFERENCE_URL') and secret('RHDL_INFERENCE_TOKEN'):models.append('TabPFN209独立推理服务')
    model=st.selectbox('Tier1粒径模型',models,key='tier1-forward-model')
    options=[None]+[r['formulation_id'] for r in tool.rows]
    template_id=st.selectbox('Tier1处方模板',options,index=options.index('F0058'),
        format_func=lambda x:x or '空白处方',key='tier1-template')
    template=next((r for r in tool.rows if r['formulation_id']==template_id),{})
    st.caption('Apo存在时全部配比归一化为Apo=1；磷脂/胆固醇用摩尔比，载荷/辅助脂质支持weight。明确不存在填none/比例0；未知留空。温度°C、时间h。')
    with st.expander('材料及工艺可用名称'):
        for kind,label in [('phos','磷脂'),('apo','Apo/模拟肽'),('cargo','载荷')]:
            st.write(label+'：'+'、'.join(sorted(tool.dictionary[kind])))
        for key in ('method_lipid_pre','method_assembly','method_post'):
            st.write(FIELD_LABELS[key]+'：'+'、'.join(sorted({r[key] for r in tool.rows if r.get(key)})))
    groups={
        '磷脂、胆固醇和中性脂质':[k for k in tool.fields if k.startswith(('phos_','chol_','neutral_lipid_'))],
        'Apo、辅助脂质和表面配体':[k for k in tool.fields if k.startswith(('apo_','helper_lipid_','surface_ligand_','ligand_'))],
        '载荷':[k for k in tool.fields if k.startswith('cargo_') or k=='has_particulate_cargo'],
        '制备条件':[k for k in tool.fields if k in tool.builder.process]}
    with st.form('tier1-forward-form'):
        values={}
        for title,keys in groups.items():
            with st.expander(title,expanded=title!='载荷'):
                columns=st.columns(2)
                for i,key in enumerate(keys):
                    value=template.get(key)
                    values[key]=columns[i%2].text_input(FIELD_LABELS.get(key,key),
                        value='' if value is None else str(value),help=key,key=f'tier1-{template_id}-{key}')
        observed=st.number_input('可选：对应实测粒径（nm）',value=None,min_value=0.,key='tier1-measured-size')
        st.caption('实测值只用于结果对照，不传入模型。')
        submitted=st.form_submit_button('运行Tier1预测',type='primary')
    if submitted:
        try:
            sample=clean_recipe(values,tool.numeric)
            with st.spinner('正在预测…'):
                result=remote_prediction(sample) if model.startswith('TabPFN') else tool.predict([sample]).iloc[0]
            st.metric('Tier1预测粒径',f'{result.predicted_size_nm:.2f} nm')
            st.dataframe(pd.DataFrame({'形态':[SHAPES[s] for s in SHAPES],
                '模型分数':[result['p_'+s] for s in SHAPES]}),hide_index=True)
            st.caption('形态分数未校准为实验成功率。')
            export={**sample,**result.to_dict(),'model_kind':model,'model_version':tool.manifest['version']}
            if observed is not None:
                export.update(entered_observed_size_nm=observed,absolute_error_nm=abs(result.predicted_size_nm-observed))
                st.metric('与填写实测值的绝对误差',f'{export["absolute_error_nm"]:.2f} nm')
            if matches_template(sample,template):
                st.write(f'模板实测粒径：{template.get("Size_Mean_nm")} nm；形态：{SHAPES.get(template.get("Shape_Observed"),"未报告")}。')
                st.caption('模板参加过最终拟合，当前回代结果不属于独立验证。')
                if template_id in tool.oof.index:
                    heldout=tool.oof.loc[template_id];col='NoCargoMeasurePFN' if model.startswith('TabPFN') else 'FrozenTree'
                    st.info(f'历史文献留出预测：{heldout[col]:.2f} nm，实测{heldout.observed:.2f} nm，绝对误差{abs(heldout[col]-heldout.observed):.2f} nm；属于已有内部验证。')
            elif template:st.caption('输入已修改，模板实测值不代表当前处方的实测结果。')
            computed=tool.builder.row_features(sample)
            unmatched=[k for k,flag in tool.builder.identities.items() if present_name(sample.get(k)) and computed[flag]==0]
            if unmatched:st.info('以下材料未匹配字典，预测依据有限：'+ '、'.join(unmatched))
            st.download_button('下载Tier1处方和预测',pd.DataFrame([export]).to_csv(index=False).encode('utf-8-sig'),
                file_name='rhdl_tier1_forward.csv',mime='text/csv',key='tier1-forward-download')
        except Exception as exc:
            st.error('Tier1预测未完成：'+str(exc) if isinstance(exc,ValueError) else 'Tier1预测未完成，请检查模型文件或推理服务连接。')


def present_name(v):
    return v is not None and str(v).strip() not in ('','none','not_reported')


def render_inverse():
    tool=runtime()
    st.markdown('### Tier 1：TabPFN保守反向推荐')
    caption_metrics()
    st.caption('来自534条队列的289条历史处方及46条未实测插值候选。只评价粒径和形态。')
    columns=st.columns(2)
    low=columns[0].number_input('目标最小粒径（nm）',value=10.,min_value=0.,key='tier1-low')
    high=columns[1].number_input('目标最大粒径（nm）',value=15.,min_value=0.,key='tier1-high')
    shape=st.selectbox('Tier1目标形态',list(SHAPES),format_func=SHAPES.get,key='tier1-shape')
    source=st.selectbox('Tier1候选来源',['interpolated','historical','all'],
        format_func=lambda v:{'interpolated':'新插值候选（未实测）','historical':'文献历史处方','all':'全部'}[v],key='tier1-source')
    cargos=[None]+sorted({r[2].get('cargo_primary_type') for r in tool.library})
    cargo=st.selectbox('Tier1主载荷',cargos,format_func=lambda v:'不限' if v is None else '无载荷' if v=='none' else v,key='tier1-cargo')
    limit=st.selectbox('最多返回数量',[3,5,10,20],index=1,key='tier1-limit')
    strict=st.checkbox('保守筛选：证据不足时不推荐',value=True,key='tier1-strict')
    st.caption('门槛：粒径区间分数≥0.8、目标形态分数≥0.8，且预测均值在区间内（左闭右开）。0.8不是成功率，不足数量不补齐。')
    if high<=low:
        st.error('最大粒径须大于最小粒径。');return
    if st.button('运行Tier1反向筛选',key='tier1-inverse-run',type='primary'):
        result=tool.recommend(low,high,shape,limit,source,cargo,strict)
        if result.empty:
            st.info('当前目标没有候选通过保守筛选，本次不推荐。' if strict else '当前条件没有候选。');return
        st.dataframe(result[['candidate_id','predicted_size_nm','p_'+shape,'size_in_range_support','rank_score']].rename(
            columns={'candidate_id':'候选编号','predicted_size_nm':'预测粒径/nm','p_'+shape:'目标形态分数',
                     'size_in_range_support':'粒径区间分数','rank_score':'排序分'}),hide_index=True)
        st.caption('分数及其乘积不代表联合成功概率。历史模板参与最终拟合，新候选仍需实验验证。')
        complete=tool.export(result)
        complete['target_low_nm']=low;complete['target_high_nm']=high;complete['target_shape']=shape
        st.dataframe(complete,hide_index=True)
        st.download_button('下载Tier1候选与完整输入',complete.to_csv(index=False).encode('utf-8-sig'),
            file_name='rhdl_tier1_candidates.csv',mime='text/csv',key='tier1-inverse-download')
    with st.expander('当前验证结果与适用限制'):
        st.write('普通TabPFN排序：第一条达标46.7%，前5条平均达标32.3%。保守筛选：75个历史查询中仅15个返回推荐；39次推荐37次达标、2次未达标。')
        st.write('94.9%主要来自盘状（33/33）；球状4/4，核壳0/2。不能视为新实验95%成功率。模型不覆盖任意材料和任意目标，200–300nm在当前评价队列没有可达实例。')
