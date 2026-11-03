#!/usr/bin/env python3
"""Bootstrap one persistent NotebookLM login for future agents and sessions."""

from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
import venv
from contextlib import contextmanager
from pathlib import Path

from credentials import (
    CredentialError,
    account_path,
    app_root,
    auth_environment,
    checked_path,
    ensure_private_directory,
    protect_storage,
    storage_path,
    validate_storage,
)

LOGGER = logging.getLogger("notebooklm-project-memory")
SDK_VERSION = "0.8.6"


def runtime_python():
    runtime = checked_path(app_root() / "runtime")
    executable = runtime / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    checked_path(executable.parent)
    return executable


def run_command(command, profile="default", timeout=600):
    LOGGER.debug("執行登入流程子程序（不輸出命令參數或原始回應）。")
    return subprocess.run(
        [str(part) for part in command],
        env=auth_environment(profile),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def checked_command(command, profile="default", timeout=600):
    result = run_command(command, profile, timeout)
    if result.returncode:
        raise CredentialError(
            "安裝或登入子程序未成功。",
            "AUTH_SUBPROCESS_FAILED",
            "檢查網路、Python 與瀏覽器環境後重試；不顯示可能含憑證的原始輸出。",
        )
    return result


def runtime_ready(python):
    if not python.is_file():
        return False
    code = (
        "from importlib.metadata import version; "
        f"assert version('notebooklm-py') == '{SDK_VERSION}'; "
        "version('playwright'); version('filelock')"
    )
    return run_command([python, "-c", code], timeout=30).returncode == 0


def prepare_runtime(browser=None):
    python = runtime_python()
    if runtime_ready(python):
        return python
    if not python.exists():
        venv.EnvBuilder(with_pip=True).create(python.parent.parent)
    requirements = Path(__file__).with_name("requirements.txt")
    checked_command([python, "-m", "pip", "install", "-r", requirements, f"notebooklm-py[browser]=={SDK_VERSION}"])
    return python


def check_auth(python, profile="default"):
    path = validate_storage(profile)
    result = run_command(
        [python, "-m", "notebooklm", "--storage", path, "auth", "check", "--test", "--passive", "--json"],
        profile,
        timeout=90,
    )
    try:
        payload = json.loads(result.stdout)
    except (TypeError, ValueError):
        return False
    checks = payload.get("checks", {}) if isinstance(payload, dict) else {}
    return (
        result.returncode == 0
        and isinstance(payload, dict)
        and payload.get("status") == "ok"
        and isinstance(checks, dict)
        and checks.get("token_fetch") is True
    )


def login(python, profile="default", browser="chromium"):
    if browser == "chromium":
        ensure_private_directory(app_root() / "browsers")
        checked_command([python, "-m", "playwright", "install", "chromium"], profile)
    print("正在開啟瀏覽器，請在瀏覽器內完成 Google 登入；登入完成後會自動繼續。", file=sys.stderr)
    try:
        # The root flag prevents legacy-profile migration; login needs its own flag to save here.
        checked_command(
            [
                python,
                "-m",
                "notebooklm",
                "--storage",
                storage_path(profile),
                "login",
                "--storage",
                storage_path(profile),
                "--browser",
                browser,
            ],
            profile,
            timeout=360,
        )
    finally:
        protect_storage(profile)


@contextmanager
def private_umask():
    previous = os.umask(0o077)
    try:
        yield
    finally:
        os.umask(previous)


@contextmanager
def setup_lock():
    ensure_private_directory(app_root())
    path = checked_path(app_root() / ".setup.lock")
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as exc:
        raise CredentialError(
            "另一個登入設定程序仍在執行。",
            "AUTH_SETUP_BUSY",
            "等待該程序結束；若曾異常中止，確認沒有設定程序後再移除 .setup.lock。",
        ) from exc
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            output.write(str(os.getpid()))
        yield
    finally:
        path.unlink(missing_ok=True)


def result_details(profile, status):
    return {
        "profile": profile,
        "status": status,
        "storage_path": str(storage_path(profile)),
        "python_path": str(runtime_python()),
        "next_step": "在 main.py init 指定 --auth-profile；後續 sync/recall 會自動使用此 profile。",
    }


def verify_existing(python, profile):
    if not check_auth(python, profile):
        raise CredentialError(
            "登入驗證未通過，可能是憑證失效或網路問題。",
            "AUTH_CHECK_FAILED",
            f"先檢查網路再執行 --check；確定需要重新登入時，執行 setup_auth.py --profile {profile} --relogin。",
        )


def configure(args):
    protect_storage(args.profile)
    print("檢查 NotebookLM 執行環境…", file=sys.stderr)
    python = prepare_runtime(args.browser)
    if storage_path(args.profile).exists() and not args.relogin:
        verify_existing(python, args.profile)
        return result_details(args.profile, "reused")
    login(python, args.profile, args.browser)
    verify_existing(python, args.profile)
    return result_details(args.profile, "authenticated")


def execute(args):
    if sys.version_info < (3, 11):  # noqa: UP036 -- bootstrap may run before the repo's environment exists.
        raise CredentialError("需要 Python 3.11 或更新版本。", "PYTHON_VERSION")
    account_path(args.profile)
    if args.dry_run:
        details = result_details(args.profile, "dry_run")
        details.update({"action": "check" if args.check else "setup", "network_access": False, "writes": False})
        return details
    if args.check:
        python = runtime_python()
        if not runtime_ready(python):
            raise CredentialError("隔離執行環境尚未安裝。", "AUTH_RUNTIME_MISSING", "先執行 setup_auth.py。")
        verify_existing(python, args.profile)
        return result_details(args.profile, "valid")
    with private_umask(), setup_lock():
        return configure(args)


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--profile", default="default")
    result.add_argument("--browser", choices=("chromium", "chrome", "msedge"), default="chromium")
    modes = result.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true")
    modes.add_argument("--relogin", action="store_true")
    result.add_argument("--dry-run", action="store_true")
    result.add_argument("--json-output", action="store_true")
    result.add_argument(
        "--yes", "-y", action="store_true", help="Compatibility flag; browser login still requires the user."
    )
    result.add_argument("--verbose", "-v", action="store_true")
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING)
    try:
        result = {"success": True, "details": execute(args)}
    except CredentialError as exc:
        result = {"success": False, "error": exc.to_dict()}
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        error = CredentialError(
            f"無法完成登入設定（{type(exc).__name__}）。",
            "AUTH_SETUP_FAILED",
            "檢查網路、目錄權限、Python 與瀏覽器後重試；已保存的憑證不會寫入輸出。",
        )
        result = {"success": False, "error": error.to_dict()}
    print(json.dumps(result, ensure_ascii=False, indent=2 if args.json_output else None))
    return 0 if result["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
