"""Deterministic isolated contract/integration/E2E harness for U7.5."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .repository_adapters import AdapterError, ApprovalScope, RepositoryAdapter
from .repository_contracts import validate_request

RESULT_SCHEMA = "omega.server.repository_integration.result.v1"


@dataclass(frozen=True)
class AuthLease:
    scope: str
    expires_at: str

    def valid(self, now: datetime | None = None) -> bool:
        try:
            expiry = datetime.fromisoformat(self.expires_at.replace("Z", "+00:00"))
        except ValueError:
            return False
        return expiry.tzinfo is not None and expiry > (now or datetime.now(timezone.utc))


class IntegrationHarness:
    """One-request-at-a-time harness with receipt cache and rollback snapshots."""

    def __init__(self, adapter: RepositoryAdapter, auth: AuthLease) -> None:
        self.adapter = adapter
        self.auth = auth
        self.receipts: dict[str, dict[str, Any]] = {}
        self.state: dict[str, Any] = {}

    def execute(self, request: dict[str, Any], *, online: bool = True,
                now: datetime | None = None) -> dict[str, Any]:
        try:
            request = validate_request(request)
        except Exception as exc:
            return self._failure("INVALID_CONTRACT", str(exc))
        key = request["idempotency_key"]
        if key in self.receipts:
            return {**self.receipts[key], "duplicate": True}
        if not online:
            return self._remember(key, self._failure("OFFLINE", "transport is offline"))
        if request["auth_scope"] != self.auth.scope or not self.auth.valid(now):
            return self._remember(key, self._failure("AUTH_EXPIRED", "auth lease expired or scope mismatched"))
        try:
            response = self.adapter.call(request)
        except AdapterError as exc:
            code = "TIMEOUT" if "TIMEOUT" in str(exc) else "CORRUPTED_RESPONSE"
            return self._remember(key, self._failure(code, str(exc)))
        return self._remember(key, {"schema": RESULT_SCHEMA, "status": "SUCCEEDED",
                                   "request_id": request["request_id"], "response": response,
                                   "duplicate": False})

    def publish_with_rollback(self, *, request: dict[str, Any], operation: str,
                              approval: ApprovalScope, key: str, value: Any,
                              fail_after_commit: bool = False) -> dict[str, Any]:
        before = dict(self.state)
        try:
            result = self.adapter.write(request=request, operation=operation, approval=approval)
            self.state[key] = value
            if fail_after_commit:
                raise RuntimeError("simulated post-commit failure")
            return {"schema": RESULT_SCHEMA, "status": "SUCCEEDED", "response": result,
                    "rollback": "NOT_REQUIRED"}
        except Exception as exc:
            self.state = before
            return {"schema": RESULT_SCHEMA, "status": "ROLLED_BACK",
                    "error": str(exc), "rollback": "APPLIED"}

    def _failure(self, code: str, message: str) -> dict[str, Any]:
        return {"schema": RESULT_SCHEMA, "status": "FAILED", "error": {"code": code, "message": message},
                "duplicate": False}

    def _remember(self, key: str, result: dict[str, Any]) -> dict[str, Any]:
        self.receipts[key] = dict(result)
        return result
