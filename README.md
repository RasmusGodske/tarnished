# tarnished

A CLI tool that tracks which quality checks need re-running after code changes.

## The Problem

AI coding assistants like Claude Code often forget to re-run tests after making changes:

1. Claude modifies 5 PHP files
2. Claude runs `test:php` - tests pass ✅
3. Claude modifies 2 more PHP files to fix an issue
4. Claude says "Done!" - **but never re-ran tests after step 3** ❌
5. User discovers broken tests later 😢

This happens because AI assistants don't have persistent memory across conversation turns about which files changed after which checks ran.

## The Solution

**tarnished** tracks file state via checksums. When you modify files, profiles tracking those files become "tarnished". When a check passes, the profile becomes "clean".

```
1. Claude modifies 5 PHP files     → test:php becomes TARNISHED
2. Claude runs test:php (pass)     → test:php becomes CLEAN
3. Claude modifies 2 more PHP files → test:php becomes TARNISHED again
4. Claude runs `tarnished status`  → sees test:php is TARNISHED
5. Claude runs test:php again      → tests pass, CLEAN
6. Claude says "Done!"             → with confidence everything works ✅
```

## Installation

```bash
# Using uv (recommended)
uv tool install tarnished

# Using pip
pip install tarnished

# From source
git clone https://github.com/RasmusGodske/tarnished.git
cd tarnished
uv tool install .
```

## Quick Start

```bash
# Initialize .tarnished/ directory with config
tarnished init

# Save a checkpoint after a successful check
tarnished save lint:php "app/**/*.php" "tests/**/*.php"

# Check if files have changed since last checkpoint
tarnished check lint:php  # Exit 0 = clean, Exit 1 = tarnished

# See status of all profiles (JSON output)
tarnished status
```

## How It Works

### Core Concepts

| Concept | Description |
|---------|-------------|
| **Profile** | A named set of glob patterns (e.g., `lint:php` tracks `app/**/*.php`) |
| **Checkpoint** | A saved checksum representing file state when a check last passed |
| **Tarnished** | Files changed since the last checkpoint - check needs re-running |
| **Clean** | No changes since last checkpoint - check can be skipped |

### Profile Statuses

| Status | Meaning | Action |
|--------|---------|--------|
| `clean` | No files changed since last pass | Safe to skip |
| `tarnished` | Files changed since last pass | Must re-run check |
| `never_saved` | Check has never passed | Must run check |

### Implementation

tarnished uses file metadata (path + size + mtime) to compute checksums:

- **Git-independent** - works regardless of commit history
- **Fast** - no file content hashing required
- **Simple** - single JSON files for config and state

### File Structure

```
.tarnished/
├── config.json    # Profile patterns (commit this)
└── state.json     # Current checksums (gitignore this)
```

## Commands

| Command | Description |
|---------|-------------|
| `tarnished init` | Initialize .tarnished/ directory |
| `tarnished save <profile> [patterns...]` | Save checkpoint for profile |
| `tarnished check <profile>` | Check if profile is tarnished (exit codes below) |
| `tarnished status` | Show JSON status of all profiles |

### Exit Codes

| Code | Meaning |
|------|---------|
| 0 | Clean (no changes) |
| 1 | Tarnished (changes detected) |
| 2 | Unknown profile |

## Integration Examples

### With Test Scripts

Auto-save checkpoints on successful runs:

```bash
#!/bin/bash
# run-tests.sh

php artisan test "$@"
exit_code=$?

# Save checkpoint on success
if [ $exit_code -eq 0 ]; then
    tarnished save test:php 2>/dev/null || true
fi

exit $exit_code
```

### Pre-commit Hook

Prevent commits when checks are tarnished:

```bash
#!/bin/bash
# .git/hooks/pre-commit

status=$(tarnished status 2>/dev/null)
if echo "$status" | grep -q '"tarnished"'; then
    echo "⚠️  Some profiles are tarnished. Please run the relevant checks."
    tarnished status
    exit 1
fi
```

### CI Pipeline

```yaml
- name: Check if tests need running
  run: |
    if ! tarnished check tests; then
      echo "Test files changed - running tests"
      npm test && tarnished save tests
    else
      echo "Tests are clean - skipping"
    fi
```

### Claude Code Integration

Add to your `CLAUDE.md` or agent instructions:

```markdown
## Before Completing Any Task

Run `tarnished status` to verify quality checks:
- If any profile is "tarnished", run that check
- If the check fails, fix it and re-run
- Only mark complete when relevant profiles are "clean"
```

## Example Configuration

```json
{
  "profiles": {
    "lint:php": {
      "patterns": ["app/**/*.php", "tests/**/*.php", "config/**/*.php"]
    },
    "lint:js": {
      "patterns": ["resources/js/**/*.vue", "resources/js/**/*.ts"]
    },
    "test:php": {
      "patterns": ["app/**/*.php", "tests/**/*.php"]
    },
    "test:e2e": {
      "patterns": ["e2e/**/*.ts", "resources/js/**/*.vue"]
    }
  }
}
```

## Why "Tarnished"?

Like silver that tarnishes when exposed to air, your code "tarnishes" when modified - it needs polishing (checking) before it's ready. Once you run your checks and they pass, the code is clean again.

## License

MIT
