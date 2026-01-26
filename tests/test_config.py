"""Tests for Config dataclass."""

import json
from pathlib import Path
from typing import Any

from tarnished.models import Config, Profile


class TestProfile:
    """Tests for Profile dataclass."""

    def test_profile_default_patterns(self) -> None:
        """Should have empty patterns by default."""
        profile = Profile()

        assert profile.patterns == []

    def test_profile_with_patterns(self) -> None:
        """Should store provided patterns."""
        patterns = ["*.py", "*.js"]
        profile = Profile(patterns=patterns)

        assert profile.patterns == patterns

    def test_profile_patterns_are_independent(self) -> None:
        """Each Profile should have its own patterns list."""
        profile1 = Profile()
        profile2 = Profile()

        profile1.patterns.append("*.py")

        assert profile1.patterns == ["*.py"]
        assert profile2.patterns == []


class TestConfig:
    """Tests for Config dataclass."""

    def test_config_default_profiles(self) -> None:
        """Should have empty profiles by default."""
        config = Config()

        assert config.profiles == {}

    def test_config_with_profiles(self) -> None:
        """Should store provided profiles."""
        profiles = {"lint:php": Profile(patterns=["*.php"])}
        config = Config(profiles=profiles)

        assert "lint:php" in config.profiles
        assert config.profiles["lint:php"].patterns == ["*.php"]


class TestConfigFromDict:
    """Tests for Config.from_dict factory method."""

    def test_from_dict_empty(self) -> None:
        """Should create empty config from empty dict."""
        config = Config.from_dict({})

        assert config.profiles == {}

    def test_from_dict_with_profiles(self) -> None:
        """Should create config with profiles from dict."""
        data = {
            "profiles": {
                "lint:php": {"patterns": ["app/**/*.php", "tests/**/*.php"]},
                "lint:js": {"patterns": ["resources/js/**/*.vue"]},
            }
        }

        config = Config.from_dict(data)

        assert len(config.profiles) == 2
        assert config.profiles["lint:php"].patterns == ["app/**/*.php", "tests/**/*.php"]
        assert config.profiles["lint:js"].patterns == ["resources/js/**/*.vue"]

    def test_from_dict_missing_patterns(self) -> None:
        """Should default to empty patterns if not provided."""
        data: dict[str, Any] = {"profiles": {"empty": {}}}

        config = Config.from_dict(data)

        assert config.profiles["empty"].patterns == []

    def test_from_dict_missing_profiles_key(self) -> None:
        """Should default to empty profiles if key missing."""
        data = {"other_key": "value"}

        config = Config.from_dict(data)

        assert config.profiles == {}


class TestConfigToDict:
    """Tests for Config.to_dict method."""

    def test_to_dict_empty(self) -> None:
        """Should convert empty config to dict."""
        config = Config()

        result = config.to_dict()

        assert result == {"profiles": {}}

    def test_to_dict_with_profiles(self) -> None:
        """Should convert config with profiles to dict."""
        config = Config(
            profiles={
                "lint:php": Profile(patterns=["*.php"]),
                "lint:js": Profile(patterns=["*.js", "*.vue"]),
            }
        )

        result = config.to_dict()

        assert result == {
            "profiles": {
                "lint:php": {"patterns": ["*.php"]},
                "lint:js": {"patterns": ["*.js", "*.vue"]},
            }
        }

    def test_to_dict_roundtrip(self) -> None:
        """Should roundtrip through to_dict and from_dict."""
        original = Config(
            profiles={
                "profile1": Profile(patterns=["*.py"]),
                "profile2": Profile(patterns=["*.js", "*.ts"]),
            }
        )

        reconstructed = Config.from_dict(original.to_dict())

        assert len(reconstructed.profiles) == 2
        assert reconstructed.profiles["profile1"].patterns == ["*.py"]
        assert reconstructed.profiles["profile2"].patterns == ["*.js", "*.ts"]


