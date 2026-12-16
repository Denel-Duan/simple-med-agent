"""Core workflows: editable inputs and persistent, explicitly versioned results."""
import hashlib
import json

import numpy as np
import pandas as pd
import streamlit as st

from .runtime import SHAPES, clean_recipe
from .forward_fields import FIELD_LABELS, matches_template

METHOD_NAMES = {
    'co_lyophilization': '共冻干', 'thermal_cycling': '热循环',
    'freeze_thaw_cycling': '冻融循环', 'cholate_dialysis': '胆酸盐透析',
    'co_incubation': '共孵育', 'sec_purification': '体积排阻纯化',
    'thin_film_hydration': '薄膜水化', 'ethanol_injection': '乙醇注入',
    'nanoprecipitation': '纳米沉淀', 'film_hydration': '薄膜水化',
    'molar': '摩尔比', 'weight': '质量比', 'not_reported': '比例未报告',
    'POPS_Na': 'POPS（钠盐）', '22A_peptide': '22A 模拟肽',
    'ApoA_I': 'ApoA-I', 'acetic_acid': '乙酸',
}


def signature(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,
        allow_nan=False,default=str).encode()).hexdigest()


def shown(value):
    if value is None:return '未知 / 未报告'
    if value == 'none':return '未添加 / 未使用'
    return METHOD_NAMES.get(value,str(value))


def model_details(model):
    from .ui import caption_metrics
    with st.expander('模型表现与使用范围'):
        st.write('当前预测粒径和形态。'+('TabPFN209：R² 0.7359、MAE 14.59 nm。' if model.startswith('TabPFN') else '冻结粒径组合：R² 0.7252、MAE 15.54 nm。')+'形态 Macro-F1 0.921。')
        caption_metrics()
        st.caption('MAE不是单条处方的误差界限；目前没有经校准的单条预测区间，也未验证EE/PDI/DL预测。')


def options(tool,key,current):
    catalog=None
    for group in ('phos','cargo','neutral_lipid','helper_lipid','apo','surface_ligand'):
        if key.startswith(group+'_') and key.endswith('_type'):
            catalog=tool.dictionary.get(group,{})
    observed={r.get(key) for r in tool.rows if r.get(key) not in (None,'none')}
    if key.endswith('_ratio_basis'):observed|={'molar','weight','not_reported'}
    if current not in (None,'none'):observed.add(current)
    return [None,'none']+sorted(observed|set(catalog or {}))


def input_field(tool,draft,key,template_id):
    label=FIELD_LABELS.get(key,key)
    current=draft.get(key)
    widget=f'tier1-{template_id}-{key}'
    if key not in tool.numeric:
        choices=options(tool,key,current)
        draft[key]=st.selectbox(label,choices,index=choices.index(current),format_func=shown,
            accept_new_options=True,key=widget,help='可搜索；未添加与未知含义不同。Excel列名：'+key)
    elif key.startswith('has_'):
        choices=[None,0,1]
        draft[key]=st.selectbox(label,choices,index=choices.index(current),
            format_func=lambda v:'未知' if v is None else '是' if v==1 else '否',key=widget,help=key)
    else:
        discrete=key.endswith('_count') or key=='num_thermal_cycles'
        value=None if current is None else int(current) if discrete else float(current)
        if widget in st.session_state:value=None
        draft[key]=st.number_input(label,value=value,step=1 if discrete else .1,key=widget,
            format='%d' if discrete else '%.4f' if key.endswith('_ratio') else '%.2f',
            help='留空表示未知；0表示明确为零。Excel列名：'+key)


def fields(tool,draft,keys,template_id):
    cols=st.columns(2)
    for i,key in enumerate(keys):
        with cols[i%2]:
            input_field(tool,draft,key,template_id)


