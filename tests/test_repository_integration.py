from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from atlas.repository_adapters import ApprovalScope, MemoryTransport, RepositoryAdapter
from atlas.repository_contracts import make_request
from atlas.repository_integration import AuthLease, IntegrationHarness, RESULT_SCHEMA


def future(minutes=5) -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()


def request(key="idem-1"):
    return make_request(request_id="req-1", repository="mojealterego/Server", operation="READ_METADATA",
                        auth_scope="repo:metadata:read", idempotency_key=key, deadline_at=future(),
                        trace_id="trace-1")


class CorruptTransport(MemoryTransport):
    def fetch(self, request):
        return ["not", "an", "object"]


class RepositoryIntegrationTests(unittest.TestCase):
    def harness(self, transport=None, auth=None):
        return IntegrationHarness(
            RepositoryAdapter("mojealterego/Server", transport or MemoryTransport([{"head_sha": "abc"}])),
            auth or AuthLease("repo:metadata:read", future()),
        )

    def test_offline_isolated_run_fails_closed_without_transport_call(self):
        transport = MemoryTransport([{"head_sha": "abc"}])
        result = self.harness(transport).execute(request(), online=False)
        self.assertEqual(result["error"]["code"], "OFFLINE")
        self.assertEqual(transport.fetch_calls, [])

    def test_timeout_is_reported_without_implicit_retry(self):
        transport = MemoryTransport(fail_with="TIMEOUT")
        result = self.harness(transport).execute(request())
        self.assertEqual(result["error"]["code"], "TIMEOUT")
        self.assertEqual(len(transport.fetch_calls), 1)

    def test_auth_expiry_is_checked_before_transport(self):
        transport = MemoryTransport([{"head_sha": "abc"}])
        result = self.harness(transport, AuthLease("repo:metadata:read", future(-1))).execute(request())
        self.assertEqual(result["error"]["code"], "AUTH_EXPIRED")
        self.assertEqual(transport.fetch_calls, [])

    def test_corrupted_response_is_rejected(self):
        result = self.harness(CorruptTransport()).execute(request())
        self.assertEqual(result["error"]["code"], "CORRUPTED_RESPONSE")

    def test_duplicate_request_reuses_receipt_without_second_transport_call(self):
        transport = MemoryTransport([{"head_sha": "abc"}, {"head_sha": "different"}])
        harness = self.harness(transport)
        first = harness.execute(request())
        second = harness.execute(request())
        self.assertEqual(first["schema"], RESULT_SCHEMA)
        self.assertTrue(second["duplicate"])
        self.assertEqual(first["response"], second["response"])
        self.assertEqual(len(transport.fetch_calls), 1)

    def test_successful_write_commits_isolated_state(self):
        harness = self.harness()
        approval = ApprovalScope("ap-1", "mojealterego/Server", frozenset({"PUBLISH_RELEASE"}), future())
        result = harness.publish_with_rollback(request=request(), operation="PUBLISH_RELEASE",
                                                approval=approval, key="release", value="v1")
        self.assertEqual(result["status"], "SUCCEEDED")
        self.assertEqual(harness.state["release"], "v1")

    def test_post_commit_failure_restores_snapshot(self):
        harness = self.harness()
        harness.state["release"] = "old"
        approval = ApprovalScope("ap-1", "mojealterego/Server", frozenset({"PUBLISH_RELEASE"}), future())
        result = harness.publish_with_rollback(request=request(), operation="PUBLISH_RELEASE",
                                                approval=approval, key="release", value="new",
                                                fail_after_commit=True)
        self.assertEqual(result["status"], "ROLLED_BACK")
        self.assertEqual(harness.state["release"], "old")

