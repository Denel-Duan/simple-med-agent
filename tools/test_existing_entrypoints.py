"""Verify replacement through the original data/model/page entrypoints."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def check(at):
    assert not list(at.exception),[x.message for x in at.exception]
    assert not list(at.error),[x.value for x in at.error]


def main():
    import app
    from rhdl_tier1.runtime import Tier1
    tool=Tier1()
    path=app.find_local_db_path();sheets=pd.ExcelFile(path).sheet_names
    frame=app.load_dataframe_from_path(path,app.choose_final_sheet(sheets))
    assert len(frame)==610
    assert set(frame.formulation_id)=={r['formulation_id'] for r in tool.rows}
    assert 'none' in set(frame.cargo_primary_type.dropna()),'Confirmed absence was converted to missing'
    assert frame.Size_Mean_nm.notna().sum()==563
    assert frame.phos_1_type.equals(frame.phos_primary_type)
    np.testing.assert_allclose(frame.EE_Percent,frame.EE_1_fraction*100,equal_nan=True)
    assert app._is_ml_output_column('EE_1_fraction') and app._is_ml_output_column('DL_2_fraction')
    bundle=app.load_model_bundle()
    assert bundle['backend']=='rhdl_portable_v1' and len(bundle['feature_cols'])==54
    assert set(bundle['models'])=={'Size_Mean_nm','Shape_Observed'}
    sample=next(r for r in tool.rows if r['formulation_id']=='F0058')
    result=app._catboost_predict(bundle,pd.DataFrame([sample]))
    assert abs(result['Size_Mean_nm']-12.32)<.01
    chat=app.predict_formulation_impl(recipe=sample)
    assert abs(chat['预测粒径(nm)']-result['Size_Mean_nm'])<1e-8
    assert 'error' in app.predict_formulation_impl(4.,1.,37.,30.)
    assert app.reverse_design_impl(target_size_min=200,target_size_max=300)['candidates']==[]
    assert 'error' in app.reverse_design_impl(target_ee_min=80)
    assert result['Shape_score_discoidal']==max(v for k,v in result.items() if k.startswith('Shape_score_'))
    recommend=app.run_bayesian_recommendation(bundle,{'Size_Min_nm':10.,'Size_Mean_nm':15.,'Shape_Observed':'discoidal'},None,1,5)
    assert not recommend.empty and (recommend.min_size_score==.8).all()
    empty=app.run_pareto_recommendation(bundle,{'Size_Min_nm':200.,'Size_Mean_nm':300.},None,1,5)
    assert empty.empty
    for function,button in [('render_formulation_prediction_page(None)','运行预测'),
                            ('render_formulation_design_page()','生成推荐处方')]:
        at=AppTest.from_string('import app\napp.init_session_state()\napp.'+function,default_timeout=90).run()
        check(at)
        assert not list(at.tabs),'Duplicate old/new feature tabs remain'
        assert not any('Tier' in x.value or 'Demo' in x.value for x in at.markdown)
        next(w for w in at.button if w.label==button).click().run();check(at)
    report=dict(status='PASS',data_entrypoint_unchanged=path,data_records=610,size_labels=563,
        confirmed_none_preserved=True,data_sha256=hashlib.sha256((ROOT/path).read_bytes()).hexdigest(),
        original_model_path=app.MODEL_BUNDLE_PATH,old_model_replaced=True,
        original_forward_predict_adapter='PASS',original_reverse_adapter='PASS',
        original_chat_predict_and_reverse_tools='PASS',old_toy_formula_not_used=True,
        both_original_page_functions='PASS',no_duplicate_feature_tabs=True,
        no_additional_navigation=True,model_fields=54)
    (ROOT/'docs/tier1/replacement_verification.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