def component(tool,draft,stem,template_id):
    type_key=stem+'_type'
    previous_type=draft.get(type_key)
    input_field(tool,draft,type_key,template_id)
    amount_key=stem+'_ratio';basis_key=stem+'_ratio_basis'
    if previous_type=='none' and draft[type_key]!='none':
        draft[amount_key]=None
    if draft[type_key]=='none':
        draft[amount_key]=0.
        if basis_key in draft:draft[basis_key]='none'
        # A hidden numeric widget may have a previous amount. Do not restore it
        # when the component is later re-enabled.
        st.session_state.pop(f'tier1-{template_id}-{amount_key}',None)
        st.session_state.pop(f'tier1-{template_id}-{basis_key}',None)
        st.caption('未添加，比例记为 0。')
    else:
        if basis_key in draft and draft[basis_key]=='none':
            draft[basis_key]=None if draft.get(amount_key) is None else 'molar'
        input_field(tool,draft,amount_key,template_id)
        if basis_key in draft:input_field(tool,draft,basis_key,template_id)


def fill_counts(draft):
    for group,slots in [('phos',('primary','secondary','tertiary')),
                        ('cargo',('primary','secondary','tertiary')),
                        ('neutral_lipid',('primary','secondary')),('helper_lipid',('primary','secondary'))]:
        names=[draft.get(f'{group}_{slot}_type') for slot in slots]
        draft[group+'_count']=None if any(n in (None,'','not_reported') for n in names) else sum(n!='none' for n in names)


def apo_fields(tool,draft,template_id):
    previous=draft.get('apo_type');a,b=st.columns(2)
    with a:input_field(tool,draft,'apo_type',template_id)
    if draft['apo_type']=='none':
        draft['apo_ratio']=0.
        st.session_state.pop(f'tier1-{template_id}-apo_ratio',None)
        b.caption('未添加Apo，比例记为0。')
    else:
        if previous=='none':
            draft['apo_ratio']=None if draft['apo_type'] is None else 1.
            st.session_state.pop(f'tier1-{template_id}-apo_ratio',None)
        elif draft['apo_type'] is not None and draft.get('apo_ratio') is None:
            draft['apo_ratio']=1.
            st.session_state[f'tier1-{template_id}-apo_ratio']=1.
        with b:input_field(tool,draft,'apo_ratio',template_id)


def solvent_fields(tool,draft,template_id):
    changed=False
    for slot in ('primary','secondary'):
        type_key=f'solvent_{slot}_type';pct_key=f'solvent_{slot}_pct';previous=draft.get(type_key)
        input_field(tool,draft,type_key,template_id)
        changed|=previous!=draft[type_key]
        if draft[type_key]=='none':
            draft[pct_key]=0.
            st.session_state.pop(f'tier1-{template_id}-{pct_key}',None)
            st.caption('未使用该溶剂，体积占比记为0。')
        else:
            if previous=='none':
                draft[pct_key]=None
                st.session_state.pop(f'tier1-{template_id}-{pct_key}',None)
            input_field(tool,draft,pct_key,template_id)
    if changed:
        names=[draft.get('solvent_primary_type'),draft.get('solvent_secondary_type')]
        draft['solvent_count']=None if None in names else sum(n!='none' for n in names)
        st.session_state[f'tier1-{template_id}-solvent_count']=draft['solvent_count']


