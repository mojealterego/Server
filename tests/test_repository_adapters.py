from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from atlas.repository_adapters import (
    AdapterError,
    ApprovalScope,
    MemoryTransport,
    ReadOnlyMemoryTransport,
    RepositoryAdapter,
)
from atlas.repository_contracts import make_request


def future() -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()


def request(operation="READ_METADATA"):
    return make_request(request_id="req-1", repository="mojealterego/Server", operation=operation,
                        auth_scope="repo:metadata:read", idempotency_key="idem-1",
                        deadline_at=future(), trace_id="trace-1")


class RepositoryAdapterTests(unittest.TestCase):
    def test_memory_transport_is_an_offline_read_test_double(self):
        transport = MemoryTransport([{"status": "OK", "head_sha": "abc"}])
        adapter = RepositoryAdapter("mojealterego/Server", transport)
        self.assertEqual(adapter.call(request())["status"], "OK")
        self.assertEqual(len(transport.fetch_calls), 1)

    def test_arbitrary_callable_is_not_an_adapter_transport(self):
        with self.assertRaises(AdapterError):
            RepositoryAdapter("mojealterego/Server", lambda _: {"status": "OK"})

    def test_repository_binding_and_capability_are_enforced(self):
        adapter = RepositoryAdapter("mojealterego/Server", ReadOnlyMemoryTransport())
        bad = request()
        bad["repository"] = "other/Repo"
        with self.assertRaises(AdapterError):
            adapter.call(bad)
        limited = RepositoryAdapter("mojealterego/Server", MemoryTransport(), capabilities={"DISCOVER"})
        with self.assertRaises(AdapterError):
            limited.call(request())

    def test_write_requires_matching_unexpired_approval(self):
        transport = MemoryTransport()
        adapter = RepositoryAdapter("mojealterego/Server", transport)
        with self.assertRaises(AdapterError):
            adapter.write(request=request(), operation="PUBLISH_RELEASE", approval=None)
        approval = ApprovalScope("ap-1", "mojealterego/Server", frozenset({"PUBLISH_RELEASE"}), future())
        result = adapter.write(request=request(), operation="PUBLISH_RELEASE", approval=approval)
        self.assertEqual(result["status"], "WRITTEN")
        self.assertEqual(len(transport.write_calls), 1)

    def test_expired_or_cross_repository_approval_is_rejected(self):
        expired = ApprovalScope("ap-1", "mojealterego/Server", frozenset({"PUBLISH_RELEASE"}),
                                "2000-01-01T00:00:00+00:00")
        adapter = RepositoryAdapter("mojealterego/Server", MemoryTransport())
        with self.assertRaises(AdapterError):
            adapter.write(request=request(), operation="PUBLISH_RELEASE", approval=expired)
        other = ApprovalScope("ap-2", "other/Repo", frozenset({"PUBLISH_RELEASE"}), future())
        with self.assertRaises(AdapterError):
            adapter.write(request=request(), operation="PUBLISH_RELEASE", approval=other)

    def test_transport_failure_is_propagated_without_implicit_retry(self):
        transport = MemoryTransport(fail_with="TIMEOUT")
        adapter = RepositoryAdapter("mojealterego/Server", transport)
        with self.assertRaisesRegex(AdapterError, "TIMEOUT"):
            adapter.call(request())
        self.assertEqual(len(transport.fetch_calls), 1)

    def test_write_is_not_available_on_read_only_transport(self):
        adapter = RepositoryAdapter("mojealterego/Server", ReadOnlyMemoryTransport())
        approval = ApprovalScope("ap-1", "mojealterego/Server", frozenset({"WRITE_ARTIFACT"}), future())
        with self.assertRaises(AdapterError):
            adapter.write(request=request(), operation="WRITE_ARTIFACT", approval=approval)

