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
codex exec --sandbox read-only --skip-git-repo-check -C <项目目录> -o <该帽报告路径> -
```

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

1. 运行 `python3 scripts/council.py pack ...`，记下打印出的 `run_dir`。
2. 为每顶帽子开一个终端，把对应 `specs/<hat>.md` 作为 stdin 交给上面的 `codex exec`。
3. 全部结束后运行 `collect` 与 `summarize`。

## 注意

- 只读沙箱下，让 Codex 通过 `-o` 写报告，不要让模型改项目文件。
- 退出码 0 仍须检查报告文件存在且非空。
- 不要把 `codex exec` 的成功退出直接当成该帽已交付。