def render_forward():
    from .ui import runtime,remote_prediction,secret
    tool=runtime()
    model_fingerprint=signature(tool.manifest)
    st.caption('填写处方 → 计算粒径与形态 → 对照实测结果。模型预测用于辅助实验决策。')
    with st.container(key='tier1-forward-workbench'):
        left,right=st.columns([1.4,1],gap='medium')
    with left,st.container(border=True,key='tier1-forward-input-panel'):
        st.markdown('#### 处方与制备条件')
        ids=[None]+[r['formulation_id'] for r in tool.rows]
        template_id=st.selectbox('处方模板',ids,index=ids.index('F0058'),
            format_func=lambda v:'从空白处方开始' if v is None else v+' · '+next(r['apo_type'] or 'Apo未知' for r in tool.rows if r['formulation_id']==v),
            key='tier1-template',help='可以在历史处方基础上修改，也可从空白开始。')
        if '_rhdl_forward_draft' not in st.session_state or st.session_state.get('_rhdl_template')!=template_id:
            template=next((r for r in tool.rows if r['formulation_id']==template_id),{})
            st.session_state['_rhdl_forward_draft']={k:template.get(k) for k in tool.fields}
            st.session_state['_rhdl_template']=template_id
        draft=dict(st.session_state['_rhdl_forward_draft'])
        template=next((r for r in tool.rows if r['formulation_id']==template_id),{})
        st.caption('有Apo时归一为1；比例相对Apo。“未添加”记为none/比例0，“未知”留空。')
        models=['冻结CatBoost＋ExtraTrees']
        if secret('RHDL_INFERENCE_URL') and secret('RHDL_INFERENCE_TOKEN'):models.append('TabPFN209独立推理服务')
        model=models[0] if len(models)==1 else st.selectbox('粒径预测模型',models,key='tier1-forward-model')
        with st.container(key='core-recipe-editor'):
            st.markdown('**主要组分**')
            a,b=st.columns(2)
            with a:component(tool,draft,'phos_primary',template_id)
            with b:component(tool,draft,'phos_secondary',template_id)
            apo_fields(tool,draft,template_id)
            input_field(tool,draft,'chol_ratio',template_id)
            with st.expander('载荷',expanded=draft.get('cargo_primary_type') not in (None,'none')):
                component(tool,draft,'cargo_primary',template_id)
                fields(tool,draft,['has_particulate_cargo'],template_id)
            with st.expander('常用制备条件'):
                fields(tool,draft,['method_lipid_pre','method_assembly','buffer_assembly_type','ph_assembly',
                    'temp_assembly_high_c','temp_assembly_low_c','num_thermal_cycles','time_assembly_h'],template_id)
            with st.expander('其他组分与完整参数'):
                for stem in ('phos_tertiary','neutral_lipid_primary','neutral_lipid_secondary',
                             'helper_lipid_primary','helper_lipid_secondary','cargo_secondary','cargo_tertiary','surface_ligand'):
                    component(tool,draft,stem,template_id)
                solvent_fields(tool,draft,template_id)
                fields(tool,draft,['ligand_attachment_phase','has_detergent','detergent_ratio',
                    'solvent_count','temp_pre_primary_c','temp_pre_dispersion_c','time_pre_h','method_post'],template_id)
                st.caption('组分种类数根据已填写的组分自动计算；不会将未知组分算作不存在。')
        fill_counts(draft)
        st.session_state['_rhdl_forward_draft']=draft
        with st.expander('可选：实测粒径对照'):
            observed=st.number_input('对应实测粒径（nm）',value=None,min_value=0.,key='tier1-measured-size')
            st.caption('只用于误差对照，不作为模型输入。')
        submitted=st.button('运行预测',type='primary',key='tier1-forward-run',width='stretch')
        input_error=None
        try:
            sample=clean_recipe(draft,tool.numeric)
            current_signature=signature({'sample':sample,'model':model,'model_fingerprint':model_fingerprint})
        except ValueError as exc:
            input_error=str(exc);current_signature=None
        if submitted:
            if input_error:st.error(input_error)
            else:
                try:
                    with st.spinner('正在计算粒径与形态…'):
                        result=remote_prediction(sample) if model.startswith('TabPFN') else tool.predict([sample]).iloc[0]
                    st.session_state['_rhdl_forward_result']=dict(signature=current_signature,sample=sample,
                        result=result.to_dict(),model=model,model_version=tool.manifest['version'],
                        model_fingerprint=model_fingerprint,
                        oof=tool.oof.loc[template_id].to_dict() if template_id in tool.oof.index else None,
                        template_id=template_id,template=template,observed=observed)
                except Exception as exc:
                    st.error(str(exc) if isinstance(exc,ValueError) else '计算未完成，请检查推理服务或模型配置。')
    with right,st.container(border=True,key='tier1-forward-result-panel'):
        st.markdown('#### 预测摘要')
        saved=st.session_state.get('_rhdl_forward_result')
        if not saved:
            with st.container(border=True):
                st.info('填写或修改左侧处方，点击“运行预测”。')
                st.caption('这里将显示粒径、预测形态和对应输入，尚未计算时不展示预测数值。')
        else:
            stale=saved['signature']!=current_signature
            if stale:st.warning('输入已改变：以下为上次计算结果，请重新运行预测。')
            else:st.caption('结果对应当前已填写的处方。')
            pred=saved['result'];shape=max(SHAPES,key=lambda s:pred['p_'+s])
            with st.container(border=True):
                cols=st.columns(2)
                cols[0].metric('预测粒径',f'{pred["predicted_size_nm"]:.2f} nm')
                cols[1].metric('预测形态',SHAPES[shape])
                st.caption('模型预测，待实验验证；形态分数不是成功概率。')
                st.write('处方来源：'+(saved['template_id'] or '空白录入'))
            actual=observed if not stale else saved['observed']
            export={**saved['sample'],**pred,'model_kind':saved['model'],'model_version':saved.get('model_version','未记录'),
                'model_manifest_fingerprint':saved.get('model_fingerprint','未记录')}
            if actual is not None:
                error=abs(pred['predicted_size_nm']-actual)
                st.metric('与实测粒径的绝对误差',f'{error:.2f} nm')
                export.update(entered_observed_size_nm=actual,absolute_error_nm=error)
            with st.expander('形态分数与历史对照'):
                st.dataframe(pd.DataFrame({'形态':[SHAPES[s] for s in SHAPES],
                    '模型分数':[pred['p_'+s] for s in SHAPES]}),hide_index=True)
                if matches_template(saved['sample'],saved['template']):
                    original=saved['template'];st.write(f'模板实测粒径：{original.get("Size_Mean_nm")} nm；形态：{SHAPES.get(original.get("Shape_Observed"),"未报告")}。')
                    st.caption('历史模板参与最终拟合，回代预测不属于独立验证。')
                    if saved.get('oof') is not None:
                        heldout=saved['oof']
                        col='NoCargoMeasurePFN' if saved['model'].startswith('TabPFN') else 'FrozenTree'
                        st.info(f'历史文献留出预测：{heldout[col]:.2f} nm；实测 {heldout["observed"]:.2f} nm；绝对误差 {abs(heldout[col]-heldout["observed"]):.2f} nm。属于内部验证。')
                elif saved['template_id']:st.caption('处方已修改，原模板实测值不代表当前处方结果。')
            with st.expander('本次计算的完整输入'):
                st.caption('计算模型：'+saved['model']+'；版本：'+saved.get('model_version','未记录'))
                st.dataframe(pd.DataFrame([(FIELD_LABELS.get(k,k),shown(v)) for k,v in saved['sample'].items()],
                    columns=['字段','输入值']),hide_index=True)
            computed=tool.builder.row_features(saved['sample'])
            unknown=[k for k,flag in tool.builder.identities.items() if saved['sample'].get(k) not in (None,'none','not_reported') and computed[flag]==0]
            if unknown:st.info('未匹配材料字典：'+ '、'.join(unknown)+'。预测依据有限。')
            st.download_button('下载处方和预测',pd.DataFrame([export]).to_csv(index=False).encode('utf-8-sig'),
                file_name='rhdl_prediction.csv',mime='text/csv',key='tier1-forward-download',on_click='ignore')
        model_details(saved['model'] if saved else model)


