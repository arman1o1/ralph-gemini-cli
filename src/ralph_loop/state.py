"""
State management for Ralph Loop.

Handles reading, writing, and updating the loop state file.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STATE_FILE = ".gemini/ralph-loop.local.md"


def _format_utc(dt: datetime) -> str:
    """Format a datetime as an ISO-8601 UTC string."""
    ts = dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_utc(raw: str) -> datetime:
    """Parse an ISO-8601 timestamp string into a timezone-aware UTC datetime."""
    parsed = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _decode_yaml_scalar(raw: str) -> str:
    """Decode a YAML scalar string, supporting JSON-escaped and legacy quoted values."""
    value = raw.strip()
    if not value:
        return ""
    if len(value) >= 2 and value.startswith('"') and value.endswith('"'):
        try:
            decoded = json.loads(value)
            if isinstance(decoded, str):
                return decoded
        except json.JSONDecodeError:
            pass
        return value[1:-1]
    if len(value) >= 2 and value.startswith("'") and value.endswith("'"):
        return value[1:-1].replace("''", "'")
    return value


@dataclass
class HistoryEntry:
    """Represents a single iteration history entry."""

    iteration: int
    summary: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> dict[str, Any]:
        """Convert history entry to a JSON-serializable dictionary."""
        return {
            "iteration": self.iteration,
            "summary": self.summary,
            "timestamp": _format_utc(self.timestamp),
        }


@dataclass
class RalphState:
    """
    Represents the current state of a Ralph loop.

    Attributes:
        active: Whether the loop is currently active
        iteration: Current iteration number
        max_iterations: Maximum iterations (0 = unlimited)
        completion_promise: Phrase that signals completion
        started_at: When the loop was started
        prompt: The task prompt
        history: List of iteration history entries
    """

    active: bool = True
    iteration: int = 1
    max_iterations: int = 0
    completion_promise: str | None = None
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    prompt: str = ""
    history: list[HistoryEntry] = field(default_factory=list)

    @classmethod
    def from_file(cls, path: Path | str = DEFAULT_STATE_FILE) -> RalphState | None:
        """
        Load state from the state file.

        Args:
            path: Path to the state file

        Returns:
            RalphState instance or None if file doesn't exist or is invalid
        """
        file_path = Path(path)
        if not file_path.exists():
            return None

        try:
            content = file_path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as e:
            print(f"Warning: Failed to read state file {file_path}: {e}", file=sys.stderr)
            return None
        return cls.from_string(content)

    @classmethod
    def from_string(cls, content: str) -> RalphState | None:
        """
        Parse state from string content.

        Returns None if content is invalid or corrupt.
        """
        try:
            return cls._parse_content(content)
        except (ValueError, KeyError, IndexError, AttributeError) as e:
            print(f"Warning: Failed to parse state file: {e}", file=sys.stderr)
            return None

    @classmethod
    def _parse_content(cls, content: str) -> RalphState | None:
        """Internal parsing logic."""
        content = content.replace("\r\n", "\n")

        match = re.match(r"^---\n(.*?)\n---(?:\n(.*))?$", content, re.DOTALL)
        if not match:
            return None

        frontmatter, prompt_raw = match.groups()
        prompt = (prompt_raw or "").strip()

        def get_field(name: str, default: str = "") -> str:
            m = re.search(rf"^{name}:\s*(.*)$", frontmatter, re.MULTILINE)
            return m.group(1).strip() if m else default

        active_raw = get_field("active")
        if active_raw not in ("true", "false"):
            raise ValueError(f"Invalid active value: {active_raw!r}")
        active = active_raw == "true"

        iteration = int(get_field("iteration", "1"))
        max_iterations = int(get_field("max_iterations", "0"))
        if iteration < 1:
            raise ValueError(f"iteration must be >= 1, got {iteration}")
        if max_iterations < 0:
            raise ValueError(f"max_iterations must be >= 0, got {max_iterations}")

        promise_raw = get_field("completion_promise")
        if promise_raw == "null" or not promise_raw:
            completion_promise = None
        else:
            completion_promise = _decode_yaml_scalar(promise_raw)

        started_at_str = _decode_yaml_scalar(get_field("started_at"))
        try:
            started_at = (
                _parse_utc(started_at_str) if started_at_str else datetime.now(timezone.utc)
            )
        except ValueError:
            started_at = datetime.now(timezone.utc)

        history: list[HistoryEntry] = []
        history_match = re.search(r"^history:\s*\n(.*)", frontmatter, re.MULTILINE | re.DOTALL)
        if history_match:
            history_text = history_match.group(1)
            for raw_line in history_text.split("\n"):
                line = raw_line.strip()
                if not line or not line.startswith("-"):
                    continue

                item_raw = line[1:].strip()
                if not item_raw:
                    continue

                entry_text = _decode_yaml_scalar(item_raw)
                ts_match = re.match(
                    r"^iteration (\d+) @([^:]+(?::[^:]+)*?): (.*)$", entry_text, re.DOTALL
                )
                if ts_match:
                    iter_num = int(ts_match.group(1))
                    ts_str = ts_match.group(2).strip()
                    try:
                        ts = _parse_utc(ts_str)
                    except ValueError:
                        ts = datetime.now(timezone.utc)
                    history.append(
                        HistoryEntry(
                            iteration=iter_num,
                            summary=ts_match.group(3),
                            timestamp=ts,
                        )
                    )
                else:
                    parts = entry_text.split(": ", 1)
                    if len(parts) == 2 and parts[0].startswith("iteration "):
                        try:
                            iter_num = int(parts[0].replace("iteration ", "", 1))
                            history.append(HistoryEntry(iteration=iter_num, summary=parts[1]))
                        except ValueError:
                            continue

        return cls(
            active=active,
            iteration=iteration,
            max_iterations=max_iterations,
            completion_promise=completion_promise,
            started_at=started_at,
            prompt=prompt,
            history=history,
        )

    def to_string(self) -> str:
        """Convert state to YAML-frontmatter Markdown string format."""
        promise_yaml = (
            json.dumps(self.completion_promise, ensure_ascii=False)
            if self.completion_promise is not None
            else "null"
        )
        started_at_str = _format_utc(self.started_at)

        history_yaml = ""
        if self.history:
            lines = ["history:"]
            for entry in self.history:
                h_ts_str = _format_utc(entry.timestamp)
                entry_payload = f"iteration {entry.iteration} @{h_ts_str}: {entry.summary}"
                lines.append(f"  - {json.dumps(entry_payload, ensure_ascii=False)}")
            history_yaml = "\n".join(lines) + "\n"

        prompt_normalized = self.prompt.replace("\r\n", "\n")
        return (
            "---\n"
            f"active: {'true' if self.active else 'false'}\n"
            f"iteration: {self.iteration}\n"
            f"max_iterations: {self.max_iterations}\n"
            f"completion_promise: {promise_yaml}\n"
            f'started_at: "{started_at_str}"\n'
            f"{history_yaml}"
            "---\n\n"
            f"{prompt_normalized}\n"
        )

    def to_dict(self) -> dict[str, Any]:
        """Convert state to a JSON-serializable dictionary."""
        return {
            "active": self.active,
            "iteration": self.iteration,
            "max_iterations": self.max_iterations,
            "completion_promise": self.completion_promise,
            "started_at": _format_utc(self.started_at),
            "progress_percent": self.progress_percent,
            "prompt": self.prompt,
            "history": [entry.to_dict() for entry in self.history],
        }

    def save(self, path: Path | str = DEFAULT_STATE_FILE) -> None:
        """Atomically save state to file."""
        file_path = Path(path)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        content = self.to_string()

        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                dir=file_path.parent,
                prefix=f".{file_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as tmp_file:
                tmp_path = Path(tmp_file.name)
                tmp_file.write(content)
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            os.replace(tmp_path, file_path)
        except Exception:
            if tmp_path is not None and tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

    def increment_iteration(self, summary: str = "") -> bool:
        """Advance to next iteration."""
        if summary:
            self.history.append(HistoryEntry(iteration=self.iteration, summary=summary))

        self.iteration += 1
        if self.max_iterations > 0 and self.iteration > self.max_iterations:
            self.active = False
            return False
        return True

    def should_continue(self) -> bool:
        """Check if loop should continue."""
        if not self.active:
            return False
        if self.max_iterations > 0 and self.iteration > self.max_iterations:
            return False
        return True

    def complete(self, summary: str = "") -> None:
        """Mark as complete."""
        if summary:
            self.history.append(HistoryEntry(iteration=self.iteration, summary=summary))
        self.active = False

    def resume(self) -> bool:
        """Resume a stopped loop."""
        if self.active:
            return False
        if self.max_iterations > 0 and self.iteration > self.max_iterations:
            self.iteration = min(self.iteration, self.max_iterations)
        self.active = True
        return True

    def check_promise(self, output: str) -> bool:
        """Check for completion promise."""
        if not self.completion_promise:
            return False
        pattern = rf"<promise>\s*{re.escape(self.completion_promise)}\s*</promise>"
        return bool(re.search(pattern, output, re.IGNORECASE))

    @property
    def progress_percent(self) -> int | None:
        """Get progress percentage."""
        if self.max_iterations <= 0:
            return None
        return min(100, int((self.iteration / self.max_iterations) * 100))

    @property
    def status_display(self) -> str:
        """Get human-readable status."""
        max_iter = str(self.max_iterations) if self.max_iterations > 0 else "∞"
        status = "active" if self.active else "stopped"
        progress = f" ({self.progress_percent}%)" if self.progress_percent is not None else ""
        return f"[{status}] Iteration {self.iteration}/{max_iter}{progress}"
