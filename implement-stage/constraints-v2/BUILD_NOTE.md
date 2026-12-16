# 完善约束搜索实现记录

| Rung | 功能 | 验收命令 | Tier | 状态 |
|---|---|---|---|---|
| F0 | 重用既有模型/系列主干 | python tools/verify_inverse_design.py --stage space | MUST | 待运行 |
| F1 | 等式/不等式可行域及固定数值搜索 | python tools/verify_inverse_constraints.py --stage numeric | MUST | 待运行 |
| F2 | 可用材料与拒绝诊断 | python tools/verify_inverse_constraints.py --stage materials | MUST | 待运行 |
| F3 | 实验记录与实测评分 | python tools/verify_inverse_constraints.py --output docs/inverse-design/constraints-v2/verification.json | MUST | 待运行 |

## Run record

实现前已检查第一版代码、假设及 10 组验证；当前分支 clean，草稿 PR #10 未合并。

## Deferred

实际实验、校准成功概率、模型再训练、新生成网络、线上部署。

## Blockers

无。
