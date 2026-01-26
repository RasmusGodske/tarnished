"""CLI entry point for tarnish."""

import argparse
import json
import sys
from pathlib import Path

from tarnish.defaults import (
    DEFAULT_CONFIG,
    DEFAULT_CONFIG_FILE,
    DEFAULT_DIR_NAME,
    DEFAULT_GITIGNORE,
)


def handle_init(args: argparse.Namespace) -> int:
    """Handle the init command - scaffold .tarnish/ directory."""
    tarnish_dir = Path.cwd() / DEFAULT_DIR_NAME
    config_path = tarnish_dir / DEFAULT_CONFIG_FILE
    gitignore_path = tarnish_dir / ".gitignore"

    if tarnish_dir.exists():
        print(f"{DEFAULT_DIR_NAME}/ already exists")
        return 0

    tarnish_dir.mkdir()
    config_path.write_text(json.dumps(DEFAULT_CONFIG, indent=2) + "\n")
    gitignore_path.write_text(DEFAULT_GITIGNORE)

    print(f"Initialized {DEFAULT_DIR_NAME}/ directory")
    return 0


def handle_save(args: argparse.Namespace) -> int:
    """Handle the save command - save checkpoint for profile."""
    print(f"save: not implemented yet (profile={args.profile}, patterns={args.patterns})")
    return 0


def handle_check(args: argparse.Namespace) -> int:
    """Handle the check command - check if profile is tarnished."""
    print(f"check: not implemented yet (profile={args.profile})")
    return 0


def handle_status(args: argparse.Namespace) -> int:
    """Handle the status command - show status of all profiles."""
    print("status: not implemented yet")
    return 0


def main() -> int:
    """Main entry point for tarnish CLI."""
    parser = argparse.ArgumentParser(
        prog="tarnish",
        description="File state checkpoint tool - has your code tarnished?"
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # init command
    subparsers.add_parser("init", help="Initialize .tarnish/ directory")

    # save command
    save_parser = subparsers.add_parser("save", help="Save checkpoint for profile")
    save_parser.add_argument("profile", help="Profile name (e.g., lint:php)")
    save_parser.add_argument(
        "patterns",
        nargs="*",
        help="Glob patterns (optional if profile exists)"
    )

    # check command
    check_parser = subparsers.add_parser("check", help="Check if profile is tarnished")
    check_parser.add_argument("profile", help="Profile name to check")

    # status command
    subparsers.add_parser("status", help="Show status of all profiles (JSON)")

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        return 0

    # Dispatch to handlers
    handlers = {
        "init": handle_init,
        "save": handle_save,
        "check": handle_check,
        "status": handle_status,
    }

    handler = handlers.get(args.command)
    if handler:
        return handler(args)

    return 0


if __name__ == "__main__":
    sys.exit(main())
