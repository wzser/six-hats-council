# 通用适配

适用于：聊天窗口、任意命令行工具、没有原生子代理的宿主，或混合使用多家 CLI。

本路径不需要 Orca，也不需要子代理 API。

## 步骤

1. 确认用户已点名六帽会诊。主 Agent 定题并选定档位。
2. 生成帽稿：

```text
python3 scripts/council.py pack \
  --tier standard \
  --decision "在方案 A 与方案 B 之间定什么，核心目标是什么" \
  --context-file examples/issue.example.md \
  --green-goal-file examples/green-goal.example.md
```

3. 并发运行，任选一种：
   - 复制 [examples/config.example.json](../examples/config.example.json)，按本机已安装 CLI 改 `argv`、`family`、`tool`，然后：

```text
python3 scripts/council.py run --run-dir <RUN_DIR> --config <CONFIG.json>
```

   - 或者打开 3~5 个终端 / 聊天窗口，每个只粘贴一顶帽子的 `<RUN_DIR>/specs/<hat>.md`，要求对方把完整报告写到或回复成 `<RUN_DIR>/reports/<hat>.md`。绿帽在 `<RUN_DIR>/green-cwd` 启动。
4. 收集：

```text
python3 scripts/council.py collect --run-dir <RUN_DIR>
python3 scripts/council.py summarize --run-dir <RUN_DIR>
```

5. 主 Agent 阅读 `blue-hat-input.md`，按 [references/blue-hat.md](../references/blue-hat.md) 输出一屏拍板视图。
6. 清理临时 prompt 与回执：

```text
python3 scripts/council.py cleanup --run-dir <RUN_DIR>
```

## 手工粘贴时的最低要求

- 每个窗口只给一顶帽子，不给其他帽子的 prompt 或报告路径以外的同轮文件。
- 绿帽只给纯目标与硬红线，不给旧方案草稿。
- 收回的文本必须落到对应报告文件，且去掉空白后非空。
- 某窗口失败就记缺帽，不要用另一顶帽子的输出顶替。

## 配置规则

- `argv` 必须是 JSON 字符串数组。
- 使用 `{prompt_path}`、`{report_path}`、`{cwd}`、`{run_dir}` 等占位符。
- 路径含空格时不要改成拼接 shell 字符串。
- 先对该 CLI 执行 `--help`，只使用帮助里出现的参数。
