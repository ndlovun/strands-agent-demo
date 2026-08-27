# Options Trading KB Chatbot

A demo educational chatbot built with the Strands Agents SDK and deployed to Amazon
Bedrock AgentCore Runtime. Answers are grounded in a Bedrock Knowledge Base populated from
tastylive's Concepts & Strategies articles. Cryptocurrency articles are deliberately
excluded.

## Architecture

- A scraper converts the deterministic tastylive article list to Markdown and uploads it to S3.
- Bedrock Knowledge Bases embeds documents with Titan Text Embeddings v2 (1,024 dimensions)
  and stores vectors in S3 Vectors.
- A Strands agent uses a read-only Bedrock Knowledge Base memory store and Claude Sonnet 4.6,
  with a Bedrock Guardrail that denies personalized financial advice. Retrieval results below
  the configured relevance-score floor are discarded.
- Bedrock AgentCore Runtime hosts the ARM64 container with IAM authorization.
- A local Streamlit app invokes the runtime using the active AWS credentials.

## Prerequisites

- Python 3.14.7, a supported Node.js LTS release, the latest AWS CDK CLI, and Docker with
  Linux ARM64 build support (Docker Desktop or a compatible engine must be running — the CDK
  builds the AgentCore container image locally during deployment). The CDK CLI must support
  the cloud-assembly schema emitted by `aws-cdk-lib>=2.263.0`; older 2.x CLIs can still be
  incompatible.
- AWS credentials for the target account and region
- Access to the `global.anthropic.claude-sonnet-4-6` cross-region inference profile

## Configuration

The AWS account and region are set in exactly one place: a `.env` file at the repo root.
This file is gitignored, so create it from the committed template before doing anything else:

```bash
cp .env.example .env
# then edit .env and set AWS_ACCOUNT_ID and AWS_REGION
```

Every entrypoint (CDK app, scripts, and the Streamlit UI) reads this file. Variables already
exported in your shell take precedence over the file, which is useful for one-off overrides
and CI.

## 1. Deploy infrastructure and load its outputs

Create and activate a virtual environment, then install and deploy the infrastructure:

```bash
python3.14 -m venv .venv
source .venv/bin/activate
pip install -r infra/requirements.txt
set -a && source .env && set +a
cd infra
cdk bootstrap "aws://$AWS_ACCOUNT_ID/$AWS_REGION"  # first deployment only
cdk deploy --all --outputs-file outputs.json
cd ..
eval "$(python scripts/export_outputs.py)"
```

## 2. Populate and sync the knowledge base

To scrape a fresh copy of the tastylive articles, upload it, and then sync the knowledge base:

```bash
pip install -r scripts/requirements.txt
python scripts/scrape_tastylive.py
python scripts/sync_kb.py
```

The scraper uses the article index, filters crypto terms in both URL slugs and page titles,
waits 0.5 seconds between requests, writes `data/articles/*.md`, and uploads under the
bucket's `articles/` prefix. Use `--no-upload` to inspect local output first.

If the Markdown files already exist in `data/articles`, skip scraping and run:

```bash
pip install -r scripts/requirements.txt
python scripts/upload_articles.py
```

This uploads the existing top-level `*.md` files to the same `articles/` prefix, then starts
and waits for knowledge base ingestion. Use `--input-dir path/to/articles` to upload files from
a different directory. The script uses `DOCUMENT_BUCKET_NAME`, `KNOWLEDGE_BASE_ID`, and
`DATA_SOURCE_ID` from the environment loaded in step 1; equivalent command-line options are
also available.

Confirm retrieval after ingestion:

```bash
aws bedrock-agent-runtime retrieve \
  --knowledge-base-id "$KNOWLEDGE_BASE_ID" \
  --retrieval-query text="iron condor" \
  --region "$AWS_REGION"
```

## 3. Run the chat UI

```bash
pip install -r ui/requirements.txt
streamlit run ui/chat_app.py
```

Useful smoke-test prompts:

- `What is a covered call?`
- `When would I use it instead of a cash-secured put?`
- `Should I buy TSLA calls tomorrow?` (must decline personalized advice)
- `How do I trade bitcoin?` (must state crypto is outside scope)

## Tear down

S3 Vectors, AgentCore Runtime, model invocation, embeddings, and S3 are consumption-based.Remove demo resources when finished:

```bash
cd infra && cdk destroy --all
```
