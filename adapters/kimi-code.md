# Kimi Code 适配

以下命令按 Kimi Code CLI `2.11.0` 的 `--help` 核对。使用前先运行：

```text
kimi --help
kimi doctor
```

未登录时先完成官方登录，不要把密钥写进配置或提示词。

## 非交互一次性运行

一次性 prompt 使用 `-p` / `--prompt`。从文件读入时必须同时带 `--prompt` 和 `--file <file-path>`。也可使用 `--prompt --stdin` 从标准输入读取。输出格式用 `--output-format text`。模型别名用 `-m` / `--model <model>`，以本机配置为准。

```text
kimi -p --file <RUN_DIR>/specs/<hat>.md --output-format text
```

或：

```text
kimi -p --stdin --output-format text
```

对应配置片段：

```json
{
  "family": "moonshot",
  "tool": "kimi",
  "argv": [
    "kimi",
    "-p",
    "--file",
    "{prompt_path}",
    "--output-format",
    "text"
  ],
  "stdin": "none"
}
```

当前帮助文本未提供非交互只读开关。`-p` 会按该 CLI 的非交互权限运行。这里的只读只是帽稿里的提示词约束，不是物理只读沙箱，也不能保证模型不会改文件。运行器会把非空 stdout 回填到报告文件。若必须物理只读，改用支持只读沙箱的工具跑该帽，或改为人工粘贴 prompt。不要把 Kimi 路径写成绝对安全承诺。

不要把 `--plan`、`--yolo` 或 `--auto` 与 `-p` 自行组合，除非当前 `kimi --help` 明确允许。

## 手工多终端

1. `pack` 后记下 `<RUN_DIR>`。
2. 每顶帽子一个终端，执行 `kimi -p --file <RUN_DIR>/specs/<hat>.md --output-format text`。绿帽先 `cd <RUN_DIR>/green-cwd` 再启动。
3. 将输出保存到 `<RUN_DIR>/reports/<hat>.md`，或使用运行器收集。
4. `python3 scripts/council.py collect --run-dir <RUN_DIR>` 与 `summarize --run-dir <RUN_DIR>`。

## 注意

- 退出码 0 仍须检查报告非空。
- 家族标签按实际模型填写，不要假设一定是某一家。
