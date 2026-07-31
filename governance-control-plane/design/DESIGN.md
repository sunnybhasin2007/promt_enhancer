# Agentic-AI Governance Control Plane — Design

**Status:** reference prototype · **Scope:** SME-scale, local, no network/API key required

This document is written *before* the implementation and describes the target the
code builds to. Where the code diverges intentionally from an idea here, the code
is the source of truth and this doc is annotated.

---

## Assumptions

These are choices made where the brief left a detail open. Each is a deliberate
default, stated so it can be challenged rather than silently baked in.

1. **A "step" is one agent invoking one tool against zero or more data sources.**
   Reasoning and tool selection happen inside the agent; the governed unit is the
   externally observable action. This is what policy is declared against and what a
   trace row represents.
2. **Policy is declared per step, ahead of the run, by a human author** (a
   `ChainSpec`). Autonomy is *granted* per step by widening `allowed_tools` /
   `allowed_sources`; it is never global. An empty allow-list means "this step may
   do nothing but think" and any action is a deviation.
3. **Deviation is defined structurally**, not semantically:
   `deviation = (tools_used ∪ sources_used) ⊄ (allowed_tools ∪ allowed_sources)`.
   We do not try to infer intent. If an agent touches a resource it was not granted,
   that is a deviation regardless of why.
4. **Evaluation gates are heuristic and deterministic** in the prototype
   (keyword/threshold based). They occupy the exact seam where a real deployment
   would call a judge model or a hosted eval service; the interface is what matters,
   not the cleverness of the scorers.
5. **The model is a swappable utility.** The prototype ships a deterministic
   `MockModel` so the whole system runs offline. A real model implements the same
   `AgentModel` protocol and changes nothing about the control plane.
6. **Single-process, synchronous execution.** SME scale is assumed to be one machine.
   The trace store (SQLite) is the only shared state; nothing depends on that being
   in-process, which is what makes the scale-up path cheap.
7. **Identity is HMAC-signed with a local secret**, sufficient to prove a trace row
   was minted by *this* control plane and not tampered with after the fact. It is not
   a full PKI; see Open questions.
8. **"Halt" pauses a run for human review and is resumable via `human_override`.
   "Kill switch" is terminal and cannot be overridden.** This distinction is central
   to the control model.

## Open questions

Recorded rather than built, to avoid inventing scope beyond the brief.

- **Cross-process / distributed chains.** The trace model is process-agnostic, but
  the prototype does not implement a network transport, leader election, or a
  distributed kill switch. How does a kill switch propagate to agents already
  executing on another node?
- **Real identity.** Should agent identity be per-deployment keys, per-tenant, or
  full workload identity (SPIFFE/mTLS)? The prototype uses one HMAC secret.
- **Eval model governance.** If a judge model gates the worker models, what governs
  the judge? (Turtles all the way down — likely a smaller, audited, pinned model.)
- **Policy authoring UX.** Chains are Python objects here. Production wants a
  reviewed, versioned, signed policy artifact (YAML/OPA) with an approval workflow.
- **Human-override authority.** Who is allowed to override a halt, and how is *that*
  authorization itself audited? Modeled as a single `reviewer_id` field for now.
- **Memory store.** The schema references `memory_ref` (memory held at app level,
  only incremental context passed per step) but the prototype keeps memory in-process
  and stores only the reference. A production memory backend is out of scope.

---

## 1. Problem framing

Agentic systems execute *sequences* of steps, so three failure modes make raw
autonomy unsafe:

1. **Blast radius scales with chain length.** A bad step 3 poisons steps 4…N. You
   cannot contain what you cannot trace back to a single unit.
2. **Agents optimise for efficiency, not compliance.** Given two data sources and
   permission for one, an agent that is faster using both will use both. The shortest
   path is rarely the *permitted* path.
3. **Regulated settings require every deviation caught and the run halted** for
   review — detection without enforcement is not governance.

