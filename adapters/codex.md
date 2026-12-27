# Codex 适配

以下命令按 Codex CLI `0.180.0` 的 `--help` 核对。使用前先运行：

```text
codex --help
codex exec --help
codex login status
```

未登录时先完成官方登录，不要把密钥写进配置或提示词。

## 非交互一次性运行

`codex exec` 可从标准输入读取 prompt。只读研判使用 `--sandbox read-only`。用 `-o` / `--output-last-message` 把最后一条消息写到该帽报告路径。工作目录用 `-C` / `--cd`。不在 Git 仓库内运行时加 `--skip-git-repo-check`。

```text
codex exec --sandbox read-only --skip-git-repo-check -C <该帽工作目录> -o <RUN_DIR>/reports/<hat>.md -
```

黑帽、黄帽、白帽、红帽的 `<该帽工作目录>` 用项目目录或配置里的 `cwd`。绿帽默认改用 `<RUN_DIR>/green-cwd`，不要从旧项目根目录启动。把 `<RUN_DIR>/specs/<hat>.md` 作为 stdin。

模型由用户指定时再加 `-m` / `--model <MODEL>`。不要在本 Skill 中写死模型名。

对应运行器配置片段：

```json
{
  "family": "openai",
  "tool": "codex",
  "argv": [
    "codex",
    "exec",
    "--sandbox",
    "read-only",
    "--skip-git-repo-check",
    "-C",
    "{cwd}",
    "-o",
    "{report_path}",
    "-"
  ],
  "stdin": "prompt"
}
```

`family` 按实际模型家族填写。若 Codex 当前走的不是 OpenAI 家族，改成真实家族名。

## 手工多终端

1. 运行 `python3 scripts/council.py pack ...`，记下打印出的 `run_dir`。后文一律写成 `<RUN_DIR>`，不要依赖当前 shell 碰巧在哪个目录。
2. 为每顶帽子开一个终端。黑/黄等帽子把 `<RUN_DIR>/specs/<hat>.md` 作为 stdin，并加 `-C <项目目录>`。绿帽先进入 `<RUN_DIR>/green-cwd`，再把 `<RUN_DIR>/specs/green.md` 作为 stdin，`-C` 也指向该中立目录，报告写到 `<RUN_DIR>/reports/green.md`。
3. 全部结束后运行 `python3 scripts/council.py collect --run-dir <RUN_DIR>` 与 `summarize --run-dir <RUN_DIR>`。

## 注意

- 只读沙箱下，让 Codex 通过 `-o` 写报告，不要让模型改项目文件。
- 退出码 0 仍须检查报告文件存在且非空。
- 不要把 `codex exec` 的成功退出直接当成该帽已交付。
