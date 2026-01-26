"""Integration tests for tarnish CLI commands."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest


def run_tarnish(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Run tarnish CLI with the given arguments.

    Args:
        *args: Arguments to pass to tarnish
        cwd: Working directory for the command

    Returns:
        CompletedProcess with stdout, stderr, and returncode
    """
    cmd = [sys.executable, "-m", "tarnish.cli", *args]
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
    )


class TestInitCommand:
    """Tests for the init command."""

    def test_init_creates_directory(self, tmp_path: Path) -> None:
        """Should create .tarnish directory with config.json and .gitignore."""
        result = run_tarnish("init", cwd=tmp_path)

        assert result.returncode == 0
        assert "Initialized .tarnish/ directory" in result.stdout

        tarnish_dir = tmp_path / ".tarnish"
        assert tarnish_dir.exists()
        assert (tarnish_dir / "config.json").exists()
        assert (tarnish_dir / ".gitignore").exists()

    def test_init_creates_valid_config(self, tmp_path: Path) -> None:
        """Should create valid JSON config file."""
        run_tarnish("init", cwd=tmp_path)

        config_path = tmp_path / ".tarnish" / "config.json"
        config = json.loads(config_path.read_text())

        assert "profiles" in config
        assert config["profiles"] == {}

    def test_init_creates_gitignore(self, tmp_path: Path) -> None:
        """Should create .gitignore that ignores state.json."""
        run_tarnish("init", cwd=tmp_path)

        gitignore_path = tmp_path / ".tarnish" / ".gitignore"
        content = gitignore_path.read_text()

        assert "state.json" in content

    def test_init_already_exists(self, tmp_path: Path) -> None:
        """Should handle case where .tarnish already exists."""
        # First init
        run_tarnish("init", cwd=tmp_path)

        # Second init
        result = run_tarnish("init", cwd=tmp_path)

        assert result.returncode == 0
        assert ".tarnish/ already exists" in result.stdout

    def test_init_idempotent(self, tmp_path: Path) -> None:
        """Should not overwrite existing config on second init."""
        run_tarnish("init", cwd=tmp_path)

        # Modify config
        config_path = tmp_path / ".tarnish" / "config.json"
        config_path.write_text('{"profiles": {"test": {"patterns": ["*.py"]}}}')

        # Second init
        run_tarnish("init", cwd=tmp_path)

        # Config should be unchanged
        config = json.loads(config_path.read_text())
        assert "test" in config["profiles"]


class TestSaveCommand:
    """Tests for the save command."""

    def test_save_new_profile_with_patterns(self, tmp_path: Path) -> None:
        """Should save new profile with patterns."""
        # Setup
        run_tarnish("init", cwd=tmp_path)
        (tmp_path / "file.py").write_text("content")

        # Save with patterns
        result = run_tarnish("save", "test", "*.py", cwd=tmp_path)

        assert result.returncode == 0
        assert "Saved checkpoint for 'test'" in result.stdout

        # Check config has profile
        config_path = tmp_path / ".tarnish" / "config.json"
        config = json.loads(config_path.read_text())
        assert "test" in config["profiles"]
        assert config["profiles"]["test"]["patterns"] == ["*.py"]

        # Check state has checkpoint
        state_path = tmp_path / ".tarnish" / "state.json"
        state = json.loads(state_path.read_text())
        assert "test" in state
        assert "checksum" in state["test"]
        assert "saved_at" in state["test"]

    def test_save_new_profile_without_patterns_fails(self, tmp_path: Path) -> None:
        """Should fail when saving new profile without patterns."""
        run_tarnish("init", cwd=tmp_path)

        result = run_tarnish("save", "test", cwd=tmp_path)

        assert result.returncode == 1
        assert "does not exist" in result.stdout
        assert "Patterns are required" in result.stdout

    def test_save_existing_profile_without_patterns(self, tmp_path: Path) -> None:
        """Should reuse stored patterns when saving existing profile."""
        # Setup
        run_tarnish("init", cwd=tmp_path)
        (tmp_path / "file.py").write_text("content")

        # First save with patterns
        run_tarnish("save", "test", "*.py", cwd=tmp_path)

        # Wait a bit to ensure different timestamp
        time.sleep(0.01)

        # Second save without patterns
        result = run_tarnish("save", "test", cwd=tmp_path)

        assert result.returncode == 0
        assert "Saved checkpoint for 'test'" in result.stdout

    def test_save_updates_patterns(self, tmp_path: Path) -> None:
        """Should update patterns when provided for existing profile."""
        # Setup
        run_tarnish("init", cwd=tmp_path)
        (tmp_path / "file.py").write_text("content")
        (tmp_path / "file.txt").write_text("content")

        # First save
        run_tarnish("save", "test", "*.py", cwd=tmp_path)

        # Second save with new patterns
        run_tarnish("save", "test", "*.txt", cwd=tmp_path)

        # Check config has updated patterns
        config_path = tmp_path / ".tarnish" / "config.json"
        config = json.loads(config_path.read_text())
        assert config["profiles"]["test"]["patterns"] == ["*.txt"]

    def test_save_multiple_patterns(self, tmp_path: Path) -> None:
        """Should save profile with multiple patterns."""
        run_tarnish("init", cwd=tmp_path)
        (tmp_path / "file.py").write_text("content")
        (tmp_path / "file.js").write_text("content")

        result = run_tarnish("save", "test", "*.py", "*.js", cwd=tmp_path)

        assert result.returncode == 0

        config_path = tmp_path / ".tarnish" / "config.json"
        config = json.loads(config_path.read_text())
        assert config["profiles"]["test"]["patterns"] == ["*.py", "*.js"]