def candidate_summary(entry):
    recipe=entry[2];parts=[]
    for stem in ('apo','phos_primary','phos_secondary','phos_tertiary','cargo_primary'):
        name=recipe.get(stem+'_type')
        if name not in (None,'none'):
            amount=recipe.get(stem+'_ratio');basis=recipe.get(stem+'_ratio_basis','molar')
            ratio='比例未知' if amount is None else f'{amount:.3g}'
            parts.append(f'{shown(name)} {ratio}'+('（质量比）' if basis=='weight' else ''))
    if recipe.get('chol_ratio') not in (None,0):parts.append(f'胆固醇 {recipe["chol_ratio"]:.3g}')
    return ' / '.join(parts)


def selection_diagnostics(tool,target):
    mask=np.array([(target['source']=='all' or e[1]==target['source']) and
        (target['cargo'] is None or e[2].get('cargo_primary_type')==target['cargo']) for e in tool.library])
    size=tool.interval_score(target['low'],target['high']);shape=tool.candidates['p_'+target['shape']].to_numpy()
    mean=tool.candidates.predicted_size_nm.to_numpy()
    return {'符合来源与载荷条件':int(mask.sum()),'粒径区间分数≥0.8':int((mask&(size>=.8)).sum()),
        '目标形态分数≥0.8':int((mask&(shape>=.8)).sum()),
        '预测粒径位于目标范围':int((mask&(mean>=target['low'])&(mean<target['high'])).sum()),
        '同时满足全部保守条件':int((mask&(size>=.8)&(shape>=.8)&(mean>=target['low'])&(mean<target['high'])).sum())}


