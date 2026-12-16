# PDI 第二轮优化交付

[完整报告](REPORT.md)保存全部策略、每次分组结果和误推荐计数，包含没有改善的方案。229条记录全部保留。当前最佳计算对照TabPFN-fast平均R²=.188、MAE=.0794；因同一批开发验证被重复使用，不能当作新的外部性能。

## 文件

- `metrics_summary.csv`、`metrics_per_seed.csv`：均值/SD和每次原始指标。
- `evidence/v2/`：19配置的逐条折外预测、内层选参/原始预测、选列/文献划分、模型参数及验证。
- `evidence/tabpfn/`：固定规格TabPFN的逐条折外预测、分组、训练折选列、环境、v3/v3b差异及dtype提示说明。
- `comparison.png/pdf`、`risk_coverage.png/pdf`：完整结果图。
- `local_model_paths.json`：实际本地模型路径。TabPFN约335MB，未添加到Git或在线服务。
- [审计报告](EXPERIMENT_AUDIT.md)：总体WARN来自复用内部开发验证；未发现阻塞性数值/实现问题。审阅为同家族provisional，不代表科学效果验收。

## 复跑

19配置使用先前的Python3.11研究环境；其依赖沿用 `../pdi-study/evidence/requirements.txt`：

```powershell
python tools/run_pdi_optimization.py --output runs/pdi_v2_01
python tools/verify_pdi_optimization.py --results runs/pdi_v2_01
```

TabPFN使用已安装的本地Python3.14环境及已缓存的授权权重（没有通过托管API发送数据）：

```powershell
& 'D:\desktop\rhdl药物设计\Tier1\.venv-tabular\Scripts\python.exe' tools/run_pdi_tabpfn.py --output runs/pdi_pfn_01
& 'D:\desktop\rhdl药物设计\Tier1\.venv-tabular\Scripts\python.exe' tools/predict_pdi_tabpfn.py --model 'D:\desktop\rhdl药物设计\Tier1\results\pdi_tabpfn_20261217_v3b\pdi_tabpfn.joblib' --recipes examples/pdi/generated_candidates.json --output runs/pdi_prediction.csv
```

所有运行目录/预测文件须不存在，避免覆盖。读取joblib只限于本项目生成的可信文件。新处方推理只有点估计，没有校准置信上界；输入保持与此前54字段相同，所有最终实测输出和ID都被剔除。数据类型提示已记录：调用者dtype相同，提示来自TabPFN对整列缺失查询做内部类别对齐，缺失未填0，混合参考批次核对预测一致。

现阶段不能保证PDI≤指定阈值，尚未接入线上逆向推荐硬约束。模型输出不是实测值，仍需回查PDI测量口径并做前瞻实验。
