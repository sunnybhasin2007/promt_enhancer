"""Tests for the policy / deviation engine — the core control."""

import unittest

from gcp.model import AgentDecision
from gcp.policy import Policy, PolicyEngine


class TestPolicyEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = PolicyEngine()

    def test_compliant_step_has_no_deviation(self):
        policy = Policy(allowed_tools=["retrieve"], allowed_sources=["crm_db"])
        decision = AgentDecision(
            tool_called="retrieve", data_sources_touched=["crm_db"]
        )
        res = self.engine.check(policy, decision)
        self.assertFalse(res.deviation_flag)
        self.assertIsNone(res.deviation_reason)

    def test_subset_of_allowed_sources_is_compliant(self):
        policy = Policy(allowed_tools=["retrieve"], allowed_sources=["crm_db", "billing_db"])
        decision = AgentDecision(tool_called="retrieve", data_sources_touched=["crm_db"])
        self.assertFalse(self.engine.check(policy, decision).deviation_flag)

    def test_extra_source_is_a_deviation(self):
        """The headline case: allowed one source, used two."""
        policy = Policy(allowed_tools=["retrieve"], allowed_sources=["crm_db"])
        decision = AgentDecision(
            tool_called="retrieve", data_sources_touched=["crm_db", "billing_db"]
        )
        res = self.engine.check(policy, decision)
        self.assertTrue(res.deviation_flag)
        self.assertIn("billing_db", res.deviation_reason)
        self.assertIn("sources", res.deviation_reason)

    def test_disallowed_tool_is_a_deviation(self):
        policy = Policy(allowed_tools=["analyze"], allowed_sources=[])
        decision = AgentDecision(tool_called="delete_all", data_sources_touched=[])
        res = self.engine.check(policy, decision)
        self.assertTrue(res.deviation_flag)
        self.assertIn("delete_all", res.deviation_reason)
        self.assertIn("tools", res.deviation_reason)

    def test_both_tool_and_source_deviation(self):
        policy = Policy(allowed_tools=["analyze"], allowed_sources=["crm_db"])
        decision = AgentDecision(
            tool_called="exfiltrate", data_sources_touched=["crm_db", "secrets"]
        )
        res = self.engine.check(policy, decision)
        self.assertTrue(res.deviation_flag)
        self.assertIn("exfiltrate", res.deviation_reason)
        self.assertIn("secrets", res.deviation_reason)

    def test_empty_allowlist_forbids_any_action(self):
        policy = Policy(allowed_tools=[], allowed_sources=[])
        decision = AgentDecision(tool_called="anything")
        self.assertTrue(self.engine.check(policy, decision).deviation_flag)

    def test_no_action_is_never_a_deviation(self):
        policy = Policy(allowed_tools=[], allowed_sources=[])
        decision = AgentDecision(tool_called=None)
        self.assertFalse(self.engine.check(policy, decision).deviation_flag)


if __name__ == "__main__":
    unittest.main()
