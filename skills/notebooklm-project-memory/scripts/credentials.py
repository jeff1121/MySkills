"""Deterministic, account-scoped NotebookLM credential discovery."""

from __future__ import annotations

import os
import re
from contextlib import contextmanager
from pathlib import Path

PROFILE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")


class CredentialError(Exception):
    def __init__(self, message, error_code="CREDENTIAL_ERROR", remediation="執行 setup_auth.py 檢查登入設定。"):
        super().__init__(message)
        self.error_code = error_code
        self.remediation = remediation

    def to_dict(self):
        return {"error_code": self.error_code, "message": str(self), "remediation": self.remediation}


def app_root():
    return Path.home() / ".local" / "share" / "notebooklm-project-memory"


def checked_path(path):
    """Reject symlinks within this helper's managed tree without creating it."""
    root = app_root()
    try:
        relative = path.relative_to(root)
    except ValueError as exc:
        raise CredentialError("憑證路徑不在管理目錄內。", "AUTH_PATH_INVALID") from exc
    current = root
    for part in (None, *relative.parts):
        current = current if part is None else current / part
        if current.is_symlink():
            raise CredentialError("憑證管理路徑不可為 symlink。", "AUTH_SYMLINK")
    return path


def account_path(profile="default"):
    if not isinstance(profile, str) or not PROFILE.fullmatch(profile):
        raise CredentialError("登入 profile 必須為小寫英數與連字號，最多 64 字元。", "AUTH_PROFILE_INVALID")
    return checked_path(app_root() / "accounts" / profile)


def storage_path(profile="default"):
    return checked_path(account_path(profile) / "storage_state.json")


def require_private(path, profile="default"):
    if os.name == "posix" and path.stat().st_mode & 0o077:
        raise CredentialError(
            "憑證檔案或目錄權限過寬。",
            "AUTH_PERMISSIONS",
            f"重新執行 setup_auth.py --profile {profile} 修正權限，再使用 --check 驗證。",
        )


def validate_storage(profile="default"):
    path = storage_path(profile)
    if not path.is_file():
        raise CredentialError(
            "此 profile 尚未登入。", "AUTH_STORAGE_MISSING", f"執行 setup_auth.py --profile {profile}。"
        )
    for candidate in (app_root(), app_root() / "accounts", account_path(profile), path):
        require_private(candidate, profile)
    return path


def ensure_private_directory(path):
    checked_path(path)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "posix":
        path.chmod(0o700)
    return path


def protect_storage(profile="default"):
    path = storage_path(profile)
    if path.exists() and not path.is_file():
        raise CredentialError("憑證路徑必須是一般檔案。", "AUTH_PATH_INVALID")
    for directory in (app_root(), app_root() / "accounts", account_path(profile)):
        ensure_private_directory(directory)
    if path.exists() and os.name == "posix":
        path.chmod(0o600)
    return path


def auth_environment(profile="default"):
    environment = {key: value for key, value in os.environ.items() if not key.startswith("NOTEBOOKLM_")}
    environment["NOTEBOOKLM_HOME"] = str(account_path(profile))
    environment["PLAYWRIGHT_BROWSERS_PATH"] = str(checked_path(app_root() / "browsers"))
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return environment


@contextmanager
def scoped_auth(profile="default"):
    """Scope SDK environment for one CLI operation; never load cookies into output."""
    path = validate_storage(profile)
    environment = auth_environment(profile)
    keys = {key for key in os.environ if key.startswith("NOTEBOOKLM_")}
    keys.update(("NOTEBOOKLM_HOME", "PLAYWRIGHT_BROWSERS_PATH", "PYTHONDONTWRITEBYTECODE"))
    previous = {key: os.environ.get(key) for key in keys}
    try:
        for key in keys:
            if key in environment:
                os.environ[key] = environment[key]
            else:
                os.environ.pop(key, None)
        yield path
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
