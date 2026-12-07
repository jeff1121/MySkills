"""Credential lifecycle checks using temporary homes and fake subprocesses only."""

import importlib.util
import json
import os
import socket
import stat
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def auth(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    scripts = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(scripts))
    modules = []
    for name, filename in (("credentials", "credentials.py"), ("setup_auth_under_test", "setup_auth.py")):
        spec = importlib.util.spec_from_file_location(name, scripts / filename)
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, module)
        spec.loader.exec_module(module)
        modules.append(module)
    return SimpleNamespace(credentials=modules[0], setup=modules[1], home=tmp_path)


def saved_session(auth, profile="default"):
    path = auth.credentials.storage_path(profile)
    for directory in (auth.credentials.app_root(), path.parent.parent, path.parent):
        directory.mkdir(parents=True, exist_ok=True)
        directory.chmod(0o700)
    path.write_text('{"cookies": []}', encoding="utf-8")
    path.chmod(0o600)
    return path


def snapshot(directory):
    return {str(path.relative_to(directory)): path.read_bytes() for path in directory.rglob("*") if path.is_file()}


def fake_runtime(auth):
    python = auth.credentials.app_root() / "runtime" / "bin" / "python"
    python.parent.mkdir(parents=True, exist_ok=True)
    python.touch()
    return python


def test_fixed_discovery_does_not_depend_on_session_environment(auth, monkeypatch):
    expected = auth.home / ".local/share/notebooklm-project-memory/accounts/default/storage_state.json"
    assert auth.credentials.storage_path() == expected
    monkeypatch.setenv("NOTEBOOKLM_HOME", "/different/session")
    monkeypatch.setenv("NOTEBOOKLM_PROFILE", "unrelated")
    assert auth.credentials.storage_path() == expected
    assert not expected.exists()


def test_profiles_are_isolated_without_creating_files(auth):
    default = auth.credentials.storage_path()
    work = auth.credentials.storage_path("work")
    assert default != work
    assert work.parent.name == "work"
    assert not list(auth.home.iterdir())


@pytest.mark.parametrize("profile", ["../escape", "/absolute", "a/b", "", "with space"])
def test_invalid_profiles_cannot_escape_credential_root(auth, profile):
    with pytest.raises(auth.credentials.CredentialError):
        auth.credentials.storage_path(profile)
    assert not list(auth.home.iterdir())


def test_auth_environment_removes_ambient_credentials_and_commands(auth, monkeypatch):
    monkeypatch.setenv("NOTEBOOKLM_AUTH_JSON", "SECRET_COOKIE_SENTINEL")
    monkeypatch.setenv("NOTEBOOKLM_REFRESH_CMD", "UNEXPECTED_COMMAND")
    monkeypatch.setenv("NOTEBOOKLM_HOME", "/wrong/account")
    monkeypatch.setenv("SOME_UNRELATED_SETTING", "keep-me")
    env = auth.credentials.auth_environment("work")
    assert "NOTEBOOKLM_AUTH_JSON" not in env
    assert "NOTEBOOKLM_REFRESH_CMD" not in env
    assert env["NOTEBOOKLM_HOME"] == str(auth.credentials.storage_path("work").parent)
    assert env["SOME_UNRELATED_SETTING"] == "keep-me"
    assert os.environ["NOTEBOOKLM_AUTH_JSON"] == "SECRET_COOKIE_SENTINEL"


def test_scoped_auth_uses_selected_profile_and_restores_environment(auth, monkeypatch):
    path = saved_session(auth, "work")
    monkeypatch.setenv("NOTEBOOKLM_AUTH_JSON", "OLD_SESSION_SECRET")
    original = dict(os.environ)
    with pytest.raises(RuntimeError), auth.credentials.scoped_auth("work") as selected:
        assert selected == path
        assert "NOTEBOOKLM_AUTH_JSON" not in os.environ
        raise RuntimeError("caller failed")
    assert dict(os.environ) == original


def test_missing_credentials_do_not_fall_back_to_unrelated_default(auth, monkeypatch):
    monkeypatch.setenv("NOTEBOOKLM_AUTH_JSON", "UNRELATED_SECRET")
    with pytest.raises(auth.credentials.CredentialError), auth.credentials.scoped_auth("work"):
        pytest.fail("An absent managed profile must not use ambient credentials")
    assert not list(auth.home.iterdir())


