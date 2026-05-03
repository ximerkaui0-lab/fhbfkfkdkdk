"""Tests for MITRE ATT&CK lookup."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sentinelflow.config import MitreConfig
from sentinelflow.mitre_attack import MitreAttackLookup


@pytest.fixture()
def mitre_data(tmp_path: Path) -> Path:
    """Create a minimal MITRE ATT&CK dataset for testing."""
    data = {
        "objects": [
            {
                "type": "attack-pattern",
                "name": "Application Layer Protocol",
                "description": (
                    "Adversaries may communicate using application"
                    " layer protocols to avoid detection."
                ),
                "kill_chain_phases": [
                    {"kill_chain_name": "mitre-attack", "phase_name": "command-and-control"}
                ],
                "external_references": [
                    {
                        "source_name": "mitre-attack",
                        "external_id": "T1071",
                        "url": "https://attack.mitre.org/techniques/T1071",
                    }
                ],
            },
            {
                "type": "attack-pattern",
                "name": "Phishing",
                "description": (
                    "Adversaries may send phishing messages to gain access to victim systems."
                ),
                "kill_chain_phases": [
                    {"kill_chain_name": "mitre-attack", "phase_name": "initial-access"}
                ],
                "external_references": [
                    {
                        "source_name": "mitre-attack",
                        "external_id": "T1566",
                        "url": "https://attack.mitre.org/techniques/T1566",
                    }
                ],
            },
            {
                "type": "attack-pattern",
                "name": "Exfiltration Over C2 Channel",
                "description": (
                    "Adversaries may steal data by exfiltrating it"
                    " over an existing command and control channel."
                ),
                "kill_chain_phases": [
                    {"kill_chain_name": "mitre-attack", "phase_name": "exfiltration"}
                ],
                "external_references": [
                    {
                        "source_name": "mitre-attack",
                        "external_id": "T1041",
                        "url": "https://attack.mitre.org/techniques/T1041",
                    }
                ],
            },
            {"type": "identity", "name": "MITRE"},
        ],
    }
    path = tmp_path / "attack.json"
    path.write_text(json.dumps(data))
    return path


@pytest.fixture()
def mitre_config(mitre_data: Path) -> MitreConfig:
    return MitreConfig(
        attack_data_url="https://unused.test",
        local_cache_path=str(mitre_data),
        cache_ttl_hours=9999,
    )


class TestMitreAttackLookup:
    @pytest.mark.asyncio
    async def test_load_from_cache(self, mitre_config: MitreConfig) -> None:
        lookup = MitreAttackLookup(mitre_config)
        await lookup.load()
        assert lookup.loaded
        assert len(lookup.get_all_technique_ids()) == 3

    @pytest.mark.asyncio
    async def test_lookup_by_id(self, mitre_config: MitreConfig) -> None:
        lookup = MitreAttackLookup(mitre_config)
        await lookup.load()
        t = lookup.lookup_by_id("T1071")
        assert t is not None
        assert t.name == "Application Layer Protocol"
        assert t.tactic == "command-and-control"

    @pytest.mark.asyncio
    async def test_lookup_missing_id(self, mitre_config: MitreConfig) -> None:
        lookup = MitreAttackLookup(mitre_config)
        await lookup.load()
        assert lookup.lookup_by_id("T9999") is None

    @pytest.mark.asyncio
    async def test_extract_ttps_from_text(self, mitre_config: MitreConfig) -> None:
        lookup = MitreAttackLookup(mitre_config)
        await lookup.load()
        results = lookup.extract_ttps_from_text("Alert references T1071 and T1566")
        assert len(results) == 2
        ids = {t.technique_id for t in results}
        assert ids == {"T1071", "T1566"}

    @pytest.mark.asyncio
    async def test_keyword_matching(self, mitre_config: MitreConfig) -> None:
        lookup = MitreAttackLookup(mitre_config)
        await lookup.load()
        results = lookup.match_by_keywords("phishing email messages access")
        assert len(results) > 0
        assert any(t.technique_id == "T1566" for t in results)
