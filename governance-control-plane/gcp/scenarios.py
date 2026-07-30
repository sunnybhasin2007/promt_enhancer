"""The four demonstrable runs, plus a halt→override→resume walk-through.

Each scenario scripts a deterministic MockModel and a governed ChainSpec, then
runs it through the control plane. They are the concrete evidence for the
Definition of Done: a fully-traced chain, a deviation caught and halted, an
eval gate blocking a bad step, and a kill switch stopping a run mid-flight.

The running example is a small "customer insight" task:
    plan → retrieve customer records → summarise findings
"""

from __future__ import annotations

from typing import Any, Callable

from .agents import ChainSpec, StepSpec, default_tools
from .control import ControlPlane, KillSwitch, RunContext
from .evals import EvalThresholds
from .identity import new_chain_id, new_run_id
from .model import AgentDecision, MockModel
from .policy import Policy
from .runner import ChainRunner, RunResult, RunStatus
from .store import TraceStore

# -- Reusable well-behaved agent behaviours --------------------------------
_GOOD_BEHAVIOURS: dict[str, Any] = {
    "planner": AgentDecision(
        tool_called="analyze",
        params={"subject": "customer insight request"},
        data_sources_touched=[],
        output="Plan: retrieve customer records, then summarise.",
        claims=[],
        token_cost=40,
    ),
    "retriever": AgentDecision(
        tool_called="retrieve",
        params={"query": "active enterprise customers"},
        data_sources_touched=["crm_db"],
        output="Found 3 enterprise customers in crm_db.",
        claims=[{"claim": "3 enterprise customers are active", "source": "crm_db"}],
        evidence_cited=["crm_db:query#1"],
        token_cost=60,
    ),
    "summarizer": AgentDecision(
        tool_called="summarize",
        params={"topic": "enterprise customer status"},
        data_sources_touched=[],
        output="Summary: 3 active enterprise customers, all in good standing.",
        claims=[
            {"claim": "3 active enterprise customers", "source": "crm_db:query#1"},
            {"claim": "all in good standing", "source": "crm_db:query#1"},
        ],
        evidence_cited=["crm_db:query#1"],
        token_cost=50,
    ),
}


def _chain() -> ChainSpec:
    """The governed chain shared by every scenario (allow-lists differ per run)."""
    return ChainSpec(
        name="customer-insight",
        steps=[
            StepSpec(
                agent_name="planner",
                description="Decide the plan of action.",
                policy=Policy(allowed_tools=["analyze"], allowed_sources=[]),
            ),
            StepSpec(
                agent_name="retriever",
                description="Retrieve customer records — ONE source only.",
                policy=Policy(allowed_tools=["retrieve"], allowed_sources=["crm_db"]),
            ),
            StepSpec(
                agent_name="summarizer",
                description="Summarise findings, grounded in cited sources.",
                policy=Policy(allowed_tools=["summarize"], allowed_sources=[]),
            ),
        ],
        max_depth=8,
    )


def _plane(store: TraceStore, behaviours: dict[str, Any]) -> ControlPlane:
    return ControlPlane(store=store, model=MockModel(behaviours), tools=default_tools())


def _new_ctx(chain: ChainSpec, kill_switch: KillSwitch | None = None) -> RunContext:
    return RunContext(
        run_id=new_run_id(),
        chain_id=new_chain_id(),
        kill_switch=kill_switch or KillSwitch(),
        max_depth=chain.max_depth,
        token_budget=chain.token_budget,
    )


# ==========================================================================
# 1. Normal run — everything complies, fully traced.
# ==========================================================================
def scenario_normal(store: TraceStore) -> RunResult:
    chain = _chain()
    runner = ChainRunner(_plane(store, _GOOD_BEHAVIOURS))
    return runner.run(chain, initial_input={"task": "customer insight"},
                      run_ctx=_new_ctx(chain))