def test_storage_symlink_is_rejected(auth):
    path = saved_session(auth)
    outside = auth.home / "outside.json"
    outside.write_text("unrelated", encoding="utf-8")
    path.unlink()
    path.symlink_to(outside)
    with pytest.raises(auth.credentials.CredentialError), auth.credentials.scoped_auth():
        pytest.fail("Must reject symlinked authentication material")
    assert outside.read_text() == "unrelated"


def test_profile_directory_symlink_is_rejected(auth):
    path = auth.credentials.storage_path("work")
    outside = auth.home / "outside"
    outside.mkdir()
    path.parent.parent.mkdir(parents=True)
    path.parent.symlink_to(outside, target_is_directory=True)
    with pytest.raises(auth.credentials.CredentialError):
        auth.credentials.storage_path("work")
    assert not list(outside.iterdir())


@pytest.mark.skipif(os.name == "nt", reason="POSIX permission bits")
def test_insecure_storage_is_rejected_without_changing_it(auth):
    path = saved_session(auth)
    path.chmod(0o644)
    with pytest.raises(auth.credentials.CredentialError), auth.credentials.scoped_auth():
        pytest.fail("Credential read must not silently accept world-readable state")
    assert stat.S_IMODE(path.stat().st_mode) == 0o644


@pytest.mark.skipif(os.name == "nt", reason="POSIX permission bits")
def test_protect_storage_restricts_file_and_managed_directories(auth):
    path = saved_session(auth)
    path.chmod(0o644)
    path.parent.chmod(0o755)
    auth.credentials.protect_storage("default")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


