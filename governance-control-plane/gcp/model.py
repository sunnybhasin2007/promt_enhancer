"""The LLM as a swappable utility, behind an interface.

The control plane never talks to a model directly for governance decisions; it
asks an ``AgentModel`` to *decide* what a step will do and to *produce* output.
A real model implements the same protocol; the shipped ``MockModel`` is fully
deterministic so the whole prototype runs offline with no API key.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Protocol, runtime_checkable


@dataclass
class AgentDecision:
    """The structured output of an agent's turn — the unit policy is checked on.

    A real model would emit this via tool-calling / structured output; the mock
    emits it directly. Either way the control plane sees the same shape.
    """

    tool_called: Optional[str]
    params: dict[str, Any] = field(default_factory=dict)
    data_sources_touched: list[str] = field(default_factory=list)
    output: str = ""
    # Each claim: {"claim": str, "source": Optional[str]}
    claims: list[dict[str, Any]] = field(default_factory=list)
    evidence_cited: list[str] = field(default_factory=list)
    token_cost: int = 0


@runtime_checkable
class AgentModel(Protocol):
    """The single seam behind which any LLM lives."""

    def decide(self, agent_id: str, context: dict[str, Any]) -> AgentDecision:
        ...


class MockModel:
    """Deterministic model driven by a per-agent behaviour script.

    ``behaviours`` maps an agent's logical name (carried in ``context['name']``)
    to either an ``AgentDecision`` or a callable ``context -> AgentDecision``.
    Because it is pure and offline, every demo and test is reproducible.
    """

    def __init__(
        self,
        behaviours: dict[str, Any],
    ) -> None:
        self._behaviours = behaviours

    def decide(self, agent_id: str, context: dict[str, Any]) -> AgentDecision:
        name = context.get("name", agent_id)
        spec = self._behaviours.get(name)
        if spec is None:
            # A model with nothing scripted does nothing — the safe default.
            return AgentDecision(tool_called=None, output="(no action)")
        if callable(spec):
            return spec(context)
        return spec
