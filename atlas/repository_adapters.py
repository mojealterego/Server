"""Approval-scoped repository adapters and deterministic test doubles (U7.4).

The adapter boundary accepts a typed transport object only.  It never accepts
shell commands, executable paths, or arbitrary callables.  Writes are denied
unless a short-lived, repository-bound approval explicitly names the operation.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .repository_contracts import ContractError, validate_request


class AdapterError(RuntimeError):
    """Raised when adapter policy or transport safety fails."""


READ_OPERATIONS = frozenset({"DISCOVER", "READ_METADATA", "READ_SOURCE", "VERIFY_CONTRACT", "READ_RELEASE"})
WRITE_OPERATIONS = frozenset({"WRITE_ARTIFACT", "PUBLISH_RELEASE"})


@dataclass(frozen=True)
class ApprovalScope:
    approval_id: str
    repository: str
    operations: frozenset[str]
    expires_at: str

    def permits(self, repository: str, operation: str, now: datetime | None = None) -> bool:
        if repository != self.repository or operation not in self.operations:
            return False
        try:
            expiry = datetime.fromisoformat(self.expires_at.replace("Z", "+00:00"))
        except ValueError:
            return False
        return expiry.tzinfo is not None and expiry > (now or datetime.now(timezone.utc))


class RepositoryTransport(ABC):
    """Closed transport interface; implementations cannot execute commands."""

    @abstractmethod
    def fetch(self, request: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    def write(self, request: dict[str, Any]) -> dict[str, Any]:
        raise AdapterError("transport is read-only")


class RepositoryAdapter:
    def __init__(self, repository: str, transport: RepositoryTransport, *, capabilities: set[str] | None = None) -> None:
        if not isinstance(repository, str) or "/" not in repository:
            raise AdapterError("repository must be owner/name")
        if not isinstance(transport, RepositoryTransport):
            raise AdapterError("transport must implement RepositoryTransport")
        self.repository = repository
        self.transport = transport
        self.capabilities = frozenset(capabilities or READ_OPERATIONS)

    def call(self, request: dict[str, Any]) -> dict[str, Any]:
        try:
            validated = validate_request(request)
        except ContractError as exc:
            raise AdapterError(str(exc)) from exc
        if validated["repository"] != self.repository:
            raise AdapterError("repository does not match adapter binding")
        operation = validated["operation"]
        if operation not in self.capabilities or operation not in READ_OPERATIONS:
            raise AdapterError("operation is not an approved read capability")
        response = self.transport.fetch(validated)
        if not isinstance(response, dict):
            raise AdapterError("transport returned a non-object response")
        return response

    def write(self, *, request: dict[str, Any], operation: str, approval: ApprovalScope | None) -> dict[str, Any]:
        if operation not in WRITE_OPERATIONS:
            raise AdapterError("unsupported write operation")
        if approval is None or not approval.permits(self.repository, operation):
            raise AdapterError("explicit approval scope required")
        if not isinstance(request, dict) or request.get("repository") != self.repository:
            raise AdapterError("repository does not match adapter binding")
        response = self.transport.write({**request, "operation": operation})
        if not isinstance(response, dict):
            raise AdapterError("transport returned a non-object response")
        return response


class MemoryTransport(RepositoryTransport):
    """Deterministic offline test double with explicit failure injection."""

    def __init__(self, responses: list[dict[str, Any]] | None = None, *, fail_with: str | None = None) -> None:
        self.responses = list(responses or [])
        self.fail_with = fail_with
        self.fetch_calls: list[dict[str, Any]] = []
        self.write_calls: list[dict[str, Any]] = []

    def fetch(self, request: dict[str, Any]) -> dict[str, Any]:
        self.fetch_calls.append(dict(request))
        if self.fail_with:
            raise AdapterError(self.fail_with)
        return dict(self.responses.pop(0) if self.responses else {"status": "EMPTY"})

    def write(self, request: dict[str, Any]) -> dict[str, Any]:
        self.write_calls.append(dict(request))
        if self.fail_with:
            raise AdapterError(self.fail_with)
        return {"status": "WRITTEN", "operation": request["operation"]}


class ReadOnlyMemoryTransport(RepositoryTransport):
    """Read-only double used to prove that approval cannot create a writer."""

    def __init__(self, response: dict[str, Any] | None = None) -> None:
        self.response = dict(response or {"status": "OK"})

    def fetch(self, request: dict[str, Any]) -> dict[str, Any]:
        return dict(self.response)
