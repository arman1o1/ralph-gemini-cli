"""
Ralph Loop - Iterative development loop extension for Gemini CLI.

A Python implementation of the Ralph technique for AI-assisted
iterative development.
"""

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
from ralph_loop.state import DEFAULT_STATE_FILE, HistoryEntry, RalphState

__version__ = "0.3.0"
__all__ = [
    "__version__",
    "DEFAULT_STATE_FILE",
    "ActiveLoopError",
    "RalphState",
    "HistoryEntry",
    "setup_ralph_loop",
    "cancel_ralph_loop",
    "complete_ralph_loop",
    "check_completion",
    "run_iteration",
    "iterate_ralph_loop",
    "resume_ralph_loop",
]
