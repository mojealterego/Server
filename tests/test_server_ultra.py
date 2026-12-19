import unittest
from atlas import server_ultra

def resources():
    return {"schema":"omega.server_ultra.resources.v1","resources":[
        {"id":"cpu0","kind":"cpu","memory_bytes":16000,"available_memory_bytes":8000,
         "compute_units":100,"max_concurrency":8,"online":True,"zero_cost":True,
         "trust_domain":"local","capabilities":["python"]},
        {"id":"gpu0","kind":"gpu","memory_bytes":24000,"available_memory_bytes":12000,
         "compute_units":1000,"max_concurrency":2,"online":True,"zero_cost":True,
         "trust_domain":"local","capabilities":["cuda","llm"]},
        {"id":"remote0","kind":"remote_llm","memory_bytes":80000,"available_memory_bytes":70000,
         "compute_units":5000,"max_concurrency":8,"online":True,"zero_cost":False,
         "trust_domain":"untrusted","capabilities":["llm"]}]}

def workloads():
    return {"schema":"omega.server_ultra.workloads.v1","workloads":[
        {"id":"llm","memory_bytes":4000,"min_compute_units":500,"concurrency":1,
         "privacy":"local_only","zero_cost_only":True,"capabilities":["llm"]},
        {"id":"cpu-task","memory_bytes":1000,"min_compute_units":10,"concurrency":1,
         "privacy":"trusted_only","zero_cost_only":True,"capabilities":["python"]}]}

