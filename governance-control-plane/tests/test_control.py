"""End-to-end tests for the control plane, runner and scenarios."""

import unittest

from gcp.control import ControlPlane, KillSwitch, RunContext, StepStatus
from gcp.identity import Identity
from gcp.model import AgentDecision, MockModel
from gcp.policy import Policy
from gcp.runner import ChainRunner, RunStatus
from gcp.scenarios import (
    scenario_deviation,
    scenario_eval_block,
    scenario_kill_switch,
    scenario_normal,
    scenario_override_resume,
)
from gcp.store import TraceStore
from gcp.agents import ChainSpec, StepSpec, default_tools


def _plane(store, behaviours):
    return ControlPlane(store=store, model=MockModel(behaviours), tools=default_tools())


class TestScenarios(unittest.TestCase):
    def setUp(self) -> None:
        self.store = TraceStore(":memory:")

    def tearDown(self) -> None:
        self.store.close()

    def test_normal_run_completes_and_traces_every_step(self):
        res = scenario_normal(self.store)
        self.assertEqual(res.status, RunStatus.COMPLETED)
        events = self.store.get_run(res.run_id)
        self.assertEqual(len(events), 3)
        self.assertTrue(all(not e.deviation_flag for e in events))
        self.assertTrue(all(not e.halted for e in events))

    def test_deviation_is_caught_and_halts(self):
        res = scenario_deviation(self.store)
        self.assertEqual(res.status, RunStatus.HALTED)
        self.assertEqual(res.stopped_at, 1)  # retriever step
        halted = res.outcomes[-1].trace
        self.assertTrue(halted.deviation_flag)
        self.assertIn("billing_db", halted.deviation_reason)
        self.assertTrue(halted.escalated_to_human)
        # Downstream step never ran → blast radius contained.
        self.assertEqual(len(res.outcomes), 2)

    def test_deviation_skips_tool_side_effects(self):
        res = scenario_deviation(self.store)
        halted = res.outcomes[-1].trace
        self.assertIsNone(halted.output_ref)  # tool not executed on deviation

    def test_eval_gate_blocks_bad_step(self):
        res = scenario_eval_block(self.store)
        self.assertEqual(res.status, RunStatus.HALTED)
        self.assertEqual(res.stopped_at, 2)  # summarizer
        blocked = res.outcomes[-1].trace
        self.assertFalse(blocked.eval_pass)
        self.assertEqual(blocked.groundedness, 0.0)
        self.assertTrue(blocked.halted)

    def test_kill_switch_stops_run_midflight(self):
        res = scenario_kill_switch(self.store)
        self.assertEqual(res.status, RunStatus.KILLED)
        self.assertEqual(res.stopped_at, 1)  # killed before step 1 executes
        killed = res.outcomes[-1].trace
        self.assertTrue(killed.kill_switch_triggered)
        self.assertTrue(killed.halted)

    def test_override_resume_completes(self):
        res = scenario_override_resume(self.store)
        self.assertEqual(res.status, RunStatus.COMPLETED)
        events = self.store.get_run(res.run_id)
        # 1 planner + 1 halted retriever + 1 override + 1 retriever-resumed?
        # Resume restarts at step 2 (summarizer); an override event is recorded.
        self.assertTrue(any(e.human_override for e in events))

    def test_kill_switch_is_terminal_not_overridable(self):
        ks = KillSwitch()
        ks.trigger("manual")
        self.assertTrue(ks.triggered)
        ks.trigger("second reason")  # no-op
        self.assertEqual(ks.reason, "manual")


class TestControlPlaneUnit(unittest.TestCase):
    def setUp(self) -> None:
        self.store = TraceStore(":memory:")

    def test_depth_cap_halts(self):
        behaviours = {
            "a": AgentDecision(tool_called="analyze", output="ok"),
        }
        chain = ChainSpec(
            name="capped",
            steps=[
                StepSpec("a", "s0", Policy(allowed_tools=["analyze"])),
                StepSpec("a", "s1", Policy(allowed_tools=["analyze"])),
            ],
            max_depth=1,  # step_index 1 >= 1 → halt
        )
        runner = ChainRunner(_plane(self.store, behaviours))
        res = runner.run(chain)
        self.assertEqual(res.status, RunStatus.HALTED)
        self.assertEqual(res.outcomes[-1].status, StepStatus.HALTED_DEPTH)

    def test_every_trace_event_is_signed_and_verifiable(self):
        res = scenario_normal(self.store)
        identity = Identity.from_env()
        for ev in self.store.get_run(res.run_id):
            self.assertIsNotNone(ev.signature)
            self.assertTrue(identity.verify(ev.signed_view(), ev.signature))

    def test_tampering_breaks_signature(self):
        res = scenario_normal(self.store)
        identity = Identity.from_env()
        ev = self.store.get_run(res.run_id)[0]
        ev.data_sources_touched = ["evil_db"]  # mutate after signing
        self.assertFalse(identity.verify(ev.signed_view(), ev.signature))


class TestStore(unittest.TestCase):
    def test_deviation_query(self):
        store = TraceStore(":memory:")
        res = scenario_deviation(store)
        devs = store.deviations(res.run_id)
        self.assertEqual(len(devs), 1)
        self.assertTrue(devs[0].deviation_flag)

    def test_list_runs_flags_status(self):
        store = TraceStore(":memory:")
        scenario_normal(store)
        scenario_kill_switch(store)
        runs = store.list_runs()
        self.assertEqual(len(runs), 2)


if __name__ == "__main__":
    unittest.main()
