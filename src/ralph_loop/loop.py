"""
Loop management for Ralph Loop.

Provides functions for setting up, running, completing, and canceling loops.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

from ralph_loop.state import DEFAULT_STATE_FILE, RalphState


class ActiveLoopError(RuntimeError):
    """Raised when attempting to start a loop while another loop is already active."""


def setup_ralph_loop(
    prompt: str,
    max_iterations: int = 0,
    completion_promise: str | None = None,
    state_file: Path | str = DEFAULT_STATE_FILE,
    quiet: bool = False,
    force: bool = True,
) -> RalphState:
    """
    Set up a new Ralph loop.

    Args:
        prompt: The task prompt
        max_iterations: Max iterations (0 = unlimited)
        completion_promise: Phrase that signals completion
        state_file: Path to the state file
        quiet: If True, suppress output
        force: If False, raise ActiveLoopError if an active loop already exists

    Returns:
        The created RalphState

    Raises:
        ValueError: If prompt is empty or max_iterations is negative
        ActiveLoopError: If force is False and an active loop already exists
    """
    if not prompt.strip():
        raise ValueError("Prompt cannot be empty")
    if max_iterations < 0:
        raise ValueError("max_iterations must be non-negative")

    if not force:
        existing = RalphState.from_file(state_file)
        if existing is not None and existing.active:
            raise ActiveLoopError(
                f"An active Ralph loop already exists at {state_file} "
                f"(iteration {existing.iteration}). "
                "Cancel it first or pass --force to overwrite."
            )

    state = RalphState(
        active=True,
        iteration=1,
        max_iterations=max_iterations,
        completion_promise=completion_promise,
        started_at=datetime.now(timezone.utc),
        prompt=prompt.strip(),
    )

    state.save(state_file)

    if not quiet:
        _print_activation(state, state_file)

    return state


def cancel_ralph_loop(
    state_file: Path | str = DEFAULT_STATE_FILE,
    quiet: bool = False,
) -> RalphState | None:
    """
    Cancel an active Ralph loop.

    Args:
        state_file: Path to the state file
        quiet: If True, suppress output

    Returns:
        The final state, or None if no loop was found
    """
    state = RalphState.from_file(state_file)

    if state is None:
        if not quiet:
            print("❌ No active Ralph loop found", file=sys.stderr)
            print(f"   State file not found: {state_file}", file=sys.stderr)
        return None

    state.active = False
    state.save(state_file)

    if not quiet:
        print("✅ Ralph loop cancelled")
        print()
        print(f"Final iteration: {state.iteration}")
        print(f"State file: {state_file}")

    return state


def complete_ralph_loop(
    summary: str = "",
    state_file: Path | str = DEFAULT_STATE_FILE,
    quiet: bool = False,
) -> RalphState | None:
    """
    Mark a Ralph loop as completed with an optional summary.

    Args:
        summary: Optional completion summary to append to history
        state_file: Path to the state file
        quiet: If True, suppress output

    Returns:
        The completed state, or None if no loop was found
    """
    state = RalphState.from_file(state_file)

    if state is None:
        if not quiet:
            print("❌ No Ralph loop found", file=sys.stderr)
            print(f"   State file not found: {state_file}", file=sys.stderr)
        return None

    if not state.active:
        if not quiet:
            print("ℹ️ Loop is already stopped")
        return state

    state.complete(summary=summary)
    state.save(state_file)

    if not quiet:
        print("🏁 Ralph loop completed")
        print(f"   Final iteration: {state.iteration}")
        if summary:
            print(f"   Summary: {summary}")

    return state


def iterate_ralph_loop(
    summary: str = "",
    state_file: Path | str = DEFAULT_STATE_FILE,
    quiet: bool = False,
) -> tuple[RalphState | None, bool]:
    """
    Advance to the next iteration of the loop.

    Args:
        summary: Optional summary of what was accomplished
        state_file: Path to the state file
        quiet: If True, suppress output

    Returns:
        Tuple of (state, can_continue)
    """
    state = RalphState.from_file(state_file)

    if state is None:
        if not quiet:
            print("❌ No active Ralph loop found", file=sys.stderr)
        return None, False

    if not state.should_continue():
        if not quiet:
            print("⏹️ Loop is not active or has reached max iterations")
        return state, False

    can_continue = state.increment_iteration(summary)
    state.save(state_file)

    if not quiet:
        progress = f" ({state.progress_percent}%)" if state.progress_percent is not None else ""
        print(f"📈 Advanced to iteration {state.iteration}{progress}")
        if summary:
            print(f"   Summary: {summary}")
        if not can_continue:
            print("⏹️ Max iterations reached, loop stopped")

    return state, can_continue


def resume_ralph_loop(
    state_file: Path | str = DEFAULT_STATE_FILE,
    quiet: bool = False,
) -> RalphState | None:
    """
    Resume a stopped Ralph loop.

    Args:
        state_file: Path to the state file
        quiet: If True, suppress output

    Returns:
        The resumed state, or None if no loop found
    """
    state = RalphState.from_file(state_file)

    if state is None:
        if not quiet:
            print("❌ No Ralph loop found to resume", file=sys.stderr)
        return None

    if state.active:
        if not quiet:
            print("ℹ️ Loop is already active")
        return state

    if state.resume():
        state.save(state_file)
        if not quiet:
            print("▶️ Ralph loop resumed!")
            print(f"   Continuing from iteration {state.iteration}")
        return state

    if not quiet:
        print("❌ Could not resume loop")
    return None


def run_iteration(
    state_file: Path | str = DEFAULT_STATE_FILE,
    summary: str = "",
) -> tuple[RalphState | None, bool]:
    """
    Run a single iteration of the loop (backwards compatible).

    This increments the iteration counter and checks if the loop should continue.

    Args:
        state_file: Path to the state file
        summary: Optional summary of work done

    Returns:
        Tuple of (state, should_continue)
    """
    return iterate_ralph_loop(summary=summary, state_file=state_file, quiet=True)


def check_completion(
    output: str,
    state_file: Path | str = DEFAULT_STATE_FILE,
    summary: str = "",
) -> bool:
    """
    Check if the output signals completion.

    Args:
        output: The output text to check
        state_file: Path to the state file
        summary: Optional summary to record if the promise is fulfilled

    Returns:
        True if the loop should end (promise fulfilled or no loop exists)
    """
    state = RalphState.from_file(state_file)

    if state is None or not state.active:
        return True

    if state.check_promise(output):
        state.complete(summary=summary)
        state.save(state_file)
        return True

    return False


def _print_activation(state: RalphState, state_file: Path | str) -> None:
    """Print activation message."""
    max_iter_display = str(state.max_iterations) if state.max_iterations > 0 else "unlimited"
    promise_display = state.completion_promise if state.completion_promise else "none"

    print("🔄 Ralph loop activated!")
    print()
    print(f"Iteration: {state.iteration}")
    print(f"Max iterations: {max_iter_display}")
    print(f"Completion promise: {promise_display}")
    print()
    print(f"To monitor: ralph status (state file: {state_file})")
    print("To cancel: ralph cancel")
    print()
    print(state.prompt)

    if state.completion_promise:
        print()
        print(f"To complete, output: <promise>{state.completion_promise}</promise>")
        print("Only when the statement is genuinely TRUE!")
