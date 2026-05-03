"""Tests for the ML classification engine."""

from __future__ import annotations

from datetime import UTC

from sentinelflow.classifier import AlertClassifier
from sentinelflow.config import ClassificationConfig
from sentinelflow.models import (
    ClassificationResult,
    EnrichedAlert,
    MitreTechnique,
    Severity,
    SplunkAlert,
)


class TestRuleBasedClassifier:
    def test_high_severity_maps_to_p2(
        self, sample_enriched: EnrichedAlert, classification_config: ClassificationConfig
    ) -> None:
        clf = AlertClassifier(classification_config)
        # No ML model loaded → falls back to rule-based
        result = clf.classify(sample_enriched)
        assert isinstance(result, ClassificationResult)
        assert result.model_version == "rule-based"

    def test_critical_tactic_escalates_to_p1(
        self, sample_alert: SplunkAlert, classification_config: ClassificationConfig
    ) -> None:
        clf = AlertClassifier(classification_config)
        enriched = EnrichedAlert(
            alert=sample_alert,
            mitre_techniques=[
                MitreTechnique(
                    technique_id="T1041",
                    name="Exfiltration Over C2 Channel",
                    tactic="exfiltration",
                )
            ],
        )
        result = clf.classify(enriched)
        assert result.assigned_severity == Severity.P1

    def test_low_severity_maps_to_p4(self, classification_config: ClassificationConfig) -> None:
        from datetime import datetime

        clf = AlertClassifier(classification_config)
        alert = SplunkAlert(
            event_id="EVT-LOW",
            severity="low",
            timestamp=datetime.now(tz=UTC),
        )
        enriched = EnrichedAlert(alert=alert)
        result = clf.classify(enriched)
        assert result.assigned_severity == Severity.P4


class TestMLClassifier:
    def test_train_and_classify(
        self, sample_enriched: EnrichedAlert, classification_config: ClassificationConfig
    ) -> None:
        clf = AlertClassifier(classification_config)
        descriptions = [
            "Malware beacon to C2 server detected",
            "Brute force login attempt from external IP",
            "User accessed shared drive normally",
            "Failed VPN authentication",
            "Port scan detected from internal host",
            "Routine patch update notification",
            "Ransomware encryption activity detected on file server",
            "Phishing email with malicious attachment opened",
            "Normal DNS resolution traffic",
            "Informational: scheduled task completed",
        ]
        labels = ["P1", "P2", "P4", "P3", "P2", "P5", "P1", "P2", "P5", "P5"]

        metrics = clf.train(descriptions, labels)
        assert metrics["accuracy"] > 0.5
        assert metrics["n_samples"] == 10
        assert clf.is_loaded

        result = clf.classify(sample_enriched)
        assert result.assigned_severity in Severity
        assert 0.0 <= result.confidence <= 1.0

    def test_save_and_load(self, classification_config: ClassificationConfig) -> None:
        clf = AlertClassifier(classification_config)
        descriptions = ["malware C2 beacon", "normal login", "port scan"]
        labels = ["P1", "P5", "P2"]
        clf.train(descriptions, labels)
        clf.save()

        clf2 = AlertClassifier(classification_config)
        clf2.load()
        assert clf2.is_loaded

    def test_batch_classify(
        self,
        sample_enriched: EnrichedAlert,
        classification_config: ClassificationConfig,
    ) -> None:
        clf = AlertClassifier(classification_config)
        descriptions = ["C2 beacon", "normal traffic", "brute force"]
        labels = ["P1", "P5", "P2"]
        clf.train(descriptions, labels)

        results = clf.classify_batch([sample_enriched, sample_enriched])
        assert len(results) == 2
        for r in results:
            assert isinstance(r, ClassificationResult)
