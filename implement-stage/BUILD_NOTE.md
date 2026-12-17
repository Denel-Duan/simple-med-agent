# 逆向设计实现记录

| Rung | 功能 | 验收命令 | Tier | 状态 |
|---|---|---|---|---|
| F0 | CLI → 真实模型 → 输入/预测 JSON | python -m rhdl_tier1.inverse_design --smoke --output docs/inverse-design/smoke | MUST | 通过 |
| F1 | 531 条输入参考系列和范围 | python tools/verify_inverse_design.py --stage space | MUST | 通过 |
| F2 | 目标驱动的新配方搜索 | python tools/verify_inverse_design.py --stage search | MUST | 通过 |
| F3 | 保守筛选、扰动、新颖性和导出 | python tools/verify_inverse_design.py --output docs/inverse-design/verification.json | MUST | 通过 |

## Run record

已只读检查现有运行时、冻结范围和输入系列；未改模型/数据/页面。

- F0 命令退出 0，生成 `docs/inverse-design/smoke/smoke.json`；F0058 粒径 12.317536328523857 nm，与现有正向运行时一致。
- F1 命令退出 0，531 条参考记录、24 个系列、3 个多文献系列；没有原始记录因清洗失败被剔除。排除无 Apo 系列是已声明的首版搜索范围限制。
- F2 命令退出 0，实际目标驱动搜索生成库外配方；F0/F1 路径保留。
- F3 完整命令退出 0，10 组工程检查通过；重复运行、标签污染/禁用旧缓存路径、改变目标、拒绝、导出及冻结字节检查均有实证。
- 三个 CLI 示例均退出 0，分别生成 3 个计算候选；各有 JSON/CSV。`tools/report_inverse_design.py` 退出 0，保存实际环境与摘要。
- 无存活 stub。F0 仅为明确标注的正向 smoke 命令，不伪装成逆向结果。
- 科学边界：本轮没有新增训练、没有新外部验证、没有实测命中率；未接入线上页面。现有 `experiment_ready=false` 并非部署错误，而是尚无完整实验操作与验证的事实。
- 已合并最新上游 main `944f809` 的导航修复；相对该 main，本分支不修改已有页面、DeepSeek 或冻结推理/资产文件。草稿 PR #10 用于审阅，不会部署到主分支。
- 假设审阅第 1 轮：0 项未声明假设，1 项过时说明（A-006 取整范围），已按原始代码/输出修正账本与 README；无模型/搜索实现或示例数值变更。第 2 轮返回 clean，0 项未声明和 0 项过时说明。原始 JSON 已保存；same-family/provisional，仅审阅假设一致性，不是科学效果验收。

## Review routing

Invocation 无覆盖；项目无 `.aris/reviewer.json`，ARIS_REPO 未设置，本地 tools 及全局技能目录均未找到 `reviewer_route.py`。解析辅助脚本不可用，记录这一限制；可用默认传输为原生 fresh Codex reviewer，使用新上下文与 xhigh。遵守宿主模型继承约束，不声称观测到某个具体模型版本。评阅按 same-family / provisional 记录，不能视为跨模型或独立实验验收。

## Deferred

新处方实际 TabPFN 推理、独立逆向网络、网站集成、前瞻实验及实验命中率；当前阶段先验证引擎。

## Blockers

GitHub HTTPS 暂时连接失败；不影响本地实现与计算检查。
