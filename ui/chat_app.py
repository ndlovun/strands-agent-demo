"""Local Streamlit client for the AgentCore-hosted options educator."""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import boto3
import streamlit as st
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def new_session_id() -> str:
    return str(uuid.uuid4())


def stream_text(response: dict[str, Any]) -> Iterator[str]:
    """Decode AgentCore SSE or JSON response chunks into displayable text."""
    body = response["response"]
    content_type = response.get("contentType", "")
    if "text/event-stream" in content_type:
        for raw_line in body.iter_lines():
            line = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else raw_line
            if not line or line.startswith(":") or not line.startswith("data:"):
                continue
            data = line[5:].lstrip()
            if data == "[DONE]":
                break
            try:
                decoded = json.loads(data)
            except json.JSONDecodeError:
                yield data
                continue
            if isinstance(decoded, str):
                yield decoded
            elif isinstance(decoded, dict):
                text = decoded.get("text") or decoded.get("data")
                if isinstance(text, str):
                    yield text
    else:
        raw = body.read()
        text = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
        try:
            decoded = json.loads(text)
            if isinstance(decoded, str):
                yield decoded
            elif isinstance(decoded, dict):
                yield str(decoded.get("text") or decoded.get("response") or decoded)
            else:
                yield str(decoded)
        except json.JSONDecodeError:
            yield text


def main() -> None:
    st.set_page_config(page_title="Options KB Educator", page_icon="📈")
    st.title("Options Trading Knowledge Base")
    st.caption("Educational answers grounded in tastylive Concepts & Strategies")

    if "runtime_session_id" not in st.session_state:
        st.session_state.runtime_session_id = new_session_id()
    if "messages" not in st.session_state:
        st.session_state.messages = []

    with st.sidebar:
        runtime_arn = st.text_input(
            "Agent Runtime ARN",
            value=os.getenv("AGENT_RUNTIME_ARN", ""),
            placeholder="arn:aws:bedrock-agentcore:...",
        )
        region = st.text_input("AWS Region", value=os.getenv("AWS_REGION", ""))
        if st.button("New conversation", use_container_width=True):
            st.session_state.runtime_session_id = new_session_id()
            st.session_state.messages = []
            st.rerun()
        st.caption(f"Session: {st.session_state.runtime_session_id}")

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    if prompt := st.chat_input("Ask about an options or stock-trading concept"):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        if not runtime_arn:
            st.error("Enter the Agent Runtime ARN in the sidebar or set AGENT_RUNTIME_ARN.")
            st.stop()
        if not region:
            st.error("Enter an AWS region in the sidebar or set AWS_REGION in the repo-root .env.")
            st.stop()

        with st.chat_message("assistant"):
            try:
                client = boto3.client("bedrock-agentcore", region_name=region)
                response = client.invoke_agent_runtime(
                    agentRuntimeArn=runtime_arn,
                    runtimeSessionId=st.session_state.runtime_session_id,
                    payload=json.dumps({"prompt": prompt}).encode("utf-8"),
                    qualifier="DEFAULT",
                    contentType="application/json",
                    accept="text/event-stream",
                )
                answer = st.write_stream(stream_text(response))
            except (BotoCoreError, ClientError, OSError, ValueError) as error:
                st.error(f"Agent invocation failed: {error}")
                answer = ""
        if answer:
            st.session_state.messages.append({"role": "assistant", "content": answer})


if __name__ == "__main__":
    main()
