"""State dataclass for tarnished checkpoints."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class FileFingerprint:
    """Per-file fingerprint: stat fast-path plus content hash.

    The stat fields (size, mtime) are a trust heuristic, not the source of
    truth: when they match the working tree, the file is assumed unchanged
    without reading it. When they differ, the content hash decides — so
    operations that rewrite identical bytes (git pull/checkout, code
    generators) do not produce false "tarnished" reports.
    """

    size: int
    mtime: float
    content_hash: str


@dataclass
class Checkpoint:
    """A saved checkpoint for a profile.

    `files` maps relative file paths to their fingerprints. It is None for
    checkpoints written by tarnished < 0.3.0, which only stored the aggregate
    metadata checksum — those fall back to the legacy comparison until the
    profile is saved again.
    """

    checksum: str
    saved_at: datetime
    files: dict[str, FileFingerprint] | None = None


@dataclass
class State:
    """State tracking for profile checkpoints."""

    checkpoints: dict[str, Checkpoint] = field(default_factory=dict)

    @classmethod
    def from_file(cls, path: Path) -> State:
        """Load state from file, return empty state if not found."""
        if not path.exists():
            return cls()
        with open(path) as f:
            data = json.load(f)
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> State:
        """Create state from dictionary."""
        checkpoints: dict[str, Checkpoint] = {}
        for name, cp_data in data.items():
            files: dict[str, FileFingerprint] | None = None
            if "files" in cp_data:
                files = {
                    path: FileFingerprint(
                        size=fp["size"],
                        mtime=fp["mtime"],
                        content_hash=fp["content_hash"],
                    )
                    for path, fp in cp_data["files"].items()
                }
            checkpoints[name] = Checkpoint(
                checksum=cp_data["checksum"],
                saved_at=datetime.fromisoformat(cp_data["saved_at"]),
                files=files,
            )
        return cls(checkpoints=checkpoints)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        result: dict[str, Any] = {}
        for name, checkpoint in self.checkpoints.items():
            entry: dict[str, Any] = {
                "checksum": checkpoint.checksum,
                "saved_at": checkpoint.saved_at.isoformat(),
            }
            if checkpoint.files is not None:
                entry["files"] = {
                    path: {
                        "size": fp.size,
                        "mtime": fp.mtime,
                        "content_hash": fp.content_hash,
                    }
                    for path, fp in checkpoint.files.items()
                }
            result[name] = entry
        return result

    def save(self, path: Path) -> None:
        """Save state to file atomically (write to temp, then rename)."""
        path.parent.mkdir(parents=True, exist_ok=True)

        # Write to a temporary file in the same directory
        # Using same directory ensures atomic rename on same filesystem
        fd, tmp_path = tempfile.mkstemp(
            dir=path.parent,
            prefix=".state_",
            suffix=".tmp",
        )
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(self.to_dict(), f, indent=2)
                f.write("\n")
            # Atomic rename
            os.replace(tmp_path, path)
        except Exception:
            # Clean up temp file on failure
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise

    def get_checkpoint(self, name: str) -> Checkpoint | None:
        """Get a checkpoint by profile name, or None if not found."""
        return self.checkpoints.get(name)

    def set_checkpoint(
        self,
        name: str,
        checksum: str,
        files: dict[str, FileFingerprint] | None = None,
    ) -> Checkpoint:
        """Set or update a checkpoint for a profile. Returns the created checkpoint."""
        checkpoint = Checkpoint(
            checksum=checksum,
            saved_at=datetime.now(UTC),
            files=files,
        )
        self.checkpoints[name] = checkpoint
        return checkpoint

    def refresh_checkpoint_files(
        self,
        name: str,
        files: dict[str, FileFingerprint],
    ) -> None:
        """Update a checkpoint's file fingerprints WITHOUT touching saved_at.

        Used after a check verified by content that stat-drifted files are
        unchanged (e.g. after a git pull rewrote identical bytes): refreshing
        the stored stat info restores the fast path for subsequent checks.
        saved_at deliberately stays put — it records when the profile's check
        last PASSED, not when fingerprints were refreshed.
        """
        existing = self.checkpoints.get(name)
        if existing is None:
            return
        self.checkpoints[name] = Checkpoint(
            checksum=existing.checksum,
            saved_at=existing.saved_at,
            files=files,
        )
