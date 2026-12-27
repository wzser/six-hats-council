# Orca 适配

Orca 可以派发只读工人，但本 Skill 默认不依赖 Orca，也不轮询任务队列。以下命令按当前 Orca CLI `--help` 核对。先解析可执行文件：若环境变量 `ORCA_CLI_COMMAND` 已设置，使用该值；否则使用 `orca`。

```text
orca --help
orca orchestration worker-start --help
orca agent launch --help
orca agent installed --json
```

## 推荐流程

1. 主 Agent 担任蓝帽，先 `pack` 生成各帽 `specs/<hat>.md`。
2. 为每顶帽子选择不同家族的 `--agent` 与可选 `--model`。可用模型以 `orca agent models --agent <id> --json` 的实时结果为准。
3. 使用 `--spec-file` 传入该帽 prompt，避免把长文本塞进命令行。
4. 启动回执成功后结束本轮等待工人完成通知，不要循环查询。
5. 工人应把完整报告写到该帽 `reports/<hat>.md`。
6. 全部归位后 `collect`、`summarize`，由主 Agent 输出一屏拍板视图。

```text
orca orchestration worker-start --environment local --worktree current --agent <agent-id> --spec-file <RUN_DIR>/specs/<hat>.md --json
```

需要指定模型时增加 `--model <id>`。`--effort` 必须与 `--model` 一起使用。工人只读，使用当前工作区，不要为会诊额外创建 Git worktree。

## 需要先开终端的代理

若某个已安装代理不能直接 `worker-start --agent`，先：

```text
orca agent launch --agent <agent-id> --worktree current --surface terminal --json
```

从 JSON 回执读取 `result.outcome.handle` 作为终端句柄。不要改用其他猜测字段。然后：

```text
orca orchestration worker-start --environment local --terminal <handle> --spec-file <RUN_DIR>/specs/<hat>.md --json
```

复用终端时不要再传 `--agent`、`--model`、`--effort`、`--worktree`。若未能绑定该句柄，执行 `orca terminal close --terminal <handle>` 清理空终端。

## 与运行器并用

Orca 会话里也可以不派原生子代理，直接按 [generic.md](generic.md) 调用 `scripts/council.py run`。这样不依赖 Orca 编排，也不轮询。

## 注意

- 蓝帽不外派。
- 启动失败不要盲目重开。
- 缺帽、同族降级必须写进最终拍板页。
- 公开配置中不要写入本机绝对安装路径、内部事项号或路由密钥。
