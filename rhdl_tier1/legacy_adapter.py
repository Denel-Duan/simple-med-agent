"""Keep the existing app model-loading/prediction contract on updated assets."""
import json

import pandas as pd

from .runtime import ASSETS, Tier1


def model_bundle():
    tool=Tier1()
    history=pd.DataFrame(tool.rows)[tool.fields]
    values={c:sorted({str(v) for v in history[c] if pd.notna(v)}) for c in tool.fields if c not in tool.numeric}
    metrics=json.loads((ASSETS/'metrics.json').read_text(encoding='utf-8'))
    summary=pd.DataFrame([{'目标':'Size_Mean_nm','R2':.7252324566702584,'MAE_nm':15.544965590976322,
        '评价记录数':534,'口径':'文献五折内部评价'},
        {'目标':'Shape_Observed','Macro_F1':metrics['shape']['Macro_F1'],'评价记录数':610,'口径':'文献五折内部评价'}])
    return dict(backend='rhdl_portable_v1',model_version=tool.manifest['version'],
        models={'Size_Mean_nm':'frozen_tree','Shape_Observed':'catboost_shape'},
        feature_cols=tool.fields,numeric_cols=sorted(tool.numeric),
        categorical_cols=[c for c in tool.fields if c not in tool.numeric],
        cat_values=values,X_base=history,history_X=history,summary=summary,
        created_at='2026-12-16',source='verified_pretrained',training_records=531)


def predict_candidates(candidates):
    from .ui import runtime
    tool=runtime()
    records=[]
    for row in candidates.to_dict('records'):
        records.append({k:None if pd.isna(row.get(k)) else row.get(k) for k in tool.fields})
    results=tool.predict(records)
    if results.empty:return {}
    row=results.iloc[0]
    return {'Size_Mean_nm':float(row.predicted_size_nm),**{
        'Shape_score_'+shape:float(row['p_'+shape]) for shape in ('discoidal','spherical','core_shell_structure')}}


def recommend(targets,constraints,top_n):
    from .ui import runtime
    tool=runtime();constraints=constraints or {}
    unsupported=[k for k in ('PDI','EE_Percent','DL_Percent','flux') if targets.get(k) is not None]
    if unsupported:raise ValueError('更新后的模型仅验证粒径和形态，请清空这些未支持目标：'+','.join(unsupported))
    low=float(targets.get('Size_Min_nm',0.));high=float(targets.get('Size_Mean_nm',40.))
    shape=targets.get('Shape_Observed','discoidal')
    result=tool.recommend(low,high,shape,min(int(top_n),20),source='all',
        cargo=constraints.get('cargo_primary_type'),conservative=True)
    output=tool.export(result)
    if 'predicted_size_nm' in output:output['预测_Size_Mean_nm']=output.predicted_size_nm
    return output