The thesis: **the fix is not better agents; it is keeping determinism ahead of
autonomy.** A deterministic control plane wraps every agent step, backed by a
per-step telemetry model that makes behaviour observable, traceable and enforceable.
The model is a utility behind an interface; **the governance layer is the product.**

## 2. Tech stack and justification

**Python 3.9+, standard library only. SQLite for traces. `http.server` for a
read-only web view. `unittest` for tests.**

One paragraph of why: the brief demands *SME-deployable, runs locally, minimal
dependencies, no API key, no heavyweight infra*, and *pick the stack and justify it*.
Zero third-party dependencies means `git clone && python -m gcp.cli demo` works on
any machine with a Python interpreter — nothing to `pip install`, nothing to reach
the network for, no version skew. SQLite is a single-file, queryable, transactional
store that ships inside Python; it satisfies "persist traces queryably" without
standing up a database. Python's dynamism makes the LLM-behind-an-interface
abstraction and the deterministic mock trivial. The trade-off — no async runtime, no
rich web framework — is the right one at SME scale and does not block the scale-up
path (§9), because the trace store is the only shared state and it is already an
out-of-process file.

## 3. Architecture

```
                         ┌────────────────────────────────────────────┐
                         │                ChainRunner                  │
                         │  (drives the chain, owns the KillSwitch)    │
                         └───────────────────┬────────────────────────┘
                                             │ for each step
                                             ▼
        ┌──────────────────────────── ControlPlane.execute_step ───────────────────────────┐
        │                                                                                   │
        │  1. Identity        stamp run/chain/agent/step ids + HMAC signature               │
        │  2. Kill switch      check ── triggered? ─────────────────────► TERMINATE run     │
        │  3. Depth cap        step_index ≥ max_depth? ─────────────────► checkpoint / halt │
        │  4. Agent decides    AgentModel.decide(ctx) → AgentDecision                       │
        │  5. Policy engine    used ⊄ allowed? ─────────────────────────► deviation → HALT  │
        │  6. Tool executes    (only if policy passed) → output, claims, evidence           │
        │  7. Eval gate        groundedness/appropriateness/toxicity → pass? ─► fail → HALT  │
        │  8. Emit trace       write one TraceEvent row to the store + structured log       │
        │                                                                                   │
        └───────────────────────────────────┬───────────────────────────────────────────────┘
                                             ▼
                                     ┌───────────────┐
                                     │  TraceStore   │  SQLite (one row per step)
                                     │  (queryable)  │  ← CLI inspect / web view read this
                                     └───────────────┘
```

### Component responsibilities

| Component | File | Responsibility |
|---|---|---|
| **Identity** | `gcp/identity.py` | Mint verifiable ids for run/chain/agent/step; HMAC-sign each trace event; verify signatures. |
| **Trace model** | `gcp/trace.py` | The `TraceEvent` dataclass — the seven-layer schema — plus (de)serialisation. The core data model. |
| **Trace store** | `gcp/store.py` | Persist trace events to SQLite; query by run/chain/deviation/halt. |
| **Policy engine** | `gcp/policy.py` | Hold declared allow-lists per step; compute `deviation_flag` and `deviation_reason` (`used ⊄ allowed`). |
| **Eval gates** | `gcp/evals.py` | Between-step groundedness / appropriateness / toxicity scoring → `eval_pass`. |
| **Control plane** | `gcp/control.py` | Orchestrate one step through identity→killswitch→depth→policy→tool→eval→trace; apply control actions. |
| **Kill switch & controls** | `gcp/control.py` | `halt`, `escalate_to_human`, `human_override`, `kill_switch` as mid-run enforceable actions. |
| **Model interface** | `gcp/model.py` | `AgentModel` protocol + deterministic `MockModel`. LLM as swappable utility. |
| **Agents / chain** | `gcp/agents.py` | Sample mock agents and `ChainSpec` / `StepSpec` describing a governed chain. |
| **Runner** | `gcp/runner.py` | Drive a `ChainSpec` end to end; own the run-level kill switch and checkpoints. |
| **Scenarios** | `gcp/scenarios.py` | The four demonstrable runs: normal, deviation-halt, eval-block, kill-switch. |
| **CLI / web view** | `gcp/cli.py`, `gcp/webview.py` | Run demos; inspect a run in the terminal or a minimal local web page. |
| **Logging** | `gcp/logging_config.py` | Structured (JSON-line) logging throughout. |

