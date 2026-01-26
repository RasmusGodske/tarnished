"""Tests for State dataclass."""

import json
from datetime import UTC, datetime
from pathlib import Path

from tarnished.models import Checkpoint, State


class TestCheckpoint:
    """Tests for Checkpoint dataclass."""

    def test_checkpoint_stores_data(self) -> None:
        """Should store checksum and saved_at."""
        now = datetime.now(UTC)
        checkpoint = Checkpoint(checksum="abc123", saved_at=now)

        assert checkpoint.checksum == "abc123"
        assert checkpoint.saved_at == now


class TestState:
    """Tests for State dataclass."""

    def test_state_default_checkpoints(self) -> None:
        """Should have empty checkpoints by default."""
        state = State()

        assert state.checkpoints == {}

    def test_state_with_checkpoints(self) -> None:
        """Should store provided checkpoints."""
        now = datetime.now(UTC)
        checkpoints = {"lint:php": Checkpoint(checksum="abc", saved_at=now)}
        state = State(checkpoints=checkpoints)

        assert "lint:php" in state.checkpoints
        assert state.checkpoints["lint:php"].checksum == "abc"


class TestStateFromDict:
    """Tests for State.from_dict factory method."""

    def test_from_dict_empty(self) -> None:
        """Should create empty state from empty dict."""
        state = State.from_dict({})

        assert state.checkpoints == {}

    def test_from_dict_with_checkpoints(self) -> None:
        """Should create state with checkpoints from dict."""
        data = {
            "lint:php": {
                "checksum": "abc123",
                "saved_at": "2025-01-23T10:30:00+00:00",
            },
            "lint:js": {
                "checksum": "def456",
                "saved_at": "2025-01-23T11:00:00+00:00",
            },
        }

        state = State.from_dict(data)

        assert len(state.checkpoints) == 2
        assert state.checkpoints["lint:php"].checksum == "abc123"
        assert state.checkpoints["lint:js"].checksum == "def456"

    def test_from_dict_parses_datetime(self) -> None:
        """Should parse ISO format datetime correctly."""
        data = {
            "test": {
                "checksum": "abc",
                "saved_at": "2025-01-23T10:30:00+00:00",
            }
        }

        state = State.from_dict(data)

        checkpoint = state.checkpoints["test"]
        assert checkpoint.saved_at.year == 2025
        assert checkpoint.saved_at.month == 1
        assert checkpoint.saved_at.day == 23
        assert checkpoint.saved_at.hour == 10
        assert checkpoint.saved_at.minute == 30

    def test_from_dict_handles_naive_datetime(self) -> None:
        """Should handle naive datetime (no timezone) in saved_at."""
        data = {
            "test": {
                "checksum": "abc",
                "saved_at": "2025-01-23T10:30:00",
            }
        }

        state = State.from_dict(data)

        # Should parse successfully
        assert state.checkpoints["test"].checksum == "abc"


class TestStateToDict:
    """Tests for State.to_dict method."""

    def test_to_dict_empty(self) -> None:
        """Should convert empty state to dict."""
        state = State()

        result = state.to_dict()

        assert result == {}

    def test_to_dict_with_checkpoints(self) -> None:
        """Should convert state with checkpoints to dict."""
        now = datetime(2025, 1, 23, 10, 30, 0, tzinfo=UTC)
        state = State(
            checkpoints={
                "lint:php": Checkpoint(checksum="abc123", saved_at=now),
            }
        )

        result = state.to_dict()

        assert "lint:php" in result
        assert result["lint:php"]["checksum"] == "abc123"
        assert result["lint:php"]["saved_at"] == "2025-01-23T10:30:00+00:00"

    def test_to_dict_roundtrip(self) -> None:
        """Should roundtrip through to_dict and from_dict."""
        now = datetime.now(UTC)
        original = State(
            checkpoints={
                "profile1": Checkpoint(checksum="abc", saved_at=now),
                "profile2": Checkpoint(checksum="def", saved_at=now),
            }
        )

        reconstructed = State.from_dict(original.to_dict())

        assert len(reconstructed.checkpoints) == 2
        assert reconstructed.checkpoints["profile1"].checksum == "abc"
        assert reconstructed.checkpoints["profile2"].checksum == "def"


class TestStateFromFile:
    """Tests for State.from_file factory method."""

    def test_from_file_not_found(self, tmp_path: Path) -> None:
        """Should return empty state if file doesn't exist."""
        state = State.from_file(tmp_path / "nonexistent.json")

        assert state.checkpoints == {}

    def test_from_file_exists(self, tmp_path: Path) -> None:
        """Should load state from existing file."""
        state_path = tmp_path / "state.json"
        state_path.write_text(
            json.dumps(
                {
                    "test": {
                        "checksum": "abc",
                        "saved_at": "2025-01-23T10:30:00+00:00",
                    }
                }
            )
        )

        state = State.from_file(state_path)

        assert "test" in state.checkpoints
        assert state.checkpoints["test"].checksum == "abc"

    def test_from_file_empty_json(self, tmp_path: Path) -> None:
        """Should handle empty JSON object."""
        state_path = tmp_path / "state.json"
        state_path.write_text("{}")

        state = State.from_file(state_path)

        assert state.checkpoints == {}


