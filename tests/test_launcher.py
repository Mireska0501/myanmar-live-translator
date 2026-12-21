import os
import subprocess
from pathlib import Path

LAUNCHER = Path(__file__).resolve().parents[1] / "start.sh"


def test_launcher_is_executable_and_valid_zsh():
    assert os.access(LAUNCHER, os.X_OK)
    result = subprocess.run(["zsh", "-n", str(LAUNCHER)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_launcher_help_works_from_any_directory(tmp_path):
    result = subprocess.run(
        [str(LAUNCHER), "--help"], cwd=tmp_path, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    assert "one-command launcher" in result.stdout
    assert "--setup" in result.stdout


def test_launcher_passes_cli_flags_through(tmp_path):
    result = subprocess.run(
        [str(LAUNCHER), "--list-devices"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert "in=" in result.stdout


def _fake_home(tmp_path):
    home = tmp_path / "home"
    (home / ".local" / "bin").mkdir(parents=True)
    return home


def test_launcher_install_creates_short_command_and_runs(tmp_path):
    home = _fake_home(tmp_path)
    env = {**os.environ, "HOME": str(home)}
    result = subprocess.run(
        [str(LAUNCHER), "--install"], cwd=tmp_path, env=env,
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    live = home / ".local" / "bin" / "live"
    assert live.is_symlink()
    assert live.resolve() == LAUNCHER
    assert (home / ".local" / "bin" / "myanmar-live-translator").is_symlink()
    # the short command itself must work from another directory
    run = subprocess.run(
        [str(live), "--help"], cwd=tmp_path, env=env,
        capture_output=True, text=True, timeout=30,
    )
    assert run.returncode == 0, run.stderr
    assert "one-command launcher" in run.stdout


def test_launcher_uninstall_removes_short_command(tmp_path):
    home = _fake_home(tmp_path)
    env = {**os.environ, "HOME": str(home)}
    subprocess.run(
        [str(LAUNCHER), "--install"], cwd=tmp_path, env=env,
        capture_output=True, text=True, timeout=30, check=True,
    )
    result = subprocess.run(
        [str(LAUNCHER), "--uninstall"], cwd=tmp_path, env=env,
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert not (home / ".local" / "bin" / "live").exists()
    assert not (home / ".local" / "bin" / "myanmar-live-translator").exists()


def test_launcher_uninstall_leaves_foreign_files(tmp_path):
    home = _fake_home(tmp_path)
    foreign = home / ".local" / "bin" / "live"
    foreign.write_text("#!/bin/sh\necho other\n")
    env = {**os.environ, "HOME": str(home)}
    result = subprocess.run(
        [str(LAUNCHER), "--uninstall"], cwd=tmp_path, env=env,
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert foreign.exists() and not foreign.is_symlink()
