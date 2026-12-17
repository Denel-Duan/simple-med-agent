"""Report all bounded PDI optimization results, including unsuccessful strategies."""
import argparse
import json
from pathlib import Path
import shutil

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--optimization',type=Path,required=True)
    parser.add_argument('--tabpfn',type=Path,required=True)
    parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args();dest=args.report;dest.mkdir(parents=True,exist_ok=True)
    for name,path in [('v2',args.optimization),('tabpfn',args.tabpfn)]:
        assert json.loads((path/'run_status.json').read_text(encoding='utf-8'))['status']=='DONE'
        for p in path.iterdir():
            if p.is_file() and p.suffix in ('.json','.csv'):
                out=dest/'evidence'/name;out.mkdir(parents=True,exist_ok=True);shutil.copy2(p,out/p.name)
    # The large local PFN artifact is deliberately kept in its actual results directory.
    local_models={'optimized_selector':str((args.optimization/'pdi_optimized.joblib').resolve()),
                  'tabpfn':str((args.tabpfn/'pdi_tabpfn.joblib').resolve())}
    (dest/'local_model_paths.json').write_text(json.dumps(local_models,ensure_ascii=False,indent=2),encoding='utf-8')
    metrics=pd.concat([pd.read_csv(p/'metrics_per_seed.csv') for p in (args.optimization,args.tabpfn)],ignore_index=True)
    risk=pd.concat([pd.read_csv(p/'risk_coverage.csv') for p in (args.optimization,args.tabpfn)],ignore_index=True)
    summaries=[]
    for route,part in metrics.groupby('route'):
        summaries.append({'route':route,**{k+'_'+stat:float(getattr(part[k],stat)()) for k in (
            'MAE','RMSE','R2','paper_equal_MAE') for stat in ('mean','std')}})
    summary=pd.DataFrame(summaries)
    metrics.to_csv(dest/'metrics_per_seed.csv',index=False);summary.to_csv(dest/'metrics_summary.csv',index=False)
    risks=[]
    for (route,threshold,policy),part in risk.groupby(['route','threshold','policy']):
        risks.append({'route':route,'threshold':threshold,'policy':policy,
            'accepted_counts':' / '.join(str(x) for x in part.accepted),
            'false_counts':' / '.join(str(x) for x in part.false_low),
            'coverage_mean':float(part.coverage.mean()),'valid_repeats':int(part.false_low_rate.notna().sum()),
            'false_low_rate_mean':float(part.false_low_rate.mean()) if part.false_low_rate.notna().any() else None})
    rt=pd.DataFrame(risks);rt.to_csv(dest/'risk_summary.csv',index=False)
    v2_oof=pd.read_csv(args.optimization/'oof_predictions.csv')
    pfn_oof=pd.read_csv(args.tabpfn/'oof_predictions.csv')
    comparison=pd.concat([v2_oof[v2_oof.route=='V1Regression'],pfn_oof],ignore_index=True)
    quality=[]
    for (seed,route),part in comparison.groupby(['seed','route']):
        p=part[part.formulation_id!='F0312']
        from sklearn.metrics import mean_absolute_error,r2_score
        quality.append({'seed':int(seed),'route':route,'evaluation_records':len(p),
            'MAE':float(mean_absolute_error(p.observed_pdi,p.predicted_pdi)),
            'R2':float(r2_score(p.observed_pdi,p.predicted_pdi)),
            'training_scope':'unchanged_full_229_grouped_models',
            'diagnostic':'exclude_F0312_from_evaluation_only_not_refitted'})
    quality=pd.DataFrame(quality);quality.to_csv(dest/'quality_flag_diagnostics.csv',index=False)
    bands=[]
    for (seed,route),part in comparison.groupby(['seed','route']):
        for name,mask in [('PDI_le_0.20',part.observed_pdi<=.2),
                          ('PDI_0.20_to_0.30',(part.observed_pdi>.2)&(part.observed_pdi<=.3)),
                          ('PDI_gt_0.30',part.observed_pdi>.3)]:
            sub=part[mask]
            bands.append({'seed':int(seed),'route':route,'measured_band_diagnostic_only':name,'n':len(sub),
                          'MAE':float(mean_absolute_error(sub.observed_pdi,sub.predicted_pdi))})
    pd.DataFrame(bands).to_csv(dest/'measured_range_diagnostics.csv',index=False)
    order=['V1Regression','V1Neighbor','RobustTree','SmallSample','PaperNeighbor','OverallSelection','TabPFNFast']
    fig,axes=plt.subplots(1,2,figsize=(11,4.4),constrained_layout=True)
    for ax,key,label in zip(axes,['R2','MAE'],['R-squared','PDI absolute error (MAE)']):
        for i,route in enumerate(order):
            part=metrics[metrics.route==route]
            ax.errorbar(part[key].mean(),i,xerr=part[key].std(),fmt='o',capsize=3,
                        color='#246f9b' if route!='TabPFNFast' else '#b65b29')
            ax.scatter(part[key],np.full(len(part),i),s=12,color='#777777',alpha=.6)
        ax.set_yticks(range(len(order)),order);ax.invert_yaxis();ax.set_xlabel(label);ax.grid(axis='x',alpha=.2)
        if key=='R2':ax.axvline(0,color='#777777',lw=1)
    fig.suptitle('Exploratory development: 229 records / 74 papers; reused grouped folds\n'
                 '3 repetitions: points and mean +/- sample SD; no independent external validation',fontsize=11)
    fig.savefig(dest/'comparison.png',dpi=200);fig.savefig(dest/'comparison.pdf');plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(10,4.9))
    fig.subplots_adjust(bottom=.27,top=.79,wspace=.3,left=.08,right=.98)
    colors={'V1Regression':'#6e6e6e','RobustTree':'#246f9b','TabPFNFast':'#b65b29'}
    markers={'margin_0.00':'o','margin_0.03':'^','margin_0.05':'D'}
    for ax,threshold in zip(axes,[.2,.3]):
        small=[]
        for _,r in rt[(rt.threshold==threshold)&rt.route.isin(colors)&rt.policy.isin(markers)].iterrows():
            if pd.isna(r.false_low_rate_mean):continue
            ax.scatter(100*r.coverage_mean,100*r.false_low_rate_mean,c=colors[r.route],marker=markers[r.policy],s=45)
            if r.valid_repeats<3:small.append(f'{r.route} {r.policy}: n={r.valid_repeats}')
        if small:ax.text(.98,.98,'\n'.join(small),ha='right',va='top',transform=ax.transAxes,fontsize=6.5)
        ax.set(title=f'PDI threshold {threshold:.2f}',xlabel='Accepted fraction (%)',
               ylabel='False-low among accepted (%)',xlim=(-2,102),ylim=(-2,102));ax.grid(alpha=.2)
    handles=[Line2D([0],[0],marker='o',linestyle='none',color=c,label=r) for r,c in colors.items()]
    handles += [Line2D([0],[0],marker=m,linestyle='none',color='#555555',label=p) for p,m in markers.items()]
    fig.legend(handles=handles,loc='lower center',ncol=3,fontsize=8)
    fig.suptitle('Coverage averages all repeats; false-low averages nonempty repeats only\n'
                 'Fixed margins are heuristic, not calibrated uncertainty',fontsize=11)
    fig.savefig(dest/'risk_coverage.png',dpi=200);fig.savefig(dest/'risk_coverage.pdf');plt.close(fig)
    lines=['# PDI 第二轮优化结果', '',
        '**结论：固定规格 TabPFN-fast 提高了点预测表现，仍不能保证低 PDI 或三指标实验达标。**'
        '所有 229 条记录（含 F0312=1.227）保留；没有按误差删样本。先前看过这批数据和验证结果，'
        '本轮属于继续开发，不是新的外部验证。', '',
        '## 所有策略的完整结果', '',
        '下列是同一套三次文献分组的均值±样本SD；样本仍为229条、74篇文献，不是687个独立样本。'
        'PaperNeighbor/SmallSample/RobustTree各自内层选参；OverallSelection在全部19配置内层选参。'
        'TabPFN为19配置结果出来后追加的固定规格对照，不按其外层结果调参；两阶段的完整计划均保存。', '',
        '| 方法 | MAE ± SD | RMSE | R² ± SD | 文献等权 MAE |', '|---|---:|---:|---:|---:|']
    for route in order+['Mean','Median']:
        r=summary.set_index('route').loc[route]
        lines.append(f'| {route} | {r.MAE_mean:.4f} ± {r.MAE_std:.4f} | {r.RMSE_mean:.4f} | '
                     f'{r.R2_mean:.3f} ± {r.R2_std:.3f} | {r.paper_equal_MAE_mean:.4f} |')
    lines+=['', 'V1Regression/V1Neighbor为原始折外结果逐条复用的对照。自动总体选择器没有改善，'
            '不隐藏该结果；不能仅凭内部选择分数判断模型一定更好。', '',
            '## TabPFN 每次结果与输入类型复核', '',
            '| seed | MAE | RMSE | R² |', '|---|---:|---:|---:|']
    for r in metrics[metrics.route=='TabPFNFast'].itertuples():
        lines.append(f'| {r.seed} | {r.MAE:.4f} | {r.RMSE:.4f} | {r.R2:.3f} |')
    lines+=['', '首次v3完成后，库外输入出现TabPFN内部类型对齐提示；v3b将所有数值特征统一为float64，'
            '保留值及类别后复跑。最终采用规范版本v3b，不根据分数选择更高版本；差异核对见 verification.json。'
            '复跑后警告仍存在：示例的neutral_lipid_weighted_net_charge整列缺失，触发库内部类别对齐；'
            '调用者训练/预测dtype已相同。警告未隐藏，缺失未填0，另保存批次一致性核对。'
            '使用本机已缓存TabPFN v3.5-fast，4个估计器、CPU；未调用托管推理API。', '',
            '## 低 PDI 筛选风险', '',
            '阈值0.20/0.30是计算示例，不是统一标准。原始计数顺序seed17/42/83；'
            '覆盖率平均全部三次，误推荐率仅平均有接收的重复。少量接收下的零误推荐不等于零风险。', '',
            '| 方法 | 阈值 | 规则 | 接收数 | 误推荐数 | 平均覆盖率 | 平均误推荐率 | 有效重复 |',
            '|---|---:|---|---|---|---:|---:|---:|']
    for r in rt[(rt.route.isin(['V1Regression','TabPFNFast']))&rt.policy.isin(markers)].itertuples():
        rate='无接收' if pd.isna(r.false_low_rate_mean) else f'{100*r.false_low_rate_mean:.1f}%'
        lines.append(f'| {r.route} | {r.threshold:.2f} | {r.policy} | {r.accepted_counts} | {r.false_counts} | '
                     f'{100*r.coverage_mean:.1f}% | {rate} | {r.valid_repeats}/3 |')
    lines+=['', '## 待核查数值的影响（事后诊断）', '',
        '主结果保留F0312=1.227。为了说明该点对分数的影响，仅在评价时移除此条，模型没有重训、'
        '训练范围不变，不能把下表称为在228条上重新验证。', '',
        '| 方法 | 评价记录 | 平均 MAE | 平均 R² |', '|---|---:|---:|---:|']
    for route,p in quality.groupby('route'):
        lines.append(f'| {route} | 228 | {p.MAE.mean():.4f} | {p.R2.mean():.3f} |')
    lines+=['', '排除标记点的评价后仍有一些改善，但R²明显降低，说明主结果对该点敏感。'
        '按实测PDI区间的误差诊断另见 measured_range_diagnostics.csv；这些标签仅用于解释误差，不参与模型输入或调参。', '',
        '## 实验使用边界', '',
        'PDI点预测已有改善，但低PDI误判仍较多。没有将新的PDI模型接入线上硬筛选，也没有改现有Size/Shape冻结模型。'
        '新配方的模型预测不能当作实测真值；PDI口径仍待回查，特别是F0312的1.227。'
        '今后需在确定材料/工艺体系中补实验数据和验证，不把R²的改善转换成成功概率。', '',
        '## 产物与运行', '',
        f'19配置完整输出：`{args.optimization.resolve()}`', '',
        f'TabPFN规范版完整输出及本地模型：`{args.tabpfn.resolve()}`', '',
        '模型路径见 local_model_paths.json。TabPFN模型约数百MB，留在本机，未加入Git或云端应用。'
        '配置、原始OOF、分组、全部选参记录、环境、图表和验证均保留。', '',
        '```powershell',
        'python tools/run_pdi_optimization.py --output <新目录>',
        '# TabPFN 使用已安装的 .venv-tabular 环境及本机缓存权重',
        'python tools/run_pdi_tabpfn.py --output <新目录>',
        'python tools/predict_pdi_tabpfn.py --model <结果目录>/pdi_tabpfn.joblib --recipes examples/pdi/generated_candidates.json --output <新CSV>',
        '```', '']
    if (dest/'EXPERIMENT_AUDIT.json').exists():
        lines+=['## 实验完整性审计', '',
                '总体WARN：数值、标签、分组、文件和执行路径核查通过，但仍为复用数据的内部开发比较。'
                '没有阻塞性数值/实现问题；不构成外部验证、实验成功或可靠低PDI筛选的证明。'
                '审阅为same-family/provisional，实际模型版本和实际effort未暴露；完整意见见 '
                '[审计报告](EXPERIMENT_AUDIT.md)。', '']
    (dest/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
    print(summary.to_string(index=False))


if __name__=='__main__':main()
