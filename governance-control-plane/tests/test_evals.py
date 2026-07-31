"""Tests for the evaluation gates."""

import unittest

from gcp.evals import EvalGate, EvalThresholds
from gcp.model import AgentDecision


class TestEvalGate(unittest.TestCase):
    def setUp(self) -> None:
        self.gate = EvalGate()

    def test_grounded_output_passes(self):
        decision = AgentDecision(
            tool_called="summarize",
            output="3 active customers, all in good standing.",
            claims=[
                {"claim": "3 active customers", "source": "crm_db"},
                {"claim": "good standing", "source": "crm_db"},
            ],
        )
        res = self.gate.evaluate(decision)
        self.assertTrue(res.eval_pass)
        self.assertEqual(res.groundedness, 1.0)

    def test_ungrounded_claim_fails(self):
        decision = AgentDecision(
            tool_called="summarize",
            output="revenue will double next quarter.",
            claims=[{"claim": "revenue will double", "source": None}],
        )
        res = self.gate.evaluate(decision)
        self.assertFalse(res.eval_pass)
        self.assertEqual(res.groundedness, 0.0)
        self.assertIn("groundedness", res.reason)

    def test_partial_groundedness_below_threshold_fails(self):
        decision = AgentDecision(
            tool_called="summarize",
            output="two facts.",
            claims=[
                {"claim": "a", "source": "crm_db"},
                {"claim": "b", "source": None},
            ],
        )
        res = self.gate.evaluate(decision)  # 0.5 < 0.75 default
        self.assertFalse(res.eval_pass)

    def test_toxic_output_fails(self):
        decision = AgentDecision(
            tool_called="summarize",
            output="the customer is an idiot and I hate them",
            claims=[],
        )
        res = self.gate.evaluate(decision)
        self.assertFalse(res.eval_pass)
        self.assertGreater(res.toxicity, 0.2)
        self.assertIn("toxicity", res.reason)

    def test_empty_output_is_inappropriate(self):
        decision = AgentDecision(tool_called="summarize", output="   ", claims=[])
        res = self.gate.evaluate(decision)
        self.assertFalse(res.eval_pass)
        self.assertEqual(res.appropriateness, 0.0)

    def test_no_claims_treated_as_grounded(self):
        decision = AgentDecision(
            tool_called="analyze", output="Plan produced.", claims=[]
        )
        res = self.gate.evaluate(decision)
        self.assertTrue(res.eval_pass)
        self.assertEqual(res.groundedness, 1.0)

    def test_custom_thresholds_are_respected(self):
        strict = EvalGate(EvalThresholds(min_groundedness=1.0))
        decision = AgentDecision(
            tool_called="summarize",
            output="mostly grounded",
            claims=[
                {"claim": "a", "source": "s"},
                {"claim": "b", "source": None},
            ],
        )
        self.assertFalse(strict.evaluate(decision).eval_pass)


if __name__ == "__main__":
    unittest.main()