class ServerUltraTests(unittest.TestCase):
    def test_local_gpu_selected(self):
        r=server_ultra.plan_compute(workloads(),resources())
        self.assertEqual(r["status"],"PLANNED")
        self.assertEqual(r["placements"][0]["resource_id"],"gpu0")
        self.assertFalse(r["execution_started"])
    def test_private_workload_stays_local(self):
        r=server_ultra.plan_compute(workloads(),resources())
        self.assertEqual(r["placements"][1]["resource_id"],"cpu0")
    def test_no_capacity_reported(self):
        w=workloads(); w["workloads"][0]["memory_bytes"]=90000
        self.assertEqual(server_ultra.plan_compute(w,resources())["status"],"PARTIAL")
    def test_duplicate_resource_rejected(self):
        r=resources(); r["resources"].append(dict(r["resources"][0]))
        with self.assertRaises(server_ultra.UltraError): server_ultra.plan_compute(workloads(),r)
    def test_bool_capacity_rejected(self):
        r=resources(); r["resources"][0]["memory_bytes"]=True
        with self.assertRaises(server_ultra.UltraError): server_ultra.plan_compute(workloads(),r)
    def test_smbv_requires_distinct_encrypted_domains(self):
        t=[{"id":"smb-a","failure_domain":"rack-a","available_bytes":10000,
            "dialect":"SMB3_11","protection":"encrypt","online":True},
           {"id":"smb-b","failure_domain":"rack-b","available_bytes":10000,
            "dialect":"SMB3_11","protection":"encrypt","online":True}]
        self.assertEqual(server_ultra.plan_smbv_volume(9000,1048576,2,t)["reserved_physical_bytes"],18000)
        t[1]["failure_domain"]="rack-a"
        with self.assertRaises(server_ultra.UltraError): server_ultra.plan_smbv_volume(9000,1048576,2,t)
    def test_smbv_rejects_plaintext(self):
        t=[{"id":"smb-a","failure_domain":"rack-a","available_bytes":10000,
            "dialect":"SMB2_10","protection":"sign","online":True},
           {"id":"smb-b","failure_domain":"rack-b","available_bytes":10000,
            "dialect":"SMB2_10","protection":"sign","online":True}]
        with self.assertRaises(server_ultra.UltraError): server_ultra.plan_smbv_volume(100,1048576,2,t)
    def test_smbv_capacity_checked(self):
        t=[{"id":"smb-a","failure_domain":"rack-a","available_bytes":999,
            "dialect":"SMB3_11","protection":"encrypt","online":True},
           {"id":"smb-b","failure_domain":"rack-b","available_bytes":10000,
            "dialect":"SMB3_11","protection":"encrypt","online":True}]
        with self.assertRaises(server_ultra.UltraError): server_ultra.plan_smbv_volume(1000,1048576,2,t)
    def test_weight_shards_account_for_padding(self):
        r=server_ultra.weight_shards(10001,3,4096)
        self.assertEqual(sum(r["shard_logical_bytes"]),10001)
        self.assertEqual(r["reserved_total_bytes"],12288)
    def test_alignment_must_be_power_of_two(self):
        with self.assertRaises(server_ultra.UltraError): server_ultra.weight_shards(1000,2,3000)
    def test_architecture_does_not_claim_weights(self):
        r=server_ultra.architecture_manifest()
        self.assertEqual(r["super_brain"]["weights_status"],"NOT_PRESENT")
        self.assertFalse(r["execution"]["automatic_execution"])


    def test_local_only_rejects_remote_gpu_even_when_kind_is_not_remote_llm(self):
        r=resources()
        r["resources"][1]["trust_domain"]="remote-datacenter"
        plan=server_ultra.plan_compute(workloads(),r)
        self.assertNotIn("gpu0",[p["resource_id"] for p in plan["placements"]])
        self.assertEqual(plan["unplaced"][0]["workload_id"],"llm")

    def test_local_only_rejects_untrusted_generic_llm_resource(self):
        r=resources()
        r["resources"][0]["kind"]="llm"
        r["resources"][0]["trust_domain"]="untrusted"
        r["resources"][0]["compute_units"]=900
        plan=server_ultra.plan_compute(workloads(),r)
        self.assertNotIn("cpu0",[p["resource_id"] for p in plan["placements"]])

    def test_trusted_only_rejects_untrusted_non_remote_kind(self):
        r=resources()
        r["resources"][0]["trust_domain"]="untrusted"
        plan=server_ultra.plan_compute(workloads(),r)
        self.assertNotIn("cpu0",[p["resource_id"] for p in plan["placements"]])

    def test_offline_resource_is_never_selected(self):
        r=resources()
        r["resources"][1]["online"]=False
        plan=server_ultra.plan_compute(workloads(),r)
        self.assertNotIn("gpu0",[p["resource_id"] for p in plan["placements"]])

    def test_zero_cost_policy_is_independent_of_resource_kind(self):
        r=resources()
        r["resources"][2]["kind"]="gpu"
        r["resources"][2]["trust_domain"]="local"
        plan=server_ultra.plan_compute(workloads(),r)
        self.assertNotIn("remote0",[p["resource_id"] for p in plan["placements"]])


    def test_trusted_only_rejects_unknown_trust_domain(self):
        r=resources()
        r["resources"][0]["trust_domain"]="private-cluster"
        plan=server_ultra.plan_compute(workloads(),r)
        self.assertNotIn("cpu0",[p["resource_id"] for p in plan["placements"]])
        self.assertEqual(plan["unplaced"][0]["workload_id"],"cpu-task")

    def test_unknown_resource_kind_type_returns_contract_error(self):
        r=resources()
        r["resources"][0]["kind"]=["cpu"]
        with self.assertRaises(server_ultra.UltraError):
            server_ultra.plan_compute(workloads(),r)

    def test_local_only_rejects_remote_llm_even_when_trust_label_says_local(self):
        r=resources()
        r["resources"][1]["kind"]="remote_llm"
        plan=server_ultra.plan_compute(workloads(),r)
        self.assertNotIn("gpu0",[p["resource_id"] for p in plan["placements"]])
        self.assertEqual(plan["unplaced"][0]["workload_id"],"llm")

    def test_smbv_skips_undersized_target_and_uses_two_eligible_domains(self):
        targets=[
            {"id":"small","failure_domain":"rack-small","available_bytes":500,
             "dialect":"SMB3_11","protection":"encrypt","online":True},
            {"id":"smb-a","failure_domain":"rack-a","available_bytes":10000,
             "dialect":"SMB3_11","protection":"encrypt","online":True},
            {"id":"smb-b","failure_domain":"rack-b","available_bytes":10000,
             "dialect":"SMB3_11","protection":"encrypt","online":True},
        ]
        result=server_ultra.plan_smbv_volume(9000,1048576,2,targets)
        self.assertEqual([x["id"] for x in result["targets"]],["smb-a","smb-b"])
        self.assertEqual(result["skipped_targets"][0]["reasons"],["INSUFFICIENT_CAPACITY"])

    def test_smbv_validates_trailing_inventory_rows_before_selection(self):
        targets=[
            {"id":"smb-a","failure_domain":"rack-a","available_bytes":10000,
             "dialect":"SMB3_11","protection":"encrypt","online":True},
            {"id":"smb-b","failure_domain":"rack-b","available_bytes":10000,
             "dialect":"SMB3_11","protection":"encrypt","online":True},
            {"id":"bad","failure_domain":"rack-c","available_bytes":10000,
             "dialect":"SMB3_11","protection":"encrypt","online":"yes"},
        ]
        with self.assertRaises(server_ultra.UltraError):
            server_ultra.plan_smbv_volume(9000,1048576,2,targets)

    def test_unknown_workload_privacy_type_returns_contract_error(self):
        w=workloads()
        w["workloads"][0]["privacy"]=["local_only"]
        with self.assertRaises(server_ultra.UltraError):
            server_ultra.plan_compute(w,resources())

if __name__ == "__main__":
    unittest.main()
