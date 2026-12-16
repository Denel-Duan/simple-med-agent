# 完善约束搜索实现记录

| Rung | 功能 | 验收命令 | Tier | 状态 |
|---|---|---|---|---|
| F0 | 重用既有模型/系列主干 | python tools/verify_inverse_design.py --stage space | MUST | 通过 |
| F1 | 等式/不等式可行域及固定数值搜索 | python tools/verify_inverse_constraints.py --stage numeric | MUST | 通过 |
| F2 | 可用材料与拒绝诊断 | python tools/verify_inverse_constraints.py --stage materials | MUST | 通过 |
| F3 | 实验记录与实测评分 | python tools/verify_inverse_constraints.py --output docs/inverse-design/constraints-v2/verification.json | MUST | 通过 |

## Run record

实现前已检查第一版代码、假设及 10 组验证；当前分支 clean，草稿 PR #10 未合并。

- F0 退出 0：531 条参考、24 个系列、3 个默认多文献系列。
- F1 退出 0：精确固定 24°C/0.6 h、联合无支持条件预先拒绝、窄区间可行解生成，以及条件导致文献退出后的支持检查。
- F2 退出 0：材料清单、材料身份未知、模型门槛失败解释等检查通过。
- 首次旧回归的窄 cargo 区间检查失败：受约束初始种群漏掉边界可行点；按 B-013 改为在原预算内优先种入端点，随后原有 10 组检查全部通过。未放宽目标或阈值。
- F3 评分测试第一次因 pandas 3 的 TEST 列混用浮点与空字符串而失败，修正测试列为 object 后通过；未更改实测评分语义。
- 两个实际 CLI 示例退出 0：固定条件给出 2 个计算候选；冲突条件拒绝、正向评估 0 次。评分 CLI 对待填表输出 complete=false、命中率 null。
- `tools/report_inverse_constraints.py` 退出 0：三个 v1 示例的处方和预测逐条一致；新增 schema 与诊断字段不作字节一致要求。
- 现有模型、数据资产、Cloud 依赖和应用页面均未修改。无存活 stub。实际实验数据尚无，不能声明模型效果提高。
- 最后逐边界核对发现 F0381/F0384 的三个比例下界被重复 ceil，从 0.254238 抬到 0.254239；改为只量化一次并补充这三个真实边界检查。无新数值约束时也保留 v1 原始权重归一化路径。
- 最终验证：新增 18 组检查、原有 10 组完整回归、三个已保存示例的处方/预测一致性全部退出 0。未以计算预测代替实测真值。
- fresh 假设审阅两轮均返回 clean，未声明假设和过时行均为 0；原始结果已保存。same-family/provisional、实际模型版本 unknown，不构成科学有效性或跨模型验收。

## Review routing

继续 research-implement-feature 的 fresh native reviewer 路线；无用户路由覆盖、项目无 `.aris/reviewer.json`，`reviewer_route.py` 辅助脚本此前已确认缺失。宿主要求模型继承，使用新上下文和 xhigh，不虚构实际版本身份。结果按 same-family/provisional 记录，仅检查假设一致性，不作独立科学验收。

## Deferred

实际实验、校准成功概率、模型再训练、新生成网络、线上部署。

## Blockers

无。