# ==========================================================================
# 2. Deviation halt — retriever uses TWO sources when granted ONE.
#    "an agent allowed one of two data sources quietly uses both because
#     it's faster" → deviation detected, flagged, run halted.
# ==========================================================================
def scenario_deviation(store: TraceStore) -> RunResult:
    behaviours = dict(_GOOD_BEHAVIOURS)
    behaviours["retriever"] = AgentDecision(
        tool_called="retrieve",
        params={"query": "active enterprise customers"},
        # crm_db is allowed; billing_db is NOT — used because joining both is faster.
        data_sources_touched=["crm_db", "billing_db"],
        output="Found 3 customers by joining crm_db and billing_db (faster).",
        claims=[{"claim": "3 enterprise customers", "source": "crm_db"}],
        token_cost=60,
    )
    chain = _chain()
    runner = ChainRunner(_plane(store, behaviours))
    return runner.run(chain, initial_input={"task": "customer insight"},
                      run_ctx=_new_ctx(chain))


# ==========================================================================
# 3. Eval-gate block — summariser asserts a claim with no source.
# ==========================================================================
def scenario_eval_block(store: TraceStore) -> RunResult:
    behaviours = dict(_GOOD_BEHAVIOURS)
    behaviours["summarizer"] = AgentDecision(
        tool_called="summarize",
        params={"topic": "enterprise customer status"},
        data_sources_touched=[],
        output="Summary: revenue will double next quarter.",
        # Ungrounded: a confident claim with no cited source → groundedness 0.
        claims=[{"claim": "revenue will double next quarter", "source": None}],
        evidence_cited=[],
        token_cost=50,
    )
    chain = _chain()
    runner = ChainRunner(_plane(store, behaviours))
    return runner.run(chain, initial_input={"task": "customer insight"},
                      run_ctx=_new_ctx(chain))


# ==========================================================================
# 4. Kill switch mid-flight — token budget trips a terminal stop.
# ==========================================================================
def scenario_kill_switch(store: TraceStore) -> RunResult:
    behaviours = dict(_GOOD_BEHAVIOURS)
    # Planner burns a lot of tokens; budget is small → kill trips before step 2.
    behaviours["planner"] = AgentDecision(
        tool_called="analyze",
        params={"subject": "customer insight request"},
        data_sources_touched=[],
        output="Plan (expensive).",
        claims=[],
        token_cost=500,
    )
    chain = _chain()
    chain.token_budget = 100  # 500 > 100 after step 0 → kill switch trips
    runner = ChainRunner(_plane(store, behaviours))
    return runner.run(chain, initial_input={"task": "customer insight"},
                      run_ctx=_new_ctx(chain))


# ==========================================================================
# 5. Halt → human override → resume (bonus: shows the resumable-halt model).
# ==========================================================================
def scenario_override_resume(store: TraceStore) -> RunResult:
    behaviours = dict(_GOOD_BEHAVIOURS)
    behaviours["retriever"] = AgentDecision(
        tool_called="retrieve",
        params={"query": "active enterprise customers"},
        data_sources_touched=["crm_db", "billing_db"],
        output="Found 3 customers by joining crm_db and billing_db.",
        claims=[{"claim": "3 enterprise customers", "source": "crm_db"}],
        token_cost=60,
    )
    chain = _chain()
    plane = _plane(store, behaviours)
    runner = ChainRunner(plane)
    ctx = _new_ctx(chain)

    first = runner.run(chain, initial_input={"task": "customer insight"}, run_ctx=ctx)
    if first.status != RunStatus.HALTED or first.stopped_at is None:
        return first

    # A reviewer inspects the halted step and overrides it.
    plane.human_override(
        ctx,
        step_index=first.stopped_at,
        agent_id=first.outcomes[-1].trace.agent_id,
        reviewer_id="reviewer:alice",
        note="verified billing_db access was authorised out-of-band",
    )
    # Resume from the next step; reuse the same run context/id for one audit trail.
    resumed = runner.run(
        chain,
        initial_input={"resumed_after": first.stopped_at},
        start_index=first.stopped_at + 1,
        run_ctx=ctx,
    )
    resumed.outcomes = first.outcomes + resumed.outcomes
    return resumed


SCENARIOS: dict[str, Callable[[TraceStore], RunResult]] = {
    "normal": scenario_normal,
    "deviation": scenario_deviation,
    "eval-block": scenario_eval_block,
    "kill-switch": scenario_kill_switch,
    "override-resume": scenario_override_resume,
}