## 4. Trace data model (the core)

One `TraceEvent` per step, in seven layers. `deviation` is derived, never authored.

| Layer | Fields | Purpose |
|---|---|---|
| **Run identity** | `run_id`, `chain_id`, `parent_agent_id`, `agent_id`, `step_index`, `timestamp`, `signature` | Reconstruct the chain; bound blast radius to one traceable unit; prove authenticity. |
| **Context** | `input_context_hash`, `memory_ref`, `incremental_tokens` | Reproducibility + token accounting. Memory held at app level; only incremental context passed/hashed. |
| **Action** | `tool_called`, `params`, `data_sources_touched[]`, `output_ref`, `token_cost` | What the agent actually did. |
| **Policy** | `allowed_tools[]`, `allowed_sources[]`, `deviation_flag`, `deviation_reason` | `deviation = used ⊄ allowed`. |
| **Provenance** | `evidence_cited[]`, `claims[] → source` | Every conclusion traces to a source. |
| **Evaluation** | `groundedness`, `appropriateness`, `toxicity`, `eval_pass` | Automated quality gates. |
| **Control** | `halted`, `escalated_to_human`, `human_override`, `kill_switch_triggered` | Enforcement actions taken. |

Persisted in a single SQLite table `trace_events`; list/dict fields are JSON-encoded
in TEXT columns so the store stays dependency-free while remaining queryable
(`WHERE deviation_flag = 1`, `WHERE run_id = ?`, etc.).

**The core control, stated once:**

```
deviation_flag = ( actual_actions  ⊄  declared_allowed_actions )  →  halt  →  human review
```

## 5. Key sequence flows

### 5.1 Normal run
```
runner → for step in chain:
  control.execute_step:
    identity.stamp → killswitch.ok → depth.ok
    → model.decide → policy.check(PASS) → tool.run
    → evals.gate(PASS) → store.write(trace)   [halted=False]
  → checkpoint(step) OK, continue
run → COMPLETED, all steps traced
```

### 5.2 Deviation halt (the headline scenario)
```
Step "retrieve": allowed_sources = {crm_db}
  model.decide → sources_touched = {crm_db, billing_db}   # faster to use both
  policy.check → {billing_db} ⊄ {crm_db}
    → deviation_flag = True
    → deviation_reason = "used sources ⊄ allowed: billing_db"
    → halted = True, escalated_to_human = True
  store.write(trace)  [tool NOT executed — halt precedes side effects]
run → HALTED at step, awaiting review. Downstream steps never run (blast radius contained).
```

### 5.3 Eval-gate block
```
Step "summarise": policy PASSES (used ⊆ allowed)
  tool.run → output makes a claim with no cited source
  evals.gate → groundedness 0.0 < threshold → eval_pass = False
    → halted = True, escalated_to_human = True
  store.write(trace)   # bad output blocked from propagating to next step
run → HALTED (eval gate).
```

### 5.4 Kill switch mid-flight
```
Monitored condition trips (e.g. cumulative token budget exceeded, or operator pull)
  killswitch.trigger("token budget exceeded")
next control.execute_step:
  killswitch.check → TRIGGERED
    → kill_switch_triggered = True, halted = True
  store.write(trace)   # records the termination point
run → KILLED. No further steps. No human_override possible (terminal).
```

### 5.5 Halt → human override (resume)
```
run HALTED at step k (deviation or eval)
  operator reviews trace k
  human_override(run, step k, reviewer_id, note)
    → writes an override trace event [human_override=True, halted=False]
  runner resumes at step k+1
run → COMPLETED (with an auditable override on record)
```

## 6. Control model

