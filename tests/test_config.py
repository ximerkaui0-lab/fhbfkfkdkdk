"""Tests for configuration loading and validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from sentinelflow.config import Settings, load_settings


class TestConfigLoading:
    def test_load_from_yaml(self, tmp_path: Path) -> None:
        cfg = tmp_path / "config.yaml"
        cfg.write_text(
            """
splunk:
  base_url: "https://splunk.example.com:8089"
  token: "my-token"
  lookback_hours: 12
crowdstrike:
  base_url: "https://api.cs.example.com"
  client_id: "cid"
  client_secret: "csecret"
"""
        )
        settings = load_settings(cfg)
        assert settings.splunk.base_url == "https://splunk.example.com:8089"
        assert settings.splunk.lookback_hours == 12
        assert settings.crowdstrike.client_id == "cid"

    def test_env_var_resolution(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("TEST_SPLUNK_TOKEN", "resolved-token")
        cfg = tmp_path / "config.yaml"
        cfg.write_text(
            """
splunk:
  base_url: "https://splunk.test:8089"
  token: "${TEST_SPLUNK_TOKEN}"
"""
        )
        settings = load_settings(cfg)
        assert settings.splunk.token == "resolved-token"

    def test_missing_env_var_kept_as_placeholder(self, tmp_path: Path) -> None:
        cfg = tmp_path / "config.yaml"
        cfg.write_text(
            """
splunk:
  base_url: "https://splunk.test:8089"
  token: "${NONEXISTENT_VAR}"
"""
        )
        settings = load_settings(cfg)
        assert settings.splunk.token == "${NONEXISTENT_VAR}"

    def test_invalid_log_level(self) -> None:
        with pytest.raises(ValueError, match="Invalid log level"):
            Settings(
                splunk={"base_url": "https://x"},  # type: ignore[arg-type]
                logging={"level": "INVALID"},  # type: ignore[arg-type]
            )

    def test_defaults(self) -> None:
        s = Settings(splunk={"base_url": "https://x"})  # type: ignore[arg-type]
        assert s.resilience.max_retries == 5
        assert s.pipeline.concurrency == 20
        assert s.classification.confidence_threshold == 0.85
