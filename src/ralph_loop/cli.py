"""
CLI interface for Ralph Loop.

Provides command-line entry points for managing Ralph loops.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ralph_loop import __version__
from ralph_loop.loop import (
    ActiveLoopError,
    cancel_ralph_loop,
    complete_ralph_loop,
    iterate_ralph_loop,
    resume_ralph_loop,
    setup_ralph_loop,
)
from ralph_loop.state import DEFAULT_STATE_FILE, RalphState


def _add_common_options(parser: argparse.ArgumentParser) -> None:
    """Register shared CLI options on a parser."""
    parser.add_argument(
        "--state-file",
        type=str,
        default=DEFAULT_STATE_FILE,
        metavar="PATH",
        help=f"Path to the loop state file (default: {DEFAULT_STATE_FILE})",
    )
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON output",
    )


def _add_start_options(parser: argparse.ArgumentParser) -> None:
    """Register start/loop options shared between `ralph start` and `ralph-loop`."""
    parser.add_argument(
        "prompt",
        nargs="+",
        help="Task prompt describing what to accomplish",
    )
    parser.add_argument(
        "--max-iterations",
        "-m",
        type=int,
        default=0,
        metavar="N",
        help="Maximum iterations before auto-stop (0 = unlimited)",
    )
    parser.add_argument(
        "--completion-promise",
        "-p",
        type=str,
        default=None,
        metavar="TEXT",
        help="Phrase that signals task completion",
    )
    parser.add_argument(
        "--force",
        "-f",
        action="store_true",
        help="Overwrite an already-active Ralph loop",
    )


def _ensure_utf8_stdio() -> None:
    """Reconfigure standard output/error streams to UTF-8 on legacy encodings (e.g. cp1252)."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            encoding = (stream.encoding or "").lower().replace("_", "-")
            if encoding != "utf-8":
                stream.reconfigure(encoding="utf-8", errors="replace")


def _emit_json(payload: dict[str, Any]) -> None:
    """Print a compact, deterministic JSON payload to stdout."""
    print(json.dumps(payload, ensure_ascii=False))


