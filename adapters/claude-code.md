# Claude Code 适配

以下命令按 Claude Code `2.1.357` 的 `--help` 核对。使用前先运行：

```text
claude --help
claude auth status
```

未登录时先完成官方登录，不要把密钥写进配置或提示词。

## 非交互一次性运行

Claude Code 默认进入交互会话。一次性输出使用 `-p` / `--print`。只读研判使用 `--permission-mode plan`，并用 `--permission-prompts none` 避免无人值守时停在授权询问。报告目录若不在当前工作区，用 `--add-dir` 加入。可用 `--output-format text`。如需指定模型，使用 `--model <model>`。

```text
claude -p --permission-mode plan --permission-prompts none --add-dir <RUN_DIR> --output-format text
```

将 `<RUN_DIR>/specs/<hat>.md` 通过标准输入传入。运行器在报告文件缺失或为空时，会把 stdout 回填为报告。

对应配置片段：

```json
{
  "family": "anthropic",
  "tool": "claude",
  "argv": [
    "claude",
    "-p",
    "--permission-mode",
    "plan",
    "--permission-prompts",
    "none",
    "--add-dir",
    "{run_dir}",
    "--output-format",
    "text"
  ],
  "stdin": "prompt"
}
```

帽稿已要求把完整报告写入 `{report_path}`。若 plan 模式阻止写文件，依赖 stdout 回填即可。

## 手工多终端

1. `pack` 后记下 `<RUN_DIR>`。不要假设当前目录就是运行目录。
2. 每顶帽子一个终端，执行上述 `claude -p ...`，stdin 接 `<RUN_DIR>/specs/<hat>.md`。绿帽先 `cd <RUN_DIR>/green-cwd` 再启动。
3. 将终端输出保存到 `<RUN_DIR>/reports/<hat>.md`，或交给运行器 `run` 自动收集。
4. `python3 scripts/council.py collect --run-dir <RUN_DIR>` 与 `summarize --run-dir <RUN_DIR>`。

## 注意

- 不要使用会跳过全部权限检查的危险开关来跑会诊。
- `--permission-mode` 的可选值以当前 `claude --help` 为准。
- 退出码 0 仍须检查报告非空。
