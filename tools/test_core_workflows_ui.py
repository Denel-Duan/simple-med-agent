"""UI regression checks for raw-input parity, persistence, stale labels and abstention."""
import json
from pathlib import Path
import sys

import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def check(at):
    assert not list(at.exception),[x.message for x in at.exception]


def button(at,label):
    return next(w for w in at.button if w.label==label)


def main():
    from rhdl_tier1.runtime import Tier1, clean_recipe
    from rhdl_tier1.workflow_ui import signature
    tool=Tier1()
    at=AppTest.from_string('from rhdl_tier1.ui import render_forward\nrender_forward()',default_timeout=90).run();check(at)
    assert set(at.session_state['_rhdl_forward_draft'])==set(tool.fields)
    reference=next(r for r in tool.rows if r['formulation_id']=='F0058')
    draft=at.session_state['_rhdl_forward_draft']
    assert all(draft[k]==reference[k] for k in tool.fields)
    button(at,'运行预测').click().run();check(at)
    assert next(m for m in at.metric if m.label=='预测粒径').value=='12.32 nm'
    assert next(m for m in at.metric if m.label=='预测形态').value=='盘状'
    original=at.session_state['_rhdl_forward_result']['signature']
    at.number_input(key='tier1-F0058-temp_assembly_high_c').set_value(40.).run();check(at)
    assert any('上次计算结果' in x.value for x in at.warning)
    assert at.session_state['_rhdl_forward_result']['signature']==original
    at.number_input(key='tier1-F0058-chol_ratio').set_value(1.).run();check(at)
    button(at,'运行预测').click().run();check(at)
    assert next(m for m in at.metric if m.label=='预测粒径').value=='28.96 nm'
    assert not list(at.warning)
    # A removed component sets structural zeros; unknown never means absence.
    at.selectbox(key='tier1-F0058-phos_secondary_type').set_value('none').run();check(at)
    draft=at.session_state['_rhdl_forward_draft']
    assert draft['phos_secondary_ratio']==0 and draft['phos_count']==1
    at.selectbox(key='tier1-F0058-phos_secondary_type').select_index(0).run();check(at)
    draft=at.session_state['_rhdl_forward_draft']
    assert draft['phos_secondary_ratio'] is None and draft['phos_count'] is None
    # Material removal and re-addition must not recover a stale amount.
    at.selectbox(key='tier1-F0058-phos_secondary_type').set_value('POPS_Na').run();check(at)
    assert at.session_state['_rhdl_forward_draft']['phos_secondary_ratio'] is None
    at.selectbox(key='tier1-F0058-apo_type').set_value('none').run();check(at)
    assert at.session_state['_rhdl_forward_draft']['apo_ratio']==0
    at.selectbox(key='tier1-F0058-apo_type').select_index(0).run();check(at)
    assert at.session_state['_rhdl_forward_draft']['apo_ratio'] is None
    at.selectbox(key='tier1-F0058-apo_type').set_value('22A_peptide').run();check(at)
    assert at.session_state['_rhdl_forward_draft']['apo_ratio']==1
    at.selectbox(key='tier1-F0058-solvent_primary_type').set_value('none').run();check(at)
    draft=at.session_state['_rhdl_forward_draft']
    assert draft['solvent_primary_pct']==0 and draft['solvent_count']==0
    at.selectbox(key='tier1-F0058-solvent_primary_type').select_index(0).run();check(at)
    draft=at.session_state['_rhdl_forward_draft']
    assert draft['solvent_primary_pct'] is None and draft['solvent_count'] is None
    at.selectbox(key='tier1-template').set_value('F0001').run();check(at)
    other=next(r for r in tool.rows if r['formulation_id']=='F0001')
    assert all(at.session_state['_rhdl_forward_draft'][k]==other[k] for k in tool.fields)
    assert any('上次计算结果' in x.value for x in at.warning)
    weighted=None
    for row in tool.rows:
        if not any(row.get(k)=='weight' for k in ('cargo_primary_ratio_basis','helper_lipid_primary_ratio_basis')):continue
        try:expected_weighted=clean_recipe({k:row.get(k) for k in tool.fields},tool.numeric)
        except ValueError:continue
        weighted=row;break
    assert weighted is not None
    at.selectbox(key='tier1-template').set_value(weighted['formulation_id']).run();check(at)
    actual_weighted=clean_recipe(at.session_state['_rhdl_forward_draft'],tool.numeric)
    assert actual_weighted==expected_weighted,'Mass/molar basis or template quantities changed'

    inverse=AppTest.from_string('from rhdl_tier1.ui import render_inverse\nrender_inverse()',default_timeout=90).run();check(inverse)
    button(inverse,'生成推荐处方').click().run();check(inverse)
    expected=tool.recommend(10,15,'discoidal',source='interpolated')
    stored=inverse.session_state['_rhdl_inverse_result']
    assert stored['result'].candidate_id.tolist()==expected.candidate_id.tolist()
    shown=next(w.value for w in inverse.dataframe if '候选编号' in w.value.columns)
    assert shown['候选编号'].tolist()==expected.candidate_id.tolist()
    if len(expected)>1:
        inverse.selectbox(key='tier1-candidate-details').set_value(expected.candidate_id.iloc[1]).run();check(inverse)
        assert inverse.session_state['_rhdl_inverse_result']['result'].candidate_id.tolist()==expected.candidate_id.tolist()
    inverse.number_input(key='tier1-low').set_value(11.).run();check(inverse)
    assert any('上次筛选结果' in x.value for x in inverse.warning)
    assert inverse.session_state['_rhdl_inverse_result']['target']['low']==10.
    button(inverse,'生成推荐处方').click().run();check(inverse)
    assert not list(inverse.warning)
    inverse.number_input(key='tier1-low').set_value(200.).run();check(inverse)
    assert button(inverse,'生成推荐处方').disabled
    inverse.number_input(key='tier1-high').set_value(300.).run();check(inverse)
    button(inverse,'生成推荐处方').click().run();check(inverse)
    assert any('本次不推荐' in x.value for x in inverse.info)
    assert inverse.session_state['_rhdl_inverse_result']['result'].empty
    assert not list(inverse.get('download_button'))

    # Exercise the real navigation and Streamlit widget cleanup across pages.
    app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=90)
    app.session_state['route']='workspace';app.session_state['onboarding_completed']=True
    app.run();check(app)
    button(app,'处方性质预测').click().run();check(app)
    assert app.button(key='right_summary_btn').label=='创建此页摘要'
    assert not any(x.label=='需要帮助？打开智能体助手' for x in app.expander)
    app.number_input(key='tier1-F0058-temp_assembly_high_c').set_value(39.).run();check(app)
    button(app,'运行预测').click().run();check(app)
    saved_size=next(m.value for m in app.metric if m.label=='预测粒径')
    button(app,'目标处方推荐').click().run();check(app)
    assert app.button(key='right_summary_btn').label=='创建此页摘要'
    chat_snapshot=[{'role':'user','content':'界面状态保留测试'},
                   {'role':'assistant','content':'仅用于验证历史消息在切页后保留，不调用模型。'}]
    app.session_state['messages']=chat_snapshot
    button(app,'生成推荐处方').click().run();check(app)
    button(app,'处方性质预测').click().run();check(app)
    assert app.number_input(key='tier1-F0058-temp_assembly_high_c').value==39.
    assert next(m.value for m in app.metric if m.label=='预测粒径')==saved_size
    assert app.session_state['messages']==chat_snapshot
    report=dict(status='PASS',fields_preserved=54,F0058_default_input_exact_parity=True,
        F0058_size_nm=12.32,edited_40C_chol1_size_nm=28.96,
        none_zero_unknown_semantics=True,re_added_material_ratio_remains_unknown=True,
        Apo_and_solvent_absence_unknown_handled=True,
        forward_and_reverse_persistent_results=True,edited_inputs_mark_previous_result=True,
        inverse_ids_match_unchanged_runtime=True,candidate_selection_keeps_results=True,
        invalid_interval_cannot_run=True,empty_target_abstains_without_old_download=True,
        actual_navigation_and_draft_persistence=True,persistent_original_right_chat=True,
        chat_history_preserved_on_navigation=True,
        model_and_threshold_changes=False)
    report['weighted_template_fields_preserved']=weighted['formulation_id']
    dest=ROOT/'docs/panel-integration';dest.mkdir(parents=True,exist_ok=True)
    (dest/'workflow_verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report),flush=True)


if __name__=='__main__':main()
