"""Drive a ChainSpec end to end through the control plane.

Owns the run-level kill switch, the chain-depth cap and the checkpoints between
stages. Monitors the cumulative token budget and trips the kill switch when it
is exceeded, demonstrating an automatic mid-flight termination.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from .agents import ChainSpec
from .control import ControlPlane, KillSwitch, RunContext, StepOutcome, StepStatus
from .identity import new_agent_id, new_chain_id, new_run_id
from .logging_config import get_logger, log_event

log = get_logger("runner")


class RunStatus(str, Enum):
    COMPLETED = "completed"
    HALTED = "halted"
    KILLED = "killed"


@dataclass
class RunResult:
    run_id: str
    chain_id: str
    status: RunStatus
    outcomes: list[StepOutcome] = field(default_factory=list)
    stopped_at: Optional[int] = None
    detail: Optional[str] = None


class ChainRunner:
    """Execute a chain, stopping the moment the control plane halts or kills."""

    def __init__(self, plane: ControlPlane) -> None:
        self.plane = plane

    def run(
        self,
        chain: ChainSpec,
        *,
        initial_input: Optional[dict[str, Any]] = None,
        kill_switch: Optional[KillSwitch] = None,
        start_index: int = 0,
        run_ctx: Optional[RunContext] = None,
    ) -> RunResult:
        if run_ctx is None:
            run_ctx = RunContext(
                run_id=new_run_id(),
                chain_id=new_chain_id(),
                kill_switch=kill_switch or KillSwitch(),
                max_depth=chain.max_depth,
                token_budget=chain.token_budget,
            )
        ctx = run_ctx

        log_event(
            log, "run.start", run_id=ctx.run_id, chain=chain.name, steps=len(chain.steps)
        )

        outcomes: list[StepOutcome] = []
        incoming: dict[str, Any] = dict(initial_input or {})
        parent_agent_id: Optional[str] = ctx.parent_agent_id

        for step_index in range(start_index, len(chain.steps)):
            spec = chain.steps[step_index]
            agent_id = new_agent_id(spec.agent_name)
            ctx.parent_agent_id = parent_agent_id

            outcome = self.plane.execute_step(
                ctx,
                step_index=step_index,
                agent_name=spec.agent_name,
                agent_id=agent_id,
                policy=spec.policy,
                incoming_context=incoming,
                eval_thresholds=spec.eval_thresholds,
            )
            outcomes.append(outcome)
            parent_agent_id = agent_id

            if outcome.status == StepStatus.KILLED:
                return RunResult(
                    ctx.run_id, ctx.chain_id, RunStatus.KILLED, outcomes,
                    stopped_at=step_index,
                    detail=ctx.kill_switch.reason,
                )
            if outcome.halted:
                log_event(
                    log, "run.halt", run_id=ctx.run_id, step=step_index,
                    status=outcome.status.value,
                )
                return RunResult(
                    ctx.run_id, ctx.chain_id, RunStatus.HALTED, outcomes,
                    stopped_at=step_index,
                    detail=outcome.trace.deviation_reason or outcome.trace.note,
                )

            # Checkpoint between stages: pass only incremental context forward
            # (memory is held here at the app level, not in the trace).
            incoming = {
                "prev_step": step_index,
                "prev_output_ref": outcome.trace.output_ref,
                "prev_summary": (outcome.output or "")[:120],
            }

            # Budget monitor → automatic kill switch mid-flight.
            if ctx.token_budget is not None and ctx.tokens_used > ctx.token_budget:
                ctx.kill_switch.trigger(
                    f"token budget exceeded: {ctx.tokens_used} > {ctx.token_budget}"
                )

        log_event(log, "run.complete", run_id=ctx.run_id, steps=len(outcomes))
        return RunResult(ctx.run_id, ctx.chain_id, RunStatus.COMPLETED, outcomes)
