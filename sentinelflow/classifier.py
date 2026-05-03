"""ML-based alert classification engine using TF-IDF + RandomForest."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer

from sentinelflow.config import ClassificationConfig
from sentinelflow.models import ClassificationResult, EnrichedAlert, Severity

logger = logging.getLogger("sentinelflow.classifier")


class AlertClassifier:
    """Classify alerts into severity levels using TF-IDF vectorisation and
    a RandomForestClassifier trained on historical SOC data.
    """

    SEVERITY_CLASSES: list[str] = [s.value for s in Severity]

    def __init__(self, config: ClassificationConfig) -> None:
        self._cfg = config
        self._vectorizer: TfidfVectorizer | None = None
        self._model: RandomForestClassifier | None = None
        self._model_version = "1.0.0"

    @property
    def is_loaded(self) -> bool:
        return self._vectorizer is not None and self._model is not None

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def load(self) -> None:
        """Load a pre-trained model and vectorizer from disk."""
        model_path = Path(self._cfg.model_path)
        vec_path = Path(self._cfg.vectorizer_path)
        if not model_path.exists() or not vec_path.exists():
            logger.warning(
                "Model artifacts not found at %s / %s – classifier will use rule-based fallback",
                model_path,
                vec_path,
            )
            return
        self._model = joblib.load(model_path)
        self._vectorizer = joblib.load(vec_path)
        logger.info("Loaded classifier model v%s", self._model_version)

    def save(self) -> None:
        """Persist the trained model and vectorizer."""
        if self._model is None or self._vectorizer is None:
            msg = "No model to save – train first"
            raise RuntimeError(msg)
        model_path = Path(self._cfg.model_path)
        vec_path = Path(self._cfg.vectorizer_path)
        model_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self._model, model_path)
        joblib.dump(self._vectorizer, vec_path)
        logger.info("Saved classifier artifacts to %s", model_path.parent)

    # ------------------------------------------------------------------
    # Training
    # ------------------------------------------------------------------

    def train(self, descriptions: list[str], labels: list[str]) -> dict[str, Any]:
        """Train the classifier on labelled alert descriptions.

        Returns training metrics dict.
        """
        self._vectorizer = TfidfVectorizer(
            max_features=5000,
            ngram_range=(1, 2),
            stop_words="english",
            sublinear_tf=True,
        )
        x_tfidf = self._vectorizer.fit_transform(descriptions)

        self._model = RandomForestClassifier(
            n_estimators=200,
            max_depth=30,
            min_samples_split=5,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        )
        self._model.fit(x_tfidf, labels)

        accuracy = float(self._model.score(x_tfidf, labels))
        logger.info("Training accuracy: %.4f on %d samples", accuracy, len(labels))
        return {"accuracy": accuracy, "n_samples": len(labels), "n_features": x_tfidf.shape[1]}

    # ------------------------------------------------------------------
    # Classification
    # ------------------------------------------------------------------

    def classify(self, enriched: EnrichedAlert) -> ClassificationResult:
        """Classify a single enriched alert."""
        text = self._build_feature_text(enriched)

        if self._model is not None and self._vectorizer is not None:
            return self._ml_classify(text)

        return self._rule_based_classify(enriched)

    def classify_batch(self, alerts: list[EnrichedAlert]) -> list[ClassificationResult]:
        """Classify a batch of enriched alerts."""
        if self._model is None or self._vectorizer is None:
            return [self._rule_based_classify(a) for a in alerts]

        texts = [self._build_feature_text(a) for a in alerts]
        x = self._vectorizer.transform(texts)
        predictions = self._model.predict(x)
        probabilities = self._model.predict_proba(x)

        results: list[ClassificationResult] = []
        for pred, probs in zip(predictions, probabilities, strict=True):
            max_conf = float(np.max(probs))
            feature_imp = self._top_features(texts[0]) if len(texts) == 1 else {}
            results.append(
                ClassificationResult(
                    assigned_severity=Severity(pred),
                    confidence=max_conf,
                    model_version=self._model_version,
                    feature_importances=feature_imp,
                )
            )
        return results

    def _ml_classify(self, text: str) -> ClassificationResult:
        assert self._vectorizer is not None  # noqa: S101
        assert self._model is not None  # noqa: S101

        x = self._vectorizer.transform([text])
        prediction = self._model.predict(x)[0]
        proba = self._model.predict_proba(x)[0]
        max_conf = float(np.max(proba))

        return ClassificationResult(
            assigned_severity=Severity(prediction),
            confidence=max_conf,
            model_version=self._model_version,
            feature_importances=self._top_features(text),
        )

    def _rule_based_classify(self, enriched: EnrichedAlert) -> ClassificationResult:
        """Fallback classification based on heuristic rules."""
        severity_str = enriched.alert.severity.lower()
        severity_map: dict[str, Severity] = {
            "critical": Severity.P1,
            "high": Severity.P2,
            "medium": Severity.P3,
            "low": Severity.P4,
            "informational": Severity.P5,
            "info": Severity.P5,
        }
        assigned = severity_map.get(severity_str, Severity.P3)

        if enriched.mitre_techniques:
            tactics = {t.tactic for t in enriched.mitre_techniques}
            if tactics & {"execution", "lateral-movement", "exfiltration"}:
                assigned = Severity.P1

        return ClassificationResult(
            assigned_severity=assigned,
            confidence=0.60,
            model_version="rule-based",
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_feature_text(enriched: EnrichedAlert) -> str:
        parts = [
            enriched.alert.signature,
            enriched.alert.description,
            enriched.alert.severity,
        ]
        if enriched.host_context:
            parts.extend(
                [
                    enriched.host_context.hostname,
                    enriched.host_context.platform_name,
                ]
            )
        for t in enriched.mitre_techniques:
            parts.append(f"{t.technique_id} {t.name} {t.tactic}")
        return " ".join(filter(None, parts))

    def _top_features(self, text: str, top_n: int = 5) -> dict[str, float]:
        if self._vectorizer is None or self._model is None:
            return {}
        feature_names = self._vectorizer.get_feature_names_out()
        importances = self._model.feature_importances_
        x = self._vectorizer.transform([text])
        nonzero = x.nonzero()[1]
        scored = {feature_names[i]: float(importances[i]) for i in nonzero}
        return dict(sorted(scored.items(), key=lambda kv: kv[1], reverse=True)[:top_n])