def test_dry_run_never_installs_logs_in_or_creates_directories(auth, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("dry-run must not run subprocesses")

    monkeypatch.setattr(auth.setup.subprocess, "run", forbidden)
    args = auth.setup.parser().parse_args(["--dry-run"])
    auth.setup.execute(args)
    assert not list(auth.home.iterdir())


def test_check_without_runtime_never_installs_or_creates_directories(auth, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("--check must not install or launch subprocess without runtime")

    monkeypatch.setattr(auth.setup.subprocess, "run", forbidden)
    assert auth.setup.main(["--check"]) != 0
    assert not list(auth.home.iterdir())


def test_first_setup_creates_private_state_and_then_verifies(auth, monkeypatch):
    calls = []
    monkeypatch.setattr(auth.setup, "prepare_runtime", lambda browser: Path("/fake/python"))

    def login(python, profile, browser):
        calls.append(("login", profile, browser))
        path = auth.credentials.storage_path(profile)
        path.write_text('{"cookies": []}', encoding="utf-8")
        auth.credentials.protect_storage(profile)

    def check(python, profile):
        calls.append(("check", profile))
        return auth.credentials.storage_path(profile).exists()

    monkeypatch.setattr(auth.setup, "login", login)
    monkeypatch.setattr(auth.setup, "check_auth", check)
    result = auth.setup.execute(auth.setup.parser().parse_args(["--profile", "work"]))
    assert result["status"] == "authenticated"
    assert calls == [("login", "work", "chromium"), ("check", "work")]
    assert not (auth.credentials.app_root() / ".setup.lock").exists()
    if os.name == "posix":
        assert stat.S_IMODE(Path(result["storage_path"]).stat().st_mode) == 0o600


def test_valid_saved_credentials_skip_browser_login(auth, monkeypatch):
    path = saved_session(auth)
    original = path.read_bytes()
    monkeypatch.setattr(auth.setup, "prepare_runtime", lambda browser: Path("/fake/python"))
    monkeypatch.setattr(auth.setup, "check_auth", lambda python, profile: True)
    monkeypatch.setattr(auth.setup, "login", lambda *args: pytest.fail("Valid credentials should be reused"))
    result = auth.setup.execute(auth.setup.parser().parse_args([]))
    assert result["status"] == "reused"
    assert path.read_bytes() == original


def test_failed_saved_credential_check_requires_explicit_relogin(auth, monkeypatch):
    path = saved_session(auth)
    original = path.read_bytes()
    monkeypatch.setattr(auth.setup, "prepare_runtime", lambda browser: Path("/fake/python"))
    monkeypatch.setattr(auth.setup, "check_auth", lambda python, profile: False)
    monkeypatch.setattr(auth.setup, "login", lambda *args: pytest.fail("Failed checks must not replace account"))
    with pytest.raises(auth.credentials.CredentialError) as caught:
        auth.setup.execute(auth.setup.parser().parse_args([]))
    assert caught.value.error_code == "AUTH_CHECK_FAILED"
    assert "--relogin" in caught.value.remediation
    assert path.read_bytes() == original
    assert not (auth.credentials.app_root() / ".setup.lock").exists()


def test_explicit_relogin_invokes_browser_even_with_existing_state(auth, monkeypatch):
    saved_session(auth)
    calls = []
    monkeypatch.setattr(auth.setup, "prepare_runtime", lambda browser: Path("/fake/python"))
    monkeypatch.setattr(auth.setup, "check_auth", lambda python, profile: True)
    monkeypatch.setattr(auth.setup, "login", lambda *args: calls.append(args))
    result = auth.setup.execute(auth.setup.parser().parse_args(["--relogin", "--browser", "chrome"]))
    assert result["status"] == "authenticated"
    assert calls == [(Path("/fake/python"), "default", "chrome")]


def test_check_preserves_files_and_does_not_install_or_login(auth, monkeypatch):
    saved_session(auth)
    fake_runtime(auth)
    before = snapshot(auth.home)
    monkeypatch.setattr(auth.setup, "runtime_ready", lambda python: True)
    monkeypatch.setattr(auth.setup, "check_auth", lambda python, profile: True)
    monkeypatch.setattr(auth.setup, "prepare_runtime", lambda *args: pytest.fail("check must not install"))
    monkeypatch.setattr(auth.setup, "login", lambda *args: pytest.fail("check must not login"))
    result = auth.setup.execute(auth.setup.parser().parse_args(["--check"]))
    assert result["status"] == "valid"
    assert snapshot(auth.home) == before


def test_passive_check_uses_explicit_storage_and_sanitized_environment(auth, monkeypatch):
    path = saved_session(auth, "work")
    calls = []
    monkeypatch.setenv("NOTEBOOKLM_AUTH_JSON", "SECRET_COOKIE_SENTINEL")

    def run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0, stdout='{"status":"ok","checks":{"token_fetch":true}}')

    monkeypatch.setattr(auth.setup.subprocess, "run", run)
    assert auth.setup.check_auth(Path("/fake/python"), "work") is True
    command, options = calls[0]
    assert command[3:] == ["--storage", str(path), "auth", "check", "--test", "--passive", "--json"]
    assert "NOTEBOOKLM_AUTH_JSON" not in options["env"]
    assert options["capture_output"] is True
    assert options["check"] is False


@pytest.mark.parametrize(
    "code,payload",
    [
        (1, {"status": "ok", "checks": {"token_fetch": True}}),
        (0, {"status": "error", "checks": {"token_fetch": True}}),
        (0, {"status": "ok", "checks": {"token_fetch": False}}),
        (0, {"status": "ok", "checks": {"token_fetch": "true"}}),
        (0, {"status": "ok"}),
        (0, []),
    ],
)
def test_auth_check_requires_success_and_real_token_fetch(auth, monkeypatch, code, payload):
    saved_session(auth)
    response = SimpleNamespace(returncode=code, stdout=json.dumps(payload))
    monkeypatch.setattr(auth.setup.subprocess, "run", lambda *args, **kwargs: response)
    assert auth.setup.check_auth(Path("/fake/python")) is False


def test_login_storage_flag_is_present_at_root_and_login_boundaries(auth, monkeypatch):
    saved_session(auth, "work")
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(auth.setup.subprocess, "run", run)
    auth.setup.login(Path("/fake/python"), "work", "chrome")
    path = str(auth.credentials.storage_path("work"))
    assert calls[0][0][3:] == ["--storage", path, "login", "--storage", path, "--browser", "chrome"]
    assert len(calls) == 1
    assert calls[0][1]["capture_output"] is True


def test_chromium_install_only_occurs_for_requested_chromium_login(auth, monkeypatch):
    saved_session(auth)
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(auth.setup.subprocess, "run", run)
    auth.setup.login(Path("/fake/python"), "default", "chromium")
    assert calls[0][1:] == ["-m", "playwright", "install", "chromium"]
    assert calls[1][5] == "login"


def test_subprocess_secret_output_never_reaches_user_result(auth, monkeypatch, capsys):
    saved_session(auth)
    monkeypatch.setattr(auth.setup, "prepare_runtime", lambda browser: Path("/fake/python"))
    response = SimpleNamespace(returncode=1, stdout="PRIVATE_COOKIE_SENTINEL", stderr="PRIVATE_COOKIE_SENTINEL")
    monkeypatch.setattr(auth.setup.subprocess, "run", lambda *args, **kwargs: response)
    assert auth.setup.main(["--relogin", "--browser", "chrome"]) == 1
    captured = capsys.readouterr()
    assert "PRIVATE_COOKIE_SENTINEL" not in captured.out + captured.err
    assert json.loads(captured.out)["success"] is False


def test_timeout_error_does_not_render_captured_credential_output(auth, monkeypatch, capsys):
    saved_session(auth)
    monkeypatch.setattr(auth.setup, "prepare_runtime", lambda browser: Path("/fake/python"))

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("command", 90, output="PRIVATE_COOKIE_SENTINEL")

    monkeypatch.setattr(auth.setup.subprocess, "run", timeout)
    assert auth.setup.main(["--relogin", "--browser", "chrome"]) == 1
    captured = capsys.readouterr()
    assert "PRIVATE_COOKIE_SENTINEL" not in captured.out + captured.err


@pytest.fixture
def sdk_cli(monkeypatch):
    pytest.importorskip("notebooklm")
    from click.testing import CliRunner
    from notebooklm.notebooklm_cli import cli

    for key in tuple(os.environ):
        if key.startswith("NOTEBOOKLM_"):
            monkeypatch.delenv(key)

    def forbid_network(*args, **kwargs):
        pytest.fail("SDK contract checks must never access the network")

    monkeypatch.setattr(socket.socket, "connect", forbid_network)
    monkeypatch.setattr(socket, "getaddrinfo", forbid_network)

    def run(command, **kwargs):
        result = CliRunner().invoke(cli, command[3:], env=kwargs["env"])
        return SimpleNamespace(returncode=result.exit_code, stdout=result.output, stderr="")

    return run


def test_sdk_aborted_login_preserves_managed_credential_path(auth, monkeypatch, sdk_cli):
    from notebooklm.cli import session_cmd

    path = saved_session(auth, "work")
    original = path.read_bytes()
    reached_browser = []

    def abort_login(*args, **kwargs):
        reached_browser.append(True)
        raise RuntimeError("Simulated user-aborted login")

    monkeypatch.setattr(session_cmd, "_run_playwright_login", abort_login)
    monkeypatch.setattr(auth.setup.subprocess, "run", sdk_cli)
    with pytest.raises(auth.credentials.CredentialError):
        auth.setup.login(Path("/fake/python"), "work", "chrome")
    assert reached_browser == [True]
    assert path.read_bytes() == original
    assert not (path.parent / "profiles").exists()


def test_sdk_passive_check_does_not_migrate_or_modify_auth_state(auth, monkeypatch, sdk_cli):
    saved_session(auth)
    before = snapshot(auth.home)
    modes_before = {str(path): stat.S_IMODE(path.stat().st_mode) for path in auth.home.rglob("*")}
    monkeypatch.setattr(auth.setup.subprocess, "run", sdk_cli)
    assert auth.setup.check_auth(Path("/fake/python")) is False
    assert snapshot(auth.home) == before
    assert {str(path): stat.S_IMODE(path.stat().st_mode) for path in auth.home.rglob("*")} == modes_before


def test_storage_directory_is_rejected_without_changing_mode(auth):
    path = auth.credentials.storage_path()
    path.mkdir(parents=True)
    path.chmod(0o755)
    with pytest.raises(auth.credentials.CredentialError):
        auth.credentials.protect_storage()
    assert path.is_dir()
    assert stat.S_IMODE(path.stat().st_mode) == 0o755


def test_runtime_bin_symlink_is_rejected(auth):
    outside = auth.home / "external-bin"
    outside.mkdir()
    runtime = auth.credentials.app_root() / "runtime"
    runtime.mkdir(parents=True)
    (runtime / ("Scripts" if os.name == "nt" else "bin")).symlink_to(outside, target_is_directory=True)
    with pytest.raises(auth.credentials.CredentialError):
        auth.setup.runtime_python()