class TestConfigFromFile:
    """Tests for Config.from_file factory method."""

    def test_from_file_not_found(self, tmp_path: Path) -> None:
        """Should return empty config if file doesn't exist."""
        config = Config.from_file(tmp_path / "nonexistent.json")

        assert config.profiles == {}

    def test_from_file_exists(self, tmp_path: Path) -> None:
        """Should load config from existing file."""
        config_path = tmp_path / "config.json"
        config_path.write_text(
            json.dumps(
                {
                    "profiles": {
                        "test": {"patterns": ["*.test"]}
                    }
                }
            )
        )

        config = Config.from_file(config_path)

        assert "test" in config.profiles
        assert config.profiles["test"].patterns == ["*.test"]

    def test_from_file_empty_json(self, tmp_path: Path) -> None:
        """Should handle empty JSON object."""
        config_path = tmp_path / "config.json"
        config_path.write_text("{}")

        config = Config.from_file(config_path)

        assert config.profiles == {}


class TestConfigSave:
    """Tests for Config.save method."""

    def test_save_creates_file(self, tmp_path: Path) -> None:
        """Should create config file."""
        config = Config(profiles={"test": Profile(patterns=["*.py"])})
        config_path = tmp_path / "config.json"

        config.save(config_path)

        assert config_path.exists()

    def test_save_creates_parent_dirs(self, tmp_path: Path) -> None:
        """Should create parent directories if they don't exist."""
        config = Config()
        config_path = tmp_path / "nested" / "dir" / "config.json"

        config.save(config_path)

        assert config_path.exists()

    def test_save_pretty_prints(self, tmp_path: Path) -> None:
        """Should save with pretty printing (indent=2)."""
        config = Config(profiles={"test": Profile(patterns=["*.py"])})
        config_path = tmp_path / "config.json"

        config.save(config_path)

        content = config_path.read_text()
        # Should have newlines and indentation
        assert "\n" in content
        assert "  " in content

    def test_save_trailing_newline(self, tmp_path: Path) -> None:
        """Should have trailing newline."""
        config = Config()
        config_path = tmp_path / "config.json"

        config.save(config_path)

        content = config_path.read_text()
        assert content.endswith("\n")

    def test_save_valid_json(self, tmp_path: Path) -> None:
        """Should save valid JSON that can be read back."""
        config = Config(
            profiles={
                "lint:php": Profile(patterns=["*.php"]),
            }
        )
        config_path = tmp_path / "config.json"

        config.save(config_path)

        # Should be able to load it back
        loaded = Config.from_file(config_path)
        assert loaded.profiles["lint:php"].patterns == ["*.php"]

    def test_save_overwrites_existing(self, tmp_path: Path) -> None:
        """Should overwrite existing file."""
        config_path = tmp_path / "config.json"
        config_path.write_text('{"profiles": {"old": {"patterns": ["*.old"]}}}')

        new_config = Config(profiles={"new": Profile(patterns=["*.new"])})
        new_config.save(config_path)

        loaded = Config.from_file(config_path)
        assert "old" not in loaded.profiles
        assert "new" in loaded.profiles


class TestConfigGetProfile:
    """Tests for Config.get_profile method."""

    def test_get_profile_exists(self) -> None:
        """Should return profile when it exists."""
        config = Config(profiles={"test": Profile(patterns=["*.py"])})

        profile = config.get_profile("test")

        assert profile is not None
        assert profile.patterns == ["*.py"]

    def test_get_profile_not_found(self) -> None:
        """Should return None when profile doesn't exist."""
        config = Config()

        profile = config.get_profile("nonexistent")

        assert profile is None


class TestConfigSetProfile:
    """Tests for Config.set_profile method."""

    def test_set_profile_new(self) -> None:
        """Should add new profile."""
        config = Config()

        config.set_profile("test", Profile(patterns=["*.py"]))

        assert "test" in config.profiles
        assert config.profiles["test"].patterns == ["*.py"]

    def test_set_profile_update(self) -> None:
        """Should update existing profile."""
        config = Config(profiles={"test": Profile(patterns=["*.old"])})

        config.set_profile("test", Profile(patterns=["*.new"]))

        assert config.profiles["test"].patterns == ["*.new"]
