---
name: six-hats-council
description: Runs a named six-hats council with one concurrent wave of 3 to 5 read-only hats and a blue-hat synthesis by the main agent. Use only when the user explicitly says 六帽会诊, 六顶思考帽, six-hats-council, or /six-hats-council. Never auto-trigger for architecture, pricing, reviews, or other decisions.
license: MIT
compatibility: Requires Python 3.9+ only if using the bundled runner. Works with Codex, Claude Code, Kimi Code, Orca, or any chat or CLI that can run a prompt and return a report.
metadata:
  version: "1.0.0"
---

# 六帽会诊 · six-hats-council

同一段 Prompt 派给多个模型时，结果常常高度雷同。本 Skill 用 **1 波并发、异家族优先、每帽实心硬约束、主 Agent 蓝帽差集统筹**，在一轮等待里找出真正影响拍板的对立证据与盲区。

安装时请把本目录命名为 `six-hats-council`，以便 `name` 与目录名一致。

## 触发红线

仅当用户明确说出「六帽会诊」「六顶思考帽」「`six-hats-council`」或「`/six-hats-council`」时启用。

未点名时，即使遇到架构重构、机制设计、产品边界、定价取舍或拿不准的决策，也不得自行加载本 Skill，不得扇出多帽任务。不要把其他近义说法扩写成自动触发条件。

## 入口准备

点名后由主 Agent 自己完成，不额外串行外派前置工人：

1. **求证题提醒**：若议题明显是纯事实求证、单点查错或清单核验，先用 1 句话提醒：这类题更适合跨族同题复审。用户坚持时，按用户口径继续。
2. **定题打包**：把议题收敛成 1 句话取舍（`在 X 与 Y 之间定什么，核心目标是什么`），整理已有事实、只读路径与已知约束。不要把主 Agent 自己的倾向写进背景包。

主 Agent 始终担任蓝帽，蓝帽不外派。

## 选档与硬约束

| 档位 | 适用场景 | 1 波并发 |
| --- | --- | --- |
| 标准档（默认） | 架构重构、调度机制、内部流程、高危止损与清理 | 白 + 黑 + 黄 + 绿 |
| 涉客/涉人档 | 定价心理、外部客户体验、员工交互、页面与文案观感 | 白 + 黑 + 黄 + 绿 + 红 |
| 轻量快评档 | 事实已在当前对话核实、低风险可逆的小型二选一 | 黑 + 黄 + 绿 |

完整提示词见 [references/hat-templates.md](references/hat-templates.md)。

- **白帽**：只核事实与缺口，强制三栏，不站队。
- **黑帽**：必须给出能打穿方案的具体反例或硬算；禁止空喊风险，禁止叠防御卡点的创可贴药方。
- **黄帽**：禁止吹捧；必须论证结构性上行空间，以及不靠多余防线也能跑通的最短路径。
- **绿帽**：禁止在旧草稿上打补丁。要么只喂 ≤10 行纯目标与物理红线，要么把 1 条默认前提强制归零。
- **红帽**：仅涉客/涉人档。必须代入具名受众，说第一眼大白话反应。

全员底线：严格单帽、禁止折中；只读分析；不改项目文件；不再派子代理；不偷看同轮其他帽子的文件。

## 执行

先根据当前宿主选择适配说明：

- [adapters/codex.md](adapters/codex.md)
- [adapters/claude-code.md](adapters/claude-code.md)
- [adapters/kimi-code.md](adapters/kimi-code.md)
- [adapters/orca.md](adapters/orca.md)
- [adapters/generic.md](adapters/generic.md)

优先让不同帽子使用不同模型家族。模型与工具由用户配置或当前环境决定，不要假设本机账号。

最低体验（宿主完全不能派子代理时也要能走通）：

1. 生成 3~5 份帽稿提示词。
2. 用多个终端或多个支持的 CLI 并发运行。
3. 收齐报告。
4. 把汇总输入交回主 Agent，得到一屏蓝帽拍板视图。

可移植运行器见 [references/runner.md](references/runner.md)：

```text
python3 scripts/council.py pack --tier standard --decision "..." --context-file ... --green-goal-file ...
python3 scripts/council.py run --run-dir <RUN_DIR> --config <CONFIG.json>
python3 scripts/council.py collect --run-dir <RUN_DIR>
python3 scripts/council.py summarize --run-dir <RUN_DIR>
```

配置必须使用 argv 数组。不要依赖 Orca 才能运行，默认也不轮询任何宿主的任务队列。

某路启动失败、额度耗尽或异常退出时，不要盲目重开。等其余已启帽子归位后直接统筹，并明牌标出缺席帽子。缺黑帽时必须声明「未完成独立风险爆破」。若被迫同家族双开，必须标注「家族多样性降级」。

进程退出 0 不等于报告有效。有效报告必须是存在且非空的文件。

## 蓝帽统筹

全部活跃帽子结算后，按 [references/blue-hat.md](references/blue-hat.md) 做差集，只向用户输出一屏拍板视图。禁止拼接原稿，禁止多数投票，禁止和稀泥取中点。

若两顶帽子争论的是客观事实且影响拍板，主 Agent 只定向复核那 1 个关键点。

## 示例

脱敏议题与配置见 [examples/issue.example.md](examples/issue.example.md) 与 [examples/config.example.json](examples/config.example.json)。
