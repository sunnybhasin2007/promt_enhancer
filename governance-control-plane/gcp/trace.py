"""The trace data model — one TraceEvent per step, in seven layers.

This is the core data model of the whole system. Every governed step produces
exactly one TraceEvent; deviation and eval verdicts are *derived* by the control
plane and stored here, never authored by the agent.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Optional


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


@dataclass
class TraceEvent:
    # --- Layer 1: Run identity -------------------------------------------
    run_id: str
    chain_id: str
    agent_id: str
    step_index: int
    parent_agent_id: Optional[str] = None
    timestamp: str = field(default_factory=_now_iso)
    signature: Optional[str] = None  # HMAC over the signed view (see signed_view)

    # --- Layer 2: Context ------------------------------------------------
    input_context_hash: str = ""
    memory_ref: Optional[str] = None
    incremental_tokens: int = 0

    # --- Layer 3: Action -------------------------------------------------
    tool_called: Optional[str] = None
    params: dict[str, Any] = field(default_factory=dict)
    data_sources_touched: list[str] = field(default_factory=list)
    output_ref: Optional[str] = None
    token_cost: int = 0

    # --- Layer 4: Policy -------------------------------------------------
    allowed_tools: list[str] = field(default_factory=list)
    allowed_sources: list[str] = field(default_factory=list)
    deviation_flag: bool = False
    deviation_reason: Optional[str] = None

    # --- Layer 5: Provenance ---------------------------------------------
    evidence_cited: list[str] = field(default_factory=list)
    # Each claim is {"claim": str, "source": Optional[str]}.
    claims: list[dict[str, Any]] = field(default_factory=list)

    # --- Layer 6: Evaluation ---------------------------------------------
    groundedness: Optional[float] = None
    appropriateness: Optional[float] = None
    toxicity: Optional[float] = None
    eval_pass: Optional[bool] = None

    # --- Layer 7: Control ------------------------------------------------
    halted: bool = False
    escalated_to_human: bool = False
    human_override: bool = False
    kill_switch_triggered: bool = False

    # Free-form note used for override/kill annotations and reviewer ids.
    note: Optional[str] = None

    # ------------------------------------------------------------------
    def signed_view(self) -> dict[str, Any]:
        """The canonical payload that the signature is computed over.

        Excludes the signature itself; includes everything else so any mutation
        of a stored row is detectable.
        """
        d = asdict(self)
        d.pop("signature", None)
        return d

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), default=str, sort_keys=True)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "TraceEvent":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in d.items() if k in known})
