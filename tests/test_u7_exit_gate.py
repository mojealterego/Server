from __future__ import annotations
import subprocess, tempfile, unittest
from pathlib import Path
from tools.u7_exit_gate import COMPONENTS, ExitGateError, build_exit_manifest, clean_checkout, verify_exit_manifest

class U7ExitGateTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.root=Path(t.name)
        subprocess.run(["git","init","-q",str(self.root)],check=True)
        for component in COMPONENTS:
            p=self.root/component; p.parent.mkdir(parents=True,exist_ok=True); p.write_text("component\n")
        subprocess.run(["git","-C",str(self.root),"add","."],check=True)
        subprocess.run(["git","-C",str(self.root),"-c","user.name=test","-c","user.email=test@example.invalid","commit","-q","-m","fixture"],check=True)
        self.commit=subprocess.run(["git","-C",str(self.root),"rev-parse","HEAD"],check=True,capture_output=True,text=True).stdout.strip()
        self.report={"status":"PASS","tests":1471,"failures":0,"errors":0}
    def manifest(self):
        return build_exit_manifest(commit_sha=self.commit,component_commits={p:self.commit for p in COMPONENTS},test_report=self.report,source_fingerprint="a"*64,package_checksum="b"*64)
    def test_clean_checkout_and_component_pins_pass(self):
        m=self.manifest(); self.assertEqual(clean_checkout(self.root,self.commit)["status"],"PASS"); self.assertEqual(verify_exit_manifest(self.root,m)["components"],len(COMPONENTS))
    def test_dirty_checkout_is_rejected(self):
        (self.root/COMPONENTS[0]).write_text("changed\n")
        with self.assertRaises(ExitGateError): clean_checkout(self.root,self.commit)
    def test_missing_component_pin_is_rejected(self):
        with self.assertRaises(ExitGateError): build_exit_manifest(commit_sha=self.commit,component_commits={p:self.commit for p in COMPONENTS[:-1]},test_report=self.report,source_fingerprint="a"*64,package_checksum="b"*64)
    def test_failed_report_is_rejected(self):
        with self.assertRaises(ExitGateError): build_exit_manifest(commit_sha=self.commit,component_commits={p:self.commit for p in COMPONENTS},test_report={"status":"FAIL","tests":1,"failures":1,"errors":0},source_fingerprint="a"*64,package_checksum="b"*64)
    def test_manifest_tamper_is_rejected(self):
        m=self.manifest(); m["component_commits"][COMPONENTS[0]]="c"*40
        with self.assertRaises(ExitGateError): verify_exit_manifest(self.root,m)
