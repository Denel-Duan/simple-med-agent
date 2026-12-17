"""Summarize saved computational examples without inventing measured outcomes."""
import importlib.metadata
import json
import platform
from pathlib import Path

root=Path(__file__).resolve().parents[1]
dest=root/'docs/inverse-design'
records=[]
for name in ('example_10_15','example_core_shell','example_lovastatin'):
    run=json.loads((dest/name/'run.json').read_text(encoding='utf-8'))
    records.append({'example':name,'query':run['query'],'status':run['status'],
                    'forward_evaluations':run['forward_evaluations'],
                    'candidates':[{'candidate_id':c['candidate_id'],**c['prediction'],
                                   'reference_papers':c['reference_papers'],
                                   'local_check':c['local_check'],
                                   'missing_input_fields':c['missing_input_fields']} for c in run['candidates']]})
(dest/'summary.json').write_text(json.dumps({'computational_examples':records,
    'experimental_hit_rate':None,'external_validation':False},ensure_ascii=False,indent=2),encoding='utf-8')
versions={p:importlib.metadata.version(p) for p in ('numpy','pandas','scipy','catboost','openpyxl')}
(dest/'environment.json').write_text(json.dumps({'python':platform.python_version(),
    'packages':versions},indent=2),encoding='utf-8')
(dest/'requirements.txt').write_text(''.join(f'{p}=={v}\n' for p,v in versions.items()),encoding='utf-8')
verification=json.loads((dest/'verification.json').read_text(encoding='utf-8'))
review=json.loads((root/'implement-stage/SILENT_ASSUMPTION_SWEEP.json').read_text(encoding='utf-8'))
ledger=(root/'implement-stage/ASSUMPTIONS.md').read_text(encoding='utf-8')
lines=['# 逆向设计第一版交付报告', '',
       '已完成可重跑的目标驱动搜索、保守拒绝、54 字段输入导出及工程检查。'
       '本轮未训练新模型，未更新既有 R²，也未部署到线上。', '',
       '## 计算示例', '', '| 示例 | 目标粒径 / nm | 形态 | 候选数 | 预测粒径范围 / nm |',
       '|---|---|---|---:|---:|']
for r in records:
    values=[c['predicted_size_nm'] for c in r['candidates']]
    span=f'{min(values):.3f}–{max(values):.3f}' if values else '无候选'
    q=r['query']
    lines.append(f'| {r["example"]} | [{q["low"]}, {q["high"]}) | {q["shape"]} | {len(values)} | {span} |')
lines+=['', '全部为新输入组合，均未实测。形态分数及局部稳定检查不表示实验成功概率。'
        '默认多文献门槛目前覆盖 3 个输入系列；这不是查询覆盖率。', '',
        '## 检查和审阅', '', f'完整工程命令退出 0，{len(verification["checks"])} 组检查通过：', '']
lines+=['- '+c for c in verification['checks']]
lines+=['', f'假设审阅第 2 轮：{review["verdict"]}，未声明语义假设 0 项。'
        '审阅为 same-family/provisional，实际模型版本未暴露；不构成独立科学验收。'
        '第 1 轮发现的取整说明已修正。', '',
        '## 交付与复跑', '',
        '使用说明见 [README](README.md)；逐条记录见各 example 目录的 run.json/candidates.csv；'
        '测试证据见 [verification.json](verification.json)。草稿 PR：'
        '[#10](https://github.com/Denel-Duan/simple-med-agent/pull/10)。', '',
        '## 已声明的语义及接口假设（完整账本）', '',ledger, '',
        '## 尚未完成的科学验证', '',
        '实际实验命中率未知。本轮可支持可复跑计算示例，不能支持外部验证或实验成功率声明。'
        '下一阶段需确定实验材料、复核完整操作、冻结候选，进行前瞻实验；'
        '上线页面接入和任意新处方 TabPFN 实际推理尚未实施。无存活实现 stub。', '']
(dest/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
for r in records:
    print(r['example'],r['status'],[(c['candidate_id'],round(c['predicted_size_nm'],3)) for c in r['candidates']])