class TestStateSave:
    """Tests for State.save method."""

    def test_save_creates_file(self, tmp_path: Path) -> None:
        """Should create state file."""
        now = datetime.now(UTC)
        state = State(checkpoints={"test": Checkpoint(checksum="abc", saved_at=now)})
        state_path = tmp_path / "state.json"

        state.save(state_path)

        assert state_path.exists()

    def test_save_creates_parent_dirs(self, tmp_path: Path) -> None:
        """Should create parent directories if they don't exist."""
        state = State()
        state_path = tmp_path / "nested" / "dir" / "state.json"

        state.save(state_path)

        assert state_path.exists()

    def test_save_pretty_prints(self, tmp_path: Path) -> None:
        """Should save with pretty printing (indent=2)."""
        now = datetime.now(UTC)
        state = State(checkpoints={"test": Checkpoint(checksum="abc", saved_at=now)})
        state_path = tmp_path / "state.json"

        state.save(state_path)

        content = state_path.read_text()
        # Should have newlines and indentation
        assert "\n" in content
        assert "  " in content

    def test_save_trailing_newline(self, tmp_path: Path) -> None:
        """Should have trailing newline."""
        state = State()
        state_path = tmp_path / "state.json"

        state.save(state_path)

        content = state_path.read_text()
        assert content.endswith("\n")

    def test_save_valid_json(self, tmp_path: Path) -> None:
        """Should save valid JSON that can be read back."""
        now = datetime.now(UTC)
        state = State(checkpoints={"lint:php": Checkpoint(checksum="abc", saved_at=now)})
        state_path = tmp_path / "state.json"

        state.save(state_path)

        # Should be able to load it back
        loaded = State.from_file(state_path)
        assert loaded.checkpoints["lint:php"].checksum == "abc"

    def test_save_overwrites_existing(self, tmp_path: Path) -> None:
        """Should overwrite existing file."""
        state_path = tmp_path / "state.json"
        old_data = '{"old": {"checksum": "old", "saved_at": "2025-01-01T00:00:00+00:00"}}'
        state_path.write_text(old_data)

        now = datetime.now(UTC)
        new_state = State(checkpoints={"new": Checkpoint(checksum="new", saved_at=now)})
        new_state.save(state_path)

        loaded = State.from_file(state_path)
        assert "old" not in loaded.checkpoints
        assert "new" in loaded.checkpoints

    def test_save_atomic_write(self, tmp_path: Path) -> None:
        """Save should be atomic (use temp file and rename)."""
        now = datetime.now(UTC)
        state = State(checkpoints={"test": Checkpoint(checksum="abc", saved_at=now)})
        state_path = tmp_path / "state.json"

        state.save(state_path)

        # The file should exist and be complete
        assert state_path.exists()
        loaded = State.from_file(state_path)
        assert loaded.checkpoints["test"].checksum == "abc"

        # No temp files should remain
        temp_files = list(tmp_path.glob(".state_*.tmp"))
        assert len(temp_files) == 0

    def test_save_no_leftover_temp_on_success(self, tmp_path: Path) -> None:
        """Should clean up temp file after successful save."""
        state = State()
        state_path = tmp_path / "state.json"

        state.save(state_path)

        # Check no temp files left
        all_files = list(tmp_path.iterdir())
        assert len(all_files) == 1
        assert all_files[0].name == "state.json"


class TestStateGetCheckpoint:
    """Tests for State.get_checkpoint method."""

    def test_get_checkpoint_exists(self) -> None:
        """Should return checkpoint when it exists."""
        now = datetime.now(UTC)
        state = State(checkpoints={"test": Checkpoint(checksum="abc", saved_at=now)})

        checkpoint = state.get_checkpoint("test")

        assert checkpoint is not None
        assert checkpoint.checksum == "abc"

    def test_get_checkpoint_not_found(self) -> None:
        """Should return None when checkpoint doesn't exist."""
        state = State()

        checkpoint = state.get_checkpoint("nonexistent")

        assert checkpoint is None


class TestStateSetCheckpoint:
    """Tests for State.set_checkpoint method."""

    def test_set_checkpoint_new(self) -> None:
        """Should add new checkpoint."""
        state = State()

        checkpoint = state.set_checkpoint("test", "abc123")

        assert "test" in state.checkpoints
        assert state.checkpoints["test"].checksum == "abc123"
        assert checkpoint.checksum == "abc123"

    def test_set_checkpoint_update(self) -> None:
        """Should update existing checkpoint."""
        now = datetime.now(UTC)
        state = State(checkpoints={"test": Checkpoint(checksum="old", saved_at=now)})

        state.set_checkpoint("test", "new")

        assert state.checkpoints["test"].checksum == "new"

    def test_set_checkpoint_sets_current_time(self) -> None:
        """Should set saved_at to current UTC time."""
        state = State()
        before = datetime.now(UTC)

        checkpoint = state.set_checkpoint("test", "abc")

        after = datetime.now(UTC)
        assert before <= checkpoint.saved_at <= after
        assert checkpoint.saved_at.tzinfo is not None  # Should be timezone-aware

    def test_set_checkpoint_returns_checkpoint(self) -> None:
        """Should return the created checkpoint."""
        state = State()

        result = state.set_checkpoint("test", "abc123")

        assert isinstance(result, Checkpoint)
        assert result.checksum == "abc123"