class TestCheckCommand:
    """Tests for the check command."""

    def test_check_clean(self, tmp_path: Path) -> None:
        """Should return exit code 0 and print 'clean' when no changes."""
        # Setup
        run_tarnish("init", cwd=tmp_path)
        (tmp_path / "file.py").write_text("content")
        run_tarnish("save", "test", "*.py", cwd=tmp_path)

        # Check (no changes)
        result = run_tarnish("check", "test", cwd=tmp_path)

        assert result.returncode == 0
        assert "test: clean" in result.stdout

    def test_check_tarnished(self, tmp_path: Path) -> None:
        """Should return exit code 1 and print 'tarnished' when files changed."""
        # Setup
        run_tarnish("init", cwd=tmp_path)
        test_file = tmp_path / "file.py"
        test_file.write_text("original")
        run_tarnish("save", "test", "*.py", cwd=tmp_path)

        # Modify file
        time.sleep(0.01)  # Ensure mtime changes
        test_file.write_text("modified")

        # Check (changes detected)
        result = run_tarnish("check", "test", cwd=tmp_path)

        assert result.returncode == 1
        assert "test: tarnished" in result.stdout
        assert "files changed since" in result.stdout

    def test_check_unknown_profile(self, tmp_path: Path) -> None:
        """Should return exit code 2 for unknown profile."""
        run_tarnish("init", cwd=tmp_path)

        result = run_tarnish("check", "nonexistent", cwd=tmp_path)

        assert result.returncode == 2
        assert "nonexistent: unknown profile" in result.stdout

    def test_check_never_saved_profile(self, tmp_path: Path) -> None:
        """Should return exit code 2 for profile that exists in config but never saved."""
        # Setup config manually with a profile but no state
        run_tarnish("init", cwd=tmp_path)
        config_path = tmp_path / ".tarnish" / "config.json"
        config_path.write_text('{"profiles": {"test": {"patterns": ["*.py"]}}}')

        result = run_tarnish("check", "test", cwd=tmp_path)

        assert result.returncode == 2
        assert "test: unknown profile" in result.stdout

    def test_check_tarnished_new_file(self, tmp_path: Path) -> None:
        """Should detect new files as tarnished."""
        # Setup
        run_tarnish("init", cwd=tmp_path)
        (tmp_path / "file1.py").write_text("content")
        run_tarnish("save", "test", "*.py", cwd=tmp_path)

        # Add new file
        (tmp_path / "file2.py").write_text("new content")

        result = run_tarnish("check", "test", cwd=tmp_path)

        assert result.returncode == 1
        assert "tarnished" in result.stdout

    def test_check_tarnished_deleted_file(self, tmp_path: Path) -> None:
        """Should detect deleted files as tarnished."""
        # Setup
        run_tarnish("init", cwd=tmp_path)
        file1 = tmp_path / "file1.py"
        file2 = tmp_path / "file2.py"
        file1.write_text("content1")
        file2.write_text("content2")
        run_tarnish("save", "test", "*.py", cwd=tmp_path)

        # Delete file
        file2.unlink()

        result = run_tarnish("check", "test", cwd=tmp_path)

        assert result.returncode == 1
        assert "tarnished" in result.stdout


