"""Bounded, read-only discovery of existing CodeBuddy installations.

Never run interpreters, PATH commands, package hooks, or read a login directory.
Only official hash-pinned SDK source files and the bundled headless binary may
be used. Unverified installations are informational, never executable input.
"""
from __future__ import annotations

import ctypes
from itertools import islice
import hashlib
from functools import lru_cache
import os
from pathlib import Path
import re
import sys

from .codebuddy_manifest import PY_FILES

PACKAGE = "codebuddy_agent_sdk"
LIMIT = 140


def local_path(value):
    if not value:
        return None
    try:
        p = Path(value)
        if not p.is_absolute() or str(p).startswith(("//", "\\\\")):
            return None
        if os.name == "nt" and ctypes.windll.kernel32.GetDriveTypeW(str(p.anchor)) not in (2, 3, 6):
            return None
        resolved = p.resolve()
        if str(resolved).startswith(("//", "\\\\")):
            return None
        if os.name == "nt" and ctypes.windll.kernel32.GetDriveTypeW(str(resolved.anchor)) not in (2, 3, 6):
            return None
        return resolved
    except (OSError, ValueError, RuntimeError):
        return None


def children(root, limit=24):
    path = local_path(root)
    if path:
        try:
            return list(islice(path.iterdir(), limit))
        except OSError:
            pass
    return []


def site_dirs(root):
    if root.name == PACKAGE:
        yield root.parent
    yield root
    yield root / "Lib" / "site-packages"
    if os.name != "nt":
        for d in children(root / "lib", 18):
            if re.fullmatch(r"python3\.\d+", d.name):
                yield d / "site-packages"


def _registry_pythons():
    if os.name != "nt":
        return
    import winreg
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, r"Software\Python") as companies:
                for i in range(min(winreg.QueryInfoKey(companies)[0], 20)):
                    company = winreg.EnumKey(companies, i)
                    with winreg.OpenKey(companies, company) as tags:
                        for j in range(min(winreg.QueryInfoKey(tags)[0], 28)):
                            try:
                                with winreg.OpenKey(tags, winreg.EnumKey(tags, j) + r"\InstallPath") as entry:
                                    value, kind = winreg.QueryValueEx(entry, None)
                                    if isinstance(value, str) and kind in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
                                        yield os.path.expandvars(value)
                            except OSError:
                                pass
        except OSError:
            continue


def _roots(app_root):
    yield sys.prefix
    hints = ("VIRTUAL_ENV", "CONDA_PREFIX", "PYTHONUSERBASE", "PYENV_ROOT", "UV_TOOL_DIR")
    for key in hints[:3]:
        yield os.getenv("CHESS_COACH_SDK_" + key) or os.getenv(key)
    for key, name in zip(hints[3:], ("versions", ""), strict=True):
        base = local_path(os.getenv("CHESS_COACH_SDK_" + key) or os.getenv(key))
        if base:
            yield from children(base / name)
    # Only the immediate launch/project directory and familiar venv names.
    # Never recurse into projects, drives or Python's site-packages.
    for value in (os.getenv("CHESS_COACH_SDK_CWD"), os.getenv("CHESS_COACH_SDK_APP_DIR"), app_root):
        root = local_path(value)
        if root:
            yield root / ".venv"
            yield root / "venv"
            yield root / "sdk-demo" / ".venv"
    home = local_path(os.getenv("USERPROFILE") or os.getenv("HOME"))
    if home:
        for name in ("anaconda3", "miniconda3", "miniforge3", "mambaforge", ".conda"):
            root = home / name
            yield root
            yield from children(root / "envs")
        for name in (".virtualenvs", ".pyenv/pyenv-win/versions", ".local/share/uv/tools"):
            yield from children(home / name)
        if sys.platform == "darwin":
            for p in children(home / "Library" / "Python"):
                if re.fullmatch(r"3\.\d+", p.name):
                    yield p / "lib" / "python" / "site-packages"
    appdata = local_path(os.getenv("APPDATA"))
    local = local_path(os.getenv("LOCALAPPDATA"))
    if appdata:
        for p in children(appdata / "Python"):
            if re.fullmatch(r"Python3\d+", p.name):
                yield p / "site-packages"
    if local:
        yield from children(local / "Programs" / "Python")
        yield from children(local / "uv" / "data" / "tools")
    yield from _registry_pythons()
    prefix = local_path(os.getenv("ProgramData"))
    if prefix:
        for name in ("Anaconda3", "Miniconda3", "Miniforge3"):
            yield prefix / name
            yield from children(prefix / name / "envs")
    for raw in os.getenv("PATH", "").split(os.pathsep)[:72]:
        p = local_path(raw)
        if p:
            yield p.parent if p.name.lower() in ("scripts", "bin") else p


