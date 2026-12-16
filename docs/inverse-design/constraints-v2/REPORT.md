# 约束搜索 v2 交付报告

已完成固定数值条件、可用材料过滤、拒绝诊断，以及待填实验表和实测评分。沿用冻结正向模型及 531 条参考记录；本轮没有新的 R² 或实际实验命中率。

## 计算示例与证据

固定 22A/eSM/docetaxel 可用材料、组装低温 24°C、总组装时间 0.6 h，目标 10–15 nm、盘状：生成 2 个新候选，预测粒径为 11.117 和 11.082 nm。每个候选保存全部 54 项输入，仍为 experiment_ready=false。完整批量、浓度和操作需实验人员复核。

改成 24°C/0.8 h 后，在历史支持域中不能同时满足条件；模型推理前返回不推荐，正向评估 0 次。这不表示物理上不可能。

- 新增约束、边界和交付检查：18 组通过，见 [verification.json](verification.json)。
- 原有完整回归：10 组通过，见 [v1-regression.json](v1-regression.json)。
- 三个旧示例：处方与预测逐条一致，见 [兼容性记录](v1-example-compatibility.json)。
- 待填实验表：6 行、全部 pending；评分 CLI 输出 complete=false、最终命中率 null，见 [待测评分](pending-experiment-score.json)。
- 测试脚本的人工 TEST 测量值只用于验证评分逻辑，不是实验结果。
- 无存活 stub。两个 CLI 示例及评分 CLI 均退出 0；模型、数据、Cloud 依赖和既有页面未改。

## 审阅与适用边界

fresh 假设审阅两轮均为 clean，未声明语义假设 0 项、过时行 0 项。审阅为 same-family/provisional，实际模型版本未暴露；仅审阅假设一致性，不是科学有效性或跨模型验收。实际实验、成功概率校准、新模型训练和线上部署均未实施。

代码在 [草稿 PR #10](https://github.com/Denel-Duan/simple-med-agent/pull/10)。复跑、字段含义和实验评分方法见 [使用说明](README.md)；可直接查看 [完整候选 CSV](fixed_process_example/candidates.csv) 与 [待填实验表](fixed_process_example/experiment_log.csv)。

## 本轮完整语义及接口假设

# 约束搜索 v2 假设账本
<!-- ASK mode: never -->

继承第一版账本；下列规则覆盖对应的 v1 行，不回写历史结果。

| ID | 未确定的问题 | 采用的规则 | Class | Source |
|---|---|---|---|---|
| B-001 | 怎样固定系列内可变数值 | 在历史参考权重上建立和为 1、非负、fixed 等式和 bounds 不等式；先用 HiGHS 线性规划查可行性，再搜索可行权重的凸组合。不突破原历史凸包。覆盖 A-013。 | semantic | default |
| B-002 | 有限搜索如何覆盖可行域 | 无新增可变约束时保持原单位权重端点；有约束时求每个参考权重的最小/最大端点及 12 个固定种子的方向极值，去重形成搜索端点；可能漏掉其他极点，不保证全域最优。LP 数值失败不能当作已证实无解。 | semantic | default |
| B-003 | fixed 精度和取整 | 用户指定的可变 fixed 数值按用户原值精确输出，其余可变值按原精度量化至历史范围与用户 bounds 的交集；固定后重新推理。无法表示的量化范围返回拒绝。覆盖 A-006/A-016 中可变字段一律取整的部分。 | semantic | default |
| B-004 | 局部检查是否改变固定条件 | 向当前可行搜索端点移动 2% 权重，而不是向违反新约束的原始端点移动；每条扰动重新验证全部硬约束及原预测门槛。覆盖 A-004。仍不是误差区间或成功概率。 | semantic | default |
| B-005 | available_materials 含义 | 仅对用户明确提供的 phos/apo/cargo/helper_lipid/neutral_lipid/surface_ligand/solvent 组使用封闭可用名称清单；空列表仅允许明确不存在，未知类别不能视作不存在。未提供的组不限。胆固醇是否允许通过 fixed.chol_ratio 或 bounds 指定。 | interface | default |
| B-006 | 参考材料或约束不支持时 | 保留每个系列的筛选/LP拒绝原因以及候选预测门槛失败计数。数值无解只表示历史支持域无解，不表示物理上不可能。失败原因计数可重叠；旧顶层 status/abstention_reason 保留。 | interface | default |
| B-007 | 原结果和复跑 | v2 使用独立 schema_version，历史示例/证据不覆盖。无新约束的查询须在原 seed 下保持候选与预测一致；新诊断/查询字段不要求 JSON 字节相同。 | semantic | default |
| B-008 | 实验记录如何定义成功 | 每候选预设 3 个独立制备批次，size 和 shape 同时达标算批次命中；3 批全部达标算处方稳定命中。制备失败算失败；待测不冒充失败或成功，全部记录完成前不报最终命中率。这是项目试点规则，不是通用行业标准。 | semantic | default |
| B-009 | 实测来源与统计单位 | 评分只读取实验人员填写的 observed_size_nm、observed_shape 和状态，不读 prediction 作真值；重复测量不增加独立处方数。保存原查询目标，禁止用实验结果回改验收目标。 | semantic | default |
| B-010 | 是否可以直接实验 | 沿用 v1 默认值 experiment_ready=false，附带待填记录和缺失字段，不自动补全 SOP；材料清单符合也不意味着制备成功。 | semantic | default |
| B-011 | LP 数值容差 | LP 可行性容差 1e-9；归一化等式/不等式残差须≤2e-8，端点去重 atol=1e-8。固定值实际输出仍须精确满足用户请求；求解器失败单独报告。F1 实现时补记此数值默认值。 | semantic | default |
| B-012 | 固定条件后文献支持是否仍有效 | 只统计在可行权重端点中能取得>1e-8 权重的参考点所属文献，作为可行域文献支持；约束将某篇文献全部权重强制归零后，不再计入 min_papers。记录系列原始文献及可行文献，不将其当成外部验证。 | semantic | default |
| B-013 | 受约束搜索的小预算初始化 | 原版窄 cargo 范围的回归检查出现初始搜索漏掉边界。受约束系列优先把可行端点放入既定大小的初始种群，其余仍用固定 seed；端点数超过 population 时按记录顺序截取。无新数值约束的初始种群不变。 | semantic | default |
| B-014 | 实验表输入规则 | 每候选 3 行，批次编号 1–3；状态 pending/completed/preparation_failed。完整记录必须与计划逐行对应；已完成须填有限非负粒径及合法形态（支持中文、英文、mixed/uncertain），制备失败须填原因，pending 不得夹带实测数据。未知/混合形态不算命中；不删除失败或待测行。 | interface | default |
