# 逆向设计第一版交付报告

已完成可重跑的目标驱动搜索、保守拒绝、54 字段输入导出及工程检查。本轮未训练新模型，未更新既有 R²，也未部署到线上。

## 计算示例

| 示例 | 目标粒径 / nm | 形态 | 候选数 | 预测粒径范围 / nm |
|---|---|---|---:|---:|
| example_10_15 | [10, 15) | discoidal | 3 | 11.117–11.326 |
| example_core_shell | [12, 20) | core_shell_structure | 3 | 15.660–15.905 |
| example_lovastatin | [50, 75) | discoidal | 3 | 59.639–60.027 |

全部为新输入组合，均未实测。形态分数及局部稳定检查不表示实验成功概率。默认多文献门槛目前覆盖 3 个输入系列；这不是查询覆盖率。

## 检查和审阅

完整工程命令退出 0，10 组检查通过：

- novel_54_field_recipes_constraints_provenance_and_local_checks
- same_seed_reproducible_and_no_measured_label_or_recommendation_cache_use
- exported_recipe_fresh_inference_and_frozen_ensemble_formula
- unsupported_material_size_shape_and_infeasible_bounds_abstain_without_relaxing
- requested_numeric_bounds_are_enforced
- changing_target_changes_generated_recipes_and_reapplies_new_interval
- malformed_queries_unknown_keys_and_outcome_constraints_rejected
- half_open_interval_two_model_agreement_and_shape_threshold_logic
- json_csv_roundtrip_missing_preserved_empty_export_and_overwrite_rejected
- all_frozen_model_and_data_asset_bytes_unchanged

假设审阅第 2 轮：clean，未声明语义假设 0 项。审阅为 same-family/provisional，实际模型版本未暴露；不构成独立科学验收。第 1 轮发现的取整说明已修正。

## 交付与复跑

使用说明见 [README](README.md)；逐条记录见各 example 目录的 run.json/candidates.csv；测试证据见 [verification.json](verification.json)。草稿 PR：[#10](https://github.com/Denel-Duan/simple-med-agent/pull/10)。

## 已声明的语义及接口假设（完整账本）

# 逆向设计假设账本
<!-- ASK mode: never -->

| ID | 未确定的问题 | 采用的规则 | Class | Source |
|---|---|---|---|---|
| A-001 | 搜索参考范围 | 使用 size_oof 的 534 个 ID，排除 ref_id 111、150；保留 531 条。全部 610 条仅用于检测重复，禁止输出已知处方。 | semantic | default |
| A-002 | 新材料和新工艺能否自由组合 | 首版固定类别、整数、溶剂百分比和缺失模式；同一上下文内连续比例、温度、pH、时间通过参考输入的凸组合生成。禁止跨 basis、跨材料和跨方法拼接。 | semantic | default |
| A-003 | 数据支持门槛 | 每系列至少 3 个不同输入；默认至少 2 篇文献；显式 min_papers=1 仅用于单篇系列探索。文献计数不等于独立验证。 | semantic | default |
| A-004 | 如何判断可推荐 | 两个粒径基模型均在半开目标区间内、目标形态分数≥0.8；对权重向每个参考点移动 2% 的局部扰动重复检查。均为启发式计算门槛，无校准成功率。 | semantic | default |
| A-005 | 搜索算法及预算 | SciPy 向量化差分进化优化凸组合权重，固定 seed；初始种群每系列 24 个，默认 8 代；不存在全局最优保证。 | semantic | default |
| A-006 | 精度与新颖性 | 仅搜索中的可变字段取整：比例 6 位、温度 1 位、pH 2 位、时间 3 位小数；固定字段保留历史原始精度，fixed 数值约束按原值精确匹配。重新清洗并评估实际输出；重复检测对固定及可变字段统一按上述精度建立键，与全部历史输入及固定库比较；同系列输出归一化距离至少 0.1。 | semantic | sweep |
| A-007 | 无支持的查询 | 非法输入报错；合法但没有支持/候选通过则返回明确空结果，不自动降低门槛或补齐数量；limit 1–20。 | interface | default |
| A-008 | 用户如何调用 | Python API InverseDesigner.generate(query) 和 CLI JSON；输出新目录，禁止覆盖旧结果；导出目标、输入、模型版本、参考 IDs、搜索范围、缺失条件及风险。 | interface | default |
| A-009 | TabPFN 对新处方的使用 | 首版实际调用已有 CatBoost+ExtraTrees 和 Shape CatBoost；不使用固定 PFN 缓存给任意新处方伪造区间分数。 | semantic | default |
| A-010 | 计算验证的含义 | 验证新颖性、约束、目标依赖、可复跑、拒绝和冻结模型未变；预测命中自己的目标不记为实际命中率。既有内部 OOF 指标不作为新配方的验证。 | semantic | default |

固定输入参数的约束值必须匹配已覆盖上下文；连续变量范围只能收窄，不能扩展历史系列范围。新配方中的未知值保留为空。

| A-011 | 没有 Apo 时比例基准 | 首版仅搜索 Apo=1 的系列；不推断无 Apo 配方的归一化基准。 | semantic | default |
| A-012 | 多样性和排名 | 排名损失=归一化中心偏差+2×(1−形态分数)+0.5×基模型分歧/区间宽；同系列欧氏归一化距离≥0.1，且距任一历史/固定库输入在精度规则下不同。不是实验成功概率。 | semantic | default |
| A-013 | fixed 与 bounds | fixed 只选择历史上下文中该值已经固定的系列；可变字段用 bounds 限制输出。bounds 可宽于历史范围，但绝不扩展历史搜索域。不能精确固定可变字段时返回无支持，不擅自忽略。 | interface | default |
| A-014 | 近邻及局部检查预算 | 归一化变量距离任一系列参考输入须≥0.05；按损失排序最多对 100 个满足基本门槛的新处方做局部检查。每次检查同时记录通过数与测试总数；预算耗尽不代表不存在解。 | semantic | default |
| A-015 | 是否可直接做实验 | 输出始终标记为未实测计算候选，experiment_ready=false；列出缺失输入。数据不含完整批量、绝对浓度和逐步操作，须实验人员复核；不自动填补这些条件。 | semantic | default |
| A-016 | 数值取整对搜索域的影响 | 可变量先按既定精度取整，再限制到历史范围内可表示的小数边界；取整误差至多半个精度单位，边界修正可能达一个单位。重新推理这些实际输出。 | semantic | default |
| A-017 | 复跑环境 | 保存本次 Python 3.11.9 和推理所需依赖的实际版本；单独提供离线引擎 requirements，不改线上 Cloud 依赖文件。跨环境数值等价需重新检查。 | interface | default |


## 尚未完成的科学验证

实际实验命中率未知。本轮可支持可复跑计算示例，不能支持外部验证或实验成功率声明。下一阶段需确定实验材料、复核完整操作、冻结候选，进行前瞻实验；上线页面接入和任意新处方 TabPFN 实际推理尚未实施。无存活实现 stub。
