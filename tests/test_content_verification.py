"""Tests for content-verified change detection (the git-index strategy).

These encode the motivating incidents: git pull/checkout and code generators
rewrite byte-identical files with fresh mtimes, which the legacy stat-only
checksum reported as "tarnished" — a false alarm that trains users to skip
the gate.
"""

import json
import os
from pathlib import Path

import pytest

from tarnished.checksum import compute_manifest, diff_manifest, manifest_checksum
from tarnished.models.State import FileFingerprint, State


def _bump_mtime(path: Path, seconds: float = 10.0) -> None:
    """Simulate a rewrite-with-identical-content (git pull/checkout)."""
    stat = path.stat()
    os.utime(path, (stat.st_atime + seconds, stat.st_mtime + seconds))


class TestDiffManifest:
    def test_unchanged_tree_is_clean(self, tmp_path: Path) -> None:
        (tmp_path / "a.txt").write_text("hello")
        manifest = compute_manifest(["*.txt"], tmp_path)

        changed, refreshed = diff_manifest(manifest, ["*.txt"], tmp_path)

        assert changed is False
        assert refreshed == manifest

    def test_identical_content_with_fresh_mtime_is_clean(self, tmp_path: Path) -> None:
        """THE motivating case: git pull rewrites identical bytes."""
        f = tmp_path / "a.txt"
        f.write_text("hello")
        manifest = compute_manifest(["*.txt"], tmp_path)

        # Rewrite identical content, then force a different mtime
        f.write_text("hello")
        _bump_mtime(f)

        changed, refreshed = diff_manifest(manifest, ["*.txt"], tmp_path)

        assert changed is False
        # The refreshed manifest carries the NEW stat so the fast path returns
        assert refreshed["a.txt"].mtime == f.stat().st_mtime
        assert refreshed["a.txt"].content_hash == manifest["a.txt"].content_hash

    def test_content_change_is_tarnished(self, tmp_path: Path) -> None:
        f = tmp_path / "a.txt"
        f.write_text("hello")
        manifest = compute_manifest(["*.txt"], tmp_path)

        f.write_text("changed")

        changed, refreshed = diff_manifest(manifest, ["*.txt"], tmp_path)

        assert changed is True
        assert refreshed == {}

    def test_added_file_is_tarnished(self, tmp_path: Path) -> None:
        (tmp_path / "a.txt").write_text("hello")
        manifest = compute_manifest(["*.txt"], tmp_path)

        (tmp_path / "b.txt").write_text("new")

        changed, _ = diff_manifest(manifest, ["*.txt"], tmp_path)

        assert changed is True

    def test_removed_file_is_tarnished(self, tmp_path: Path) -> None:
        (tmp_path / "a.txt").write_text("hello")
        (tmp_path / "b.txt").write_text("world")
        manifest = compute_manifest(["*.txt"], tmp_path)

        (tmp_path / "b.txt").unlink()

        changed, _ = diff_manifest(manifest, ["*.txt"], tmp_path)

        assert changed is True

    def test_stat_fast_path_skips_reading(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Files with unchanged stat must not be opened at all."""
        (tmp_path / "a.txt").write_text("hello")
        manifest = compute_manifest(["*.txt"], tmp_path)

        def explode(*args: object, **kwargs: object) -> None:
            raise AssertionError("fast path must not read file contents")

        monkeypatch.setattr("tarnished.checksum.fingerprint_file", explode)

        changed, _ = diff_manifest(manifest, ["*.txt"], tmp_path)

        assert changed is False


class TestManifestChecksum:
    def test_stable_across_mtime_churn(self, tmp_path: Path) -> None:
        f = tmp_path / "a.txt"
        f.write_text("hello")
        before = manifest_checksum(compute_manifest(["*.txt"], tmp_path))

        _bump_mtime(f)
        after = manifest_checksum(compute_manifest(["*.txt"], tmp_path))

        assert before == after

    def test_changes_with_content(self, tmp_path: Path) -> None:
        f = tmp_path / "a.txt"
        f.write_text("hello")
        before = manifest_checksum(compute_manifest(["*.txt"], tmp_path))

        f.write_text("changed")
        after = manifest_checksum(compute_manifest(["*.txt"], tmp_path))

        assert before != after


class TestCliContentVerification:
    """End-to-end through the CLI handlers, including state refresh."""

    @pytest.fixture
    def project(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        monkeypatch.chdir(tmp_path)
        from tarnished.cli import handle_init

        class Args:
            pass

        handle_init(Args())
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "a.py").write_text("print('hi')")
        return tmp_path

    def _save(self, profile: str = "lint") -> int:
        from tarnished.cli import handle_save

        class Args:
            pass

        args = Args()
        args.profile = profile
        args.patterns = ["src/**/*.py"]
        return handle_save(args)

    def _check(self, profile: str = "lint") -> int:
        from tarnished.cli import handle_check

        class Args:
            pass

        args = Args()
        args.profile = profile
        return handle_check(args)

    def test_check_clean_after_identical_rewrite(self, project: Path) -> None:
        assert self._save() == 0

        f = project / "src" / "a.py"
        f.write_text("print('hi')")
        _bump_mtime(f)

        assert self._check() == 0  # clean — content verified

    def test_check_tarnished_after_content_change(self, project: Path) -> None:
        assert self._save() == 0

        (project / "src" / "a.py").write_text("print('changed')")

        assert self._check() == 1

    def test_refresh_persists_new_stat_without_touching_saved_at(self, project: Path) -> None:
        assert self._save() == 0
        state_path = project / ".tarnished" / "state.json"
        saved_at_before = json.loads(state_path.read_text())["lint"]["saved_at"]

        f = project / "src" / "a.py"
        _bump_mtime(f)
        assert self._check() == 0

        data = json.loads(state_path.read_text())["lint"]
        assert data["saved_at"] == saved_at_before
        assert data["files"]["src/a.py"]["mtime"] == f.stat().st_mtime

    def test_legacy_checkpoint_still_compares(self, project: Path) -> None:
        """State written by < 0.3.0 (no files manifest) keeps legacy semantics."""
        assert self._save() == 0
        state_path = project / ".tarnished" / "state.json"

        # Strip the manifest to simulate a legacy state file
        data = json.loads(state_path.read_text())
        from tarnished.checksum import compute_checksum

        data["lint"].pop("files")
        data["lint"]["checksum"] = compute_checksum(["src/**/*.py"], project)
        state_path.write_text(json.dumps(data))

        assert self._check() == 0  # untouched tree: clean

        _bump_mtime(project / "src" / "a.py")
        assert self._check() == 1  # legacy semantics: mtime change tarnishes

    def test_state_roundtrip_preserves_manifest(self, project: Path) -> None:
        assert self._save() == 0
        state = State.from_file(project / ".tarnished" / "state.json")
        cp = state.get_checkpoint("lint")
        assert cp is not None and cp.files is not None
        assert isinstance(cp.files["src/a.py"], FileFingerprint)
