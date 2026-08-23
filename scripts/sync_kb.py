"""Start a Bedrock Knowledge Base ingestion job and wait for completion."""

from __future__ import annotations

import argparse
import os
import time
from typing import Any

import boto3

TERMINAL_STATES = {"COMPLETE", "FAILED", "STOPPED"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--knowledge-base-id",
        default=os.getenv("KNOWLEDGE_BASE_ID"),
        required=not bool(os.getenv("KNOWLEDGE_BASE_ID")),
    )
    parser.add_argument(
        "--data-source-id",
        default=os.getenv("DATA_SOURCE_ID"),
        required=not bool(os.getenv("DATA_SOURCE_ID")),
    )
    parser.add_argument("--interval", type=float, default=10.0)
    return parser.parse_args()


def run_ingestion(
    client: Any, knowledge_base_id: str, data_source_id: str, interval: float
) -> dict[str, Any]:
    started = client.start_ingestion_job(
        knowledgeBaseId=knowledge_base_id,
        dataSourceId=data_source_id,
        description="Tastylive Concepts & Strategies refresh",
    )["ingestionJob"]
    ingestion_job_id = started["ingestionJobId"]
    print(f"Started ingestion job {ingestion_job_id}")

    while True:
        job = client.get_ingestion_job(
            knowledgeBaseId=knowledge_base_id,
            dataSourceId=data_source_id,
            ingestionJobId=ingestion_job_id,
        )["ingestionJob"]
        status = job["status"]
        print(f"Status: {status}")
        if status in TERMINAL_STATES:
            break
        time.sleep(max(interval, 0))

    statistics = job.get("statistics", {})
    print(
        "Statistics: "
        f"scanned={statistics.get('numberOfDocumentsScanned', 0)}, "
        f"new={statistics.get('numberOfNewDocumentsIndexed', 0)}, "
        f"modified={statistics.get('numberOfModifiedDocumentsIndexed', 0)}, "
        f"deleted={statistics.get('numberOfDocumentsDeleted', 0)}, "
        f"failed={statistics.get('numberOfDocumentsFailed', 0)}"
    )
    if job["status"] != "COMPLETE":
        reasons = "; ".join(job.get("failureReasons", [])) or "no reason returned"
        raise RuntimeError(f"Ingestion ended in {job['status']}: {reasons}")
    return job


def main() -> None:
    args = parse_args()
    client = boto3.client("bedrock-agent")
    run_ingestion(
        client,
        args.knowledge_base_id,
        args.data_source_id,
        args.interval,
    )


if __name__ == "__main__":
    main()