class TestStatusCommand:
    """Tests for the status command."""

    def test_status_empty(self, tmp_path: Path) -> None:
        """Should output empty profiles for newly initialized repo."""
        run_tarnish("init", cwd=tmp_path)

        result = run_tarnish("status", cwd=tmp_path)

        assert result.returncode == 0
        output = json.loads(result.stdout)
        assert output == {"profiles": {}}

    def test_status_clean_profile(self, tmp_path: Path) -> None:
        """Should show clean status for unchanged profile."""
        # Setup
        run_tarnish("init", cwd=tmp_path)
        (tmp_path / "file.py").write_text("content")
        run_tarnish("save", "test", "*.py", cwd=tmp_path)

        result = run_tarnish("status", cwd=tmp_path)

        assert result.returncode == 0
        output = json.loads(result.stdout)
        assert output["profiles"]["test"]["status"] == "clean"
        assert output["profiles"]["test"]["saved_at"] is not None

    def test_status_tarnished_profile(self, tmp_path: Path) -> None:
        """Should show tarnished status for changed profile."""
        # Setup
        run_tarnish("init", cwd=tmp_path)
        test_file = tmp_path / "file.py"
        test_file.write_text("original")
        run_tarnish("save", "test", "*.py", cwd=tmp_path)

        # Modify file
        time.sleep(0.01)
        test_file.write_text("modified")

        result = run_tarnish("status", cwd=tmp_path)

        assert result.returncode == 0
        output = json.loads(result.stdout)
        assert output["profiles"]["test"]["status"] == "tarnished"

    def test_status_never_saved_profile(self, tmp_path: Path) -> None:
        """Should show never_saved status for profile in config but never saved."""
        # Setup config manually with a profile but no state
        run_tarnish("init", cwd=tmp_path)
        config_path = tmp_path / ".tarnish" / "config.json"
        config_path.write_text('{"profiles": {"test": {"patterns": ["*.py"]}}}')

        result = run_tarnish("status", cwd=tmp_path)

        assert result.returncode == 0
        output = json.loads(result.stdout)
        assert output["profiles"]["test"]["status"] == "never_saved"
        assert output["profiles"]["test"]["saved_at"] is None

    def test_status_multiple_profiles(self, tmp_path: Path) -> None:
        """Should show status for multiple profiles."""
        # Setup
        run_tarnish("init", cwd=tmp_path)
        py_file = tmp_path / "file.py"
        js_file = tmp_path / "file.js"
        py_file.write_text("python")
        js_file.write_text("javascript")

        run_tarnish("save", "lint:py", "*.py", cwd=tmp_path)
        run_tarnish("save", "lint:js", "*.js", cwd=tmp_path)

        # Modify py file
        time.sleep(0.01)
        py_file.write_text("modified python")

        result = run_tarnish("status", cwd=tmp_path)

        assert result.returncode == 0
        output = json.loads(result.stdout)
        assert output["profiles"]["lint:py"]["status"] == "tarnished"
        assert output["profiles"]["lint:js"]["status"] == "clean"

    def test_status_valid_json(self, tmp_path: Path) -> None:
        """Should output valid JSON."""
        run_tarnish("init", cwd=tmp_path)
        (tmp_path / "file.py").write_text("content")
        run_tarnish("save", "test", "*.py", cwd=tmp_path)

        result = run_tarnish("status", cwd=tmp_path)

        # Should not raise
        output = json.loads(result.stdout)
        assert isinstance(output, dict)
        assert "profiles" in output


