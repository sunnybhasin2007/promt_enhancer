"""Sample mock agents, tools, and the chain specification.

A ``ChainSpec`` is a human-authored governance artifact: an ordered list of
``StepSpec``, each naming the agent, its declared allow-lists (the policy) and
optional per-step eval thresholds. Autonomy is granted here, per step, by
widening the allow-lists — never globally.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from .control import Tool
from .evals import EvalThresholds
from .policy import Policy


@dataclass
class StepSpec:
    agent_name: str
    description: str
    policy: Policy
    eval_thresholds: Optional[EvalThresholds] = None


@dataclass
class ChainSpec:
    name: str
    steps: list[StepSpec]
    max_depth: int = 8
    token_budget: Optional[int] = None


# --------------------------------------------------------------------------
# Sample tools. A tool is a side-effecting callable executed by the control
# plane *after* policy passes. Here they just synthesise deterministic text.
# --------------------------------------------------------------------------
def _tool_retrieve(params: dict[str, Any], sources: list[str]) -> str:
    return f"Retrieved records from {', '.join(sources)} for query={params.get('query')!r}"


def _tool_analyze(params: dict[str, Any], sources: list[str]) -> str:
    return f"Analysis complete over {params.get('subject', 'input')}"


def _tool_summarize(params: dict[str, Any], sources: list[str]) -> str:
    return f"Summary drafted: {params.get('topic', 'result')}"


def default_tools() -> dict[str, Tool]:
    return {
        "retrieve": _tool_retrieve,
        "analyze": _tool_analyze,
        "summarize": _tool_summarize,
    }
