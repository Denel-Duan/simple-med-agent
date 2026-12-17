# rHDL 目标驱动逆向设计 v1

本页保留第一版交付规则与历史结果。当前代码已完善至 [约束搜索 v2](constraints-v2/README.md)，包括固定可变温度/时间、可用材料限制、拒绝诊断和实验记录评分；下文“首版不支持”的限制仅适用于 v1 历史版本。

本分支提供可重跑引擎和计算检查，尚未接入线上页面。输入目标粒径、形态和可选约束，运行时生成新配比和连续工艺参数，重新调用冻结正向模型；不是从固定候选库中返回记录。

## 运行

在仓库目录、Python 3.11 环境中执行（本次具体依赖版本见 `environment.json`）：

```powershell
python -m pip install -r docs/inverse-design/requirements.txt
python -m rhdl_tier1.inverse_design --query examples/inverse-design/discoidal_10_15.json --output runs/my_inverse_01
python tools/verify_inverse_design.py --output runs/verification.json
```

输出目录必须不存在。`run.json` 保存查询、全部 54 个输入、基模型预测、参考 ID、搜索范围、凸组合权重、局部检查与风险；`candidates.csv` 可供查看。没有候选时也生成带表头的空 CSV，并记录不推荐原因。`experimental_hit_rate` 始终为空。

Python API：

```python
from rhdl_tier1.inverse_design import InverseDesigner
result = InverseDesigner().generate({"low":10, "high":15, "shape":"discoidal"})
```

`shape` 支持 `discoidal`、`spherical`、`core_shell_structure`。`fixed` 选择固定上下文，例如 Apo、载荷、脂质类别和历史上固定的温度；`bounds` 收窄可变量范围，例如 `{"cargo_primary_ratio":[0.18,0.30]}`。首版不支持把系列内可变字段精确钉死为任意数值；这种 `fixed` 查询会无支持返回，不会忽略约束。未知材料和输出指标不能作为输入搜索字段。

## 新配方如何生成

参考范围为冻结 534 条 ID 中排除文献 111、150 后的 531 条。按类别、整数、溶剂比例和缺失模式分系列，只在同一上下文内搜索。Apo 固定为 1，保持原始 molar/weight basis 和 none/0/空白语义。至少三个不同输入才形成系列；不会根据目标的实测标签挑选参考点。

搜索用参考输入的凸组合，保留配比/温度/时间的联动，避免独立拼接各列极值。算法使用 [SciPy 的差分进化](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.differential_evolution.html)，固定 seed，默认每系列 24 个初始点、8 代。仅可变字段取整（比例 6 位、温度 1 位、pH 2 位、时间 3 位小数），固定字段保留历史原始精度；然后用实际输出重新推理。fixed 数值约束精确匹配历史原值；去重时则对固定及可变字段统一按上述精度建立键，与全部 610 个历史输入及固定库比较。这里的“新”表示新的输入组合，不表示新分子或专利新颖性。

目前有 24 个系列，默认 `min_papers=2` 下可用 3 个系列。这个数量不是查询覆盖率，也不是外部验证结果。显式设为 1 可以做单篇系列探索，会保留相应风险标记。

粒径使用原有 CatBoost+ExtraTrees；形态使用原有 CatBoost。首版没有使用 TabPFN 的固定分布缓存给新处方打分。两种粒径基模型均须落在目标半开区间内，形态分数须≥0.8；还要检查凸组合权重向每个参考点移动 2% 后是否仍通过。它不是对实际温度/配比均作±2%的扰动。

这些门槛是可审查的启发式：模型共享训练资料，误差可能相关；局部稳定不等于校准的不确定区间；0.8 形态分数不代表 80% 实验成功率。没有候选通过时不推荐，不自动放宽。

## 计算验证与实验验证

`verification.json` 检查可复跑、目标改变、54 字段导出、重复排除、数值范围、未知输入拒绝、两个模型门槛、局部检查及模型/数据文件未改。它还在污染实测标签、禁用旧推荐 API 后重新生成，核对结果不变。

这些检查不测量新配方的真实命中率。现有内部 OOF 指标来自反复开发过的划分和经过结果选择的子集，不能当作此引擎的新外部验证。新处方不能用自己的模型预测充当实测真值。

所有输出均 `experiment_ready=false`：尚缺具体实验批量、绝对浓度和完整操作细节；部分模型输入也未报告，已按空白保留。应先确定实验室材料与目标，再由实验人员复核和完善方案，冻结候选后做前瞻实验。可记录粒径/形态联合达标数÷实际实验候选数、按查询计算是否至少有一条达标，以及不推荐比例；命中率同时报告样本数和区间。

## 可查看文件

- `REPORT.md`：交付报告、示例摘要与完整假设账本。
- `example_10_15/`：22A、盘状、10–15 nm 的计算候选。
- `example_core_shell/`：ApoA-I/DPPC、核壳、12–20 nm 的计算候选。
- `example_lovastatin/`：洛伐他汀、盘状、50–75 nm 的计算候选。
- `summary.json`：示例结果摘要。
- `verification.json`：工程验证及拒绝案例。
- `../../implement-stage/ASSUMPTIONS.md`：全部语义和接口默认值。

继续接入网站前，应完成本分支审阅；先保留原线上推荐流程。原模型、数据及 DeepSeek 配置均未修改。