class TestExitCodes:
    """Tests specifically for exit codes."""

    def test_init_exit_code_success(self, tmp_path: Path) -> None:
        """init should return 0 on success."""
        result = run_tarnish("init", cwd=tmp_path)
        assert result.returncode == 0

    def test_init_exit_code_already_exists(self, tmp_path: Path) -> None:
        """init should return 0 even when directory exists."""
        run_tarnish("init", cwd=tmp_path)
        result = run_tarnish("init", cwd=tmp_path)
        assert result.returncode == 0

    def test_save_exit_code_success(self, tmp_path: Path) -> None:
        """save should return 0 on success."""
        run_tarnish("init", cwd=tmp_path)
        (tmp_path / "file.py").write_text("content")

        result = run_tarnish("save", "test", "*.py", cwd=tmp_path)
        assert result.returncode == 0

    def test_save_exit_code_missing_patterns(self, tmp_path: Path) -> None:
        """save should return 1 when patterns are missing for new profile."""
        run_tarnish("init", cwd=tmp_path)

        result = run_tarnish("save", "test", cwd=tmp_path)
        assert result.returncode == 1

    def test_check_exit_code_clean(self, tmp_path: Path) -> None:
        """check should return 0 when clean."""
        run_tarnish("init", cwd=tmp_path)
        (tmp_path / "file.py").write_text("content")
        run_tarnish("save", "test", "*.py", cwd=tmp_path)

        result = run_tarnish("check", "test", cwd=tmp_path)
        assert result.returncode == 0

    def test_check_exit_code_tarnished(self, tmp_path: Path) -> None:
        """check should return 1 when tarnished."""
        run_tarnish("init", cwd=tmp_path)
        test_file = tmp_path / "file.py"
        test_file.write_text("original")
        run_tarnish("save", "test", "*.py", cwd=tmp_path)

        time.sleep(0.01)
        test_file.write_text("modified")

        result = run_tarnish("check", "test", cwd=tmp_path)
        assert result.returncode == 1

    def test_check_exit_code_unknown(self, tmp_path: Path) -> None:
        """check should return 2 when profile is unknown."""
        run_tarnish("init", cwd=tmp_path)

        result = run_tarnish("check", "nonexistent", cwd=tmp_path)
        assert result.returncode == 2

    def test_status_exit_code_success(self, tmp_path: Path) -> None:
        """status should return 0 on success."""
        run_tarnish("init", cwd=tmp_path)

        result = run_tarnish("status", cwd=tmp_path)
        assert result.returncode == 0

    def test_help_exit_code(self, tmp_path: Path) -> None:
        """No command should return 0 and show help."""
        result = run_tarnish(cwd=tmp_path)
        assert result.returncode == 0


class TestCLIEdgeCases:
    """Tests for edge cases and error handling."""

    def test_save_without_init(self, tmp_path: Path) -> None:
        """Should handle save when .tarnish doesn't exist."""
        # Should handle missing directory gracefully (creates empty config/state)
        result = run_tarnish("save", "test", "*.py", cwd=tmp_path)

        # Should save successfully - Config.from_file returns empty config
        # This is valid behavior - first save will create the state file
        assert result.returncode == 0

    def test_check_without_init(self, tmp_path: Path) -> None:
        """Should handle check when .tarnish doesn't exist."""
        result = run_tarnish("check", "test", cwd=tmp_path)

        # Should return unknown profile (config is empty)
        assert result.returncode == 2

    def test_status_without_init(self, tmp_path: Path) -> None:
        """Should handle status when .tarnish doesn't exist."""
        result = run_tarnish("status", cwd=tmp_path)

        # Should return empty profiles
        assert result.returncode == 0
        output = json.loads(result.stdout)
        assert output == {"profiles": {}}

    def test_profile_name_with_colon(self, tmp_path: Path) -> None:
        """Should handle profile names with colons."""
        run_tarnish("init", cwd=tmp_path)
        (tmp_path / "file.py").write_text("content")

        result = run_tarnish("save", "lint:php", "*.py", cwd=tmp_path)
        assert result.returncode == 0

        result = run_tarnish("check", "lint:php", cwd=tmp_path)
        assert result.returncode == 0
        assert "lint:php: clean" in result.stdout

    def test_recursive_pattern(self, tmp_path: Path) -> None:
        """Should handle recursive glob patterns."""
        run_tarnish("init", cwd=tmp_path)
        subdir = tmp_path / "subdir"
        subdir.mkdir()
        (tmp_path / "root.py").write_text("root")
        (subdir / "nested.py").write_text("nested")

        result = run_tarnish("save", "test", "**/*.py", cwd=tmp_path)
        assert result.returncode == 0

        result = run_tarnish("check", "test", cwd=tmp_path)
        assert result.returncode == 0

    def test_no_matching_files(self, tmp_path: Path) -> None:
        """Should handle patterns that match no files."""
        run_tarnish("init", cwd=tmp_path)
        (tmp_path / "file.txt").write_text("content")

        # Save with pattern that matches nothing
        result = run_tarnish("save", "test", "*.py", cwd=tmp_path)
        assert result.returncode == 0

        # Check should be clean
        result = run_tarnish("check", "test", cwd=tmp_path)
        assert result.returncode == 0
