"""CLI entry point for SentinelFlow."""

from __future__ import annotations

import asyncio
import json
import logging
import sys

from sentinelflow.config import load_settings
from sentinelflow.logging_config import setup_logging
from sentinelflow.pipeline import SentinelFlowPipeline

logger = logging.getLogger("sentinelflow")


async def main() -> None:
    config_path = sys.argv[1] if len(sys.argv) > 1 else "config.yaml"
    settings = load_settings(config_path)
    audit_logger = setup_logging(settings.logging)

    pipeline = SentinelFlowPipeline(settings, audit_logger)
    try:
        await pipeline.initialize()
        enriched = await pipeline.run()
        reports = pipeline.get_reports(enriched)
        print(json.dumps(reports, indent=2, default=str))  # noqa: T201
        logger.info("Pipeline complete: %d incidents generated", len(reports))
    finally:
        await pipeline.close()


if __name__ == "__main__":
    asyncio.run(main())