| Action | Trigger | Effect | Reversible? |
|---|---|---|---|
| `halt` | deviation, eval fail, depth cap | pause run at this step; no downstream execution | yes, via `human_override` |
| `escalate_to_human` | any halt | flag the run for a reviewer; recorded on the trace | — |
| `human_override` | reviewer decision on a halted run | append override event, allow resume from next step | — |
| `kill_switch` | monitored condition or operator | terminate the whole run immediately | **no (terminal)** |

Autonomy is the *absence* of a halt, and it is bounded per step by the allow-lists
and the depth cap. Default posture is human-in-the-loop: a halted run does nothing
until a human acts.

## 7. Failure & threat modes

| # | Mode | Mitigation in prototype |
|---|---|---|
| T1 | Agent silently uses an ungranted source (efficiency > compliance) | Structural deviation check; tool side-effects run *only after* policy passes. |
| T2 | Bad output poisons the rest of the chain | Eval gate between steps blocks propagation; halt stops downstream steps. |
| T3 | Runaway chain / cost blow-up | Chain-depth cap + cumulative token budget feeding the kill switch. |
| T4 | Trace tampering / forged audit trail | HMAC signature per event; `verify()` detects mutation. |
| T5 | Unstoppable run | Kill switch checked before every step; terminal, non-overridable. |
| T6 | "It passed review" with no record | Every control action is itself a trace event (halt, override, kill all persisted). |
| T7 | Non-reproducible incident | `input_context_hash` + `params` + token accounting recorded per step. |
| T8 | Unauthorised resume | `human_override` records `reviewer_id` + note; override is auditable (authority model is an Open question). |

## 8. Design decisions & rationale

- **Structural, not semantic, deviation.** Judging intent is unreliable and
  unauditable. `used ⊄ allowed` is a decidable predicate a regulator can re-check.
- **Policy check gates side effects.** The tool runs only after policy passes, so a
  deviation is caught *before* it touches data — detection and prevention in one.
- **One trace row per step, derived deviation.** The audit unit equals the governed
  unit equals the blast-radius unit. Deviation is computed by the plane, never
  supplied by the agent (agents cannot self-certify compliance).
- **Control actions are data.** Halts, overrides and kills are trace events, so the
  audit trail is complete by construction, not by discipline.
- **Zero dependencies.** Removes the single biggest barrier to "runs from a clean
  clone" and to SME adoption.
- **Model behind a protocol + deterministic mock.** Makes the whole system testable
  and reproducible offline, and proves the model is genuinely swappable.

## 9. Scale-up path (SME prototype → production)

The prototype is deliberately one process, but every seam was chosen so the growth
path is additive, not a rewrite:

1. **Trace store.** SQLite file → Postgres / an OLAP columnar store; the `TraceStore`
   interface stays, only the driver changes. Trace events already JSON-serialise, so
   streaming them to a warehouse or SIEM is a writer swap.
2. **Transport.** In-process calls → a control-plane service the agents call over
   gRPC/HTTP. `execute_step` is already the natural RPC boundary.
3. **Kill switch.** Local flag → a distributed signal (a watched key in
   etcd/Redis/Consul) so a kill propagates to every node; agents poll it at the same
   pre-step checkpoint.
4. **Eval gates.** Heuristic scorers → hosted judge models / eval services behind the
   same `EvalGate` interface, run async with results joined back on `run_id`.
5. **Policy authoring.** Python `ChainSpec` → a versioned, signed policy artifact
   (YAML/OPA/Rego) with a review-and-approval workflow; the engine loads it instead of
   importing it.
6. **Identity.** Single HMAC secret → per-workload identity (SPIFFE/mTLS), signatures
   chained so a run's provenance is verifiable end to end.
7. **Web view.** Read-only `http.server` page → a real observability UI (traces,
   deviation dashboards, live halts) reading the same store.

Capability may keep outrunning governance ~5:1; this architecture holds the line by
keeping the deterministic plane — not the models — as the thing that scales.
