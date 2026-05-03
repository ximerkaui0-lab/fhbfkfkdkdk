"""MITRE ATT&CK framework TTP cross-referencing."""

from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Any

import aiohttp

from sentinelflow.config import MitreConfig
from sentinelflow.models import MitreTechnique

logger = logging.getLogger("sentinelflow.mitre")

_TECHNIQUE_ID_RE = re.compile(r"T\d{4}(?:\.\d{3})?")


class MitreAttackLookup:
    """Load and query the MITRE ATT&CK enterprise knowledge base."""

    def __init__(self, config: MitreConfig) -> None:
        self._cfg = config
        self._techniques: dict[str, MitreTechnique] = {}
        self._keyword_index: dict[str, list[str]] = {}
        self._loaded_at: float = 0.0

    @property
    def loaded(self) -> bool:
        return len(self._techniques) > 0

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------

    async def load(self, session: aiohttp.ClientSession | None = None) -> None:
        """Load ATT&CK data from local cache or remote URL."""
        cache_path = Path(self._cfg.local_cache_path)
        if self._is_cache_valid(cache_path):
            logger.info("Loading MITRE ATT&CK data from cache: %s", cache_path)
            data = json.loads(cache_path.read_text(encoding="utf-8"))
        else:
            logger.info("Downloading MITRE ATT&CK data from %s", self._cfg.attack_data_url)
            data = await self._download(session)
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(data), encoding="utf-8")

        self._parse(data)
        self._loaded_at = time.time()
        logger.info("Loaded %d MITRE ATT&CK techniques", len(self._techniques))

    def _is_cache_valid(self, path: Path) -> bool:
        if not path.exists():
            return False
        age_hours = (time.time() - path.stat().st_mtime) / 3600
        return age_hours < self._cfg.cache_ttl_hours

    async def _download(self, session: aiohttp.ClientSession | None = None) -> dict[str, Any]:
        close_after = False
        if session is None:
            session = aiohttp.ClientSession()
            close_after = True
        try:
            async with session.get(self._cfg.attack_data_url) as resp:
                resp.raise_for_status()
                return await resp.json(content_type=None)  # type: ignore[return-value]
        finally:
            if close_after:
                await session.close()

    def _parse(self, data: dict[str, Any]) -> None:
        objects: list[dict[str, Any]] = data.get("objects", [])
        for obj in objects:
            if obj.get("type") != "attack-pattern":
                continue

            refs = obj.get("external_references", [])
            technique_id = ""
            url = ""
            for ref in refs:
                if ref.get("source_name") == "mitre-attack":
                    technique_id = ref.get("external_id", "")
                    url = ref.get("url", "")
                    break
            if not technique_id:
                continue

            tactic = ""
            kill_chain = obj.get("kill_chain_phases", [])
            if kill_chain:
                tactic = kill_chain[0].get("phase_name", "")

            technique = MitreTechnique(
                technique_id=technique_id,
                name=obj.get("name", ""),
                tactic=tactic,
                description=(obj.get("description", "") or "")[:500],
                url=url,
            )
            self._techniques[technique_id] = technique

            keywords = _extract_keywords(technique.name + " " + technique.description)
            for kw in keywords:
                self._keyword_index.setdefault(kw, []).append(technique_id)

    # ------------------------------------------------------------------
    # Querying
    # ------------------------------------------------------------------

    def lookup_by_id(self, technique_id: str) -> MitreTechnique | None:
        return self._techniques.get(technique_id)

    def lookup_by_ids(self, technique_ids: list[str]) -> list[MitreTechnique]:
        return [t for tid in technique_ids if (t := self._techniques.get(tid))]

    def extract_ttps_from_text(self, text: str) -> list[MitreTechnique]:
        """Extract technique IDs from text and return matching techniques."""
        ids = _TECHNIQUE_ID_RE.findall(text)
        return self.lookup_by_ids(ids)

    def match_by_keywords(self, text: str, max_results: int = 5) -> list[MitreTechnique]:
        """Fuzzy-match techniques by keywords in the text."""
        keywords = _extract_keywords(text)
        score: dict[str, int] = {}
        for kw in keywords:
            for tid in self._keyword_index.get(kw, []):
                score[tid] = score.get(tid, 0) + 1

        ranked = sorted(score.items(), key=lambda x: x[1], reverse=True)[:max_results]
        return [self._techniques[tid] for tid, _ in ranked if tid in self._techniques]

    def get_all_technique_ids(self) -> list[str]:
        return list(self._techniques.keys())


def _extract_keywords(text: str) -> list[str]:
    """Simple keyword extraction: lowercase, alpha-only tokens ≥ 3 chars."""
    return [w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in _STOP_WORDS]


_STOP_WORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "that",
        "this",
        "with",
        "from",
        "are",
        "was",
        "were",
        "been",
        "have",
        "has",
        "had",
        "not",
        "but",
        "can",
        "may",
        "use",
        "used",
        "also",
        "such",
        "into",
        "over",
        "which",
        "when",
        "where",
        "how",
        "all",
        "each",
        "every",
        "both",
        "few",
        "more",
        "most",
        "other",
        "some",
        "than",
        "too",
        "very",
        "just",
        "about",
    }
)
