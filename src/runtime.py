"""冻结（PyInstaller）兼容的子进程与 worker 启动工具。

PyInstaller 冻结后 `sys.executable` 是后端可执行文件，不能再传
`-m src.module` 或 `-c script`。所有子进程统一经 `desktop/backend_entry.py`
（开发）或后端 exe（冻结）的 `--worker <name>` 子命令分派。
"""
from __future__ import annotations

import sys

from . import paths


def dev_entry_path():
    return paths.resource_path("desktop", "backend_entry.py")


def worker_command(worker: str, *args: str) -> list[str]:
    """返回启动后台 worker 的命令行参数列表。"""
    if paths.is_frozen():
        return [sys.executable, "--worker", worker, *args]
    return [
        sys.executable,
        "-B",
        "-X",
        "utf8",
        str(dev_entry_path()),
        "--worker",
        worker,
        *args,
    ]
