#!/usr/bin/env python3
"""Portable six-hats council runner. Python 3.9+, standard library only."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


SKILL_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_FILE = SKILL_ROOT / "references" / "hat-templates.md"
VERSION_FILE = SKILL_ROOT / "VERSION"

HAT_ORDER = ("white", "black", "yellow", "green", "red")
TIER_HATS = {
    "standard": ("white", "black", "yellow", "green"),
    "customer": ("white", "black", "yellow", "green", "red"),
    "light": ("black", "yellow", "green"),
}
HAT_LABELS = {
    "white": "白帽",
    "black": "黑帽",
    "yellow": "黄帽",
    "green": "绿帽",
    "red": "红帽",
}
PLACEHOLDERS = (
    "prompt_path",
    "report_path",
    "hat",
    "cwd",
    "run_dir",
    "prompt",
)
PLACEHOLDER_RE = re.compile(r"\{([a-z_]+)\}")
TEMPLATE_RE = re.compile(
    r"<!-- council-template:([a-z]+) -->\n(.*?)<!-- /council-template:\1 -->",
    re.DOTALL,
)
GREEN_MODES = {
    "blind": "模式 A · 零基盲推",
    "zero": "模式 B · 默认前提归零",
}
RUNNER_SKILL_ID = "six-hats-council"
KNOWN_RUN_FILES = (
    "manifest.json",
    "collect.json",
    "collect.md",
    "blue-hat-input.md",
)
KNOWN_RUN_DIRS = (
    "specs",
    "reports",
    "receipts",
    "logs",
    "green-cwd",
)


class CouncilError(Exception):
    """User-facing runner error."""


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(path: Path, payload: Any) -> None:
    write_text(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def load_json(path: Path) -> Any:
    try:
        return json.loads(read_text(path))
    except FileNotFoundError as exc:
        raise CouncilError("找不到文件: %s" % path) from exc
    except json.JSONDecodeError as exc:
        raise CouncilError("JSON 无法解析: %s (%s)" % (path, exc)) from exc


def skill_version() -> str:
    if VERSION_FILE.is_file():
        return read_text(VERSION_FILE).strip() or "1.0.0"
    return "1.0.0"


def load_templates() -> Dict[str, str]:
    if not TEMPLATE_FILE.is_file():
        raise CouncilError("缺少模板文件: %s" % TEMPLATE_FILE)
    found = {name: body.strip() + "\n" for name, body in TEMPLATE_RE.findall(read_text(TEMPLATE_FILE))}
    required = ("top", "bottom", "white", "black", "yellow", "green", "red")
    missing = [name for name in required if name not in found]
    if missing:
        raise CouncilError("模板缺失: %s" % ", ".join(missing))
    return found


def fill(template: str, mapping: Dict[str, str]) -> str:
    result = template
    for key, value in mapping.items():
        result = result.replace("{{%s}}" % key, value)
    leftover = sorted(set(re.findall(r"\{\{[A-Z0-9_]+\}\}", result)))
    if leftover:
        raise CouncilError("模板仍有未替换占位符: %s" % ", ".join(leftover))
    return result


def nonempty_file(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        return bool(path.read_text(encoding="utf-8").strip())
    except OSError:
        return False


def resolve_run_dir(raw: str) -> Path:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    return path.resolve()


def load_manifest(run_dir: Path) -> Dict[str, Any]:
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.is_file():
        raise CouncilError("不是有效的会诊目录，缺少 manifest.json: %s" % run_dir)
    payload = load_json(manifest_path)
    if not isinstance(payload, dict) or "hats" not in payload:
        raise CouncilError("manifest.json 格式无效: %s" % manifest_path)
    return payload


def hat_paths(run_dir: Path, hat: str) -> Dict[str, Path]:
    return {
        "prompt": run_dir / "specs" / ("%s.md" % hat),
        "report": run_dir / "reports" / ("%s.md" % hat),
        "receipt": run_dir / "receipts" / ("%s.json" % hat),
        "stdout": run_dir / "logs" / ("%s.stdout.txt" % hat),
        "stderr": run_dir / "logs" / ("%s.stderr.txt" % hat),
    }


def is_runner_run_dir(run_dir: Path) -> bool:
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.is_file():
        return False
    try:
        payload = json.loads(read_text(manifest_path))
    except (OSError, json.JSONDecodeError):
        return False
    return isinstance(payload, dict) and payload.get("skill") == RUNNER_SKILL_ID and "hats" in payload


def clear_known_run_artifacts(run_dir: Path) -> None:
    for name in KNOWN_RUN_FILES:
        path = run_dir / name
        if path.is_file() or path.is_symlink():
            path.unlink()
    for name in KNOWN_RUN_DIRS:
        path = run_dir / name
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)


def resolve_dir(raw: str) -> Path:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    return path.resolve()


def default_green_cwd(run_dir: Path) -> Path:
    return (run_dir / "green-cwd").resolve()


def optional_text(value: Optional[str], file_value: Optional[str], label: str) -> str:
    if value and file_value:
        raise CouncilError("%s 不能同时提供文本和文件" % label)
    if file_value:
        path = Path(file_value).expanduser()
        if not path.is_file():
            raise CouncilError("找不到%s文件: %s" % (label, path))
        return read_text(path).strip()
    if value:
        return value.strip()
    return ""


def cmd_pack(args: argparse.Namespace) -> int:
    hats = TIER_HATS[args.tier]
    decision = (args.decision or "").strip()
    if not decision:
        raise CouncilError("必须提供 --decision")
    context = optional_text(args.context, args.context_file, "背景")
    if not context:
        context = "（主 Agent 未提供额外背景。帽子只能基于议题本身做只读研判，并明确列出信息缺口。）"
    green_goal = optional_text(args.green_goal, args.green_goal_file, "绿帽目标")
    if "green" in hats and not green_goal:
        raise CouncilError("本档位包含绿帽，必须提供 --green-goal 或 --green-goal-file")
    if args.green_mode == "zero" and not (args.zeroed_assumption or "").strip():
        raise CouncilError("绿帽模式 zero 必须提供 --zeroed-assumption")
    audience = (args.audience or "").strip()
    if "red" in hats and not audience:
        raise CouncilError("涉客/涉人档必须提供 --audience")

    if args.out_dir:
        run_dir = resolve_run_dir(args.out_dir)
        if run_dir.exists() and any(run_dir.iterdir()):
            if not args.force:
                raise CouncilError("输出目录非空，默认拒绝复用；若确认这是本运行器生成的目录，可加 --force: %s" % run_dir)
            if not is_runner_run_dir(run_dir):
                raise CouncilError("--force 只能用于本运行器生成的目录（需含 skill=six-hats-council 的 manifest.json）: %s" % run_dir)
            clear_known_run_artifacts(run_dir)
        run_dir.mkdir(parents=True, exist_ok=True)
    else:
        if args.force:
            raise CouncilError("--force 只能与 --out-dir 一起使用")
        run_dir = Path(tempfile.mkdtemp(prefix="six-hats-")).resolve()

    for name in ("specs", "reports", "receipts", "logs", "green-cwd"):
        (run_dir / name).mkdir(parents=True, exist_ok=True)

    templates = load_templates()
    cwd = Path(args.cwd).expanduser()
    if not cwd.is_absolute():
        cwd = Path.cwd() / cwd
    cwd = cwd.resolve()

    top_block = fill(
        templates["top"],
        {
            "ONE_SENTENCE_DECISION": decision,
            "NEUTRAL_CONTEXT_AND_READONLY_PATHS": context,
        },
    )
    bottom_common = {
        "RUN_DIR": str(run_dir),
    }

    written = {}
    for hat in hats:
        paths = hat_paths(run_dir, hat)
        bottom = fill(
            templates["bottom"],
            dict(bottom_common, REPORT_PATH=str(paths["report"])),
        )
        mapping = {
            "TOP_TOPIC_BLOCK": top_block.rstrip(),
            "BOTTOM_ISOLATION_BLOCK": bottom.rstrip(),
            "PURE_GOAL_AND_REDLINES": green_goal,
            "GREEN_KNIFE_MODE": GREEN_MODES[args.green_mode],
            "ZEROED_ASSUMPTION": (args.zeroed_assumption or "（未指定）").strip(),
            "NAMED_AUDIENCE": audience or "（未指定）",
        }
        prompt = fill(templates[hat], mapping)
        write_text(paths["prompt"], prompt)
        written[hat] = {
            "label": HAT_LABELS[hat],
            "prompt": str(paths["prompt"]),
            "report": str(paths["report"]),
        }

    manifest = {
        "skill": "six-hats-council",
        "version": skill_version(),
        "created_at": utc_now(),
        "tier": args.tier,
        "hats": list(hats),
        "decision": decision,
        "green_mode": args.green_mode,
        "cwd": str(cwd),
        "green_cwd": str(default_green_cwd(run_dir)),
        "run_dir": str(run_dir),
        "paths": written,
    }
    write_json(run_dir / "manifest.json", manifest)

    result = {"ok": True, "run_dir": str(run_dir), "hats": list(hats), "manifest": str(run_dir / "manifest.json")}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("run_dir=%s" % run_dir)
        for hat in hats:
            print("%s prompt=%s report=%s" % (hat, written[hat]["prompt"], written[hat]["report"]))
    return 0


def expand_argv(argv: Sequence[str], mapping: Dict[str, str]) -> List[str]:
    expanded = []
    for item in argv:
        if not isinstance(item, str):
            raise CouncilError("argv 的每一项都必须是字符串")

        def replace(match: re.Match) -> str:
            key = match.group(1)
            if key not in mapping:
                raise CouncilError("未知占位符 {%s}" % key)
            return mapping[key]

        expanded.append(PLACEHOLDER_RE.sub(replace, item))
    return expanded


def validate_worker(hat: str, worker: Any) -> Dict[str, Any]:
    if not isinstance(worker, dict):
        raise CouncilError("workers.%s 必须是对象" % hat)
    argv = worker.get("argv")
    if isinstance(argv, str):
        raise CouncilError("workers.%s.argv 必须是字符串数组，不能是 shell 字符串" % hat)
    if not isinstance(argv, list) or not argv:
        raise CouncilError("workers.%s.argv 必须是非空字符串数组" % hat)
    if not all(isinstance(item, str) and item != "" for item in argv):
        raise CouncilError("workers.%s.argv 只能包含非空字符串" % hat)
    family = worker.get("family")
    if not isinstance(family, str) or not family.strip():
        raise CouncilError("workers.%s.family 必须是非空字符串" % hat)
    tool = worker.get("tool", "")
    if tool is None:
        tool = ""
    if not isinstance(tool, str):
        raise CouncilError("workers.%s.tool 必须是字符串" % hat)
    stdin_mode = worker.get("stdin", "prompt")
    if stdin_mode not in ("prompt", "none"):
        raise CouncilError("workers.%s.stdin 只能是 prompt 或 none" % hat)
    worker_cwd = worker.get("cwd")
    if worker_cwd is not None and (not isinstance(worker_cwd, str) or not worker_cwd.strip()):
        raise CouncilError("workers.%s.cwd 必须是非空字符串" % hat)
    unknown = []
    for item in argv:
        for key in PLACEHOLDER_RE.findall(item):
            if key not in PLACEHOLDERS:
                unknown.append(key)
    if unknown:
        raise CouncilError("workers.%s.argv 含未知占位符: %s" % (hat, ", ".join(sorted(set(unknown)))))
    return {
        "family": family.strip(),
        "tool": tool.strip(),
        "argv": list(argv),
        "stdin": stdin_mode,
        "cwd": None if worker_cwd is None else worker_cwd.strip(),
    }


def load_config(path: Path, expected_hats: Sequence[str]) -> Dict[str, Any]:
    payload = load_json(path)
    if not isinstance(payload, dict):
        raise CouncilError("配置文件必须是 JSON 对象")
    workers = payload.get("workers")
    if not isinstance(workers, dict) or not workers:
        raise CouncilError("配置缺少 workers 对象")
    extra = sorted(set(workers) - set(HAT_ORDER))
    if extra:
        raise CouncilError("配置含未知帽子: %s" % ", ".join(extra))
    parsed_workers = {}
    for hat, worker in workers.items():
        parsed_workers[hat] = validate_worker(hat, worker)
    timeout = payload.get("timeout_seconds", 900)
    if not isinstance(timeout, (int, float)) or timeout <= 0:
        raise CouncilError("timeout_seconds 必须是正数")
    cwd_raw = payload.get("cwd", ".")
    if not isinstance(cwd_raw, str) or not cwd_raw.strip():
        raise CouncilError("cwd 必须是非空字符串")
    green_cwd_raw = payload.get("green_cwd")
    if green_cwd_raw is not None and (not isinstance(green_cwd_raw, str) or not green_cwd_raw.strip()):
        raise CouncilError("green_cwd 必须是非空字符串")
    copy_stdout = payload.get("copy_stdout_to_report", True)
    if not isinstance(copy_stdout, bool):
        raise CouncilError("copy_stdout_to_report 必须是布尔值")
    missing = [hat for hat in expected_hats if hat not in parsed_workers]
    return {
        "timeout_seconds": float(timeout),
        "cwd": cwd_raw,
        "green_cwd": None if green_cwd_raw is None else green_cwd_raw.strip(),
        "copy_stdout_to_report": copy_stdout,
        "workers": parsed_workers,
        "missing_config_hats": missing,
    }


def hat_cwd(hat: str, worker: Dict[str, Any], config: Dict[str, Any], run_dir: Path, default_cwd: Path) -> Path:
    if worker.get("cwd"):
        cwd = resolve_dir(worker["cwd"])
    elif hat == "green":
        if config.get("green_cwd"):
            cwd = resolve_dir(config["green_cwd"])
        else:
            cwd = default_green_cwd(run_dir)
        cwd.mkdir(parents=True, exist_ok=True)
    else:
        cwd = default_cwd
    if not cwd.is_dir():
        raise CouncilError("帽子 %s 的工作目录不存在: %s" % (hat, cwd))
    return cwd


def kill_process(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGTERM)
        else:
            proc.terminate()
    except OSError:
        proc.terminate()
    try:
        proc.wait(timeout=3)
        return
    except subprocess.TimeoutExpired:
        pass
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except OSError:
        proc.kill()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        pass


def popen_kwargs() -> Dict[str, Any]:
    kwargs: Dict[str, Any] = {"shell": False}
    if os.name == "posix":
        kwargs["start_new_session"] = True
    elif hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP"):
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    return kwargs


def run_one_hat(
    hat: str,
    worker: Dict[str, Any],
    run_dir: Path,
    cwd: Path,
    timeout: float,
    copy_stdout: bool,
) -> Dict[str, Any]:
    paths = hat_paths(run_dir, hat)
    prompt_text = read_text(paths["prompt"]) if paths["prompt"].is_file() else ""
    mapping = {
        "prompt_path": str(paths["prompt"]),
        "report_path": str(paths["report"]),
        "hat": hat,
        "cwd": str(cwd),
        "run_dir": str(run_dir),
        "prompt": prompt_text,
    }
    argv = expand_argv(worker["argv"], mapping)
    started = time.time()
    receipt: Dict[str, Any] = {
        "hat": hat,
        "family": worker["family"],
        "tool": worker["tool"],
        "argv": argv,
        "cwd": str(cwd),
        "started_at": utc_now(),
        "timeout_seconds": timeout,
        "timed_out": False,
        "exit_code": None,
        "error": None,
        "copied_stdout_to_report": False,
    }
    stdin_handle = None
    stdout_handle = None
    stderr_handle = None
    proc = None
    try:
        if not paths["prompt"].is_file():
            raise CouncilError("缺少 prompt: %s" % paths["prompt"])
        paths["stdout"].parent.mkdir(parents=True, exist_ok=True)
        stdout_handle = paths["stdout"].open("w", encoding="utf-8")
        stderr_handle = paths["stderr"].open("w", encoding="utf-8")
        stdin_target: Any
        if worker["stdin"] == "prompt":
            stdin_handle = paths["prompt"].open("r", encoding="utf-8")
            stdin_target = stdin_handle
        else:
            stdin_target = subprocess.DEVNULL
        proc = subprocess.Popen(
            argv,
            cwd=str(cwd),
            stdin=stdin_target,
            stdout=stdout_handle,
            stderr=stderr_handle,
            **popen_kwargs()
        )
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            receipt["timed_out"] = True
            kill_process(proc)
        receipt["exit_code"] = proc.returncode
    except FileNotFoundError:
        receipt["error"] = "找不到可执行文件: %s" % argv[0]
        receipt["exit_code"] = 127
    except CouncilError as exc:
        receipt["error"] = str(exc)
        receipt["exit_code"] = 2
    except OSError as exc:
        receipt["error"] = "启动失败: %s" % exc
        receipt["exit_code"] = 1
    finally:
        for handle in (stdin_handle, stdout_handle, stderr_handle):
            if handle is not None:
                handle.close()

    stdout_text = read_text(paths["stdout"]) if paths["stdout"].is_file() else ""
    if copy_stdout and not nonempty_file(paths["report"]) and stdout_text.strip():
        write_text(paths["report"], stdout_text)
        receipt["copied_stdout_to_report"] = True

    receipt["ended_at"] = utc_now()
    receipt["elapsed_seconds"] = round(time.time() - started, 3)
    receipt["report_exists"] = paths["report"].is_file()
    receipt["report_nonempty"] = nonempty_file(paths["report"])
    write_json(paths["receipt"], receipt)
    return receipt


def cmd_run(args: argparse.Namespace) -> int:
    run_dir = resolve_run_dir(args.run_dir)
    manifest = load_manifest(run_dir)
    expected = list(manifest["hats"])
    config = load_config(Path(args.config).expanduser(), expected)
    timeout = float(args.timeout) if args.timeout is not None else config["timeout_seconds"]
    cwd = Path(args.cwd or config["cwd"]).expanduser()
    if not cwd.is_absolute():
        cwd = Path.cwd() / cwd
    cwd = cwd.resolve()
    if not cwd.is_dir():
        raise CouncilError("工作目录不存在: %s" % cwd)

    runnable = [hat for hat in expected if hat in config["workers"]]
    hat_cwds = {
        hat: hat_cwd(hat, config["workers"][hat], config, run_dir, cwd)
        for hat in runnable
    }
    if args.dry_run:
        preview = []
        for hat in runnable:
            paths = hat_paths(run_dir, hat)
            prompt_text = read_text(paths["prompt"]) if paths["prompt"].is_file() else ""
            this_cwd = hat_cwds[hat]
            mapping = {
                "prompt_path": str(paths["prompt"]),
                "report_path": str(paths["report"]),
                "hat": hat,
                "cwd": str(this_cwd),
                "run_dir": str(run_dir),
                "prompt": prompt_text,
            }
            preview.append(
                {
                    "hat": hat,
                    "family": config["workers"][hat]["family"],
                    "cwd": str(this_cwd),
                    "argv": expand_argv(config["workers"][hat]["argv"], mapping),
                    "stdin": config["workers"][hat]["stdin"],
                }
            )
        payload = {
            "ok": True,
            "dry_run": True,
            "cwd": str(cwd),
            "green_cwd": str(hat_cwds["green"]) if "green" in hat_cwds else None,
            "missing_config_hats": config["missing_config_hats"],
            "workers": preview,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else _format_dry_run(payload))
        return 0

    receipts = []
    workers_n = max(1, len(runnable))
    with ThreadPoolExecutor(max_workers=workers_n) as pool:
        futures = {
            pool.submit(
                run_one_hat,
                hat,
                config["workers"][hat],
                run_dir,
                hat_cwds[hat],
                timeout,
                config["copy_stdout_to_report"],
            ): hat
            for hat in runnable
        }
        for future in as_completed(futures):
            receipts.append(future.result())

    collect_payload = collect_run(run_dir, config=config)
    write_json(run_dir / "collect.json", collect_payload)
    write_text(run_dir / "collect.md", render_collect_markdown(collect_payload))
    if args.json:
        print(json.dumps(collect_payload, ensure_ascii=False, indent=2))
    else:
        print(render_collect_markdown(collect_payload), end="")
    return 0 if collect_payload["all_valid"] else 2


def _format_dry_run(payload: Dict[str, Any]) -> str:
    lines = ["dry_run cwd=%s" % payload["cwd"]]
    if payload["missing_config_hats"]:
        lines.append("missing_config_hats=%s" % ",".join(payload["missing_config_hats"]))
    for worker in payload["workers"]:
        lines.append("%s family=%s cwd=%s argv=%s" % (worker["hat"], worker["family"], worker.get("cwd"), json.dumps(worker["argv"], ensure_ascii=False)))
    return "\n".join(lines) + "\n"


def family_degradation(families: Iterable[str]) -> Tuple[bool, Dict[str, int]]:
    counts: Dict[str, int] = {}
    for family in families:
        counts[family] = counts.get(family, 0) + 1
    degraded = any(count > 1 for count in counts.values())
    return degraded, counts


def hat_status(run_dir: Path, hat: str, receipt: Optional[Dict[str, Any]], configured: bool) -> Dict[str, Any]:
    paths = hat_paths(run_dir, hat)
    report_exists = paths["report"].is_file()
    report_nonempty = nonempty_file(paths["report"])
    reasons: List[str] = []
    if receipt is None and not configured:
        reasons.append("尚未收集到运行回执")
    if receipt is None and configured:
        reasons.append("尚未运行")
    if receipt is not None:
        if receipt.get("timed_out"):
            reasons.append("超时")
        if receipt.get("error"):
            reasons.append(str(receipt["error"]))
        exit_code = receipt.get("exit_code")
        if exit_code not in (0, None):
            reasons.append("退出码 %s" % exit_code)
    if not report_exists:
        reasons.append("报告文件不存在")
    elif not report_nonempty:
        reasons.append("报告文件为空")

    valid = report_nonempty
    if valid:
        if receipt is not None and receipt.get("timed_out"):
            status = "report_ok_but_timeout"
        elif receipt is not None and receipt.get("exit_code") not in (0, None):
            status = "report_ok_but_nonzero_exit"
        else:
            status = "ok"
    elif receipt is not None and receipt.get("timed_out"):
        status = "timeout"
    elif receipt is not None and receipt.get("error"):
        status = "failed"
    elif not report_exists:
        status = "missing_report" if receipt is not None or not configured else "not_started"
    elif not report_nonempty:
        status = "empty_report"
    elif receipt is not None and receipt.get("exit_code") not in (0, None):
        status = "nonzero_exit"
    else:
        status = "missing_report"
    return {
        "hat": hat,
        "label": HAT_LABELS[hat],
        "status": status,
        "valid": valid,
        "reasons": reasons,
        "family": None if receipt is None else receipt.get("family"),
        "tool": None if receipt is None else receipt.get("tool"),
        "exit_code": None if receipt is None else receipt.get("exit_code"),
        "timed_out": False if receipt is None else bool(receipt.get("timed_out")),
        "report_path": str(paths["report"]),
        "prompt_path": str(paths["prompt"]),
        "copied_stdout_to_report": False if receipt is None else bool(receipt.get("copied_stdout_to_report")),
    }


def collect_run(run_dir: Path, config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    manifest = load_manifest(run_dir)
    expected = list(manifest["hats"])
    hats = []
    families = []
    missing = []
    for hat in expected:
        receipt = None
        receipt_path = hat_paths(run_dir, hat)["receipt"]
        if receipt_path.is_file():
            loaded = load_json(receipt_path)
            if isinstance(loaded, dict):
                receipt = loaded
        configured = True
        if config is not None:
            configured = hat in config["workers"]
            if receipt is None and configured:
                # run() writes receipts for launched hats; absence means not started
                pass
        elif receipt is None:
            configured = False
        item = hat_status(run_dir, hat, receipt, configured=configured or receipt is not None)
        if receipt is None and config is not None and hat not in config["workers"]:
            item["status"] = "missing_config" if not item["valid"] else item["status"]
            if "配置中没有该帽" not in item["reasons"]:
                item["reasons"].append("配置中没有该帽")
        hats.append(item)
        if item["family"]:
            families.append(item["family"])
        elif config is not None and hat in config["workers"]:
            families.append(config["workers"][hat]["family"])
            item["family"] = config["workers"][hat]["family"]
            item["tool"] = config["workers"][hat]["tool"]
        if not item["valid"]:
            missing.append(hat)
    degraded, family_counts = family_degradation(families)
    payload = {
        "ok": True,
        "run_dir": str(run_dir),
        "decision": manifest.get("decision"),
        "tier": manifest.get("tier"),
        "expected_hats": expected,
        "all_valid": len(missing) == 0,
        "missing_or_invalid_hats": missing,
        "black_hat_missing": "black" in expected and "black" in missing,
        "family_diversity_degraded": degraded,
        "family_counts": family_counts,
        "hats": hats,
        "collected_at": utc_now(),
    }
    if payload["black_hat_missing"]:
        payload["black_hat_warning"] = "未完成独立风险爆破"
    return payload


def render_collect_markdown(payload: Dict[str, Any]) -> str:
    lines = [
        "# 六帽收集结果",
        "",
        "- 议题: %s" % payload.get("decision"),
        "- 档位: %s" % payload.get("tier"),
        "- 全部有效: %s" % ("是" if payload.get("all_valid") else "否"),
    ]
    if payload.get("missing_or_invalid_hats"):
        lines.append("- 缺席或无效帽子: %s" % ", ".join(payload["missing_or_invalid_hats"]))
    if payload.get("black_hat_missing"):
        lines.append("- 警告: 未完成独立风险爆破")
    if payload.get("family_diversity_degraded"):
        lines.append("- 警告: 家族多样性降级")
    lines.append("")
    lines.append("| 帽子 | 状态 | 有效报告 | 家族 | 工具 | 退出码 | 报告 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for item in payload["hats"]:
        lines.append(
            "| %s | %s | %s | %s | %s | %s | %s |"
            % (
                item["hat"],
                item["status"],
                "是" if item["valid"] else "否",
                item.get("family") or "-",
                item.get("tool") or "-",
                "-" if item.get("exit_code") is None else item.get("exit_code"),
                item["report_path"],
            )
        )
        if item.get("reasons"):
            lines.append("|  | 原因: %s |  |  |  |  |  |" % "; ".join(item["reasons"]))
    lines.append("")
    return "\n".join(lines)


def cmd_collect(args: argparse.Namespace) -> int:
    run_dir = resolve_run_dir(args.run_dir)
    config = None
    if args.config:
        manifest = load_manifest(run_dir)
        config = load_config(Path(args.config).expanduser(), manifest["hats"])
    payload = collect_run(run_dir, config=config)
    write_json(run_dir / "collect.json", payload)
    write_text(run_dir / "collect.md", render_collect_markdown(payload))
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(render_collect_markdown(payload), end="")
    return 0 if payload["all_valid"] else 2


def excerpt(path: Path, limit: int = 1200) -> str:
    if not nonempty_file(path):
        return "（无有效报告）"
    text = read_text(path).strip()
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "\n…（后文见报告原文）"


def cmd_summarize(args: argparse.Namespace) -> int:
    run_dir = resolve_run_dir(args.run_dir)
    collect_path = run_dir / "collect.json"
    if collect_path.is_file() and not args.refresh:
        payload = load_json(collect_path)
    else:
        payload = collect_run(run_dir)
        write_json(collect_path, payload)
        write_text(run_dir / "collect.md", render_collect_markdown(payload))
    lines = [
        "# 蓝帽统筹输入",
        "",
        "主 Agent 担任蓝帽。先读本文件，再抽读各帽报告原文核对限定词，最后只向用户输出一屏拍板视图。",
        "禁止拼接原稿，禁止多数投票，禁止和稀泥。",
        "",
        "## 议题",
        "",
        str(payload.get("decision") or ""),
        "",
        "## 运行状态",
        "",
        "- 档位: %s" % payload.get("tier"),
        "- 全部有效: %s" % ("是" if payload.get("all_valid") else "否"),
        "- 缺席或无效帽子: %s" % (", ".join(payload.get("missing_or_invalid_hats") or []) or "无"),
    ]
    if payload.get("black_hat_missing"):
        lines.append("- 未完成独立风险爆破")
    if payload.get("family_diversity_degraded"):
        lines.append("- 家族多样性降级：不得写成跨族共识")
        lines.append("- 家族计数: %s" % json.dumps(payload.get("family_counts") or {}, ensure_ascii=False))
    lines.extend(["", "## 各帽材料", ""])
    for item in payload.get("hats") or []:
        report_path = Path(item["report_path"])
        lines.extend(
            [
                "### %s（%s）" % (item["hat"], item["label"]),
                "",
                "- 状态: %s" % item["status"],
                "- 有效报告: %s" % ("是" if item["valid"] else "否"),
                "- 家族: %s" % (item.get("family") or "未知"),
                "- 工具: %s" % (item.get("tool") or "未知"),
                "- 退出码: %s" % ("-" if item.get("exit_code") is None else item.get("exit_code")),
                "- 报告: %s" % item["report_path"],
                "",
                excerpt(report_path),
                "",
            ]
        )
    lines.extend(
        [
            "## 蓝帽输出格式",
            "",
            "【结论倾向】直接推荐哪条路线 + 1 句核心理由（不和稀泥）",
            "【真分歧（≤3 条）】争点 → 甲帽论据 vs 乙帽论据（事实争点附主 Agent 实核结果）",
            "【隐藏盲区 / 少数派（≤2 条）】单帽独有、能翻转结论的硬证据",
            "【未核实假设（≤2 条）】若这条假设错，结论怎么翻",
            "【各帽原稿与模型】每帽 1 行摘要 + 文件链接 + 实际模型家族（缺席或同族降级在此明牌）",
            "",
        ]
    )
    output = run_dir / "blue-hat-input.md"
    write_text(output, "\n".join(lines))
    result = {"ok": True, "blue_hat_input": str(output), "all_valid": payload.get("all_valid")}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("blue_hat_input=%s" % output)
    return 0


def cmd_cleanup(args: argparse.Namespace) -> int:
    run_dir = resolve_run_dir(args.run_dir)
    if not run_dir.is_dir():
        raise CouncilError("目录不存在: %s" % run_dir)
    load_manifest(run_dir)
    removed = []
    if args.all:
        names = list(KNOWN_RUN_FILES) + list(KNOWN_RUN_DIRS)
    else:
        names = ["specs", "receipts", "logs", "green-cwd"]
    for name in names:
        target = run_dir / name
        if not target.exists() and not target.is_symlink():
            continue
        if target.is_symlink() or target.is_file():
            target.unlink()
            removed.append(str(target))
            continue
        for child in sorted(target.rglob("*"), reverse=True):
            if child.is_file() or child.is_symlink():
                child.unlink()
                removed.append(str(child))
            elif child.is_dir():
                child.rmdir()
        target.rmdir()
        removed.append(str(target))
    if args.all:
        leftover = [child.name for child in run_dir.iterdir()]
        if not leftover:
            run_dir.rmdir()
            removed.append(str(run_dir))
    result = {"ok": True, "removed": removed, "kept_reports": not args.all}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("cleaned=%s kept_reports=%s" % (run_dir, not args.all))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="six-hats-council portable runner (Python 3 stdlib only)"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    pack = sub.add_parser("pack", help="生成每帽独立 prompt 与 report 路径")
    pack.add_argument("--tier", choices=sorted(TIER_HATS), default="standard")
    pack.add_argument("--decision", required=True)
    pack.add_argument("--context")
    pack.add_argument("--context-file")
    pack.add_argument("--green-goal")
    pack.add_argument("--green-goal-file")
    pack.add_argument("--green-mode", choices=sorted(GREEN_MODES), default="blind")
    pack.add_argument("--zeroed-assumption")
    pack.add_argument("--audience")
    pack.add_argument("--cwd", default=".")
    pack.add_argument("--out-dir")
    pack.add_argument("--force", action="store_true")
    pack.add_argument("--json", action="store_true")
    pack.set_defaults(func=cmd_pack)

    run = sub.add_parser("run", help="按配置并发启动一次性 CLI 并收集结果")
    run.add_argument("--run-dir", required=True)
    run.add_argument("--config", required=True)
    run.add_argument("--cwd")
    run.add_argument("--timeout", type=float)
    run.add_argument("--dry-run", action="store_true")
    run.add_argument("--json", action="store_true")
    run.set_defaults(func=cmd_run)

    collect = sub.add_parser("collect", help="检查报告是否存在且非空")
    collect.add_argument("--run-dir", required=True)
    collect.add_argument("--config")
    collect.add_argument("--json", action="store_true")
    collect.set_defaults(func=cmd_collect)

    summarize = sub.add_parser("summarize", help="生成蓝帽统筹输入")
    summarize.add_argument("--run-dir", required=True)
    summarize.add_argument("--refresh", action="store_true")
    summarize.add_argument("--json", action="store_true")
    summarize.set_defaults(func=cmd_summarize)

    cleanup = sub.add_parser("cleanup", help="清理本轮临时文件")
    cleanup.add_argument("--run-dir", required=True)
    cleanup.add_argument(
        "--all",
        action="store_true",
        help="删除本轮已知产物；若目录已空则移除 run_dir，unrelated 文件保持不动",
    )
    cleanup.add_argument("--json", action="store_true")
    cleanup.set_defaults(func=cmd_cleanup)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except CouncilError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
