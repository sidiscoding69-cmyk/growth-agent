"""Load and validate YAML + environment configuration."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from app.config.schema import AppConfig, EnvSettings
from app.paths import config_dir, project_root


class ConfigError(Exception):
    """Raised when configuration files are missing or invalid."""


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"Missing configuration file: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ConfigError(f"Configuration root must be a mapping: {path}")
    return data


def load_env_settings(env_file: Path | None = None) -> EnvSettings:
    """Load environment settings; secrets never enter AppConfig YAML."""
    kwargs: dict[str, Any] = {}
    if env_file is not None:
        kwargs["_env_file"] = env_file
    else:
        default_env = project_root() / ".env"
        if default_env.exists():
            kwargs["_env_file"] = default_env
    return EnvSettings(**kwargs)


def load_app_config(config_path: Path | None = None) -> AppConfig:
    """Load and validate campaigns.yaml (primary app config)."""
    path = config_path or (config_dir() / "campaigns.yaml")
    raw = _read_yaml(path)
    try:
        return AppConfig.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(f"Invalid configuration in {path}:\n{exc}") from exc


def load_schedule_yaml(path: Path | None = None) -> dict[str, Any]:
    return _read_yaml(path or (config_dir() / "schedule.yaml"))


def load_integrations_yaml(path: Path | None = None) -> dict[str, Any]:
    return _read_yaml(path or (config_dir() / "integrations.yaml"))
