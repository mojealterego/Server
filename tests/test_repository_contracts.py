from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from atlas.repository_contracts import (
    ContractError,
    EVENT_SCHEMA,
    ERROR_SCHEMA,
    REQUEST_SCHEMA,
    deprecation_policy,
    error_response,
    make_event,
    make_request,
    validate_request,
)


def future() -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()


def request() -> dict:
    return make_request(request_id="req-1", repository="mojealterego/Server",
                        operation="READ_METADATA", auth_scope="repo:metadata:read",
                        idempotency_key="idem-1", deadline_at=future(), trace_id="trace-1",
                        payload={"ref": "main"}, max_attempts=3,
                        retry_on=["TIMEOUT"])


class RepositoryContractTests(unittest.TestCase):
    def test_request_is_versioned_and_idempotent(self):
        value = request()
        self.assertEqual(value["schema"], REQUEST_SCHEMA)
        self.assertEqual(validate_request(value), value)
        self.assertEqual(value["retry"]["max_attempts"], 3)

    def test_request_rejects_bad_scope_and_deadline(self):
        value = request()
        value["auth_scope"] = "repo:admin"
        with self.assertRaises(ContractError):
            validate_request(value)
        value = request()
        value["deadline_at"] = "2000-01-01T00:00:00+00:00"
        with self.assertRaises(ContractError):
            validate_request(value)

    def test_retry_policy_is_bounded_and_fail_closed(self):
        value = request()
        value["retry"]["max_attempts"] = 9
        with self.assertRaises(ContractError):
            validate_request(value)
        value = request()
        value["retry"]["retry_on"] = ["AUTH_DENIED"]
        with self.assertRaises(ContractError):
            validate_request(value)

    def test_event_carries_trace_and_idempotency_identity(self):
        event = make_event(request=request(), event_type="metadata", status="SUCCEEDED", sequence=2)
        self.assertEqual(event["schema"], EVENT_SCHEMA)
        self.assertEqual(event["event_id"], "req-1:2")
        self.assertEqual(event["trace_id"], "trace-1")

    def test_event_rejects_negative_sequence(self):
        with self.assertRaises(ContractError):
            make_event(request=request(), event_type="metadata", status="ACCEPTED", sequence=-1)

    def test_error_model_matches_retryability(self):
        value = error_response(request_id="req-1", trace_id="trace-1", code="TIMEOUT",
                               message="deadline exceeded", retryable=True)
        self.assertEqual(value["schema"], ERROR_SCHEMA)
        with self.assertRaises(ContractError):
            error_response(request_id="req-1", trace_id="trace-1", code="AUTH_DENIED",
                           message="denied", retryable=True)

    def test_deprecation_requires_explicit_successor_and_sunset(self):
        value = deprecation_policy(version="v1", successor="v2", sunset_at=future())
        self.assertTrue(value["replacement_required"])
        self.assertEqual(value["status"], "DEPRECATED")

    def test_deprecation_rejects_invalid_sunset(self):
        with self.assertRaises(ContractError):
            deprecation_policy(version="v1", sunset_at="not-a-date")
