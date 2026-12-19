"""Tests for Ralph Loop CLI entry points."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ralph_loop import __version__
from ralph_loop.cli import cancel_loop, main, start_loop


class TestCliLifecycle:
    """End-to-end CLI tests using isolated state files."""

    def test_version_flag(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Test --version prints current package version."""
        with pytest.raises(SystemExit) as exc:
            main(["--version"])
        assert exc.value.code == 0
        captured = capsys.readouterr()
        assert __version__ in captured.out

    def test_entry_point_version_flags(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Test ralph-loop and ralph-cancel support --version."""
        for fn in (start_loop, cancel_loop):
            with pytest.raises(SystemExit) as exc:
                fn(["--version"])
            assert exc.value.code == 0
            assert __version__ in capsys.readouterr().out

    def test_start_iterate_status_history_check_json(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test full lifecycle through CLI with --json and --state-file."""
        state_file = str(tmp_path / "loop.md")

        # Start
        assert (
            main(
                [
                    "start",
                    "Build",
                    "CLI",
                    "-m",
                    "5",
                    "-p",
                    "ALL TESTS PASS",
                    "--state-file",
                    state_file,
                    "--json",
                ]
            )
            == 0
        )
        start_data = json.loads(capsys.readouterr().out)
        assert start_data["ok"] is True
        assert start_data["state"]["prompt"] == "Build CLI"
        assert start_data["state"]["max_iterations"] == 5

        # Guard against overwriting active loop without --force
        assert main(["start", "New task", "--state-file", state_file, "--json"]) == 1
        err_data = json.loads(capsys.readouterr().out)
        assert err_data["ok"] is False
        assert "already exists" in err_data["error"]

        # Iterate
        assert (
            main(
                [
                    "iterate",
                    "-s",
                    'Implemented "parser" step',
                    "--state-file",
                    state_file,
                    "--json",
                ]
            )
            == 0
        )
        iter_data = json.loads(capsys.readouterr().out)
        assert iter_data["ok"] is True
        assert iter_data["can_continue"] is True
        assert iter_data["state"]["iteration"] == 2

        # Status
        assert main(["status", "--state-file", state_file, "--json"]) == 0
        status_data = json.loads(capsys.readouterr().out)
        assert status_data["exists"] is True
        assert status_data["state"]["active"] is True

        # History
        assert main(["history", "--state-file", state_file, "--json"]) == 0
        hist_data = json.loads(capsys.readouterr().out)
        assert hist_data["exists"] is True
        assert hist_data["history"][0]["summary"] == 'Implemented "parser" step'

        # Check (miss)
        assert main(["check", "not done yet", "--state-file", state_file, "--json"]) == 1
        miss_data = json.loads(capsys.readouterr().out)
        assert miss_data["matched"] is False
        assert miss_data["state"]["active"] is True

        # Check (match)
        assert (
            main(
                [
                    "check",
                    "<promise>ALL TESTS PASS</promise>",
                    "-s",
                    "Done!",
                    "--state-file",
                    state_file,
                    "--json",
                ]
            )
            == 0
        )
        hit_data = json.loads(capsys.readouterr().out)
        assert hit_data["matched"] is True
        assert hit_data["state"]["active"] is False
        assert len(hit_data["state"]["history"]) == 2

        # Re-checking an already-stopped loop does not duplicate history
        assert (
            main(
                [
                    "check",
                    "<promise>ALL TESTS PASS</promise>",
                    "-s",
                    "Duplicate!",
                    "--state-file",
                    state_file,
                    "--json",
                ]
            )
            == 0
        )
        repeat_data = json.loads(capsys.readouterr().out)
        assert repeat_data["matched"] is True
        assert len(repeat_data["state"]["history"]) == 2

    def test_cp1252_stdout_does_not_crash_cli(self, tmp_path: Path) -> None:
        """Test CLI handles Unicode prompts and emojis under legacy cp1252 stdout."""
        state_file = str(tmp_path / "loop.md")
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "cp1252"
        env.pop("PYTHONUTF8", None)

        for cmd in (
            [sys.executable, "-m", "ralph_loop", "start", "Fix ∞ bug", "--state-file", state_file],
            [sys.executable, "-m", "ralph_loop", "status", "--state-file", state_file],
        ):
            result = subprocess.run(cmd, env=env, capture_output=True, check=False)
            assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")

        miss = subprocess.run(
            [sys.executable, "-m", "ralph_loop", "check", "nope", "--state-file", state_file],
            env=env,
            capture_output=True,
            check=False,
        )
        assert miss.returncode == 1
        assert "UnicodeEncodeError" not in miss.stderr.decode("utf-8", errors="replace")

    def test_check_reads_from_stdin(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Test `ralph check` reads completion text from stdin when no text args given."""
        state_file = str(tmp_path / "loop.md")
        assert (
            main(["start", "Stdin task", "-p", "SHIP IT", "--state-file", state_file, "--json"])
            == 0
        )
        capsys.readouterr()

        monkeypatch.setattr("sys.stdin", io.StringIO("Output...\n<promise>SHIP IT</promise>\n"))
        assert main(["check", "--state-file", state_file, "--json"]) == 0
        data = json.loads(capsys.readouterr().out)
        assert data["matched"] is True

    def test_complete_cancel_resume_and_force_overwrite(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test complete, cancel, resume, and --force overwrite via direct entry points."""
        state_file = str(tmp_path / "loop.md")

        assert start_loop(["Initial", "task", "--state-file", state_file]) == 0
        capsys.readouterr()

        assert cancel_loop(["--state-file", state_file]) == 0
        assert "cancelled" in capsys.readouterr().out.lower()

        assert main(["resume", "--state-file", state_file]) == 0
        assert "resumed" in capsys.readouterr().out.lower()

        assert start_loop(["Replaced", "task", "--force", "--state-file", state_file]) == 0
        assert "Replaced task" in capsys.readouterr().out

        assert main(["complete", "-s", "Finished", "--state-file", state_file]) == 0
        assert "completed" in capsys.readouterr().out.lower()

    def test_status_and_history_when_missing(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test informational status/history output when no state file exists."""
        missing = str(tmp_path / "does-not-exist.md")
        assert main(["status", "--state-file", missing]) == 0
        assert "No active Ralph loop" in capsys.readouterr().out

        assert main(["history", "--state-file", missing]) == 0
        assert "No Ralph loop found" in capsys.readouterr().out
