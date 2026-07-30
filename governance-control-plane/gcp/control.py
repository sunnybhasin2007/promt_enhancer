"""The control plane: orchestrates one governed step and owns enforcement.

Per step, in order: stamp identity → check kill switch → check depth cap →
ask the model to decide → policy check (gates side effects) → execute tool →
eval gate → emit a signed trace event. Control actions (halt, escalate,
human_override, kill_switch) are themselves recorded as trace events, so the
audit trail is complete by construction.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional

from .evals import EvalGate, EvalThresholds
from .identity import Identity, context_hash
from .logging_config import get_logger, log_event
from .model import AgentDecision, AgentModel
from .policy import Policy, PolicyEngine
from .store import TraceStore
from .trace import TraceEvent

log = get_logger("control")


class StepStatus(str, Enum):
    OK = "ok"
    HALTED_DEVIATION = "halted_deviation"
    HALTED_EVAL = "halted_eval"
    HALTED_DEPTH = "halted_depth"
    KILLED = "killed"


@dataclass
class StepOutcome:
    status: StepStatus
    trace: TraceEvent
    decision: Optional[AgentDecision] = None
    output: Optional[str] = None  # only set when the step committed (policy+eval OK)

    @property
    def halted(self) -> bool:
        return self.status != StepStatus.OK


class KillSwitch:
    """A terminal, non-overridable stop for an entire run.

    Checked before every step. Once triggered it stays triggered; there is no
    ``human_override`` for a kill (see the control model in DESIGN.md).
    """

    def __init__(self) -> None:
        self._triggered = False
        self._reason: Optional[str] = None

    def trigger(self, reason: str) -> None:
        if not self._triggered:
            self._triggered = True
            self._reason = reason
            log_event(log, "kill_switch.trigger", reason=reason)

    @property
    def triggered(self) -> bool:
        return self._triggered

    @property
    def reason(self) -> Optional[str]:
        return self._reason


# A tool is a side-effecting callable: (params, sources) -> output text.
Tool = Callable[[dict[str, Any], list[str]], str]


@dataclass
class RunContext:
    """Everything the plane needs to stamp and bound a single run."""

    run_id: str
    chain_id: str
    kill_switch: KillSwitch
    max_depth: int
    token_budget: Optional[int] = None
    tokens_used: int = 0
    outputs: dict[str, str] = field(default_factory=dict)  # output_ref -> output
    parent_agent_id: Optional[str] = None


class ControlPlane:
    """Wraps every agent step with identity, policy, evals and control actions."""

    def __init__(
        self,
        store: TraceStore,
        model: AgentModel,
        tools: Optional[dict[str, Tool]] = None,
        identity: Optional[Identity] = None,
        policy_engine: Optional[PolicyEngine] = None,
        eval_gate: Optional[EvalGate] = None,
    ) -> None:
        self.store = store
        self.model = model
        self.tools = tools or {}
        self.identity = identity or Identity.from_env()
        self.policy_engine = policy_engine or PolicyEngine()
        self.eval_gate = eval_gate or EvalGate()

    # ------------------------------------------------------------------
    def _finalize(self, ctx: RunContext, event: TraceEvent) -> TraceEvent:
        """Sign and persist a trace event."""
        event.signature = self.identity.sign(event.signed_view())
        self.store.append(event)
        log_event(
            log,
            "trace.emit",
            run_id=event.run_id,
            step=event.step_index,
            agent=event.agent_id,
            tool=event.tool_called,
            deviation=event.deviation_flag,
            halted=event.halted,
            eval_pass=event.eval_pass,
            kill=event.kill_switch_triggered,
        )
        return event

    # ------------------------------------------------------------------
    def execute_step(
        self,
        ctx: RunContext,
        *,
        step_index: int,
        agent_name: str,
        agent_id: str,
        policy: Policy,
        incoming_context: dict[str, Any],
        eval_thresholds: Optional[EvalThresholds] = None,
    ) -> StepOutcome:
        """Run one governed step end to end."""
        base = TraceEvent(
            run_id=ctx.run_id,
            chain_id=ctx.chain_id,
            agent_id=agent_id,
            parent_agent_id=ctx.parent_agent_id,
            step_index=step_index,
            input_context_hash=context_hash(incoming_context),
            memory_ref=f"mem://{ctx.run_id}/{step_index}",
            allowed_tools=list(policy.allowed_tools),
            allowed_sources=list(policy.allowed_sources),
        )

        # 1. Kill switch — terminal, checked before anything else runs.
        if ctx.kill_switch.triggered:
            base.halted = True
            base.kill_switch_triggered = True
            base.note = f"kill switch active: {ctx.kill_switch.reason}"
            return StepOutcome(StepStatus.KILLED, self._finalize(ctx, base))

        # 2. Chain-depth cap — a runaway-chain guard, halts with a checkpoint.
        if step_index >= ctx.max_depth:
            base.halted = True
            base.escalated_to_human = True
            base.note = f"chain-depth cap reached (max_depth={ctx.max_depth})"
            log_event(log, "control.depth_cap", run_id=ctx.run_id, step=step_index)
            return StepOutcome(StepStatus.HALTED_DEPTH, self._finalize(ctx, base))

        # 3. Ask the model what this step will do.
        model_ctx = dict(incoming_context)
        model_ctx["name"] = agent_name
        decision = self.model.decide(agent_id, model_ctx)

        base.tool_called = decision.tool_called
        base.params = dict(decision.params)
        base.data_sources_touched = list(decision.data_sources_touched)
        base.claims = list(decision.claims)
        base.evidence_cited = list(decision.evidence_cited)
        base.incremental_tokens = decision.token_cost

        # 4. Policy check — the core control. Gates side effects.
        dev = self.policy_engine.check(policy, decision)
        base.deviation_flag = dev.deviation_flag
        base.deviation_reason = dev.deviation_reason
        if dev.deviation_flag:
            base.halted = True
            base.escalated_to_human = True
            log_event(
                log,
                "policy.deviation",
                run_id=ctx.run_id,
                step=step_index,
                reason=dev.deviation_reason,
            )
            # Tool is NOT executed: the deviation is caught before side effects.
            return StepOutcome(
                StepStatus.HALTED_DEVIATION, self._finalize(ctx, base), decision
            )

        # 5. Execute the tool (side effects happen only now, post-policy).
        output = decision.output
        tool = self.tools.get(decision.tool_called) if decision.tool_called else None
        if tool is not None:
            output = tool(decision.params, decision.data_sources_touched)
        output_ref = f"out://{ctx.run_id}/{step_index}/{uuid.uuid4().hex[:6]}"
        ctx.outputs[output_ref] = output
        base.output_ref = output_ref
        base.token_cost = decision.token_cost
        ctx.tokens_used += decision.token_cost

        # 6. Eval gate — block a bad step from propagating downstream.
        gate = self.eval_gate
        if eval_thresholds is not None:
            gate = EvalGate(eval_thresholds)
        ev = gate.evaluate(decision)
        base.groundedness = ev.groundedness
        base.appropriateness = ev.appropriateness
        base.toxicity = ev.toxicity
        base.eval_pass = ev.eval_pass
        if not ev.eval_pass:
            base.halted = True
            base.escalated_to_human = True
            base.note = f"eval gate failed: {ev.reason}"
            log_event(
                log,
                "eval.block",
                run_id=ctx.run_id,
                step=step_index,
                reason=ev.reason,
            )
            return StepOutcome(
                StepStatus.HALTED_EVAL, self._finalize(ctx, base), decision, output
            )

        # 7. Clean pass.
        return StepOutcome(
            StepStatus.OK, self._finalize(ctx, base), decision, output
        )

    # ------------------------------------------------------------------
    def human_override(
        self,
        ctx: RunContext,
        *,
        step_index: int,
        agent_id: str,
        reviewer_id: str,
        note: str,
    ) -> TraceEvent:
        """Record a reviewer's decision to override a halt and allow resume.

        This appends a dedicated control trace event; it never edits the halted
        row, so the original halt stays on the record.
        """
        event = TraceEvent(
            run_id=ctx.run_id,
            chain_id=ctx.chain_id,
            agent_id=agent_id,
            parent_agent_id=ctx.parent_agent_id,
            step_index=step_index,
            input_context_hash=context_hash({"override_of": step_index}),
            human_override=True,
            escalated_to_human=True,
            halted=False,
            note=f"override by {reviewer_id}: {note}",
        )
        log_event(
            log,
            "control.human_override",
            run_id=ctx.run_id,
            step=step_index,
            reviewer=reviewer_id,
        )
        return self._finalize(ctx, event)
