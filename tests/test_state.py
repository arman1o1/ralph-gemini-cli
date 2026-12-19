"""Tests for Ralph Loop state management."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from ralph_loop.state import HistoryEntry, RalphState


class TestRalphState:
    """Tests for RalphState class."""

    def test_default_state(self) -> None:
        """Test creating a default state."""
        state = RalphState(prompt="Test task")

        assert state.active is True
        assert state.iteration == 1
        assert state.max_iterations == 0
        assert state.completion_promise is None
        assert state.prompt == "Test task"

    def test_to_string_and_from_string(self) -> None:
        """Test serialization roundtrip."""
        state = RalphState(
            active=True,
            iteration=5,
            max_iterations=10,
            completion_promise="DONE",
            started_at=datetime(2025, 1, 6, 12, 0, 0, tzinfo=timezone.utc),
            prompt="Build a REST API",
        )

        content = state.to_string()
        parsed = RalphState.from_string(content)

        assert parsed is not None
        assert parsed.active == state.active
        assert parsed.iteration == state.iteration
        assert parsed.max_iterations == state.max_iterations
        assert parsed.completion_promise == state.completion_promise
        assert parsed.started_at == state.started_at
        assert parsed.prompt == state.prompt

    def test_roundtrip_quotes_backslashes_and_newlines(self) -> None:
        """Test escaping and parsing of quotes, backslashes, colons, and newlines."""
        ts = datetime(2026, 1, 12, 8, 30, 0, tzinfo=timezone.utc)
        state = RalphState(
            active=True,
            iteration=2,
            max_iterations=5,
            completion_promise='ALL "TESTS" PASS\\OK',
            started_at=ts,
            prompt='Line 1\n---\nLine 2 with "quotes"',
            history=[
                HistoryEntry(
                    iteration=1,
                    summary='Fixed "auth" bug: path C:\\app\\auth.py\nAdded regression test',
                    timestamp=ts,
                )
            ],
        )

        parsed = RalphState.from_string(state.to_string())

        assert parsed is not None
        assert parsed.completion_promise == 'ALL "TESTS" PASS\\OK'
        assert parsed.prompt == 'Line 1\n---\nLine 2 with "quotes"'
        assert len(parsed.history) == 1
        assert parsed.history[0].iteration == 1
        assert (
            parsed.history[0].summary
            == 'Fixed "auth" bug: path C:\\app\\auth.py\nAdded regression test'
        )
        assert parsed.history[0].timestamp == ts

    def test_parse_legacy_history_format(self) -> None:
        """Test backwards-compatible parsing of legacy unescaped history entries."""
        legacy = (
            "---\n"
            "active: true\n"
            "iteration: 3\n"
            "max_iterations: 5\n"
            'completion_promise: "DONE"\n'
            'started_at: "2026-01-12T10:00:00Z"\n'
            "history:\n"
            '  - "iteration 1: Initial scaffold"\n'
            '  - "iteration 2 @2026-01-12T10:05:00Z: Added tests"\n'
            "---\n\n"
            "Build parser\n"
        )

        parsed = RalphState.from_string(legacy)

        assert parsed is not None
        assert len(parsed.history) == 2
        assert parsed.history[0].iteration == 1
        assert parsed.history[0].summary == "Initial scaffold"
        assert parsed.history[1].iteration == 2
        assert parsed.history[1].summary == "Added tests"
        assert parsed.history[1].timestamp == datetime(2026, 1, 12, 10, 5, 0, tzinfo=timezone.utc)

    def test_from_string_corrupt_returns_none(self) -> None:
        """Test corrupt or malformed state files return None safely."""
        assert RalphState.from_string("not frontmatter") is None
        assert RalphState.from_string("---\nactive: maybe\n---\nPrompt\n") is None
        assert RalphState.from_string("---\nactive: true\niteration: 0\n---\nPrompt\n") is None
        assert RalphState.from_string("---\nactive: true\niteration: abc\n---\nPrompt\n") is None

    def test_save_and_load_atomic(self, tmp_path: Path) -> None:
        """Test atomic file save and load leaves no stray temp files."""
        state_file = tmp_path / ".gemini" / "ralph-loop.local.md"

        state = RalphState(
            prompt="Test task",
            max_iterations=5,
            completion_promise="TEST COMPLETE",
        )
        state.save(state_file)

        loaded = RalphState.from_file(state_file)

        assert loaded is not None
        assert loaded.prompt == "Test task"
        assert loaded.max_iterations == 5
        assert loaded.completion_promise == "TEST COMPLETE"
        assert b"\r\n" not in state_file.read_bytes()
        assert list(state_file.parent.glob("*.tmp")) == []

    def test_save_cleans_up_temp_file_on_fsync_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test failed save removes its temporary file."""
        state_file = tmp_path / "loop.md"
        state = RalphState(prompt="Fail safely")

        def _boom(_fd: int) -> None:
            raise OSError("disk full")

        monkeypatch.setattr("ralph_loop.state.os.fsync", _boom)
        with pytest.raises(OSError, match="disk full"):
            state.save(state_file)

        assert not state_file.exists()
        assert list(tmp_path.glob("*.tmp")) == []

    def test_from_file_handles_bom_invalid_utf8_and_directory(self, tmp_path: Path) -> None:
        """Test from_file reads UTF-8 BOM and returns None for unreadable/invalid files."""
        bom_file = tmp_path / "bom.md"
        state = RalphState(prompt="BOM task", completion_promise="DONE")
        bom_file.write_bytes(b"\xef\xbb\xbf" + state.to_string().encode("utf-8"))
        loaded = RalphState.from_file(bom_file)
        assert loaded is not None
        assert loaded.prompt == "BOM task"

        bad_utf8 = tmp_path / "bad.md"
        bad_utf8.write_bytes(b"\xff\xfe\x00\x00")
        assert RalphState.from_file(bad_utf8) is None

        assert RalphState.from_file(tmp_path) is None

    def test_single_quote_char_scalar(self) -> None:
        """Test lone quote characters are preserved rather than sliced to empty strings."""
        for quote in ('"', "'"):
            raw = f"---\nactive: true\niteration: 1\ncompletion_promise: {quote}\n---\nTask\n"
            parsed = RalphState.from_string(raw)
            assert parsed is not None
            assert parsed.completion_promise == quote

    def test_to_dict(self) -> None:
        """Test JSON-serializable dict conversion."""
        ts = datetime(2026, 1, 12, 12, 0, 0, tzinfo=timezone.utc)
        state = RalphState(
            active=True,
            iteration=2,
            max_iterations=4,
            completion_promise="DONE",
            started_at=ts,
            prompt="Ship feature",
            history=[HistoryEntry(iteration=1, summary="Started", timestamp=ts)],
        )

        data = state.to_dict()
        assert data["active"] is True
        assert data["iteration"] == 2
        assert data["max_iterations"] == 4
        assert data["progress_percent"] == 50
        assert data["started_at"] == "2026-01-12T12:00:00Z"
        assert data["history"] == [
            {"iteration": 1, "summary": "Started", "timestamp": "2026-01-12T12:00:00Z"}
        ]

    def test_increment_iteration(self) -> None:
        """Test iteration increment."""
        state = RalphState(
            prompt="Test",
            iteration=1,
            max_iterations=3,
        )

        assert state.increment_iteration("step 1") is True
        assert state.iteration == 2
        assert len(state.history) == 1

        assert state.increment_iteration("step 2") is True
        assert state.iteration == 3

        assert state.increment_iteration("step 3") is False
        assert state.iteration == 4
        assert state.active is False

    def test_increment_unlimited(self) -> None:
        """Test unlimited iterations."""
        state = RalphState(
            prompt="Test",
            iteration=1,
            max_iterations=0,
        )

        for _ in range(100):
            assert state.increment_iteration() is True

        assert state.iteration == 101
        assert state.active is True

    def test_should_continue(self) -> None:
        """Test should_continue logic."""
        state = RalphState(prompt="Test", active=True)
        assert state.should_continue() is True

        state.active = False
        assert state.should_continue() is False

    def test_check_promise(self) -> None:
        """Test promise checking."""
        state = RalphState(
            prompt="Test",
            completion_promise="ALL TESTS PASS",
        )

        assert state.check_promise("Some output") is False
        assert state.check_promise("<promise>ALL TESTS PASS</promise>") is True
        assert state.check_promise("<PROMISE>  ALL TESTS PASS  </PROMISE>") is True

    def test_check_promise_none(self) -> None:
        """Test promise checking when no promise set."""
        state = RalphState(prompt="Test")

        assert state.check_promise("<promise>ANYTHING</promise>") is False

    def test_complete_and_resume(self) -> None:
        """Test completing and resuming the loop."""
        state = RalphState(prompt="Test", iteration=4, max_iterations=3, active=True)
        state.complete(summary="Wrapped up")

        assert state.active is False
        assert state.history[-1].summary == "Wrapped up"

        assert state.resume() is True
        assert state.active is True
        assert state.iteration == 3
        assert state.resume() is False

    def test_from_file_not_found(self, tmp_path: Path) -> None:
        """Test loading from non-existent file."""
        state = RalphState.from_file(tmp_path / "missing.md")
        assert state is None

    def test_status_display(self) -> None:
        """Test status display string."""
        state = RalphState(prompt="Test", iteration=5, max_iterations=10, active=True)
        assert "[active]" in state.status_display
        assert "5/10" in state.status_display
        assert "(50%)" in state.status_display

        state.active = False
        assert "[stopped]" in state.status_display

        state.max_iterations = 0
        assert "∞" in state.status_display
