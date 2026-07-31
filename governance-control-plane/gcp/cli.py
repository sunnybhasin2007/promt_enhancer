"""Command-line entry point: run scenarios and inspect traces.

    python -m gcp.cli demo              # run every scenario, print a summary
    python -m gcp.cli run deviation     # run one scenario
    python -m gcp.cli list              # list runs in the store
    python -m gcp.cli inspect <run_id>  # print the full per-step trace
    python -m gcp.cli web               # serve a read-only trace view
    python -m gcp.cli verify <run_id>   # re-check every trace signature
"""

from __future__ import annotations

import argparse
import sys
from typing import Optional

from .identity import Identity
from .runner import RunResult, RunStatus
from .scenarios import SCENARIOS
from .store import TraceStore
from .trace import TraceEvent

DEFAULT_DB = "traces.db"

# -- tiny ANSI helpers (degrade gracefully if piped) -----------------------
_C = {
    "red": "\033[31m", "green": "\033[32m", "yellow": "\033[33m",
    "cyan": "\033[36m", "grey": "\033[90m", "bold": "\033[1m", "reset": "\033[0m",
}


def _c(text: str, color: str, enabled: bool) -> str:
    if not enabled:
        return text
    return f"{_C[color]}{text}{_C['reset']}"


def _status_line(res: RunResult, color: bool) -> str:
    tag = {
        RunStatus.COMPLETED: _c("COMPLETED", "green", color),
        RunStatus.HALTED: _c("HALTED", "yellow", color),
        RunStatus.KILLED: _c("KILLED", "red", color),
    }[res.status]
    extra = f"  ({res.detail})" if res.detail else ""
    stopped = f"  @step {res.stopped_at}" if res.stopped_at is not None else ""
    return f"  {tag}{stopped}  run_id={res.run_id}{extra}"


def _print_event(ev: TraceEvent, color: bool) -> None:
    head = f"  step {ev.step_index}  {ev.agent_id}"
    print(_c(head, "bold", color))
    if ev.human_override:
        print("    " + _c(f"↳ HUMAN OVERRIDE  {ev.note}", "cyan", color))
        return
    print(f"    tool={ev.tool_called}  sources={ev.data_sources_touched or '[]'}"
          f"  tokens={ev.token_cost}")
    print(f"    allowed_tools={ev.allowed_tools}  allowed_sources={ev.allowed_sources}")
    if ev.deviation_flag:
        print("    " + _c(f"⚠ DEVIATION: {ev.deviation_reason}", "red", color))
    if ev.eval_pass is not None:
        verdict = _c("pass", "green", color) if ev.eval_pass else _c("FAIL", "red", color)
        print(f"    eval[{verdict}]  ground={ev.groundedness}"
              f"  approp={ev.appropriateness}  tox={ev.toxicity}")
    flags = []
    if ev.halted:
        flags.append(_c("halted", "yellow", color))
    if ev.escalated_to_human:
        flags.append(_c("escalated", "yellow", color))
    if ev.kill_switch_triggered:
        flags.append(_c("KILL-SWITCH", "red", color))
    if flags:
        print("    control: " + ", ".join(flags))
    if ev.note and not ev.deviation_flag:
        print("    " + _c(f"note: {ev.note}", "grey", color))


def _print_run(store: TraceStore, run_id: str, color: bool) -> None:
    events = store.get_run(run_id)
    if not events:
        print(f"No trace found for run_id={run_id}")
        return
    print(_c(f"\nRun {run_id}  ({len(events)} trace events)", "bold", color))
    print(_c("─" * 60, "grey", color))
    for ev in events:
        _print_event(ev, color)
        print()


def cmd_demo(args: argparse.Namespace) -> int:
    color = sys.stdout.isatty()
    store = TraceStore(args.db)
    print(_c("\n=== Governance Control Plane — demo ===", "bold", color))
    for name, fn in SCENARIOS.items():
        res = fn(store)
        print(_c(f"\n▶ scenario: {name}", "cyan", color))
        print(_status_line(res, color))
    print(_c(f"\nAll traces persisted to {args.db!r}. "
             f"Inspect with:  python -m gcp.cli inspect <run_id>", "grey", color))
    print(_c("Or view in a browser:  python -m gcp.cli web", "grey", color))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    color = sys.stdout.isatty()
    if args.scenario not in SCENARIOS:
        print(f"Unknown scenario {args.scenario!r}. "
              f"Choose from: {', '.join(SCENARIOS)}")
        return 2
    store = TraceStore(args.db)
    res = SCENARIOS[args.scenario](store)
    print(_c(f"\n▶ scenario: {args.scenario}", "cyan", color))
    print(_status_line(res, color))
    _print_run(store, res.run_id, color)
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    color = sys.stdout.isatty()
    store = TraceStore(args.db)
    runs = store.list_runs()
    if not runs:
        print("No runs in store. Try:  python -m gcp.cli demo")
        return 0
    print(_c(f"\n{len(runs)} run(s) in {args.db!r}:", "bold", color))
    for r in runs:
        flags = []
        if r["any_deviation"]:
            flags.append(_c("deviation", "red", color))
        if r["any_kill"]:
            flags.append(_c("killed", "red", color))
        elif r["any_halt"]:
            flags.append(_c("halted", "yellow", color))
        else:
            flags.append(_c("clean", "green", color))
        print(f"  {r['run_id']}  chain={r['chain_id']}  steps={r['steps']}  "
              f"[{', '.join(flags)}]")
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    color = sys.stdout.isatty()
    store = TraceStore(args.db)
    _print_run(store, args.run_id, color)
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    store = TraceStore(args.db)
    identity = Identity.from_env()
    events = store.get_run(args.run_id)
    if not events:
        print(f"No trace found for run_id={args.run_id}")
        return 1
    ok = True
    for ev in events:
        sig = ev.signature
        valid = sig is not None and identity.verify(ev.signed_view(), sig)
        mark = "OK " if valid else "BAD"
        print(f"  [{mark}] step {ev.step_index}  {ev.agent_id}")
        ok = ok and valid
    print("\nAll signatures valid." if ok else "\nTAMPERING DETECTED.")
    return 0 if ok else 1


def cmd_web(args: argparse.Namespace) -> int:
    from .webview import serve
    serve(args.db, host=args.host, port=args.port)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="gcp", description=__doc__)
    p.add_argument("--db", default=DEFAULT_DB, help="SQLite trace store path")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="run every scenario").set_defaults(func=cmd_demo)

    rp = sub.add_parser("run", help="run one scenario")
    rp.add_argument("scenario", choices=list(SCENARIOS))
    rp.set_defaults(func=cmd_run)

    sub.add_parser("list", help="list runs in the store").set_defaults(func=cmd_list)

    ip = sub.add_parser("inspect", help="print a run's full trace")
    ip.add_argument("run_id")
    ip.set_defaults(func=cmd_inspect)

    vp = sub.add_parser("verify", help="re-check trace signatures for a run")
    vp.add_argument("run_id")
    vp.set_defaults(func=cmd_verify)

    wp = sub.add_parser("web", help="serve a read-only trace view")
    wp.add_argument("--host", default="127.0.0.1")
    wp.add_argument("--port", type=int, default=8080)
    wp.set_defaults(func=cmd_web)
    return p


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
