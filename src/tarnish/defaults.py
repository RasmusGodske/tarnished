"""Default configuration and constants for tarnish."""

from typing import Any

DEFAULT_DIR_NAME: str = ".tarnish"
DEFAULT_CONFIG_FILE: str = "config.json"
DEFAULT_STATE_FILE: str = "state.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "profiles": {}
}

DEFAULT_GITIGNORE: str = """# tarnish state file (local, not committed)
state.json
"""
