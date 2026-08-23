"""Strands options educator hosted by Amazon Bedrock AgentCore Runtime."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from typing import Any

from bedrock_agentcore.runtime import BedrockAgentCoreApp
from strands import Agent
from strands.memory import MemoryManager
from strands.models import BedrockModel

if __package__:
    from .knowledge_base import RelevanceFilteredBedrockKnowledgeBaseStore
    from .prompt_policy import normalize_general_comparison
    from .system_prompt import SYSTEM_PROMPT
else:
    from knowledge_base import RelevanceFilteredBedrockKnowledgeBaseStore
    from prompt_policy import normalize_general_comparison
    from system_prompt import SYSTEM_PROMPT


def required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Required environment variable {name} is not set")
    return value


def relevance_score_floor() -> float:
    try:
        score = float(os.getenv("MIN_SCORE", "0.4"))
    except ValueError as error:
        raise RuntimeError("MIN_SCORE must be a number between 0.0 and 1.0") from error
    if not 0.0 <= score <= 1.0:
        raise RuntimeError("MIN_SCORE must be a number between 0.0 and 1.0")
    return score


def build_agent() -> Agent:
    region_name = required_env("AWS_REGION")
    model = BedrockModel(
        model_id=os.getenv("BEDROCK_MODEL_ID", "global.anthropic.claude-sonnet-4-6"),
        region_name=region_name,
        guardrail_id=required_env("GUARDRAIL_ID"),
        guardrail_version=required_env("GUARDRAIL_VERSION"),
        guardrail_trace="enabled",
    )
    knowledge_base = RelevanceFilteredBedrockKnowledgeBaseStore(
        config={
            "knowledge_base_id": required_env("KNOWLEDGE_BASE_ID"),
            "knowledge_base_type": "VECTOR",
            "region_name": region_name,
        },
        name="tastylive_concepts_and_strategies",
        description="Educational articles about stocks, options, and trading strategies.",
        max_search_results=10,
        writable=False,
        min_score=relevance_score_floor(),
    )
    memory_manager = MemoryManager(
        stores=[knowledge_base],
        search_tool_config={
            "name": "search_knowledge_base",
            "description": (
                "Search the tastylive Concepts & Strategies knowledge base for educational "
                "information about stocks, options, trading mechanics, terminology, and risk."
            ),
        },
        add_tool_config=False,
        injection=False,
    )
    return Agent(model=model, memory_manager=memory_manager, system_prompt=SYSTEM_PROMPT)


app = BedrockAgentCoreApp()
# AgentCore keeps this module alive inside the runtime session's isolated microVM. Keeping
# the Agent at module scope therefore preserves Strands conversation history for that session.
agent = build_agent()


@app.entrypoint
async def invoke(payload: dict[str, Any], context: Any = None) -> AsyncIterator[str]:
    """Stream only user-visible text deltas from a Strands response."""
    del context
    prompt = payload.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        yield "Please provide a non-empty prompt."
        return

    guarded_prompt = normalize_general_comparison(prompt.strip())
    async for event in agent.stream_async(guarded_prompt):
        # Strands emits model text increments in the `data` member. Tool lifecycle and
        # metadata events intentionally remain server-side.
        delta = event.get("data") if isinstance(event, dict) else None
        if isinstance(delta, str) and delta:
            yield delta


if __name__ == "__main__":
    app.run()
