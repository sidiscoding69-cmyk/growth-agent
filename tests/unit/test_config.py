"""Config validation tests."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from app.config.loader import ConfigError, load_app_config
from app.config.schema import AppConfig, EnvSettings
from app.paths import config_dir, project_root


def test_default_campaigns_yaml_loads() -> None:
    config = load_app_config()
    assert config.app.name == "Oldo Growth Agent"
    assert config.app.timezone == "Asia/Kolkata"
    assert len(config.campaigns) >= 4
    assert config.models.cloud_quality.max_spend_usd_per_run == 0.20
    assert config.models.cloud_quality.max_spend_usd_per_day == 0.60
    assert config.models.cloud_quality.max_spend_usd_per_month == 15.00
    assert config.publishing.auto_publish_enabled is False
    assert config.reddit.live_collection_enabled is True
    assert config.integrations.octosift.live_access_approval_recorded is True


def test_openmagpie_rejects_disabled_connectors(tmp_path: Path) -> None:
    raw = yaml.safe_load((config_dir() / "campaigns.yaml").read_text(encoding="utf-8"))
    raw["integrations"]["openmagpie"]["connectors"]["reddit"] = True
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.dump(raw), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_app_config(bad)


def test_publishing_rejects_auto_publish() -> None:
    with pytest.raises(Exception):
        AppConfig.model_validate(
            {
                "publishing": {
                    "auto_publish_enabled": True,
                    "manual_submission_required": True,
                }
            }
        )


def test_bind_host_must_be_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OLDO_IN_DOCKER", raising=False)
    monkeypatch.delenv("OLDO_BIND_HOST", raising=False)
    monkeypatch.delenv("OLDO_OLLAMA_BASE_URL", raising=False)
    monkeypatch.setenv("OLDO_IN_DOCKER", "0")
    monkeypatch.setenv("OLDO_BIND_HOST", "0.0.0.0")
    with pytest.raises(Exception):
        EnvSettings(_env_file=None)


def test_bind_host_allows_all_interfaces_in_docker(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OLDO_IN_DOCKER", "1")
    monkeypatch.setenv("OLDO_BIND_HOST", "0.0.0.0")
    monkeypatch.delenv("OLDO_OLLAMA_BASE_URL", raising=False)
    settings = EnvSettings(_env_file=None)
    assert settings.oldo_bind_host == "0.0.0.0"
    assert settings.ollama_base_url("http://127.0.0.1:11434/v1") == "http://127.0.0.1:11434/v1"
    monkeypatch.setenv("OLDO_OLLAMA_BASE_URL", "http://host.docker.internal:11434/v1")
    settings2 = EnvSettings(_env_file=None)
    assert (
        settings2.ollama_base_url("http://127.0.0.1:11434/v1")
        == "http://host.docker.internal:11434/v1"
    )


def test_env_example_exists() -> None:
    assert (project_root() / ".env.example").exists()
