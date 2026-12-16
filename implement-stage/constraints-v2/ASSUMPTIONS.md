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
| B-010 | 是否可以直接实验 | 输出 experiment_ready=false，附带待填记录和缺失字段，不自动补全 SOP；材料清单符合也不意味着制备成功。 | semantic | user |
