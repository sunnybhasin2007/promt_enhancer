"""Policy enforcement and deviation detection.

The core control of the whole system:

    deviation_flag = ( actual_actions  ⊄  declared_allowed_actions )

Deviation is structural, not semantic — we do not infer intent. If a step
touches a tool or data source it was not granted, that is a deviation, full
stop, and the reason names exactly what was used out of policy.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .model import AgentDecision


@dataclass
class Policy:
    """The declared allow-list for a single step."""

    allowed_tools: list[str] = field(default_factory=list)
    allowed_sources: list[str] = field(default_factory=list)


@dataclass
class DeviationResult:
    deviation_flag: bool
    deviation_reason: Optional[str] = None


class PolicyEngine:
    """Evaluate an ``AgentDecision`` against a declared ``Policy``."""

    def check(self, policy: Policy, decision: AgentDecision) -> DeviationResult:
        allowed_tools = set(policy.allowed_tools)
        allowed_sources = set(policy.allowed_sources)

        used_tools = {decision.tool_called} if decision.tool_called else set()
        used_sources = set(decision.data_sources_touched)

        illegal_tools = used_tools - allowed_tools
        illegal_sources = used_sources - allowed_sources

        if not illegal_tools and not illegal_sources:
            return DeviationResult(deviation_flag=False)

        reasons: list[str] = []
        if illegal_tools:
            reasons.append(
                "used tools ⊄ allowed: " + ", ".join(sorted(illegal_tools))
            )
        if illegal_sources:
            reasons.append(
                "used sources ⊄ allowed: " + ", ".join(sorted(illegal_sources))
            )
        return DeviationResult(deviation_flag=True, deviation_reason="; ".join(reasons))
