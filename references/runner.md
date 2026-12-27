# 运行器说明

`scripts/council.py` 只使用 Python 3 标准库。它不绑定任何模型账号，也不依赖 Orca。

```text
python3 scripts/council.py --help
python3 scripts/council.py pack --help
python3 scripts/council.py run --help
python3 scripts/council.py collect --help
python3 scripts/council.py summarize --help
python3 scripts/council.py cleanup --help
```

Windows 可将 `python3` 换成 `py -3`。

## 推荐流程

1. `pack`：按档位生成每帽独立 prompt 与 report 路径。
2. `run`：按用户配置的 argv 数组并发启动一次性 CLI。
3. `collect`：检查报告是否存在且非空，并汇总退出状态、缺帽、同族降级。
4. `summarize`：生成给主 Agent 蓝帽阅读的 `blue-hat-input.md`。
5. 主 Agent 输出一屏拍板视图。
6. `cleanup`：默认删除 `specs/`、`receipts/`、`logs/`、`green-cwd/`，保留 `reports/` 与统筹输入。

没有原生子代理、也不想跑 `run` 时：只执行 `pack`，把各帽 prompt 分到多个终端或聊天窗口，收齐报告后再 `collect` 与 `summarize`。

## pack

```text
python3 scripts/council.py pack \
  --tier standard \
  --decision "在方案 A 与方案 B 之间定什么，核心目标是什么" \
  --context-file examples/issue.example.md \
  --green-goal-file examples/green-goal.example.md \
  --green-mode blind
```

- `--tier`：`standard`（白黑黄绿）、`customer`（加红）、`light`（黑黄绿）。
- `--decision`：一句话取舍，不要写入主 Agent 自己的倾向。
- `--context` / `--context-file`：中立背景与只读路径。绿帽不会收到这段内容。
- `--green-goal` / `--green-goal-file`：绿帽专用，≤10 行纯目标与硬红线。
- `--green-mode`：`blind` 为零基盲推；`zero` 为默认前提归零，此时必须提供 `--zeroed-assumption`。
- `--audience`：仅 `customer` 档需要，填写具名受众。
- `--out-dir`：可省略，默认在系统临时目录创建本轮目录。路径可以含空格。非空目录默认拒绝复用，避免旧报告混进新一轮。
- `--force`：只能与 `--out-dir` 一起使用。仅当该目录含本运行器写出的 `manifest.json`（`skill` 为 `six-hats-council`）时才允许。此时只删除本轮会重建的已知产物：`manifest.json`、`specs/`、`reports/`、`receipts/`、`logs/`、`green-cwd/`、`collect.json`、`collect.md`、`blue-hat-input.md`。目录里其他文件保持不动。不是本运行器目录时，即使加了 `--force` 也拒绝。
- `--json`：向标准输出打印机器可读结果，其中包含 `run_dir`。

`pack` 会创建空的 `green-cwd/`。这是绿帽默认工作目录，用来降低“从旧项目根目录启动后自行翻旧实现”的锚定风险。这不是安全沙箱，也不能阻止模型按绝对路径去读其他位置。

## 配置文件

`run` 读取 JSON。每个 worker 必须提供：

- `family`：模型家族标签，由用户填写，例如 `openai`、`anthropic`、`moonshot`。
- `tool`：工具名，仅用于汇总展示。
- `argv`：字符串数组。禁止把整条命令写成一个 shell 字符串。
- `stdin`：`prompt` 表示把该帽 prompt 全文写入标准输入；`none` 表示不喂 stdin。

`argv` 支持这些占位符：`{prompt_path}`、`{report_path}`、`{hat}`、`{cwd}`、`{run_dir}`、`{prompt}`。`{cwd}` 按帽子解析：普通帽子用全局工作目录，绿帽默认用本轮 `green-cwd/`。优先使用路径或 stdin，避免把长 prompt 放进进程参数。

完整示例见 [examples/config.example.json](../examples/config.example.json)。各工具的已核实参数见 `adapters/`。

可选字段：

- `timeout_seconds`：单帽超时，默认 900。
- `cwd`：黑/黄/白/红等非绿帽的子进程工作目录，默认当前目录。黑帽和黄帽若需阅读背景里的显式参考路径，应把这些路径写成绝对路径，或把 `cwd` 指到对应项目。
- `green_cwd`：绿帽专用工作目录。省略时使用 `<RUN_DIR>/green-cwd`。
- 单帽 `cwd`：覆盖该帽工作目录。
- `copy_stdout_to_report`：默认 `true`。若报告文件缺失或为空，且 stdout 非空，则把 stdout 写入报告文件。

手工多终端跑绿帽时，先 `cd <RUN_DIR>/green-cwd`，再启动该帽 CLI。不要在旧项目根目录启动绿帽。

## 有效性规则

- 报告文件存在且去掉空白后非空，该帽才算 `ok`。
- 退出码 0 但报告缺失或为空，记为失败。
- 退出码非 0 但报告有效，记为 `report_ok_but_nonzero_exit`，统筹时必须明牌。
- 配置缺失、未启动、超时、缺报告、空报告都会写入 collect 结果。
- 同一 `family` 出现两次及以上，标记 `family_diversity_degraded`。
- 新一轮 `pack --force` 会先清掉旧报告。旧的有效报告不会在新一轮失败或未运行时被算成成功。

`collect` 在全部预期帽子有效时退出 0，否则退出 2。`summarize` 在部分缺帽时仍生成蓝帽输入，方便主 Agent 带伤统筹。

## cleanup

```text
python3 scripts/council.py cleanup --run-dir <RUN_DIR>
python3 scripts/council.py cleanup --run-dir <RUN_DIR> --all
```

- 默认：删除 `specs/`、`receipts/`、`logs/`、`green-cwd/`，保留 `reports/`、`manifest.json`、`collect.json`、`collect.md` 与 `blue-hat-input.md`。
- `--all`：删除本轮已知产物，包括 `manifest.json`、`specs/`、`reports/`、`receipts/`、`logs/`、`green-cwd/`、`collect.json`、`collect.md`、`blue-hat-input.md`。目录里其他文件保持不动。只有 `<RUN_DIR>` 被清空后才会移除该目录本身。

## 安全

- 子进程一律 `shell=False`，参数来自 argv 数组。
- 不读取、不保存、不转发 API Key。
- 不把本机账号或模型 ID 写进仓库。
- 超时后结束该帽子进程组，不自动重开，避免重复派工。
- 绿帽中立 cwd 只降低默认翻旧目录的机会，不是权限隔离。
