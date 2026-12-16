# 逆向设计实现记录

| Rung | 功能 | 验收命令 | Tier | 状态 |
|---|---|---|---|---|
| F0 | CLI → 真实模型 → 输入/预测 JSON | python -m rhdl_tier1.inverse_design --smoke --output docs/inverse-design/smoke | MUST | 待运行 |
| F1 | 531 条输入参考系列和范围 | python tools/verify_inverse_design.py --stage space | MUST | 待运行 |
| F2 | 目标驱动的新配方搜索 | python tools/verify_inverse_design.py --stage search | MUST | 待运行 |
| F3 | 保守筛选、扰动、新颖性和导出 | python tools/verify_inverse_design.py --output docs/inverse-design/verification.json | MUST | 待运行 |

## Run record

已只读检查现有运行时、冻结范围和输入系列；未改模型/数据/页面。

## Deferred

新处方实际 TabPFN 推理、独立逆向网络、网站集成、前瞻实验及实验命中率；当前阶段先验证引擎。

## Blockers

GitHub HTTPS 暂时连接失败；不影响本地实现与计算检查。
