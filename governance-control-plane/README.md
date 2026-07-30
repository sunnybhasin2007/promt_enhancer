# Agentic-AI Governance Control Plane

A working reference prototype of a **governance and observability "control plane"**
that wraps around a multi-agent AI system and keeps it safe to run in regulated or
resource-constrained (SME) environments.

The thesis: the fix for unsafe autonomy is **not better agents** — it is an
architecture that keeps **determinism ahead of autonomy**. A deterministic control
plane wraps every agent step, backed by a per-step trace model that makes behaviour
**observable, traceable and enforceable**. The model is a swappable utility; the
governance layer is the product.

See [`design/DESIGN.md`](design/DESIGN.md) for the full design (assumptions, open
questions, architecture, trace model, sequence flows, threat modes, and the
SME→production scale-up path). Read it first.

## What it does

Per governed step it enforces, in order:

1. **Identity** — every run/agent/step gets a verifiable id; every trace event is HMAC-signed.
2. **Kill switch** — a terminal, non-overridable stop checked before every step.
3. **Chain-depth cap** — a checkpointed guard against runaway chains.
4. **Policy enforcement** — declared *allowed* tools/sources per step; `deviation = used ⊄ allowed`.
5. **Tool execution** — side effects run **only after** policy passes.
6. **Eval gates** — groundedness / appropriateness / toxicity block a bad step from propagating.
7. **Trace emission** — one structured, signed `TraceEvent` per step, persisted queryably.

Control actions — `halt`, `escalate_to_human`, `human_override`, `kill_switch` — are
themselves recorded as trace events, so the audit trail is complete by construction.

## Requirements

**Python 3.9+. That's it.** No third-party packages, no API key, no network. The LLM
is mocked behind an interface so the whole system runs deterministically offline.

## Run it from a clean clone

```bash
git clone <this-repo>
cd governance-control-plane

# 1. Run every demonstrable scenario (writes traces to ./traces.db)
python3 -m gcp.cli demo

# 2. List the runs that were recorded
python3 -m gcp.cli list

# 3. Inspect any run's full per-step trace in the terminal
python3 -m gcp.cli inspect <run_id>

# 4. Verify every trace signature for a run (tamper check)
python3 -m gcp.cli verify <run_id>

# 5. Or browse the traces in a minimal local web view
python3 -m gcp.cli web            # http://127.0.0.1:8080
```

Run a single scenario directly:

```bash
python3 -m gcp.cli run deviation      # normal | deviation | eval-block | kill-switch | override-resume
```

## What the demo proves (Definition of Done)

| Scenario | What you see |
|---|---|
| `normal` | A 3-step chain (plan → retrieve → summarise) traced fully, `COMPLETED`. |
| `deviation` | Retriever is allowed **one** data source but uses **two** because it's faster → deviation detected, flagged with a reason, run **HALTED** before the tool runs; downstream steps never execute. |
| `eval-block` | Summariser asserts a claim with no source → groundedness `0.0` fails the eval gate → step **HALTED**, blocked from propagating. |
| `kill-switch` | Cumulative token budget is exceeded mid-run → kill switch trips → next step **KILLED**, terminal (no override). |
| `override-resume` | A halted deviation is reviewed, `human_override` is recorded, and the run **resumes to completion** — the whole audit trail (halt → override → resume) is on record. |

## Run the tests

```bash
python3 -m unittest discover -s tests -v
```

26 tests cover the policy/deviation engine, the eval gates, signing/tamper detection,
the depth cap, and every scenario end to end.

## Project layout

```
governance-control-plane/
├── design/DESIGN.md      # design document (read first)
├── gcp/
│   ├── identity.py       # verifiable ids + HMAC signing of traces
│   ├── trace.py          # the 7-layer TraceEvent — the core data model
│   ├── store.py          # queryable SQLite trace store
│   ├── policy.py         # deviation detection: used ⊄ allowed
│   ├── evals.py          # groundedness / appropriateness / toxicity gates
│   ├── control.py        # the control plane + kill switch + control actions
│   ├── model.py          # AgentModel interface + deterministic MockModel
│   ├── agents.py         # sample tools + ChainSpec / StepSpec
│   ├── runner.py         # drives a chain; owns budget monitor → kill switch
│   ├── scenarios.py      # the five demonstrable runs
│   ├── logging_config.py # structured JSON-line logging
│   ├── cli.py            # demo / list / inspect / verify / web
│   └── webview.py        # read-only local trace view (stdlib http.server)
└── tests/                # unittest suite (zero external deps)
```

## Swapping in a real model

`MockModel` implements the `AgentModel` protocol (`gcp/model.py`): a single
`decide(agent_id, context) -> AgentDecision` method. A production model implements the
same method (via tool-calling / structured output) and **nothing in the control plane
changes** — that is the point. The governance layer, not the model, is the product.