def packages(app_root):
    seen = set()
    for value in islice(_roots(app_root), LIMIT):
        root = local_path(value)
        if not root:
            continue
        for parent in site_dirs(root):
            candidate = parent / PACKAGE
            key = os.path.normcase(str(candidate))
            if key not in seen:
                seen.add(key)
                if candidate.is_dir():
                    yield candidate


def cli_paths(exe_name):
    # No .cmd/.exe from PATH is ever invoked. Just show what the user already
    # has and explain why a terminal-only package is not a Python Agent SDK.
    names = ((exe_name, "codebuddy.exe", "codebuddy.cmd", "codebuddy-code.cmd", "codebuddy", "buddycn.exe")
             if os.name == "nt" else (exe_name, "codebuddy", "codebuddy-code", "buddycn"))
    dirs = [local_path(p) for p in os.getenv("PATH", "").split(os.pathsep)[:72]]
    for env, extensions in (
        ("APPDATA", ("npm",)), ("LOCALAPPDATA", ("CodeBuddy/bin", "Programs/CodeBuddy", "Programs/WorkBuddy Code")),
        ("USERPROFILE" if os.name == "nt" else "HOME", (".local/bin", ".codebuddy/bin"))):
        base = local_path(os.getenv(env))
        if base:
            dirs.extend(base / ext for ext in extensions)
    seen = set()
    for d in dirs:
        d = local_path(d)
        if not d:
            continue
        for n in dict.fromkeys(names):
            p = d / n
            if p.is_file() and str(d) not in seen:
                seen.add(str(d))
                yield p
                break


def package_version(package):
    try:
        with (package / "_version.py").open("rb") as stream:
            raw = stream.read(4096)
        m = re.search(rb'__version__\s*=\s*["\x27]([0-9.]{1,24})["\x27]', raw)
        return m.group(1).decode("ascii") if m else ""
    except OSError:
        return ""


def stamp(p):
    s = p.stat()
    return s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino


@lru_cache(maxsize=24)
def _exe_digest(p, fingerprint):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verified_executable(p, expected):
    try:
        resolved = local_path(p)
        if not resolved or resolved != p or not p.is_file() or p.is_symlink():
            return False
        s = stamp(p)
        return 25 * 1024**2 <= s[0] <= 256 * 1024**2 and _exe_digest(p, s) == expected and stamp(p) == s
    except OSError:
        return False


def checked_py(read):
    """One exact byte set. Unknown files or bytecode are never imported."""
    records = {}
    for name, (size, digest) in PY_FILES.items():
        data = read(name, size)
        if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("CodeBuddy SDK Python 文件未通过官方 SHA256 校验。")
        records[PACKAGE + "/" + name] = data
    return records


def read_package(package, name, size):
    path = package / name
    if local_path(path) != path or path.is_symlink():
        raise ValueError("不使用带有外部路径的 SDK 源文件。")
    with path.open("rb") as f:
        return f.read(size + 1)


@lru_cache(maxsize=16)
def _check_sources(package, fingerprint):
    return bool(checked_py(lambda name, size: read_package(package, name, size)))


def verify_package(candidate, version, exe_name, exe_hash):
    package = local_path(candidate)
    if not package or package != candidate or package.name != PACKAGE:
        raise ValueError("SDK 不在本机固定路径。")
    current = package_version(package)
    if current != version:
        raise ValueError(f"已找到 Python SDK {current or '（版本未知）'}，此版棋课仅支持已校验的 {version}。")
    try:
        _check_sources(package, tuple(stamp(package / name) for name in PY_FILES))
        exe = package / "bin" / exe_name
        if not verified_executable(exe, exe_hash):
            raise ValueError("已找到 Python SDK，但未验证到与官方版本匹配的 headless 程序。")
        return exe
    except OSError as exc:
        raise ValueError("此 Python SDK 缺文件或不可读取。") from exc


def selected_packages(value):
    root = local_path(value)
    if root:
        seen = set()
        for base in (root, root / ".venv", root / "venv", root / "sdk-demo" / ".venv"):
            for directory in site_dirs(base):
                package = directory / PACKAGE
                if package not in seen and package.is_dir():
                    seen.add(package)
                    yield package
