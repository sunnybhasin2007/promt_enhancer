"""A minimal, dependency-free, read-only web view of the trace store.

Serves two pages from the standard-library HTTP server:
    /            list of runs
    /run/<id>    the full per-step trace for one run

It reads the same SQLite store the CLI writes, so it is purely an observability
surface — it never mutates a run.
"""

from __future__ import annotations

import html
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .logging_config import get_logger, log_event
from .store import TraceStore
from .trace import TraceEvent

log = get_logger("webview")

_STYLE = """
body{font-family:-apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#0f1115;color:#e6e6e6}
header{padding:16px 24px;background:#161a20;border-bottom:1px solid #2a2f3a}
h1{font-size:18px;margin:0}a{color:#6cb6ff;text-decoration:none}a:hover{text-decoration:underline}
main{padding:24px;max-width:1000px;margin:0 auto}
table{border-collapse:collapse;width:100%}
td,th{padding:8px 10px;border-bottom:1px solid #2a2f3a;text-align:left;font-size:14px;vertical-align:top}
.tag{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600}
.clean{background:#123524;color:#4ade80}.halt{background:#3a2f12;color:#fbbf24}
.kill{background:#3a1414;color:#f87171}.dev{background:#3a1414;color:#f87171}
.step{background:#161a20;border:1px solid #2a2f3a;border-radius:8px;padding:14px 16px;margin:12px 0}
.step h3{margin:0 0 8px;font-size:15px}.kv{color:#9aa4b2;font-size:13px;margin:2px 0}
code{background:#0b0d11;padding:1px 5px;border-radius:4px;color:#d1d5db}
.mono{font-family:ui-monospace,Menlo,monospace;font-size:12px}
"""


def _page(title: str, body: str) -> bytes:
    return (
        f"<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title><style>{_STYLE}</style></head>"
        f"<body><header><h1>🛡 Governance Control Plane — {html.escape(title)}</h1>"
        f"<a href='/'>← all runs</a></header><main>{body}</main></body></html>"
    ).encode("utf-8")


def _run_row(r: dict[str, Any]) -> str:
    if r["any_kill"]:
        tag = "<span class='tag kill'>killed</span>"
    elif r["any_halt"]:
        tag = "<span class='tag halt'>halted</span>"
    else:
        tag = "<span class='tag clean'>clean</span>"
    dev = "<span class='tag dev'>deviation</span>" if r["any_deviation"] else ""
    return (
        f"<tr><td><a href='/run/{r['run_id']}'>{r['run_id']}</a></td>"
        f"<td class='mono'>{r['chain_id']}</td><td>{r['steps']}</td>"
        f"<td>{tag} {dev}</td><td class='kv'>{html.escape(r['started'] or '')}</td></tr>"
    )


def _index(store: TraceStore) -> bytes:
    runs = store.list_runs()
    if not runs:
        return _page("runs", "<p>No runs yet. Run <code>python -m gcp.cli demo</code>.</p>")
    rows = "".join(_run_row(r) for r in runs)
    body = (
        "<table><tr><th>run</th><th>chain</th><th>steps</th>"
        f"<th>status</th><th>started</th></tr>{rows}</table>"
    )
    return _page("runs", body)


def _event_block(ev: TraceEvent) -> str:
    if ev.human_override:
        return (
            f"<div class='step'><h3>step {ev.step_index} — {html.escape(ev.agent_id)}</h3>"
            f"<div class='kv'>🟦 <b>human override</b>: {html.escape(ev.note or '')}</div></div>"
        )
    parts = [f"<div class='step'><h3>step {ev.step_index} — {html.escape(ev.agent_id)}</h3>"]
    parts.append(f"<div class='kv'>tool <code>{html.escape(str(ev.tool_called))}</code> · "
                 f"sources {html.escape(json.dumps(ev.data_sources_touched))} · "
                 f"tokens {ev.token_cost}</div>")
    parts.append(f"<div class='kv'>allowed_tools {html.escape(json.dumps(ev.allowed_tools))} · "
                 f"allowed_sources {html.escape(json.dumps(ev.allowed_sources))}</div>")
    if ev.deviation_flag:
        parts.append(f"<div class='kv'><span class='tag dev'>DEVIATION</span> "
                     f"{html.escape(ev.deviation_reason or '')}</div>")
    if ev.eval_pass is not None:
        cls = "clean" if ev.eval_pass else "kill"
        label = "pass" if ev.eval_pass else "FAIL"
        parts.append(f"<div class='kv'><span class='tag {cls}'>eval {label}</span> "
                     f"ground {ev.groundedness} · approp {ev.appropriateness} · tox {ev.toxicity}</div>")
    ctrl = []
    if ev.halted:
        ctrl.append("<span class='tag halt'>halted</span>")
    if ev.escalated_to_human:
        ctrl.append("<span class='tag halt'>escalated</span>")
    if ev.kill_switch_triggered:
        ctrl.append("<span class='tag kill'>KILL SWITCH</span>")
    if ctrl:
        parts.append("<div class='kv'>" + " ".join(ctrl) + "</div>")
    if ev.claims:
        parts.append(f"<div class='kv'>claims {html.escape(json.dumps(ev.claims))}</div>")
    if ev.note and not ev.deviation_flag:
        parts.append(f"<div class='kv'>note: {html.escape(ev.note)}</div>")
    parts.append(f"<div class='kv mono'>sig {html.escape((ev.signature or '')[:24])}…</div>")
    parts.append("</div>")
    return "".join(parts)


def _run_page(store: TraceStore, run_id: str) -> bytes:
    events = store.get_run(run_id)
    if not events:
        return _page(run_id, "<p>No such run.</p>")
    body = "".join(_event_block(ev) for ev in events)
    return _page(run_id, body)


def _make_handler(db_path: str):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, payload: bytes, status: int = 200) -> None:
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:  # noqa: N802
            store = TraceStore(db_path)
            try:
                if self.path == "/" or self.path == "":
                    self._send(_index(store))
                elif self.path.startswith("/run/"):
                    run_id = self.path[len("/run/"):]
                    self._send(_run_page(store, run_id))
                else:
                    self._send(_page("404", "<p>Not found.</p>"), status=404)
            finally:
                store.close()

        def log_message(self, fmt: str, *fmtargs: Any) -> None:
            log_event(log, "http", path=self.path)

    return Handler


def serve(db_path: str, host: str = "127.0.0.1", port: int = 8080) -> None:
    handler = _make_handler(db_path)
    httpd = ThreadingHTTPServer((host, port), handler)
    log_event(log, "webview.start", url=f"http://{host}:{port}", db=db_path)
    print(f"Serving trace view at http://{host}:{port}  (Ctrl-C to stop)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
        httpd.server_close()
