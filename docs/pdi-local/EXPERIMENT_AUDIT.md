# Fresh local PDI experiment audit

Reviewer: `/root/pdi_local_integrity`; audited HEAD `71aa3cd`; date 2026-12-17.
Review independence: same-family/provisional. Requested reasoning effort: ultra; observed model version and reasoning effort: unknown.

## Reviewer response (verbatim)

审阅完成，基于 HEAD `71aa3cd`。**总体 WARN：未发现造假、数值错配或折间泄漏；证据只支持探索性内部诊断。** 审阅为 same-family/provisional；本次实际模型版本与 reasoning effort 未暴露，记为 unknown。

独立只读核验已完成：工作表全部610条记录与 `recipes.json` 逐字段一致，其中229条有PDI；8份本地结果与报告 evidence 文件逐字节一致；复算通过1284条OOF、70份折划分及选列、60行指标、120行风险、20行汇总和5行配对差值。未编辑文件、未拟合模型。

| 项目 | 结论 | 直接证据与判断 |
|---|---|---|
| A 真值及泄漏 | **PASS** | `tools/run_pdi_local.py:19`读取资产实测PDI，`:49`–`:56`仅以其他文献训练，`:52`检查文献不交叉。`rhdl_tier1/pdi_models.py:23`–`:28`明确排除最终输出及ID；`rhdl_tier1/pdi_optimization.py:51`–`:60`只按训练输入覆盖及变异选列。独立检查全部70份manifest与既有全局折一致，训练/测试文献无交叉。工作表 `Sheet1!BN313` 的F0312=1.227保留，未删改。这里只核实到提供的工作表，未重新核实原论文测量定义。 |
| B 指标及分母 | **PASS** | `tools/run_pdi_local.py:74`–`:82`使用原始MAE、RMSE、组内R²及文献等权MAE；误推荐率分母为实际接收数，零接收时留空。没有以预测最大值等归一化。全部数值按独立公式复算通过。 |
| C 文件与主张 | **PASS** | `experiments/pdi_local/TRACKER.md:3`和`docs/pdi-local/evidence/status.json:2`均为DONE；全部8份原始结果存在并与evidence一致。`docs/pdi-local/REPORT.md:9`–`:40`表格及`paired_differences.csv:2`–`:6`与复算吻合。C04 MAE差值为−0.01188518，LocalPFN与BlendHalf均改善3/3次；其他四组LocalPFN均0/3。全局229条R²均值复算为0.1882044，与报告约.188一致。 |
| D 实际执行代码 | **PASS** | `tools/run_pdi_local.py:55`–`:68`实际调用选列、拟合和预测，并保存四种方法OOF；`:73`–`:94`计算和输出指标、风险及DONE状态；`:98`为入口。保存的70份选列均能由对应训练输入精确重建，LocalMedian和固定各半混合也逐条一致。未发现声称结果来自未调用指标的情况。 |
| E 范围与解释 | **WARN** | 只有5组、107条，重复使用seed17/42/83的开发折；最小局部训练折仅4条/3篇文献。限制已在`experiments/pdi_local/PLAN.md:15`及`docs/pdi-local/REPORT.md:5,32,44`明确说明。C04仅16条且全部≤.30，零误推荐不能证明排除高PDI；C03在.30下接收25条、误推荐2条，等同全部接收，相关说明正确。规则澄清记录在`PLAN.md:7`与`TRACKER.md:5`，最终保留全部符合输入规则的组及负结果。 |
| F 评价类型 | **PASS — real_gt** | 本轮OOF针对工作表提供的实测标签；不是模型生成参考。`docs/pdi-local/verification.json:11`–`:13`明确外部验证=false、前瞻实验=0、development_only=true。`docs/pdi-local/NEXT_STEP.md:9`–`:20`将候选与6–9批小试标为待定草案，要求实际测量，不以预测充当实测，也不声称统计充分或可靠命中率。 |

**必要修正：无新增数值或代码修正项；保留现有范围限定。** 本轮没有图，因此没有图像审查项。

**主张影响：** 可以说“局部化未带来普遍改善，C04出现值得后续验证的内部信号”；不能据此宣称低PDI保证、可靠筛选、外部泛化或局部模型已可交付。现有结论支持结束本轮算法拆组尝试，转向PDI口径核查、固定实验体系与同一SOP下的数据收集。
