"""Emit shell exports from the CDK deployment outputs file.

Usage:
    eval "$(python scripts/export_outputs.py)"
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

OUTPUTS = {
    "DOCUMENT_BUCKET_NAME": ("OptionsKnowledgeBaseStack", "DocumentBucketName"),
    "KNOWLEDGE_BASE_ID": ("OptionsKnowledgeBaseStack", "KnowledgeBaseId"),
    "DATA_SOURCE_ID": ("OptionsKnowledgeBaseStack", "DataSourceId"),
    "AGENT_RUNTIME_ARN": ("OptionsAgentStack", "AgentRuntimeArn"),
}


def read_outputs(path: Path, region: str) -> dict[str, str]:
    """Map CDK stack outputs to the environment variables used by this project."""
    try:
        document: Any = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ValueError(
            f"CDK outputs file not found: {path}. Deploy with "
            "'cdk deploy --all --outputs-file outputs.json' first."
        ) from error
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON in {path}: {error}") from error

    if not isinstance(document, dict):
        raise TypeError(f"Expected a JSON object in {path}")

    values: dict[str, str] = {}
    missing: list[str] = []
    for environment_name, (stack_name, output_name) in OUTPUTS.items():
        stack = document.get(stack_name)
        value = stack.get(output_name) if isinstance(stack, dict) else None
        if not isinstance(value, str) or not value:
            missing.append(f"{stack_name}.{output_name}")
        else:
            values[environment_name] = value

    if missing:
        raise ValueError(f"Missing required CDK outputs: {', '.join(missing)}")

    values["AWS_REGION"] = region
    return values


def shell_exports(values: dict[str, str]) -> str:
    """Render values safely for evaluation by POSIX-compatible shells."""
    return "\n".join(f"export {name}={shlex.quote(value)}" for name, value in values.items())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--outputs-file",
        type=Path,
        default=Path("infra/outputs.json"),
        help="CDK outputs JSON file (default: infra/outputs.json)",
    )
    parser.add_argument(
        "--region",
        default=os.getenv("AWS_REGION"),
        help="AWS region to export (default: AWS_REGION from the environment or repo-root .env)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if not args.region:
        raise SystemExit(
            "error: no region configured. Copy .env.example to .env at the repo root "
            "or pass --region."
        )
    try:
        values = read_outputs(args.outputs_file, args.region)
    except (TypeError, ValueError) as error:
        raise SystemExit(f"error: {error}") from error
    print(shell_exports(values))


if __name__ == "__main__":
    main()
