"""Verify portable inference against existing saved models; no new accuracy claims."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd


def main():
    from threadpoolctl import threadpool_limits
    threadpool_limits(limits=4)
    import torch
    torch.set_num_threads(4)
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--tier1',type=Path,required=True)
    args=parser.parse_args();root=Path(__file__).resolve().parents[1];src=args.tier1.resolve()
    sys.path.insert(0,str(root));from rhdl_tier1.runtime import Tier1,clean_recipe
    cloud=Tier1()
    sys.path.insert(0,str(src))
    from predict import FormulationTool
    from inverse_tabpfn import interval_scores
    local=FormulationTool();lib,pred=local.prepare_library('pfn209_531')
    rows=local.rows
    got=cloud.predict(rows);expected=local.predict(rows,size_model='frozen_531')
    errors={c:float(abs(got[c]-expected[c]).max()) for c in expected}
    np.testing.assert_allclose(got[expected.columns],expected,rtol=0,atol=1e-8)
    print('PASS: all610 original recipes, frozen size and three shape scores match.',flush=True)
    dest=root/'docs/tier1';dest.mkdir(parents=True,exist_ok=True)
    expected.assign(formulation_id=[r['formulation_id'] for r in rows]).to_csv(dest/'parity_reference.csv',index=False)
    gaps={}
    for low,high in [(5,15),(15,40),(40,100),(100,200),(200,300),(10,15),(8,20),(0,500)]:
        ref=interval_scores(pred.attrs['tabpfn_distribution'],low,high)
        actual=cloud.interval_score(low,high);gaps[f'{low}-{high}']=float(abs(actual-ref).max())
        np.testing.assert_allclose(actual,ref,rtol=0,atol=2e-6)
        for shape in ('discoidal','spherical','core_shell_structure'):
            for strict in (True,False):
                for source in ('all','historical','interpolated'):
                    a=cloud.recommend(low,high,shape,limit=5,source=source,conservative=strict)
                    b=local.rank(lib,pred,low,high,shape,limit=5,source=source,conservative=strict)
                    assert a.candidate_id.tolist()==b.candidate_id.tolist(),(low,high,shape,strict,source)
    print('PASS:144 ranking configurations and8 interval distributions match.',flush=True)
    sample=next(r for r in rows if r['formulation_id']=='F0058')
    edited={**sample,'temp_assembly_high_c':40,'chol_ratio':1}
    edited_expected=local.predict([edited],size_model='frozen_531')
    np.testing.assert_allclose(cloud.predict([edited])[edited_expected.columns],edited_expected,rtol=0,atol=1e-8)
    assert abs(cloud.predict([edited]).predicted_size_nm.iloc[0]-28.96)<.01
    inputs={k:sample.get(k) for k in cloud.fields}
    prepared=clean_recipe(inputs,cloud.numeric)
    np.testing.assert_allclose(cloud.predict([prepared]),cloud.predict([sample]),rtol=0,atol=1e-8)
    try:clean_recipe({**inputs,'temp_assembly_high_c':'abc'},cloud.numeric)
    except ValueError:pass
    else:raise AssertionError('Invalid temperature was accepted')
    from streamlit.testing.v1 import AppTest
    def check(at):
        assert not list(at.exception),[e.message for e in at.exception]
        assert not list(at.error),[e.value for e in at.error]
    at=AppTest.from_string('from rhdl_tier1.ui import render_forward\nrender_forward()',default_timeout=60).run();check(at)
    assert set(at.session_state['_rhdl_forward_draft'])==set(cloud.fields)
    next(b for b in at.button if b.label=='运行预测').click().run();check(at)
    assert next(m for m in at.metric if m.label=='预测粒径').value=='12.32 nm'
    at=AppTest.from_string('from rhdl_tier1.ui import render_inverse\nrender_inverse()',default_timeout=60).run();check(at)
    next(b for b in at.button if b.label=='生成推荐处方').click().run();check(at)
    shown=next(x.value for x in at.dataframe if '候选编号' in x.value.columns)
    expected=cloud.recommend(10,15,'discoidal',source='interpolated')
    assert shown['候选编号'].tolist()==expected.candidate_id.tolist()
    next(w for w in at.number_input if w.label=='目标最小粒径（nm）').set_value(200)
    next(w for w in at.number_input if w.label=='目标最大粒径（nm）').set_value(300)
    next(b for b in at.button if b.label=='生成推荐处方').click().run();check(at)
    assert any('本次不推荐' in x.value for x in at.info)
    result=dict(status='PASS',original_recipes_checked=len(rows),max_forward_absolute_difference=errors,
        interval_score_max_absolute_difference=gaps,ranking_configurations_checked=144,
        edited_temperature_cholesterol_checked=True,forward_and_inverse_AppTest='PASS',
        invalid_numeric_rejected=True,empty_recommendation_preserved=True,
        interpretation='portability parity and UI checks; no retraining or new validation accuracy')
    dest=root/'docs/tier1';dest.mkdir(parents=True,exist_ok=True)
    (dest/'verification.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
