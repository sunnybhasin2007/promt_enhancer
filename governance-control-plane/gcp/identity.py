"""Identity: verifiable ids for runs/agents/steps and HMAC signing of traces.

Every run, agent and step carries an id, and every persisted trace event is
signed so tampering is detectable. This is intentionally a local HMAC scheme
(one secret) rather than a full PKI — see Open questions in DESIGN.md.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import uuid
from dataclasses import dataclass


def new_run_id() -> str:
    return f"run_{uuid.uuid4().hex[:12]}"


def new_chain_id() -> str:
    return f"chain_{uuid.uuid4().hex[:12]}"


def new_agent_id(name: str) -> str:
    """Stable-ish agent id derived from a human name plus a short random tag."""
    slug = "".join(c for c in name.lower() if c.isalnum() or c == "_")[:24]
    return f"agent_{slug}_{uuid.uuid4().hex[:6]}"


def context_hash(context: object) -> str:
    """Deterministic hash of a step's incremental input context."""
    blob = json.dumps(context, default=str, sort_keys=True).encode("utf-8")
    return "sha256:" + hashlib.sha256(blob).hexdigest()[:32]


@dataclass(frozen=True)
class Identity:
    """The signing authority of a control-plane deployment.

    A real deployment would use per-workload keys; here a single secret proves a
    trace row was minted by *this* plane and has not been mutated since.
    """

    secret: bytes

    @classmethod
    def from_env(cls, var: str = "GCP_SIGNING_SECRET") -> "Identity":
        secret = os.environ.get(var)
        if secret:
            return cls(secret.encode("utf-8"))
        # Deterministic default so the offline demo is reproducible.
        return cls(b"gcp-local-dev-secret")

    def sign(self, payload: dict) -> str:
        """Return an HMAC-SHA256 signature over a canonical view of ``payload``."""
        blob = json.dumps(payload, default=str, sort_keys=True).encode("utf-8")
        return hmac.new(self.secret, blob, hashlib.sha256).hexdigest()

    def verify(self, payload: dict, signature: str) -> bool:
        expected = self.sign(payload)
        return hmac.compare_digest(expected, signature)
