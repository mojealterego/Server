"""Versioned, fail-closed contracts for repository integration (U7.3).

The contract is transport-neutral.  It describes the boundary and its safety
rules; it does not perform network calls, authenticate against GitHub/GitLab,
or retry an operation by itself.
"""
from __future__ import annotations

import copy
import re
from datetime import datetime, timezone
from typing import Any

REQUEST_SCHEMA = "omega.server.repository_integration.request.v1"
EVENT_SCHEMA = "omega.server.repository_integration.event.v1"
ERROR_SCHEMA = "omega.server.repository_integration.error.v1"
CONTRACT_VERSION = "1.0.0"
AUTH_SCOPES = frozenset({"repo:metadata:read", "repo:source:read", "repo:contract:write", "repo:release:read"})
OPERATIONS = frozenset({"DISCOVER", "READ_METADATA", "READ_SOURCE", "VERIFY_CONTRACT", "READ_RELEASE"})
RETRYABLE_ERRORS = frozenset({"TEMPORARY_UNAVAILABLE", "TIMEOUT", "RATE_LIMITED", "CONFLICT_RETRYABLE"})
_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_REPOSITORY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")


class ContractError(ValueError):
    """Raised when a boundary contract is malformed or unsafe."""


def _token(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _TOKEN.fullmatch(value):
        raise ContractError(f"invalid {field}")
    return value


def _repository(value: Any) -> str:
    if not isinstance(value, str) or not _REPOSITORY.fullmatch(value):
        raise ContractError("invalid repository")
    return value


def _deadline(value: Any) -> str:
    if not isinstance(value, str):
        raise ContractError("deadline_at must be RFC3339 text")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError("deadline_at must be RFC3339 text") from exc
    if parsed.tzinfo is None or parsed <= datetime.now(timezone.utc):
        raise ContractError("deadline_at must be a future, timezone-aware timestamp")
    return value


def make_request(*, request_id: str, repository: str, operation: str, auth_scope: str,
                 idempotency_key: str, deadline_at: str, trace_id: str,
                 payload: dict[str, Any] | None = None, max_attempts: int = 1,
                 backoff_ms: int = 100, retry_on: list[str] | None = None) -> dict[str, Any]:
    request = {
        "schema": REQUEST_SCHEMA,
        "contract_version": CONTRACT_VERSION,
        "request_id": request_id,
        "repository": repository,
        "operation": operation,
        "auth_scope": auth_scope,
        "idempotency_key": idempotency_key,
        "deadline_at": deadline_at,
        "trace_id": trace_id,
        "retry": {"max_attempts": max_attempts, "backoff_ms": backoff_ms, "retry_on": retry_on or []},
        "payload": copy.deepcopy(payload or {}),
    }
    return validate_request(request)


def validate_request(request: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(request, dict) or request.get("schema") != REQUEST_SCHEMA:
        raise ContractError("unsupported request schema")
    for field in ("request_id", "idempotency_key", "trace_id"):
        _token(request.get(field), field)
    _repository(request.get("repository"))
    if request.get("operation") not in OPERATIONS:
        raise ContractError("unsupported operation")
    if request.get("auth_scope") not in AUTH_SCOPES:
        raise ContractError("unsupported auth scope")
    _deadline(request.get("deadline_at"))
    retry = request.get("retry")
    if not isinstance(retry, dict) or set(retry) != {"max_attempts", "backoff_ms", "retry_on"}:
        raise ContractError("retry must contain max_attempts, backoff_ms and retry_on")
    if not isinstance(retry["max_attempts"], int) or not 1 <= retry["max_attempts"] <= 8:
        raise ContractError("max_attempts outside 1..8")
    if not isinstance(retry["backoff_ms"], int) or not 0 <= retry["backoff_ms"] <= 60_000:
        raise ContractError("backoff_ms outside 0..60000")
    if (not isinstance(retry["retry_on"], list)
            or any(code not in RETRYABLE_ERRORS for code in retry["retry_on"])
            or len(retry["retry_on"]) != len(set(retry["retry_on"]))):
        raise ContractError("retry_on contains an unsupported or duplicate error")
    if not isinstance(request.get("payload"), dict):
        raise ContractError("payload must be an object")
    return copy.deepcopy(request)


def make_event(*, request: dict[str, Any], event_type: str, status: str,
               payload: dict[str, Any] | None = None, sequence: int = 0) -> dict[str, Any]:
    validate_request(request)
    if not _TOKEN.fullmatch(event_type) or status not in {"ACCEPTED", "SUCCEEDED", "FAILED", "EXPIRED"}:
        raise ContractError("invalid event type or status")
    if not isinstance(sequence, int) or sequence < 0:
        raise ContractError("sequence must be a non-negative integer")
    return {"schema": EVENT_SCHEMA, "contract_version": CONTRACT_VERSION,
            "event_id": f"{request['request_id']}:{sequence}", "event_type": event_type,
            "status": status, "sequence": sequence, "request_id": request["request_id"],
            "idempotency_key": request["idempotency_key"], "trace_id": request["trace_id"],
            "payload": copy.deepcopy(payload or {})}


def error_response(*, request_id: str, trace_id: str, code: str, message: str,
                   retryable: bool = False) -> dict[str, Any]:
    _token(request_id, "request_id")
    _token(trace_id, "trace_id")
    if code not in RETRYABLE_ERRORS | {"AUTH_DENIED", "INVALID_CONTRACT", "NOT_FOUND", "DEPRECATED", "INTERNAL"}:
        raise ContractError("unknown error code")
    if not isinstance(message, str) or not message or len(message) > 512:
        raise ContractError("invalid error message")
    if retryable != (code in RETRYABLE_ERRORS):
        raise ContractError("retryable flag conflicts with error code")
    return {"schema": ERROR_SCHEMA, "contract_version": CONTRACT_VERSION,
            "request_id": request_id, "trace_id": trace_id, "code": code,
            "message": message, "retryable": retryable}


def deprecation_policy(*, version: str, successor: str | None = None,
                       sunset_at: str | None = None) -> dict[str, Any]:
    _token(version, "version")
    if successor is not None:
        _token(successor, "successor")
    if sunset_at is not None:
        _deadline(sunset_at)
    return {"version": version, "status": "DEPRECATED", "successor": successor,
            "sunset_at": sunset_at, "replacement_required": successor is not None}
