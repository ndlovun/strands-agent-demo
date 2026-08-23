"""CDK entry point for the options knowledge-base chatbot."""

import os
from pathlib import Path

import aws_cdk as cdk
from dotenv import load_dotenv
from stacks.agent_stack import AgentStack
from stacks.knowledge_base_stack import KnowledgeBaseStack

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def required_setting(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(
            f"error: {name} is not set. Copy .env.example to .env at the repo root "
            "and fill in your AWS account ID and region."
        )
    return value


app = cdk.App()
environment = cdk.Environment(
    account=required_setting("AWS_ACCOUNT_ID"),
    region=required_setting("AWS_REGION"),
)

knowledge_base = KnowledgeBaseStack(
    app,
    "OptionsKnowledgeBaseStack",
    env=environment,
    description="S3 Vectors-backed Bedrock knowledge base for options education",
)
AgentStack(
    app,
    "OptionsAgentStack",
    knowledge_base_id=knowledge_base.knowledge_base_id,
    knowledge_base_arn=knowledge_base.knowledge_base_arn,
    env=environment,
    description="Strands options educator on Bedrock AgentCore Runtime",
)

app.synth()