def render_inverse():
    from .ui import runtime,caption_metrics
    tool=runtime()
    model_fingerprint=signature(tool.manifest)
    st.caption('设定粒径和形态 → 保守筛选 → 查看配比与实验依据。分数不是实验成功率。')
    with st.container(key='tier1-inverse-workbench'):
        right,left=st.columns([1.9,1],gap='medium')
    defaults=st.session_state.get('_rhdl_inverse_target',dict(low=10.,high=15.,shape='discoidal',cargo=None,
        source='interpolated',limit=5,strict=True))
    with left,st.container(border=True,key='tier1-inverse-goals'):
        st.markdown('#### 实验目标')
        a,b=st.columns(2)
        low=a.number_input('目标最小粒径（nm）',value=float(defaults['low']),min_value=0.,key='tier1-low')
        high=b.number_input('目标最大粒径（nm）',value=float(defaults['high']),min_value=0.,key='tier1-high')
        shape=st.selectbox('目标形态',list(SHAPES),index=list(SHAPES).index(defaults['shape']),format_func=SHAPES.get,key='tier1-shape')
        cargos=[None]+sorted({e[2].get('cargo_primary_type') for e in tool.library})
        cargo=st.selectbox('主载荷',cargos,index=cargos.index(defaults['cargo']),
            format_func=lambda v:'不限' if v is None else '无载荷' if v=='none' else v,key='tier1-cargo')
        strict=st.checkbox('保守筛选：证据不足时不推荐',value=defaults['strict'],key='tier1-strict')
        st.caption('粒径区间分数≥0.8、形态分数≥0.8，且预测粒径在目标范围内。0.8不代表80%成功率。')
        with st.expander('高级筛选'):
            sources=['interpolated','historical','all']
            source=st.selectbox('候选来源',sources,index=sources.index(defaults['source']),
                format_func=lambda v:{'interpolated':'新插值候选（未实测）','historical':'历史文献处方','all':'全部'}[v],key='tier1-source')
            limits=[3,5,10,20]
            limit=st.selectbox('最多返回数量',limits,index=limits.index(defaults['limit']),key='tier1-limit')
        target=dict(low=low,high=high,shape=shape,cargo=cargo,source=source,limit=limit,strict=strict)
        st.session_state['_rhdl_inverse_target']=target
        valid=high>low
        if not valid:st.error('最大粒径须大于最小粒径。')
        if st.button('生成推荐处方',type='primary',key='tier1-inverse-run',disabled=not valid,width='stretch'):
            result=tool.recommend(low,high,shape,limit,source,cargo,strict)
            lookup={e[0]:e for e in tool.library}
            st.session_state['_rhdl_inverse_result']=dict(target=target.copy(),result=result,
                signature=signature({'target':target,'model_fingerprint':model_fingerprint}),
                model_version=tool.manifest['version'],model_fingerprint=model_fingerprint,export=tool.export(result),
                entries={cid:lookup[cid] for cid in result.candidate_id},
                diagnostics=selection_diagnostics(tool,target))
        with st.expander('当前验证结果与使用范围'):
            caption_metrics()
            st.write('固定候选库：289条历史处方、46条未实测插值处方。')
            st.write('历史TabPFN普通排序前5条平均达标32.3%；保守筛选75个查询仅15个返回候选，39次推荐37次达标。')
            st.caption('37/39主要由盘状33/33贡献，球状4/4、核壳0/2。不能当作新实验95%成功率；新候选尚未验证。')
    with right,st.container(border=True,key='tier1-inverse-results'):
        st.markdown('#### 候选与配比')
        saved=st.session_state.get('_rhdl_inverse_result')
        if not saved:
            with st.container(border=True):
                st.info('设置目标后点击“生成推荐处方”。')
                st.caption('符合几条就返回几条；没有候选通过时明确不推荐。')
            return
        snapshot=saved['target'];result=saved['result']
        if saved['signature']!=signature({'target':target,'model_fingerprint':model_fingerprint}):st.warning('目标或模型已改变：以下是上次筛选结果，请重新生成推荐处方。')
        st.caption(f'本次结果目标：{snapshot["low"]:g}–{snapshot["high"]:g} nm · {SHAPES[snapshot["shape"]]} · 最多{snapshot["limit"]}条')
        if result.empty:
            st.info('当前目标没有候选通过保守筛选，本次不推荐。' if snapshot['strict'] else '当前条件没有候选。')
            counts=saved['diagnostics']
            st.write('来源与载荷条件下没有候选。' if counts['符合来源与载荷条件']==0 else '当前候选未满足全部筛选条件；这不能证明实验不可行。')
            with st.expander('查看筛选原因',expanded=True):
                st.dataframe(pd.DataFrame(counts.items(),columns=['条件','候选条数']),hide_index=True)
                st.caption('各条件分别统计，候选可能重复计入；不会自动降低门槛或补齐数量。')
            return
        lookup=saved['entries']
        a,b=st.columns(2);a.metric('本次返回',f'{len(result)} 条');b.metric('筛选方式','保守筛选' if snapshot['strict'] else '探索排序')
        concise=[]
        for row in result.to_dict('records'):
            entry=lookup[row['candidate_id']]
            predicted_shape=max(SHAPES,key=lambda s:row['p_'+s])
            concise.append({'候选编号':row['candidate_id'],'配方摘要（Apo=1）':candidate_summary(entry),
                '预测粒径/nm':round(row['predicted_size_nm'],2),'预测形态':SHAPES[predicted_shape],
                '实验依据':'未实测插值候选' if entry[1]=='interpolated' else '历史文献处方'})
        st.dataframe(pd.DataFrame(concise),hide_index=True,width='stretch')
        st.caption('通过筛选仍需实验确认；分数及乘积不代表联合成功概率。')
        selected=st.selectbox('查看候选配比与参考处方',result.candidate_id.tolist(),key='tier1-candidate-details')
        entry=lookup[selected];recipe=entry[2];one=result[result.candidate_id.eq(selected)]
        with st.container(border=True):
            st.markdown('**'+selected+'**')
            st.write(candidate_summary(entry))
            st.caption('此处方未实测。下面的实测值仅属于参考处方。' if entry[1]=='interpolated' else '此历史处方参与过最终模型拟合，当前预测不是独立验证。')
            refs=[{'参考处方':r['formulation_id'],'内部文献编号':str(r.get('ref_id','')),
                '参考实测粒径/nm':r.get('Size_Mean_nm'),'参考实测形态':SHAPES.get(r.get('Shape_Observed'),'未报告')} for r in entry[3]]
            st.dataframe(pd.DataFrame(refs),hide_index=True)
            with st.expander('完整配方、工艺与模型分数'):
                st.dataframe(saved['export'][saved['export'].candidate_id.eq(selected)],hide_index=True)
        complete=saved['export'].copy()
        complete['model_manifest_fingerprint']=saved.get('model_fingerprint','未记录')
        complete['target_low_nm']=snapshot['low'];complete['target_high_nm']=snapshot['high'];complete['target_shape']=snapshot['shape']
        st.download_button('下载候选与完整输入',complete.to_csv(index=False).encode('utf-8-sig'),
            file_name='rhdl_candidates.csv',mime='text/csv',key='tier1-inverse-download',on_click='ignore')
