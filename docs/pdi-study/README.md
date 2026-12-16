# PDI 两条路线研究产物

本目录保存两条已运行的探索性模型、逐条折外预测、全部分组/选参证据和图表。结果尚不支持可靠跨文献 PDI 预测，未接入线上推荐。

- [结果报告](REPORT.md)：229 条、74 篇文献，3 次文献分组验证及 228 条质量标记敏感性分析。
- [实验完整性审计](EXPERIMENT_AUDIT.md)：三项披露/配置修正后，A–F 均通过；同家族 provisional 审阅，不代表预测有效性或实验验收。
- `models/pdi_neighbor.joblib`：最终 k=5 近邻估计。
- `models/pdi_regression.joblib`：最终 CatBoost 独立回归。
- `evidence/`：完整 OOF、内外层分组、每次选参、指标与风险计数、环境和验证。
- `evidence/inverse_family_pdi_support.csv`：事后描述当前逆向系列的 PDI 标签覆盖，未用于调参或选择样本。
- `generated_candidate_neighbor.csv`、`generated_candidate_regression.csv`：两个已有库外计算候选的推理示例，未实测。
- `pdi_oof.png/pdf`、`pdi_risk_coverage.png/pdf`：内部验证图，不能作为实验成功率。

## 本地复跑

在仓库根目录、Python 3.11 下执行：

```powershell
python -m pip install -r docs/pdi-study/evidence/requirements.txt
python tools/run_pdi_comparison.py --output runs/pdi_01
python tools/verify_pdi_results.py --results runs/pdi_01
python tools/report_pdi_comparison.py --results runs/pdi_01 --report runs/pdi_01_report
```

结果目录必须是新目录，防止覆盖。输出含两条最终模型及全部验证证据；最终拟合的训练内预测不用于性能评价。

使用本次保存的模型预测处方（仅加载本仓库生成的可信 joblib）：

```powershell
python -m rhdl_tier1.pdi_models --model docs/pdi-study/models/pdi_neighbor.joblib --recipes examples/pdi/generated_candidates.json --output runs/pdi_neighbor.csv --pdi-max 0.2
python -m rhdl_tier1.pdi_models --model docs/pdi-study/models/pdi_regression.joblib --recipes examples/pdi/generated_candidates.json --output runs/pdi_regression.csv --pdi-max 0.2
```

`predicted_pdi` 为点估计，`empirical_screening_upper` 为点估计加内层正残差经验余量，**不是独立校准的置信上限**。`passes_empirical_screen` 仅表示是否通过该计算规则，不表示实际满足 PDI 要求。候选示例的两条路线均未通过上限 0.20 的经验保守筛选。

近邻不按未知新处方的最终实测 Size 过滤，因此是论文近邻思路的无输出泄漏改编，并非完整复刻论文。所有最终实测 Size/Shape/PDI/EE/DL/Zeta 与 ID 均从输入剔除；记录中原有预包裹 cargo 性质描述符按此前确认保留。

原表空白和缺失 PDI 标签不填零。模型内部预处理：部分缺失数值用训练折中位数填补；整列训练数据缺失时以 0 编码并保留缺失指示（最终近邻模型有 8 列），这是计算编码，不能解释为已知不存在或实验实际为 0。风险图中覆盖率对三次全部取均值，误推荐率只对有接收的重复取均值；图表均标记有效重复次数。

下一步应优先核查 PDI 的跨文献可比性和缺失制备细节、回查 F0312 的定义/录入，并围绕确定的实验体系积累新实测数据。当前保留两种方法作为研究对照，不自动替换原有模型，也不删更多高误差数据。
