"""Tests for Ralph Loop management functions."""

from __future__ import annotations

from pathlib import Path

import pytest

from ralph_loop.loop import (
    ActiveLoopError,
    cancel_ralph_loop,
    check_completion,
    complete_ralph_loop,
    iterate_ralph_loop,
    resume_ralph_loop,
    run_iteration,
    setup_ralph_loop,
)
from ralph_loop.state import RalphState


class TestSetupRalphLoop:
    """Tests for setup_ralph_loop function."""

    def test_basic_setup(self, tmp_path: Path) -> None:
        """Test basic loop setup."""
        state_file = tmp_path / ".gemini" / "ralph-loop.local.md"

        state = setup_ralph_loop(
            prompt="Build a REST API",
            state_file=state_file,
            quiet=True,
        )

        assert state.active is True
        assert state.iteration == 1
        assert state.prompt == "Build a REST API"
        assert state_file.exists()

    def test_setup_with_options(self, tmp_path: Path) -> None:
        """Test setup with all options."""
        state_file = tmp_path / ".gemini" / "ralph-loop.local.md"

        state = setup_ralph_loop(
            prompt="Fix the auth bug",
            max_iterations=10,
            completion_promise="DONE",
            state_file=state_file,
            quiet=True,
        )

        assert state.max_iterations == 10
        assert state.completion_promise == "DONE"

    def test_setup_validation(self, tmp_path: Path) -> None:
        """Test invalid inputs raise ValueError."""
        state_file = tmp_path / "state.md"
        with pytest.raises(ValueError, match="Prompt cannot be empty"):
            setup_ralph_loop("   ", state_file=state_file, quiet=True)
        with pytest.raises(ValueError, match="non-negative"):
            setup_ralph_loop("Task", max_iterations=-1, state_file=state_file, quiet=True)

    def test_setup_active_guard(self, tmp_path: Path) -> None:
        """Test force=False raises ActiveLoopError when an active loop exists."""
        state_file = tmp_path / "state.md"
        setup_ralph_loop("First task", state_file=state_file, quiet=True)

        with pytest.raises(ActiveLoopError):
            setup_ralph_loop("Second task", state_file=state_file, quiet=True, force=False)

        overwritten = setup_ralph_loop("Second task", state_file=state_file, quiet=True, force=True)
        assert overwritten.prompt == "Second task"


class TestCancelAndCompleteRalphLoop:
    """Tests for cancel_ralph_loop and complete_ralph_loop functions."""

    def test_cancel_loop(self, tmp_path: Path) -> None:
        """Test canceling an active loop."""
        state_file = tmp_path / "state.md"
        setup_ralph_loop("Test task", state_file=state_file, quiet=True)

        result = cancel_ralph_loop(state_file=state_file, quiet=True)

        assert result is not None
        assert result.active is False

    def test_cancel_no_loop(self, tmp_path: Path) -> None:
        """Test canceling when no loop exists."""
        result = cancel_ralph_loop(state_file=tmp_path / "missing.md", quiet=True)
        assert result is None

    def test_complete_loop(self, tmp_path: Path) -> None:
        """Test marking a loop completed with a summary."""
        state_file = tmp_path / "state.md"
        setup_ralph_loop("Test task", state_file=state_file, quiet=True)

        result = complete_ralph_loop(summary="Shipped v1", state_file=state_file, quiet=True)

        assert result is not None
        assert result.active is False
        assert result.history[-1].summary == "Shipped v1"

        second = complete_ralph_loop(summary="Duplicate", state_file=state_file, quiet=True)
        assert second is not None
        assert len(second.history) == 1
        assert second.history[0].summary == "Shipped v1"

    def test_check_completion_inactive_loop_does_not_append_history(self, tmp_path: Path) -> None:
        """Test check_completion is idempotent once the loop is stopped."""
        state_file = tmp_path / "state.md"
        setup_ralph_loop("Test task", completion_promise="DONE", state_file=state_file, quiet=True)
        assert check_completion("<promise>DONE</promise>", state_file=state_file, summary="first")
        assert check_completion("<promise>DONE</promise>", state_file=state_file, summary="second")

        state = RalphState.from_file(state_file)
        assert state is not None
        assert [entry.summary for entry in state.history] == ["first"]


class TestIterateAndResume:
    """Tests for iterate_ralph_loop, run_iteration, and resume_ralph_loop."""

    def test_run_iteration(self, tmp_path: Path) -> None:
        """Test running iterations until max_iterations."""
        state_file = tmp_path / "state.md"
        setup_ralph_loop("Test task", max_iterations=3, state_file=state_file, quiet=True)

        state, should_continue = run_iteration(state_file, summary="step 1")
        assert state is not None
        assert should_continue is True
        assert state.iteration == 2

        state, should_continue = run_iteration(state_file, summary="step 2")
        assert state is not None
        assert should_continue is True
        assert state.iteration == 3

        state, should_continue = run_iteration(state_file, summary="step 3")
        assert state is not None
        assert should_continue is False
        assert state.iteration == 4
        assert state.active is False

    def test_iterate_when_stopped(self, tmp_path: Path) -> None:
        """Test iterating a stopped loop returns can_continue=False."""
        state_file = tmp_path / "state.md"
        setup_ralph_loop("Test task", state_file=state_file, quiet=True)
        cancel_ralph_loop(state_file=state_file, quiet=True)

        state, can_continue = iterate_ralph_loop("nope", state_file=state_file, quiet=True)
        assert state is not None
        assert can_continue is False
        assert state.iteration == 1

    def test_resume_loop(self, tmp_path: Path) -> None:
        """Test resuming a cancelled loop."""
        state_file = tmp_path / "state.md"
        setup_ralph_loop("Test task", max_iterations=2, state_file=state_file, quiet=True)
        cancel_ralph_loop(state_file=state_file, quiet=True)

        resumed = resume_ralph_loop(state_file=state_file, quiet=True)
        assert resumed is not None
        assert resumed.active is True

        already_active = resume_ralph_loop(state_file=state_file, quiet=True)
        assert already_active is not None
        assert already_active.active is True

    def test_resume_no_loop(self, tmp_path: Path) -> None:
        """Test resuming when no loop exists returns None."""
        assert resume_ralph_loop(state_file=tmp_path / "missing.md", quiet=True) is None


class TestCheckCompletion:
    """Tests for check_completion function."""

    def test_check_completion_true(self, tmp_path: Path) -> None:
        """Test when completion promise is met."""
        state_file = tmp_path / "state.md"
        setup_ralph_loop(
            "Test task",
            completion_promise="ALL DONE",
            state_file=state_file,
            quiet=True,
        )

        result = check_completion(
            "<promise>ALL DONE</promise>",
            state_file=state_file,
            summary="Verified promise",
        )
        assert result is True

        state = RalphState.from_file(state_file)
        assert state is not None
        assert state.active is False
        assert state.history[-1].summary == "Verified promise"

    def test_check_completion_false(self, tmp_path: Path) -> None:
        """Test when completion promise is not met."""
        state_file = tmp_path / "state.md"
        setup_ralph_loop(
            "Test task",
            completion_promise="ALL DONE",
            state_file=state_file,
            quiet=True,
        )

        result = check_completion("Still working...", state_file)
        assert result is False
