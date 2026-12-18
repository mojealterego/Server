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

if __name__ == "__main__":
    unittest.main()
