# PDI 实验记录

状态：DONE（计算实验；新处方实测为 0）。

- 主分析：229 条、74 篇文献、外层 5 折×3 种子；每折内层 3 折选参。
- 对照：Median、Nearest1、Neighbor、Regression；主分析与标记值敏感性分析均已完成。
- 本地完整输出：`D:/desktop/rhdl药物设计/Tier1/results/pdi_routes_20261217_v1`。
- 结果：两条路线当前均不支持可靠的跨文献 PDI 预测；不作为线上逆向推荐硬门槛。
- 规则：未修改原始 Excel，未沿用 Size 的删行，没有按 OOF 误差追加删样本。
- 配置范围在训练前写定，未因外层结果追加搜索；最终独立回归在全量 229 条上选中 CatBoost（深度 5，350 轮），最终近邻选中 k=5。
- 自动复核：逐条真值、原始指标、风险计数及全部划分独立重算，保存 `independent_recompute.json`。
- 产物：最终模型、逐条 OOF、完整参数/划分、阈值规则、PNG/PDF 图、复跑代码及环境。
- 结果仅为内部验证。正残差余量只是经验规则，不是独立校准或正式覆盖率保证。
- 事后输入系列覆盖诊断：默认三个多文献 Size 系列中，F0012 有 2 条 PDI 来自同一篇文献，另外两系列的参考输入没有 PDI；该诊断没有改变任何模型或参数。

## 审计路由

按 experiment-audit 使用 fresh native reviewer；用户无 reviewer 覆盖，项目无 `.aris/reviewer.json`，ARIS_REPO 未设置，工具目录及技能目录无 `reviewer_route.py`。原生新上下文、ultra；遵守宿主模型继承约束，不虚构具体版本。记录 same-family/provisional，不能描述为独立跨模型或科学验收。

## 审计修正记录

第一轮 WARN 的三项修正均不改变已保存模型或 OOF 数字：澄清全缺失数值输入列的零编码（不是目标标签填零）；图表明确误推荐率只对有接收的重复取均值并展示有效重复数；接通 inner_folds/residual_quantile 配置，值保持原实验的 3/.9。自动复核新增编码和配置传递检查并通过；原始执行源快照未覆盖，保留审计前的真实运行代码。

最终审计：同一 fresh 审阅者二轮核查 A–F 均 PASS（仅实验完整性），剩余必改项 0。same-family/provisional、实际版本 unknown；不证明模型有效。报告已保存 `docs/pdi-study/EXPERIMENT_AUDIT.md/json`，原始第一轮意见另存。未重新拟合或修改原始 OOF 数字。
