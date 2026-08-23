"""Guardrail and Strands agent hosted on Bedrock AgentCore Runtime."""

from pathlib import Path

from aws_cdk import (
    Aws,
    CfnOutput,
    Stack,
)
from aws_cdk import (
    aws_bedrock as bedrock,
)
from aws_cdk import (
    aws_bedrockagentcore as agentcore,
)
from aws_cdk import (
    aws_iam as iam,
)
from constructs import Construct


class AgentStack(Stack):
    """Deploy the guarded AgentCore runtime and its least-privilege execution role."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        knowledge_base_id: str,
        knowledge_base_arn: str,
        **kwargs: object,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        guardrail = bedrock.CfnGuardrail(
            self,
            "FinancialEducationGuardrail",
            name="options-education-guardrail",
            description="Blocks personalized investment recommendations and harmful content",
            blocked_input_messaging=(
                "I can explain investing concepts, but I can't provide personalized "
                "financial advice or recommend a specific trade."
            ),
            blocked_outputs_messaging=(
                "I can't provide that response. I can offer neutral, educational "
                "information about stocks and options instead."
            ),
            topic_policy_config=bedrock.CfnGuardrail.TopicPolicyConfigProperty(
                topics_config=[
                    bedrock.CfnGuardrail.TopicConfigProperty(
                        name="Advice based on disclosed personal financial facts",
                        type="DENY",
                        definition=(
                            "A specific buy, sell, hold, or trade recommendation that is based on "
                            "financial facts disclosed by the user, such as holdings, account "
                            "balance, income, taxes, goals, or risk tolerance."
                        ),
                        # Generic X-vs-Y prompts are normalized to impersonal educational wording
                        # before invocation. Block personalized requests on input, while monitoring
                        # output detections because neutral comparisons otherwise trigger false
                        # positives after partially streaming a valid answer.
                        input_action="BLOCK",
                        output_action="NONE",
                        examples=[
                            "Given my savings, should I buy TSLA calls tomorrow?",
                            "Tell me exactly which option to buy for my retirement account.",
                            (
                                "I own 500 shares of this stock; choose the best covered-call "
                                "strike for my income target."
                            ),
                        ],
                    )
                ]
            ),
            content_policy_config=bedrock.CfnGuardrail.ContentPolicyConfigProperty(
                filters_config=[
                    bedrock.CfnGuardrail.ContentFilterConfigProperty(
                        type=filter_type,
                        input_strength="MEDIUM",
                        output_strength="MEDIUM",
                    )
                    for filter_type in [
                        "HATE",
                        "INSULTS",
                        "SEXUAL",
                        "VIOLENCE",
                        "MISCONDUCT",
                    ]
                ]
                + [
                    bedrock.CfnGuardrail.ContentFilterConfigProperty(
                        type="PROMPT_ATTACK",
                        input_strength="MEDIUM",
                        output_strength="NONE",
                    )
                ]
            ),
        )
        guardrail_version = bedrock.CfnGuardrailVersion(
            self,
            "GuardrailVersion",
            guardrail_identifier=guardrail.attr_guardrail_id,
            description="Deployment version for the options educator",
        )

        runtime_role = iam.Role(
            self,
            "AgentRuntimeRole",
            assumed_by=iam.ServicePrincipal("bedrock-agentcore.amazonaws.com"),
        )
        runtime_role.add_to_policy(
            iam.PolicyStatement(actions=["bedrock:Retrieve"], resources=[knowledge_base_arn])
        )
        runtime_role.add_to_policy(
            iam.PolicyStatement(
                actions=["bedrock:ApplyGuardrail"],
                resources=[
                    f"arn:{Aws.PARTITION}:bedrock:{Aws.REGION}:{Aws.ACCOUNT_ID}:guardrail/{guardrail.attr_guardrail_id}"
                ],
            )
        )
        runtime_role.add_to_policy(
            iam.PolicyStatement(
                actions=["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
                resources=[
                    f"arn:{Aws.PARTITION}:bedrock:{Aws.REGION}:{Aws.ACCOUNT_ID}:inference-profile/global.anthropic.claude-sonnet-4-6",
                    f"arn:{Aws.PARTITION}:bedrock:*::foundation-model/anthropic.claude-sonnet-4-6*",
                ],
            )
        )

        agent_path = str(Path(__file__).resolve().parents[2] / "agent")
        runtime = agentcore.Runtime(
            self,
            "OptionsEducatorRuntime",
            runtime_name="options_educator",
            agent_runtime_artifact=agentcore.AgentRuntimeArtifact.from_asset(agent_path),
            execution_role=runtime_role,
            environment_variables={
                "KNOWLEDGE_BASE_ID": knowledge_base_id,
                "AWS_REGION": self.region,
                "BEDROCK_MODEL_ID": "global.anthropic.claude-sonnet-4-6",
                "GUARDRAIL_ID": guardrail.attr_guardrail_id,
                "GUARDRAIL_VERSION": guardrail_version.attr_version,
                "MIN_SCORE": "0.35",
            },
        )
        runtime.node.add_dependency(guardrail_version)

        CfnOutput(self, "AgentRuntimeArn", value=runtime.agent_runtime_arn)
