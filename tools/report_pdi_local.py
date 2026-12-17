"""Verify and report every input-defined local PDI comparison, including failures."""
import argparse
import json
from pathlib import Path
import shutil

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error,r2_score


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--results',type=Path,required=True)
    parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args();src=args.results;dest=args.report
    assert json.loads((src/'status.json').read_text(encoding='utf-8'))['status']=='DONE'
    dest.mkdir(parents=True,exist_ok=True)
    cohorts=json.loads((src/'cohorts.json').read_text(encoding='utf-8'))
    folds=json.loads((src/'folds.json').read_text(encoding='utf-8'))
    oof=pd.read_csv(src/'oof.csv',dtype={'ref_id':str});metrics=pd.read_csv(src/'metrics.csv')
    risk=pd.read_csv(src/'risk.csv')
    assert len(cohorts)==5 and sum(c['records'] for c in cohorts)==107
    assert not oof.duplicated(['cohort_id','seed','route','formulation_id']).any()
    for fold in folds:assert set(fold['train_papers']).isdisjoint(fold['test_papers'])
    root=Path(__file__).resolve().parents[1]
    prior=pd.read_csv(root/'docs/pdi-optimization/evidence/tabpfn/oof_predictions.csv',dtype={'ref_id':str})
    raw=json.loads((root/'rhdl_tier1/assets/recipes.json').read_text(encoding='utf-8'))
    lookup={r['formulation_id']:r for r in raw}
    rows=[]
    for (cid,seed,route),part in oof.groupby(['cohort_id','seed','route']):
        cohort=next(c for c in cohorts if c['cohort_id']==cid)
        assert len(part)==cohort['records'] and set(part.formulation_id)==set(cohort['formulation_ids'])
        assert all(lookup[r.formulation_id]['PDI']==r.observed_pdi for r in part.itertuples())
        baseline=prior[(prior.seed==seed)].set_index('formulation_id')
        if route=='GlobalPFN':assert np.allclose(part.predicted_pdi,baseline.loc[part.formulation_id,'predicted_pdi'],rtol=0,atol=1e-12)
        if route=='BlendHalf':
            a=oof[(oof.cohort_id==cid)&(oof.seed==seed)&(oof.route=='GlobalPFN')].set_index('formulation_id')
            b=oof[(oof.cohort_id==cid)&(oof.seed==seed)&(oof.route=='LocalPFN')].set_index('formulation_id')
            assert np.allclose(part.predicted_pdi,.5*(a.loc[part.formulation_id,'predicted_pdi'].to_numpy()+b.loc[part.formulation_id,'predicted_pdi'].to_numpy()),rtol=0,atol=1e-12)
        record=metrics[(metrics.cohort_id==cid)&(metrics.seed==seed)&(metrics.route==route)].iloc[0]
        assert abs(record.MAE-mean_absolute_error(part.observed_pdi,part.predicted_pdi))<1e-12
        assert abs(record.R2-r2_score(part.observed_pdi,part.predicted_pdi))<1e-12
    for r in risk.itertuples():
        part=oof[(oof.cohort_id==r.cohort_id)&(oof.seed==r.seed)&(oof.route==r.route)]
        accepted=part.predicted_pdi<=r.threshold;false=accepted&(part.observed_pdi>r.threshold)
        assert accepted.sum()==r.accepted and false.sum()==r.false_low
        if accepted.any():assert abs(r.false_low_rate-false.sum()/accepted.sum())<1e-12
        else:assert pd.isna(r.false_low_rate)
    evidence=dest/'evidence';evidence.mkdir(exist_ok=True)
    for p in src.iterdir():
        if p.is_file():shutil.copy2(p,evidence/p.name)
    summary=pd.read_csv(src/'summary.csv')
    gains=[]
    for c in cohorts:
        by=summary[summary.cohort_id==c['cohort_id']].set_index('route')
        per=metrics[metrics.cohort_id==c['cohort_id']].pivot(index='seed',columns='route',values='MAE')
        gains.append({'cohort_id':c['cohort_id'],**{k:c[k] for k in ('apo_type','phos_primary_type','method_assembly','records','papers')},
            'local_vs_global_mae_delta':float(by.loc['LocalPFN','MAE_mean']-by.loc['GlobalPFN','MAE_mean']),
            'local_mae_better_repeats':int((per.LocalPFN<per.GlobalPFN).sum()),
            'blend_mae_better_repeats':int((per.BlendHalf<per.GlobalPFN).sum())})
    pd.DataFrame(gains).to_csv(dest/'paired_differences.csv',index=False)
    verification={'status':'PASS','cohorts':5,'evaluation_records':107,'main_dataset_records':229,
        'original_labels_preserved':True,'paper_disjoint':True,'all_oof_records_present':True,
        'global_oof_matches_prior':True,'metrics_and_risk_recomputed':True,
        'external_validation':False,'prospective_experiments':0,'development_only':True}
    (dest/'verification.json').write_text(json.dumps(verification,indent=2),encoding='utf-8')
    lines=['# PDI 限定体系诊断', '',
        '全229条主结果未变；以下是已知Apo/主磷脂/组装方法，且PDI≥15条、文献≥5的全部5组，'
        '覆盖107条。分组由输入和标签是否报告的计数确定，不根据PDI值或预测误差选择。'
        '材料/工艺的三个相同字段不代表其他组分及SOP相同。', '',
        '全局模型为已有TabPFN同一文献折的OOF；局部模型仅用该组其他文献训练。'
        '三次划分仍为开发性内部比较，不是外部验证；R²只在各组内评价，不能替代229条主结果。', '',
        '| 组 | Apo / 主磷脂 / 组装方法 | 条数 / 文献 | 方法 | MAE均值 | R²均值 |',
        '|---|---|---:|---|---:|---:|']
    for c in cohorts:
        for route in ('GlobalPFN','LocalPFN','BlendHalf','LocalMedian'):
            r=summary[(summary.cohort_id==c['cohort_id'])&(summary.route==route)].iloc[0]
            label=' / '.join(c[k] for k in ('apo_type','phos_primary_type','method_assembly'))
            lines.append(f'| {c["cohort_id"]} | {label} | {c["records"]} / {c["papers"]} | {route} | {r.MAE_mean:.4f} | {r.R2_mean:.3f} |')
    lines+=['', '## 配对变化', '',
        '下表以MAE比较；负的变化代表局部更小。三次重复只改变文献折，不增加独立样本数。', '',
        '| 组 | 局部−全局 MAE | 局部改善次数 | 固定各半混合改善次数 |', '|---|---:|---:|---:|']
    for g in gains:lines.append(f'| {g["cohort_id"]} | {g["local_vs_global_mae_delta"]:.4f} | {g["local_mae_better_repeats"]}/3 | {g["blend_mae_better_repeats"]}/3 |')
    lines+=['', '所有组及失败结果保留。没有因成绩选一个组上线，没有删除1.227，未拟合或部署最终局部模型。'
        '风险原始计数见 evidence/risk.csv；原始OOF及各折训练/测试文献和选列均保存。', '',
        'C04的16条实测PDI全部≤0.30，因而该阈值的零误推荐不能证明高PDI识别能力，全部接收也会零误推荐。'
        'C03全局模型在25条子组的R²约.406是子组诊断，不能替代全229条约.188；其.30阈值全部接收25条、误推荐2条，'
        '也没有胜过全部接收基线。分数较高或零误推荐本身不能证明局部体系可交付实验使用。', '',
        '## 接下来', '',
        '该检查用于判断局部化能否支持下一步，不能提前保证R²或实验达标率。'
        'PDI原文定义/测量口径仍需核实，实际实验方案须确定材料与批量后由实验人员复核。'
        '具体试点结构见 [下一步草案](NEXT_STEP.md)。', '',
        f'本地完整输出：`{src.resolve()}`', '',
        '```powershell',
        "& 'D:\\desktop\\rhdl药物设计\\Tier1\\.venv-tabular\\Scripts\\python.exe' tools/run_pdi_local.py --output <新目录>",
        'python tools/report_pdi_local.py --results <结果目录> --report <报告目录>', '```','']
    (dest/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
    print(pd.DataFrame(gains).to_string(index=False))


if __name__=='__main__':main()
