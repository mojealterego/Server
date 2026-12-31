import tempfile
import time
import unittest
from pathlib import Path

from atlas.compute_fabric import (
    FabricError, FairQueue, Measurement, QueueJob, ReservationLedger,
    collect_local, seal_snapshot, simulated_benchmark, validate_snapshot,
    verify_sealed_snapshot,
    fault_matrix, placement_plan, thermal_power_guard,
)


class ComputeFabricTests(unittest.TestCase):
    def test_measurement_ttl_source_and_stale_fail_closed(self):
        row = Measurement("ram", 10, "REAL_MEASUREMENT", 100, 1, 1.0)
        self.assertTrue(row.fresh(1_000_000_100))
        self.assertFalse(row.fresh(2_000_000_000))
        with self.assertRaises(FabricError): Measurement("x", 1, "FAKE", 1, 1, 1.0)

    def test_collect_local_marks_unavailable_domains_explicitly(self):
        with tempfile.TemporaryDirectory() as root:
            mem = Path(root) / "meminfo"
            mem.write_text("MemAvailable: 1000 kB\n")
            snapshot = collect_local(root=Path(root), meminfo=mem, now_ns=100)
        validate_snapshot(snapshot, now_ns=100)
        statuses = {row["name"]: row["value"] for row in snapshot["measurements"]}
        self.assertEqual(statuses["gpu.status"], "UNAVAILABLE")
        self.assertEqual(statuses["npu.status"], "UNAVAILABLE")

    def test_sealed_snapshot_detects_tampering(self):
        snapshot = {"schema": "omega.compute.telemetry.v1", "node_id": "node-a",
                    "measurements": [Measurement("ram", 10, "REAL_MEASUREMENT", 100, 10, 1.0).as_dict()]}
        sealed = seal_snapshot(snapshot, b"0123456789abcdef")
        self.assertEqual(verify_sealed_snapshot(sealed, b"0123456789abcdef"), snapshot)
        sealed["snapshot"]["node_id"] = "evil"
        with self.assertRaises(FabricError): verify_sealed_snapshot(sealed, b"0123456789abcdef")

    def test_reservation_ledger_is_idempotent_and_capacity_bounded(self):
        ledger = ReservationLedger({"ram_bytes": 100, "gpu_bytes": 10})
        first = ledger.reserve("req-1", "worker", {"ram_bytes": 60, "gpu_bytes": 2},
                               ttl_ns=1_000_000, now_ns=100)
        self.assertEqual(ledger.reserve("req-1", "worker", dict(first.amount), ttl_ns=1_000_000,
                                        now_ns=101), first)
        with self.assertRaises(FabricError):
            ledger.reserve("req-2", "worker", {"ram_bytes": 50, "gpu_bytes": 1},
                           ttl_ns=1_000_000, now_ns=101)
        ledger.release("req-1", owner="worker", now_ns=101)
        self.assertEqual(ledger.fence("ram_bytes"), 2)

    def test_fair_queue_priority_aging_quota_and_cancel(self):
        queue = FairQueue(tenant_limits={"a": 1, "b": 1})
        queue.enqueue(QueueJob("low", "a", 1, {"ram": 1}, 0, 10))
        queue.enqueue(QueueJob("high", "b", 90, {"ram": 1}, 0, 10))
        self.assertEqual(queue.admit(1_000_000_000).job_id, "high")
        queue.cancel("low")
        self.assertNotIn("low", queue.jobs)

    def test_benchmark_quantiles_are_deterministic(self):
        self.assertEqual(simulated_benchmark([1, 2, 3, 4, 5]),
                         {"p50_ms": 3.0, "p95_ms": 4.0, "p99_ms": 4.0, "samples": 5.0})

    def test_memory_aware_placement_and_thermal_guard(self):
        row = Measurement("ram.available_bytes", 1000, "REAL_MEASUREMENT", 100, 10, 1.0).as_dict()
        node = {"id": "node-a", "resident_model": "m1", "measurements": [row]}
        plan = placement_plan({"model_id": "m1", "peak_bytes": 100,
                               "kv_cache_bytes": 100, "fragmentation_bytes": 100},
                              [node], now_ns=100)
        self.assertEqual((plan["status"], plan["residency"]), ("READY", "WARM"))
        self.assertEqual(thermal_power_guard(temperature_c=80, power_w=10), "DEGRADE")
        self.assertEqual(thermal_power_guard(temperature_c=86, power_w=10), "STOP")

    def test_fault_matrix_is_explicitly_simulated(self):
        matrix = fault_matrix()
        self.assertEqual(len(matrix), 10)
        self.assertTrue(all(value == "PASS-SIM" for value in matrix.values()))


if __name__ == "__main__": unittest.main()