def _handle_start(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """Execute the start/ralph-loop flow."""
    prompt = " ".join(args.prompt)
    if not prompt.strip():
        parser.error("Prompt cannot be empty")
    if args.max_iterations < 0:
        parser.error("--max-iterations must be non-negative")

    try:
        state = setup_ralph_loop(
            prompt=prompt,
            max_iterations=args.max_iterations,
            completion_promise=args.completion_promise,
            state_file=args.state_file,
            quiet=args.as_json,
            force=args.force,
        )
    except UnicodeEncodeError:
        raise
    except (ValueError, ActiveLoopError) as e:
        if args.as_json:
            _emit_json({"ok": False, "error": str(e), "state_file": str(args.state_file)})
        else:
            print(f"Error: {e}", file=sys.stderr)
        return 1

    if args.as_json:
        _emit_json({"ok": True, "state_file": str(args.state_file), "state": state.to_dict()})
    return 0


def _handle_cancel(args: argparse.Namespace) -> int:
    """Execute the cancel/ralph-cancel flow."""
    state = cancel_ralph_loop(state_file=args.state_file, quiet=args.as_json)
    if args.as_json:
        _emit_json(
            {
                "ok": state is not None,
                "state_file": str(args.state_file),
                "state": state.to_dict() if state is not None else None,
            }
        )
    return 0 if state is not None else 1


def _handle_complete(args: argparse.Namespace) -> int:
    """Mark the loop completed with an optional summary."""
    state = complete_ralph_loop(
        summary=args.summary,
        state_file=args.state_file,
        quiet=args.as_json,
    )
    if args.as_json:
        _emit_json(
            {
                "ok": state is not None,
                "state_file": str(args.state_file),
                "state": state.to_dict() if state is not None else None,
            }
        )
    return 0 if state is not None else 1


def _handle_iterate(args: argparse.Namespace) -> int:
    """Advance the active loop by one iteration."""
    state, can_continue = iterate_ralph_loop(
        summary=args.summary,
        state_file=args.state_file,
        quiet=args.as_json,
    )
    if args.as_json:
        _emit_json(
            {
                "ok": state is not None,
                "can_continue": can_continue,
                "state_file": str(args.state_file),
                "state": state.to_dict() if state is not None else None,
            }
        )
    return 0 if state is not None else 1


def _handle_resume(args: argparse.Namespace) -> int:
    """Resume a stopped Ralph loop."""
    state = resume_ralph_loop(state_file=args.state_file, quiet=args.as_json)
    if args.as_json:
        _emit_json(
            {
                "ok": state is not None,
                "state_file": str(args.state_file),
                "state": state.to_dict() if state is not None else None,
            }
        )
    return 0 if state is not None else 1


def _handle_check(args: argparse.Namespace) -> int:
    """Check output text (or stdin) for the active loop's completion promise."""
    state = RalphState.from_file(args.state_file)
    if state is None:
        if args.as_json:
            _emit_json(
                {
                    "ok": False,
                    "matched": False,
                    "error": "No Ralph loop found",
                    "state_file": str(args.state_file),
                }
            )
        else:
            print("❌ No Ralph loop found", file=sys.stderr)
        return 1

    if args.text:
        output = " ".join(args.text)
    elif not sys.stdin.isatty():
        output = sys.stdin.read()
    else:
        output = ""

    matched = state.check_promise(output)
    if matched and state.active:
        state.complete(summary=args.summary)
        state.save(args.state_file)

    if args.as_json:
        _emit_json(
            {
                "ok": True,
                "matched": matched,
                "state_file": str(args.state_file),
                "state": state.to_dict(),
            }
        )
    elif matched:
        print(f'✅ Completion promise matched: "{state.completion_promise}"')
    else:
        print("⏳ Completion promise not matched")

    return 0 if matched else 1


def main(argv: Sequence[str] | None = None) -> int:
    """Main CLI entry point with subcommands."""
    _ensure_utf8_stdio()
    parser = argparse.ArgumentParser(
        prog="ralph",
        description="Ralph iterative development loop for Gemini CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  ralph start "Build a REST API" --max-iterations 20
  ralph start "Fix auth bug" --completion-promise "ALL TESTS PASS"
  ralph iterate --summary "Added login feature"
  ralph check "<promise>ALL TESTS PASS</promise>"
  ralph complete --summary "All endpoints verified"
  ralph resume
  ralph cancel
  ralph status --json
        """,
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    start_parser = subparsers.add_parser("start", help="Start a new Ralph loop")
    _add_start_options(start_parser)
    _add_common_options(start_parser)

    cancel_parser = subparsers.add_parser("cancel", help="Cancel the active Ralph loop")
    _add_common_options(cancel_parser)

    status_parser = subparsers.add_parser("status", help="Show current loop status")
    _add_common_options(status_parser)

    iterate_parser = subparsers.add_parser("iterate", help="Advance to next iteration")
    iterate_parser.add_argument(
        "--summary",
        "-s",
        type=str,
        default="",
        help="Summary of what was accomplished in this iteration",
    )
    _add_common_options(iterate_parser)

    resume_parser = subparsers.add_parser("resume", help="Resume a stopped loop")
    _add_common_options(resume_parser)

    history_parser = subparsers.add_parser("history", help="Show iteration history")
    _add_common_options(history_parser)

    complete_parser = subparsers.add_parser("complete", help="Mark the loop as completed")
    complete_parser.add_argument(
        "--summary",
        "-s",
        type=str,
        default="",
        help="Optional completion summary",
    )
    _add_common_options(complete_parser)

    check_parser = subparsers.add_parser(
        "check",
        help="Check text (or stdin) for the completion promise tag",
    )
    check_parser.add_argument(
        "text",
        nargs="*",
        help="Output text to inspect (reads from stdin when omitted)",
    )
    check_parser.add_argument(
        "--summary",
        "-s",
        type=str,
        default="",
        help="Optional summary recorded if the promise matches",
    )
    _add_common_options(check_parser)

    args = parser.parse_args(argv)

    if args.command == "start":
        return _handle_start(parser, args)
    if args.command == "cancel":
        return _handle_cancel(args)
    if args.command == "status":
        return show_status(state_file=args.state_file, as_json=args.as_json)
    if args.command == "iterate":
        return _handle_iterate(args)
    if args.command == "resume":
        return _handle_resume(args)
    if args.command == "history":
        return show_history(state_file=args.state_file, as_json=args.as_json)
    if args.command == "complete":
        return _handle_complete(args)
    if args.command == "check":
        return _handle_check(args)

    return 1


def start_loop(argv: Sequence[str] | None = None) -> int:
    """Direct entry point for ralph-loop command."""
    _ensure_utf8_stdio()
    parser = argparse.ArgumentParser(
        prog="ralph-loop",
        description="Start a Ralph iterative development loop",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    _add_start_options(parser)
    _add_common_options(parser)
    args = parser.parse_args(argv)
    return _handle_start(parser, args)


def cancel_loop(argv: Sequence[str] | None = None) -> int:
    """Direct entry point for ralph-cancel command."""
    _ensure_utf8_stdio()
    parser = argparse.ArgumentParser(
        prog="ralph-cancel",
        description="Cancel the active Ralph loop",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    _add_common_options(parser)
    args = parser.parse_args(argv)
    return _handle_cancel(args)


def show_status(
    state_file: Path | str = DEFAULT_STATE_FILE,
    as_json: bool = False,
) -> int:
    """Show the current loop status."""
    state = RalphState.from_file(state_file)

    if as_json:
        _emit_json(
            {
                "exists": state is not None,
                "state_file": str(state_file),
                "state": state.to_dict() if state is not None else None,
            }
        )
        return 0

    if state is None:
        print("No active Ralph loop")
        return 0

    print("📊 Ralph Loop Status")
    print("=" * 40)
    print(f"Status: {'🟢 Active' if state.active else '🔴 Stopped'}")

    if state.max_iterations > 0:
        progress = state.progress_percent
        print(f"Iteration: {state.iteration} / {state.max_iterations} ({progress}%)")
    else:
        print(f"Iteration: {state.iteration} (unlimited)")

    if state.completion_promise:
        print(f'Promise: "{state.completion_promise}"')
    else:
        print("Promise: none")

    print(f"Started: {state.started_at.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    print()
    print("Prompt:")
    print("-" * 40)
    print(state.prompt)

    return 0


def show_history(
    state_file: Path | str = DEFAULT_STATE_FILE,
    as_json: bool = False,
) -> int:
    """Show iteration history."""
    state = RalphState.from_file(state_file)

    if as_json:
        _emit_json(
            {
                "exists": state is not None,
                "state_file": str(state_file),
                "iteration": state.iteration if state is not None else None,
                "history": [entry.to_dict() for entry in state.history]
                if state is not None
                else [],
            }
        )
        return 0

    if state is None:
        print("No Ralph loop found")
        return 0

    print("📜 Ralph Loop History")
    print("=" * 40)

    if not state.history:
        print("No history entries yet")
        return 0

    for entry in state.history:
        ts_str = entry.timestamp.strftime("%Y-%m-%d %H:%M:%S UTC")
        print(f"  [{entry.iteration}] {entry.summary} (@{ts_str})")

    print()
    print(f"Current iteration: {state.iteration}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
