"""Upload existing Markdown articles to S3 and sync the Bedrock Knowledge Base."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

import boto3

if __package__:
    from .sync_kb import run_ingestion
else:
    from sync_kb import run_ingestion


def article_files(input_dir: Path) -> list[Path]:
    """Return top-level Markdown files in deterministic order."""
    files = sorted(path for path in input_dir.glob("*.md") if path.is_file())
    if not files:
        raise ValueError(f"No Markdown articles found in {input_dir}")
    return files


def upload_articles(client: Any, files: list[Path], bucket: str) -> None:
    """Upload articles to the knowledge base's S3 document prefix."""
    for file_path in files:
        client.upload_file(
            str(file_path),
            bucket,
            f"articles/{file_path.name}",
            ExtraArgs={"ContentType": "text/markdown"},
        )
    print(f"Uploaded {len(files)} articles to s3://{bucket}/articles/")


def upload_and_sync(
    input_dir: Path,
    bucket: str,
    knowledge_base_id: str,
    data_source_id: str,
    interval: float,
    *,
    s3_client: Any = None,
    bedrock_client: Any = None,
) -> dict[str, Any]:
    """Upload local articles, then start and wait for knowledge base ingestion."""
    files = article_files(input_dir)
    s3_client = s3_client if s3_client is not None else boto3.client("s3")
    upload_articles(s3_client, files, bucket)

    bedrock_client = (
        bedrock_client if bedrock_client is not None else boto3.client("bedrock-agent")
    )
    return run_ingestion(
        bedrock_client,
        knowledge_base_id,
        data_source_id,
        max(interval, 0),
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path("data/articles"))
    parser.add_argument(
        "--bucket",
        default=os.getenv("DOCUMENT_BUCKET_NAME"),
        required=not bool(os.getenv("DOCUMENT_BUCKET_NAME")),
        help="Document bucket name (or set DOCUMENT_BUCKET_NAME)",
    )
    parser.add_argument(
        "--knowledge-base-id",
        default=os.getenv("KNOWLEDGE_BASE_ID"),
        required=not bool(os.getenv("KNOWLEDGE_BASE_ID")),
        help="Knowledge base ID (or set KNOWLEDGE_BASE_ID)",
    )
    parser.add_argument(
        "--data-source-id",
        default=os.getenv("DATA_SOURCE_ID"),
        required=not bool(os.getenv("DATA_SOURCE_ID")),
        help="Data source ID (or set DATA_SOURCE_ID)",
    )
    parser.add_argument("--interval", type=float, default=10.0)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        upload_and_sync(
            args.input_dir,
            args.bucket,
            args.knowledge_base_id,
            args.data_source_id,
            args.interval,
        )
    except ValueError as error:
        raise SystemExit(str(error)) from error


if __name__ == "__main__":
    main()
