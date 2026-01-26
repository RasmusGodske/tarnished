"""Tests for checksum computation module."""

import os
import time
from pathlib import Path

import pytest

from tarnished.checksum import EMPTY_CHECKSUM, compute_checksum, expand_patterns


class TestExpandPatterns:
    """Tests for expand_patterns function."""

    def test_expand_single_pattern(self, tmp_path: Path) -> None:
        """Should expand a single glob pattern to matching files."""
        # Create test files
        (tmp_path / "file1.py").write_text("content1")
        (tmp_path / "file2.py").write_text("content2")
        (tmp_path / "file3.txt").write_text("content3")

        result = expand_patterns(["*.py"], tmp_path)

        assert len(result) == 2
        assert all(f.suffix == ".py" for f in result)

    def test_expand_multiple_patterns(self, tmp_path: Path) -> None:
        """Should expand multiple glob patterns."""
        # Create test files
        (tmp_path / "app.py").write_text("python")
        (tmp_path / "test.js").write_text("javascript")
        (tmp_path / "data.json").write_text("json")

        result = expand_patterns(["*.py", "*.js"], tmp_path)

        assert len(result) == 2
        names = {f.name for f in result}
        assert "app.py" in names
        assert "test.js" in names
        assert "data.json" not in names

    def test_expand_recursive_pattern(self, tmp_path: Path) -> None:
        """Should expand recursive glob patterns."""
        # Create nested structure
        subdir = tmp_path / "subdir"
        subdir.mkdir()
        (tmp_path / "root.py").write_text("root")
        (subdir / "nested.py").write_text("nested")

        result = expand_patterns(["**/*.py"], tmp_path)

        assert len(result) == 2
        names = {f.name for f in result}
        assert "root.py" in names
        assert "nested.py" in names

    def test_expand_no_matches(self, tmp_path: Path) -> None:
        """Should return empty list when no files match."""
        (tmp_path / "file.txt").write_text("content")

        result = expand_patterns(["*.py"], tmp_path)

        assert result == []

    def test_expand_empty_patterns(self, tmp_path: Path) -> None:
        """Should return empty list for empty patterns."""
        (tmp_path / "file.py").write_text("content")

        result = expand_patterns([], tmp_path)

        assert result == []

    def test_expand_deduplicates(self, tmp_path: Path) -> None:
        """Should deduplicate files matched by multiple patterns."""
        (tmp_path / "app.py").write_text("content")

        result = expand_patterns(["*.py", "app.*"], tmp_path)

        assert len(result) == 1

    def test_expand_excludes_directories(self, tmp_path: Path) -> None:
        """Should only include files, not directories."""
        subdir = tmp_path / "subdir.py"  # Directory with .py extension
        subdir.mkdir()
        (tmp_path / "file.py").write_text("content")

        result = expand_patterns(["*.py"], tmp_path)

        assert len(result) == 1
        assert result[0].name == "file.py"

    def test_expand_sorted_order(self, tmp_path: Path) -> None:
        """Should return files in sorted order for determinism."""
        (tmp_path / "c.py").write_text("c")
        (tmp_path / "a.py").write_text("a")
        (tmp_path / "b.py").write_text("b")

        result = expand_patterns(["*.py"], tmp_path)

        names = [f.name for f in result]
        assert names == sorted(names)

    @pytest.mark.skipif(os.name == "nt", reason="Symlinks may require admin on Windows")
    def test_expand_follows_symlinks(self, tmp_path: Path) -> None:
        """Should follow symlinks to their targets."""
        # Create a file and symlink
        real_file = tmp_path / "real.py"
        real_file.write_text("content")
        link = tmp_path / "link.py"
        link.symlink_to(real_file)

        result = expand_patterns(["*.py"], tmp_path)

        # Both should resolve to the same file, so only one in result
        assert len(result) == 1
        assert result[0] == real_file.resolve()

    def test_expand_special_characters_in_path(self, tmp_path: Path) -> None:
        """Should handle special characters in file paths."""
        # Create files with special characters (that are valid on most systems)
        (tmp_path / "file with spaces.py").write_text("spaces")
        (tmp_path / "file-with-dashes.py").write_text("dashes")
        (tmp_path / "file_with_underscores.py").write_text("underscores")

        result = expand_patterns(["*.py"], tmp_path)

        assert len(result) == 3


