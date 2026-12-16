"""Produce tables/figures from measured-label OOF files; no new model fitting."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path,required=True)
    parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args()
    source=args.results;dest=args.report
    assert json.loads((source/'run_status.json').read_text(encoding='utf-8'))['status']=='DONE'
    dest.mkdir(parents=True,exist_ok=True)
    summary=pd.read_csv(source/'metrics_summary.csv')
    risk=pd.read_csv(source/'risk_coverage.csv')
    oof=pd.read_csv(source/'oof_predictions.csv',dtype={'ref_id':str})
    reduced=[]
    for keys,part in risk.groupby(['scope','route','pdi_threshold','policy'],sort=False):
        scope,route,threshold,policy=keys
        reduced.append({'scope':scope,'route':route,'pdi_threshold':threshold,'policy':policy,
            'accepted_per_seed':' / '.join(str(x) for x in part.accepted),
            'false_low_per_seed':' / '.join(str(x) for x in part.false_low),
            'coverage_mean':float(part.coverage.mean()),
            'false_low_rate_mean':None if part.false_low_rate.isna().all() else float(part.false_low_rate.mean()),
            'low_pdi_recall_mean':float(part.low_pdi_recall.mean()),
            'n_seeds_with_acceptance':int(part.false_low_rate.notna().sum())})
    table=pd.DataFrame(reduced)
    table.to_csv(dest/'risk_summary.csv',index=False)
    summary.to_csv(dest/'metrics_summary.csv',index=False)
    # Plot one predeclared seed only: no tripling the apparent data size.
    scope=oof[(oof.scope=='full_229')&(oof.seed==17)]
    fig,axes=plt.subplots(1,2,figsize=(9,4),constrained_layout=True)
    for ax,route in zip(axes,['Neighbor','Regression']):
        part=scope[scope.route==route]
        flag=part.formulation_id.eq('F0312')
        ax.scatter(part.loc[~flag,'observed_pdi'],part.loc[~flag,'predicted_pdi'],s=19,alpha=.7,color='#216b99')
        ax.scatter(part.loc[flag,'observed_pdi'],part.loc[flag,'predicted_pdi'],s=45,marker='x',color='#c74539',label='F0312: review flag')
        ax.plot([0,1.3],[0,1.3],color='#888888',lw=1,linestyle='--')
        ax.set(xlabel='Measured PDI',ylabel='Outer-fold predicted PDI',title=route,xlim=(0,1.3),ylim=(0,1.3))
        ax.legend(fontsize=8)
    fig.suptitle('Internal grouped OOF, seed 17; 229 records / 74 papers')
    fig.savefig(dest/'pdi_oof.png',dpi=200);fig.savefig(dest/'pdi_oof.pdf');plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(9,5.1))
    fig.subplots_adjust(left=.08,right=.98,bottom=.30,top=.78,wspace=.28)
    colors={'Neighbor':'#216b99','Regression':'#bb6339'}
    markers={'margin_0.00':'o','margin_0.03':'^','margin_0.05':'D','inner_residual90':'s'}
    for ax,threshold in zip(axes,[.2,.3]):
        small=[]
        for route in colors:
            part=table[(table.scope=='full_229')&(table.route==route)&(table.pdi_threshold==threshold)]
            for _,row in part.iterrows():
                if pd.isna(row.false_low_rate_mean):continue
                marker=markers[row.policy]
                ax.scatter(100*row.coverage_mean,100*row.false_low_rate_mean,color=colors[route],marker=marker,
                           s=45,alpha=.8)
                if row.n_seeds_with_acceptance<3:
                    small.append(f'{route} {row.policy}: n={int(row.n_seeds_with_acceptance)}')
        ax.set(xlabel='Accepted fraction (%)',ylabel='False-low rate among accepted (%)',
               title=f'PDI upper threshold = {threshold:.2f}',xlim=(-2,102),ylim=(-2,102))
        ax.grid(alpha=.2)
        if small:
            ax.text(.98,.98,'\n'.join(small),ha='right',va='top',transform=ax.transAxes,fontsize=6.5,
                    bbox={'facecolor':'white','alpha':.8,'edgecolor':'#dddddd'})
    handles=[Line2D([0],[0],marker='o',color=color,linestyle='none',label=route) for route,color in colors.items()]
    handles += [Line2D([0],[0],marker=marker,color='#555555',linestyle='none',label=policy)
                for policy,marker in markers.items()]
    fig.legend(handles=handles,loc='lower center',ncol=3,fontsize=8,bbox_to_anchor=(.5,.04))
    fig.suptitle('Coverage: mean over all 3 repetitions; false-low rate: mean over nonempty repetitions\n'
                 'n labels show fewer than 3 defined rates; not experimental success probabilities',fontsize=10)
    fig.savefig(dest/'pdi_risk_coverage.png',dpi=200);fig.savefig(dest/'pdi_risk_coverage.pdf');plt.close(fig)
    lines=['# PDI 近邻估计与独立回归对照', '',
           '这是一轮使用文献实测 PDI 标签的内部重复分组验证，不是新处方实验或独立外部验证。'
           '三个种子重复使用相同记录，不能当作 687 个独立样本。', '',
           '**结论：当前两条路线均不足以支持可靠的跨文献 PDI 预测或低 PDI 保证。**'
           '独立回归仅略好于中位数基线，近邻估计更差；暂不将 PDI 接为线上逆向推荐的硬约束。', '',
           '## 主分析：229 条、74 篇文献', '',
           '| 方法 | MAE 均值 ± SD | RMSE 均值 | R² 均值 ± SD | 文献等权 MAE |',
           '|---|---:|---:|---:|---:|']
    for _,r in summary[summary.scope=='full_229'].iterrows():
        lines.append(f'| {r.route} | {r.MAE_mean:.4f} ± {r.MAE_std:.4f} | {r.RMSE_mean:.4f} | '
                     f'{r.R2_mean:.3f} ± {r.R2_std:.3f} | {r.paper_equal_MAE_mean:.4f} |')
    lines+=['', 'Median 是训练折中位数；Nearest1 是固定单近邻；Neighbor 在内层选 k=1/3/5；'
            'Regression 在内层从 CatBoost/ExtraTrees 的四组参数中选择。所有预处理只拟合训练折，'
            '不使用最终实测 Size/Shape 或其他输出作输入。', '',
            '## 低 PDI 误推荐与覆盖率', '',
            '阈值 0.20/0.30 是预先固定的计算示例，不是行业统一界值。误推荐率=接收且实测超阈值的数目÷接收数。'
            '不接收任何样本时误推荐率为空，不记为 0%。覆盖率对全部三次取均值，误推荐率仅对有接收的重复取均值；'
            '“有效重复数”列给出该分母，不能把一次零误推荐当作三次均验证。以下计数顺序为种子 17/42/83。', '',
            '| PDI 上限 | 方法 | 规则 | 接收数/次 | 误推荐数/次 | 平均覆盖率 | 平均误推荐率 | 有效重复数 |',
            '|---|---|---|---|---|---:|---:|---:|']
    for _,r in table[(table.scope=='full_229')&table.route.isin(['Neighbor','Regression'])].iterrows():
        rate='无接收' if pd.isna(r.false_low_rate_mean) else f'{100*r.false_low_rate_mean:.1f}%'
        lines.append(f'| {r.pdi_threshold:.2f} | {r.route} | {r.policy} | {r.accepted_per_seed} | '
                     f'{r.false_low_per_seed} | {100*r.coverage_mean:.1f}% | {rate} | {r.n_seeds_with_acceptance}/3 |')
    lines+=['', 'inner_residual90 是根据内层折外正残差加的经验余量，不是经独立校准的置信上界；'
            '内层参数选择可能使余量乐观，因此必须看外层风险表现。表中所有规则均展示，不事后挑一条宣称已验证。'
            '少数规则出现零次误推荐，但接收数量极少，且有些重复完全不接收；不能据此宣称零风险或稳定可靠。', '',
            '## 预先标记值的敏感性分析', '',
            'F0312（文献 109）的 PDI=1.227 原值留在主分析。下面仅按事前质量标记去掉该条，'
            '沿用原文献折分配；没有修改 Excel，也没有按误差追加删样本。', '',
            '| 方法 | MAE | R² |', '|---|---:|---:|']
    for _,r in summary[summary.scope=='without_flagged_228'].iterrows():
        lines.append(f'| {r.route} | {r.MAE_mean:.4f} | {r.R2_mean:.3f} |')
    support_path=dest/'evidence/inverse_family_pdi_support.csv'
    if support_path.exists():
        support=pd.read_csv(support_path)
        lines+=['', '## 当前逆向搜索系列的 PDI 支持（事后诊断）', '',
                '该表只描述已测标签覆盖，没有据此重新训练或调参。Size 的多文献支持不代表 PDI 有相同支持。', '',
                '| 系列 | Size 参考文献数 | PDI 已测参考记录 | PDI 参考文献数 |',
                '|---|---:|---:|---:|']
        for r in support[support.default_multi_paper_size_family].itertuples():
            lines.append(f'| {r.family_id} | {r.size_reference_papers} | {r.pdi_labeled_reference_records} | {r.pdi_reference_papers} |')
    lines+=['', '## 交付与限制', '',
            '原始逐条预测、所有划分、选参、阈值规则、最终模型及环境文件保存在：', '',
            f'`{source.resolve()}`', '',
            '最终两条路线均在主分析 229 条上拟合，并保存为本地可信 joblib 文件。训练内推理示例不作性能证据。'
            '线上 Shape/Size、冻结资产和现有反向推荐未改变；本轮不自动用 PDI 承诺新处方三指标联合达标。', '',
            '运行：', '', '```powershell',
            'python tools/run_pdi_comparison.py --output <一个新的结果目录>',
            'python -m rhdl_tier1.pdi_models --model <结果目录>/pdi_regression.joblib --recipes <处方JSON> --output <新CSV> --pdi-max 0.2',
            '```', '',
            'PDI 的 MAE 是无量纲绝对误差，例如 0.05 表示预测 0.20、实测 0.25 这一量级的偏差。'
            '这不是百分之五误差。需要回查 F0312、进一步检验材料/工艺支持与缺失模式，并用前瞻实验验证。', '']
    if (dest/'EXPERIMENT_AUDIT.json').exists():
        lines+=['## 实验完整性审计', '',
                '两轮审阅后，真值来源、原始指标、结果存在性、代码执行、范围与评估类型 A–F 均通过。'
                '审阅为同家族 provisional，实际版本未暴露，仅确认实验完整性；不证明预测有效性。'
                '完整意见见 [审计报告](EXPERIMENT_AUDIT.md)。', '']
    (dest/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
    print(summary.to_string(index=False))


if __name__=='__main__':main()
