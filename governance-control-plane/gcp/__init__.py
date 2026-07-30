"""Agentic-AI Governance Control Plane — reference prototype.

A deterministic control plane that wraps every agent step with identity,
observability, policy enforcement, evaluation gates and kill switches, backed
by a per-step trace model. Runs entirely offline with the standard library.
"""

__version__ = "1.0.0"