class TestComputeChecksum:
    """Tests for compute_checksum function."""

    def test_compute_checksum_basic(self, tmp_path: Path) -> None:
        """Should compute a valid MD5 checksum."""
        (tmp_path / "file.py").write_text("content")

        result = compute_checksum(["*.py"], tmp_path)

        # Should be a valid MD5 hex digest (32 characters)
        assert len(result) == 32
        assert all(c in "0123456789abcdef" for c in result)

    def test_compute_checksum_deterministic(self, tmp_path: Path) -> None:
        """Should produce same checksum for same files."""
        (tmp_path / "file.py").write_text("content")

        result1 = compute_checksum(["*.py"], tmp_path)
        result2 = compute_checksum(["*.py"], tmp_path)

        assert result1 == result2

    def test_compute_checksum_empty_patterns(self, tmp_path: Path) -> None:
        """Should return EMPTY_CHECKSUM for empty patterns."""
        (tmp_path / "file.py").write_text("content")

        result = compute_checksum([], tmp_path)

        assert result == EMPTY_CHECKSUM

    def test_compute_checksum_no_matches(self, tmp_path: Path) -> None:
        """Should return EMPTY_CHECKSUM when no files match."""
        (tmp_path / "file.txt").write_text("content")

        result = compute_checksum(["*.py"], tmp_path)

        assert result == EMPTY_CHECKSUM

    def test_compute_checksum_empty_directory(self, tmp_path: Path) -> None:
        """Should return EMPTY_CHECKSUM for empty directory."""
        result = compute_checksum(["*.py"], tmp_path)

        assert result == EMPTY_CHECKSUM

    def test_compute_checksum_changes_with_content(self, tmp_path: Path) -> None:
        """Checksum should change when file content changes."""
        file = tmp_path / "file.py"
        file.write_text("original")

        checksum1 = compute_checksum(["*.py"], tmp_path)

        # Wait a bit to ensure mtime changes
        time.sleep(0.01)
        file.write_text("modified")

        checksum2 = compute_checksum(["*.py"], tmp_path)

        assert checksum1 != checksum2

    def test_compute_checksum_changes_with_new_file(self, tmp_path: Path) -> None:
        """Checksum should change when a new file is added."""
        (tmp_path / "file1.py").write_text("content1")

        checksum1 = compute_checksum(["*.py"], tmp_path)

        (tmp_path / "file2.py").write_text("content2")

        checksum2 = compute_checksum(["*.py"], tmp_path)

        assert checksum1 != checksum2

    def test_compute_checksum_changes_with_deleted_file(self, tmp_path: Path) -> None:
        """Checksum should change when a file is deleted."""
        file1 = tmp_path / "file1.py"
        file2 = tmp_path / "file2.py"
        file1.write_text("content1")
        file2.write_text("content2")

        checksum1 = compute_checksum(["*.py"], tmp_path)

        file2.unlink()

        checksum2 = compute_checksum(["*.py"], tmp_path)

        assert checksum1 != checksum2

    def test_compute_checksum_multiple_patterns(self, tmp_path: Path) -> None:
        """Should work with multiple patterns."""
        (tmp_path / "app.py").write_text("python")
        (tmp_path / "test.js").write_text("javascript")

        result = compute_checksum(["*.py", "*.js"], tmp_path)

        assert len(result) == 32
        assert result != EMPTY_CHECKSUM

    def test_compute_checksum_nested_files(self, tmp_path: Path) -> None:
        """Should work with recursive patterns."""
        subdir = tmp_path / "subdir"
        subdir.mkdir()
        (tmp_path / "root.py").write_text("root")
        (subdir / "nested.py").write_text("nested")

        result = compute_checksum(["**/*.py"], tmp_path)

        assert len(result) == 32
        assert result != EMPTY_CHECKSUM

    def test_compute_checksum_order_independent(self, tmp_path: Path) -> None:
        """Pattern order should not affect checksum (files are sorted)."""
        (tmp_path / "a.py").write_text("a")
        (tmp_path / "b.js").write_text("b")

        checksum1 = compute_checksum(["*.py", "*.js"], tmp_path)
        checksum2 = compute_checksum(["*.js", "*.py"], tmp_path)

        assert checksum1 == checksum2

    def test_compute_checksum_with_special_characters(self, tmp_path: Path) -> None:
        """Should handle special characters in file names."""
        (tmp_path / "file with spaces.py").write_text("spaces")
        (tmp_path / "file-dashes.py").write_text("dashes")

        result = compute_checksum(["*.py"], tmp_path)

        assert len(result) == 32
        assert result != EMPTY_CHECKSUM

    def test_compute_checksum_with_empty_file(self, tmp_path: Path) -> None:
        """Should handle empty files correctly."""
        (tmp_path / "empty.py").write_text("")

        result = compute_checksum(["*.py"], tmp_path)

        assert len(result) == 32
        # Empty file should still produce a checksum (based on path/size/mtime)
        assert result != EMPTY_CHECKSUM


class TestEmptyChecksum:
    """Tests for EMPTY_CHECKSUM constant."""

    def test_empty_checksum_is_valid_md5(self) -> None:
        """EMPTY_CHECKSUM should be a valid MD5 hex digest."""
        assert len(EMPTY_CHECKSUM) == 32
        assert all(c in "0123456789abcdef" for c in EMPTY_CHECKSUM)

    def test_empty_checksum_is_consistent(self) -> None:
        """EMPTY_CHECKSUM should always be the same value."""
        import hashlib

        expected = hashlib.md5(b"").hexdigest()
        assert EMPTY_CHECKSUM == expected
