# 完善正向模型＋约束搜索

目标：补齐实验用户的硬约束、可用材料限制、拒绝原因与实验记录交付。保持冻结正向模型、531 条搜索参考、默认多文献及预测门槛不变。

Base commit: `20e5b3ae7ce17b0d49a9ddd09dbca29db4c63510`。

输入：现有 JSON 查询，新增可用材料列表；允许 fixed 固定系列内可变数值。输出：受约束的新候选、可行域与拒绝诊断、CSV/JSON 和待填实验记录；实验评分仅消费实测填写结果。

成功命令：`python tools/verify_inverse_constraints.py --output docs/inverse-design/constraints-v2/verification.json`，并运行原有完整回归检查另存文件。

边界：不训练/重选模型，不再删数据，不声称提高实验命中率，不编造浓度、批量或操作，不部署线上。继续草稿 PR #10。
