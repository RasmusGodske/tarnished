"""Checksum computation logic for tarnished."""

import hashlib
from pathlib import Path

from tarnished.models.State import FileFingerprint

# Consistent checksum for empty file list
EMPTY_CHECKSUM = hashlib.md5(b"").hexdigest()


def expand_patterns(patterns: list[str], base_path: Path) -> list[Path]:
    """Expand glob patterns to a sorted list of files.

    Args:
        patterns: List of glob patterns to expand
        base_path: Base directory for glob expansion

    Returns:
        Sorted list of unique file paths matching the patterns.
        Symlinks are followed (resolved to their targets).
    """
    files: set[Path] = set()

    for pattern in patterns:
        for path in base_path.glob(pattern):
            # Only include files, not directories
            if path.is_file():
                # Follow symlinks by resolving the path
                resolved = path.resolve()
                files.add(resolved)

    # Sort for deterministic order
    return sorted(files)


def compute_checksum(patterns: list[str], base_path: Path) -> str:
    """Compute checksum from file metadata matching patterns.

    Uses file path (relative to base_path), size, and modification time
    to compute a deterministic checksum. This is faster than hashing
    file contents.

    Args:
        patterns: List of glob patterns to match files
        base_path: Base directory for pattern matching

    Returns:
        MD5 hex digest of combined file metadata, or EMPTY_CHECKSUM
        if no files match.
    """
    base_path = base_path.resolve()
    files = expand_patterns(patterns, base_path)

    if not files:
        return EMPTY_CHECKSUM

    # Build metadata string
    metadata_parts: list[str] = []

    for file_path in files:
        stat = file_path.stat()
        # Use relative path for portability, stat for change detection
        try:
            relative_path = file_path.relative_to(base_path)
        except ValueError:
            # File is outside base_path (e.g., resolved symlink)
            # Use absolute path as fallback
            relative_path = file_path

        # Include path, size, and mtime in metadata
        # Using repr() for mtime to preserve full precision
        metadata_parts.append(f"{relative_path} {stat.st_size} {stat.st_mtime!r}")

    # Hash the combined metadata
    combined = "\n".join(metadata_parts)
    return hashlib.md5(combined.encode()).hexdigest()


def _relative_key(file_path: Path, base_path: Path) -> str:
    """Stable manifest key for a file: relative to base when possible."""
    try:
        return str(file_path.relative_to(base_path))
    except ValueError:
        # File is outside base_path (e.g., resolved symlink)
        return str(file_path)


def fingerprint_file(file_path: Path) -> FileFingerprint:
    """Compute a file's fingerprint: stat fast-path fields + content hash."""
    stat = file_path.stat()
    hasher = hashlib.md5()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            hasher.update(chunk)
    return FileFingerprint(
        size=stat.st_size,
        mtime=stat.st_mtime,
        content_hash=hasher.hexdigest(),
    )


def compute_manifest(patterns: list[str], base_path: Path) -> dict[str, FileFingerprint]:
    """Fingerprint every file matching the patterns.

    Reads file contents (unlike compute_checksum) — used at save time, where
    the cost is paid once so that later checks can verify by content instead
    of trusting mtime.
    """
    base_path = base_path.resolve()
    manifest: dict[str, FileFingerprint] = {}
    for file_path in expand_patterns(patterns, base_path):
        manifest[_relative_key(file_path, base_path)] = fingerprint_file(file_path)
    return manifest


def manifest_checksum(manifest: dict[str, FileFingerprint]) -> str:
    """Aggregate content-based checksum for a manifest.

    Derived purely from paths and content hashes — deliberately NOT from
    stat data — so it is stable across operations that rewrite identical
    bytes (git pull/checkout, code generators).
    """
    if not manifest:
        return EMPTY_CHECKSUM
    parts = [f"{path} {fp.content_hash}" for path, fp in sorted(manifest.items())]
    return hashlib.md5("\n".join(parts).encode()).hexdigest()


def diff_manifest(
    manifest: dict[str, FileFingerprint],
    patterns: list[str],
    base_path: Path,
) -> tuple[bool, dict[str, FileFingerprint]]:
    """Compare the working tree against a saved manifest.

    The git-index strategy: a file whose size and mtime match its fingerprint
    is trusted unchanged without reading it; a file whose stat drifted is
    verified by content hash. Identical bytes with a fresh mtime — git
    pull/checkout, regenerated-but-identical files — therefore compare clean.

    (Shared limitation with git: a content change that preserves both size
    and mtime is not detected by the fast path. This requires deliberately
    back-dating mtimes and does not occur in normal workflows.)

    Returns:
        (changed, refreshed_manifest). When changed is False,
        refreshed_manifest carries current stat info for any stat-drifted
        (but content-identical) files, so the caller can persist it and
        restore the fast path for subsequent checks. When changed is True,
        refreshed_manifest is empty and must not be persisted.
    """
    base_path = base_path.resolve()
    current_files = expand_patterns(patterns, base_path)

    current_keys = {_relative_key(p, base_path): p for p in current_files}
    if set(current_keys) != set(manifest):
        # Files were added or removed
        return True, {}

    refreshed: dict[str, FileFingerprint] = {}
    for key, file_path in current_keys.items():
        saved = manifest[key]
        stat = file_path.stat()
        if stat.st_size == saved.size and stat.st_mtime == saved.mtime:
            # Stat fast-path: trust unchanged without reading
            refreshed[key] = saved
            continue
        current = fingerprint_file(file_path)
        if current.content_hash != saved.content_hash:
            return True, {}
        # Content identical despite stat drift — remember the new stat
        refreshed[key] = current

    return False, refreshed
