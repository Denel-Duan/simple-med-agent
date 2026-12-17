# PDI 限定体系诊断

全229条主结果未变；以下是已知Apo/主磷脂/组装方法，且PDI≥15条、文献≥5的全部5组，覆盖107条。分组由输入和标签是否报告的计数确定，不根据PDI值或预测误差选择。材料/工艺的三个相同字段不代表其他组分及SOP相同。

全局模型为已有TabPFN同一文献折的OOF；局部模型仅用该组其他文献训练。三次划分仍为开发性内部比较，不是外部验证；R²只在各组内评价，不能替代229条主结果。

| 组 | Apo / 主磷脂 / 组装方法 | 条数 / 文献 | 方法 | MAE均值 | R²均值 |
|---|---|---:|---|---:|---:|
| C01 | 22A_peptide / DMPC / thermal_cycling | 16 / 6 | GlobalPFN | 0.1018 | -0.010 |
| C01 | 22A_peptide / DMPC / thermal_cycling | 16 / 6 | LocalPFN | 0.1293 | -0.496 |
| C01 | 22A_peptide / DMPC / thermal_cycling | 16 / 6 | BlendHalf | 0.1140 | -0.217 |
| C01 | 22A_peptide / DMPC / thermal_cycling | 16 / 6 | LocalMedian | 0.1191 | -0.452 |
| C02 | apoA_I / EPC / cholate_dialysis | 25 / 13 | GlobalPFN | 0.1431 | 0.239 |
| C02 | apoA_I / EPC / cholate_dialysis | 25 / 13 | LocalPFN | 0.1945 | 0.046 |
| C02 | apoA_I / EPC / cholate_dialysis | 25 / 13 | BlendHalf | 0.1597 | 0.271 |
| C02 | apoA_I / EPC / cholate_dialysis | 25 / 13 | LocalMedian | 0.1358 | -0.075 |
| C03 | apoA_I / EPC / co_incubation | 25 / 8 | GlobalPFN | 0.0332 | 0.406 |
| C03 | apoA_I / EPC / co_incubation | 25 / 8 | LocalPFN | 0.0457 | -0.373 |
| C03 | apoA_I / EPC / co_incubation | 25 / 8 | BlendHalf | 0.0348 | 0.322 |
| C03 | apoA_I / EPC / co_incubation | 25 / 8 | LocalMedian | 0.0553 | -0.581 |
| C04 | apoA_I / SPC / co_incubation | 16 / 12 | GlobalPFN | 0.0483 | -0.201 |
| C04 | apoA_I / SPC / co_incubation | 16 / 12 | LocalPFN | 0.0364 | 0.223 |
| C04 | apoA_I / SPC / co_incubation | 16 / 12 | BlendHalf | 0.0406 | 0.078 |
| C04 | apoA_I / SPC / co_incubation | 16 / 12 | LocalMedian | 0.0443 | -0.206 |
| C05 | apoE3 / DMPC / co_incubation | 25 / 9 | GlobalPFN | 0.0466 | -0.003 |
| C05 | apoE3 / DMPC / co_incubation | 25 / 9 | LocalPFN | 0.0487 | 0.006 |
| C05 | apoE3 / DMPC / co_incubation | 25 / 9 | BlendHalf | 0.0475 | 0.013 |
| C05 | apoE3 / DMPC / co_incubation | 25 / 9 | LocalMedian | 0.0450 | -0.147 |

## 配对变化

下表以MAE比较；负的变化代表局部更小。三次重复只改变文献折，不增加独立样本数。

| 组 | 局部−全局 MAE | 局部改善次数 | 固定各半混合改善次数 |
|---|---:|---:|---:|
| C01 | 0.0275 | 0/3 | 0/3 |
| C02 | 0.0513 | 0/3 | 0/3 |
| C03 | 0.0125 | 0/3 | 1/3 |
| C04 | -0.0119 | 3/3 | 3/3 |
| C05 | 0.0021 | 0/3 | 0/3 |

所有组及失败结果保留。没有因成绩选一个组上线，没有删除1.227，未拟合或部署最终局部模型。风险原始计数见 evidence/risk.csv；原始OOF及各折训练/测试文献和选列均保存。

C04的16条实测PDI全部≤0.30，因而该阈值的零误推荐不能证明高PDI识别能力，全部接收也会零误推荐。C03全局模型在25条子组的R²约.406是子组诊断，不能替代全229条约.188；其.30阈值全部接收25条、误推荐2条，也没有胜过全部接收基线。分数较高或零误推荐本身不能证明局部体系可交付实验使用。

## 接下来

Fresh审阅完成：总体WARN，仅支持内部探索性诊断；没有新增数值或代码修正项。详见 [审阅原文](EXPERIMENT_AUDIT.md)。

该检查用于判断局部化能否支持下一步，不能提前保证R²或实验达标率。PDI原文定义/测量口径仍需核实，实际实验方案须确定材料与批量后由实验人员复核。具体试点结构见 [下一步草案](NEXT_STEP.md)。

本地完整输出：`D:\desktop\rhdl药物设计\Tier1\results\pdi_local_20261217_known`

```powershell
& 'D:\desktop\rhdl药物设计\Tier1\.venv-tabular\Scripts\python.exe' tools/run_pdi_local.py --output <新目录>
python tools/report_pdi_local.py --results <结果目录> --report <报告目录>
```
