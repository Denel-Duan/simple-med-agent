# 目标约束搜索 v2

本版完善实际使用约束，继续使用冻结 CatBoost+ExtraTrees 粒径模型和 CatBoost 形态模型。不更新 R²，不再删除训练数据。代码仍在草稿 PR #10，未上线。

## 已增加的能力

- 可以固定系列内可变温度、时间、配比等数值。先在线性规划中求满足所有条件的参考权重，再搜索新配方；各列单独落在历史范围内，不代表它们能在历史支持域中同时满足。
- 可以限定可用 Apo、磷脂、载荷、辅助脂质、中性脂质、表面配体和溶剂。名称与处方表一致；只限制明确提供的材料组。空列表表示该组材料不可用，材料未知不能当作未添加。胆固醇不允许时使用 `fixed.chol_ratio=0`。
- 施加条件后，某篇文献的参考权重若全部必须为零，就不再计入可行域的多文献支持。默认 min_papers=2 保持不变。
- 区分材料不符、条件超范围、约束联合不支持、数值求解失败、预测粒径不达标、形态分数不达标和局部不稳定。不会自动降低筛选门槛。
- 导出每个候选 3 个独立制备批次的待填实验表，并提供基于实测结果的评分命令。未填写数据时不计算命中率。

## 计算示例

`fixed_process_example/` 固定组装低温 **24°C**、总组装时间 **0.6 h**，限定 22A/eSM/docetaxel/acetic_acid 等可用材料，目标为 **10–15 nm、盘状**。预算内给出 **2 个**新候选，预测粒径 **11.117、11.082 nm**；请求上限为 3，没有补齐第三个。完整 54 个输入见候选 CSV。

`conflicting_process_example/` 改为低温 24°C、时间 0.8 h，在当前历史凸包内没有同时满足条件的组合，因此在模型推理前拒绝。该结论仅说明现有数据不支持这一组合，不表示实验物理上不可能。

这些仍是未实测的计算候选，`experiment_ready=false`。当前字段没有完整批量、绝对浓度、每阶段停留时间等 SOP；须实验人员补全复核，不可自动认定为可直接制备。

## 复跑

从仓库目录、Python 3.11 环境执行；依赖沿用 `../requirements.txt` 中已测试的版本。

```powershell
python -m pip install -r docs/inverse-design/requirements.txt
python -m rhdl_tier1.inverse_design --query examples/inverse-design/fixed_process_materials_v2.json --output runs/fixed_process_01
python tools/verify_inverse_constraints.py --output runs/constraints_verification.json
python tools/verify_inverse_design.py --output runs/previous_workflow_verification.json
```

新运行目录包含 `run.json`、`candidates.csv` 和 `experiment_log.csv`。目录必须不存在，避免覆盖冻结候选。

## 实验记录与评分

`experiment_log.csv` 的测量列全部为空，每个候选有三个批次。每行应代表一次独立制备，不是同一样品测三次。

| 字段 | 填写方式 |
|---|---|
| candidate_id / batch_number | 保留原计划编号，不删除失败/待测行 |
| status | pending、completed 或 preparation_failed |
| observed_size_nm | 实测粒径；pending/制备失败时留空 |
| observed_shape | 实测 discoidal/spherical/core_shell_structure，也可填盘状/球状/核壳；混合或无法确认用 mixed/uncertain |
| failure_reason | 制备失败须填原因；不能用预测值替代实测值 |
| notes | 可填仪器、操作者和其他记录 |

填写后运行：

```powershell
python -m rhdl_tier1.inverse_experiments --run runs/fixed_process_01/run.json --measurements runs/fixed_process_01/experiment_log.csv --output runs/fixed_process_01/measured_score.json
```

本轮试点约定：粒径位于原目标半开区间且形态符合，算一个批次联合命中；三个独立制备批次均命中，算处方稳定命中。制备失败计入失败。任何计划批次未完成时，最终处方命中率保持空值，同时报告已确认命中/失败和待测数量。不能把重复测量次数当作不同处方数；不同处方也未被假定为统计独立。

这项约定可在未来实验启动前讨论修改，不能看到结果后回改本轮的目标或成功规则。它不是通用行业标准。当前 `pending-experiment-score.json` 中最终命中率为空，表明没有实验数据；测试脚本中的人工 TEST 数值仅用于验证评分逻辑，未作为实验结果保存或宣称。

## 验证边界

新增检查覆盖固定值、联合无支持约束、窄范围、可用材料、拒绝原因、实验表和实测评分；原有 10 组回归检查保留。`v1-example-compatibility.json` 核对三个旧示例：无新增约束时，原处方和预测逐条相同。数值约束 LP 的容差、有限端点搜索和取整规则详见完整账本：`../../../implement-stage/constraints-v2/ASSUMPTIONS.md`。

局部检查现在向可行端点移动 2% 权重，避免违反用户固定条件。线性规划确认可行性，不保证候选能实验成功；差分进化也不保证找到全局最优。没有新的外部验证或实验成功率结论。
