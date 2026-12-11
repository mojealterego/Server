#!/usr/bin/env python3
"""Run real offline host tests; never invent Android/GPU/Docker results."""
from __future__ import annotations
from datetime import datetime,timezone
import io
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
# unittest discovery from tools/verify.py otherwise omits project root from sys.path.
sys.path.insert(0, str(ROOT))
REPORTS=ROOT/'reports'

def command_test(cmd:list[str]):
    try:
        cp=subprocess.run(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          text=True,timeout=60,check=False)
        return {'status':'PASS' if cp.returncode==0 else 'FAIL', 'exit_code':cp.returncode,
                'stderr':cp.stderr[-3000:]}
    except (OSError,subprocess.TimeoutExpired) as exc:
        return {'status':'FAIL','error':str(exc)}

def suite_passed(result: unittest.TestResult) -> bool:
    """Local release verification requires a nonempty suite with no omissions."""
    return (result.wasSuccessful() and result.testsRun > 0
            and not result.skipped and not result.expectedFailures)


def docker_simulation_check() -> dict:
    """Run the deterministic Docker service contract simulation without an OCI daemon."""
    try:
        cp=subprocess.run([sys.executable,'tools/docker_runtime_sim.py','--json'],
                          cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          text=True,timeout=60,check=False)
        report=json.loads(cp.stdout)
        passed=report.get('status')=='SIM_PASS'
        count=report.get('executed_scenarios',0)
        succeeded=report.get('passed_scenarios',0)
        failed=report.get('failed_scenarios',[])
        ok=(cp.returncode==0 and passed and type(count) is int and count>0
            and succeeded==count and failed==[])
        return {'status':'PASS' if ok else 'FAIL',
                'simulation_status':report.get('status','UNKNOWN'),
                'executed_scenarios':count,'passed_scenarios':succeeded,
                'failed_scenarios':failed,'stderr':cp.stderr[-3000:]}
    except (OSError,subprocess.TimeoutExpired,json.JSONDecodeError,AttributeError) as exc:
        return {'status':'FAIL','simulation_status':'ERROR','error':str(exc)}



def oci_runtime_preflight_check() -> dict:
    """Run the read-only OCI readiness probe; BLOCKED is an infrastructure state, not a local test failure."""
    try:
        cp = subprocess.run(
            [sys.executable, 'tools/oci_runtime_preflight.py', '--json'],
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, timeout=30, check=False,
        )
        report = json.loads(cp.stdout)
        readiness = report.get('status')
        checks = report.get('checks')
        expected_code = 0 if readiness == 'READY' else 2 if readiness == 'BLOCKED' else None
        internally_consistent = (
            report.get('schema') == 'omega.oci_runtime_preflight.v1'
            and isinstance(checks, list)
            and all(isinstance(item, dict) and item.get('status') in {'PASS', 'WARN', 'FAIL'} for item in checks)
            and any(item.get('status') == 'FAIL' for item in checks) == (readiness == 'BLOCKED')
            and cp.returncode == expected_code
        )
        return {
            'execution_status': 'PASS' if internally_consistent else 'FAIL',
            'readiness_status': readiness if readiness in {'READY', 'BLOCKED'} else 'ERROR',
            'daemon_scope': report.get('daemon_scope', 'unknown'),
            'checks': checks if isinstance(checks, list) else [],
            'limitations': report.get('limitations', []) if isinstance(report.get('limitations', []), list) else [],
        }
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError, AttributeError, TypeError):
        return {
            'execution_status': 'FAIL',
            'readiness_status': 'ERROR',
            'daemon_scope': 'unknown',
            'checks': [],
            'limitations': ['OCI preflight could not produce a valid machine-readable report.'],
        }


def compose_checks() -> dict:
    """Validate both configurations without printing expanded environment values."""
    if not shutil.which('docker'):
        def unavailable():
            return {'status': 'NOT_RUN', 'reason': 'Docker not installed in this runner'}
        return {**unavailable(), 'base': unavailable(), 'smb': unavailable()}
    base = command_test(['docker', 'compose', '-f', 'vps/compose.yaml', 'config', '--quiet'])
    smb = command_test(['docker', 'compose', '-f', 'vps/compose.yaml', '-f',
                        'vps/compose.smb.yaml', '--profile', 'smb', 'config', '--quiet'])
    return {'status': 'PASS' if base['status'] == smb['status'] == 'PASS' else 'FAIL',
            'base': base, 'smb': smb}


def main():
    REPORTS.mkdir(exist_ok=True)
    tests=unittest.defaultTestLoader.discover(str(ROOT/'tests'),pattern='test_*.py')
    stream=io.StringIO()
    runner=unittest.TextTestRunner(stream=stream,verbosity=2)
    result=runner.run(tests)
    (REPORTS/'unittest.txt').write_text(stream.getvalue(),encoding='utf-8')
    shell_files=[*ROOT.glob('cloud/*.sh'),*ROOT.glob('termux/*.sh'),*ROOT.glob('vps/*.sh')]
    shell_files += [*ROOT.glob('vps/*/entrypoint.sh')]
    shells=[]
    for p in sorted(shell_files):
        runner_cmd=['sh' if p.name=='entrypoint.sh' else 'bash','-n',str(p)]
        check=command_test(runner_cmd)
        shells.append({'path':p.relative_to(ROOT).as_posix(),**check})
    compile_result=command_test([sys.executable,'-m','compileall','-q','termux','vps/media_worker.py','tools','atlas'])
    docker_config=compose_checks()
    docker_simulation=docker_simulation_check()
    oci_preflight=oci_runtime_preflight_check()
    try:
        synthetic = json.loads(subprocess.run([sys.executable, 'tools/phasebench.py', '--cases', '200', '--seed', '20261115'],
                         cwd=ROOT, capture_output=True, text=True, timeout=60, check=True).stdout)
        (REPORTS/'phaseshift_benchmark.json').write_text(json.dumps(synthetic,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        benchmark_ok = synthetic['verified_certificates'] == synthetic['cases'] == 200
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        synthetic = {'status':'FAIL','error':str(exc)}
        benchmark_ok = False
    ok=suite_passed(result) and all(x['status']=='PASS' for x in shells) and compile_result['status']=='PASS' and docker_config['status']!='FAIL' and docker_simulation['status']=='PASS' and oci_preflight['execution_status']=='PASS' and benchmark_ok
    report={
        'schema':'omega.verification.v4.3','component':'OMEGA-X v4.3.0 PHASECHAT + PHASESHIFT + ATLAS + CAS',
        'timestamp_utc':datetime.now(timezone.utc).isoformat(),
        'runner':{'system':platform.system(),'machine':platform.machine(),'python':platform.python_version()},
        'local':{'status':'PASS' if ok else 'FAIL','unittest':{'executed':result.testsRun,
                  'failures':len(result.failures),'errors':len(result.errors),
                  'skipped':len(result.skipped), 'expected_failures':len(result.expectedFailures)},
                 'shell_syntax':shells,'python_compile':compile_result, 'synthetic_benchmark':synthetic,
                 'docker_compose_config':docker_config,
                 'docker_runtime_simulation':docker_simulation,
                 'oci_runtime_preflight':oci_preflight},
        'external_evidence':{'S24_Ultra_device':'NOT_RUN','VPS_Docker_runtime':'NOT_RUN',
                             'GPU_Adreno_OpenCL':'NOT_RUN','Hexagon_NPU':'NOT_RUN',
                             'Wan_LTX_actual_inference':'NOT_RUN','cloud_real_transfer':'NOT_RUN'},
        'test_limits':'PHASECHAT runs a real local HTTP test server and child processes but no actual AI weights. SupervisedExecutor runs real local subprocesses and CAS writes, but not AI models or a sandbox. Runtime RAM reservation is declarative, single-host SQLite only. PHASESHIFT certifies only declared resources and restart scenarios. SQLite lease is single-host only. Synthetic benchmark is not GPU/energy/latency evidence. Rclone and sd-cli tests use controlled subprocess doubles. No real S24/VPS/GPU/cloud E2E.'
    }
    (REPORTS/'green-mobile.txt').write_text('STATUS=NOT_RUN_ON_S24_ULTRA\nNO_REAL_MOBILE_E2E_EVIDENCE\nLOCAL_SIMULATIONS_IN=verification.json\n',encoding='utf-8')
    (REPORTS/'verification.txt').write_text(
        f"LOCAL_UNIT_TESTS={result.testsRun}\nLOCAL_FAILURES={len(result.failures)+len(result.errors)}\n"
        f"LOCAL_STATUS={'PASS' if ok else 'FAIL'}\nMOBILE_STATUS=NOT_RUN\nVPS_RUNTIME_STATUS=NOT_RUN\n",encoding='utf-8')
    (REPORTS/'red.txt').write_text('LOCAL_FAILURES=%d\n' % (len(result.failures)+len(result.errors)),encoding='utf-8')
    # The verification report must be written LAST: hash post-test inputs.
    # Exclude the verification JSON itself to avoid a self-referential digest.
    try:
        from tools.package import source_tree_digest
        report['local']['verified_sources'] = source_tree_digest(ROOT)
    except (OSError, ValueError) as exc:
        report['local']['status'] = 'FAIL'
        report['local']['source_pin_error'] = str(exc)
        ok = False
    (REPORTS/'verification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f"OMEGA-X v4.3 host verification: {'PASS' if ok else 'FAIL'}; tests={result.testsRun}; mobile=NOT_RUN; Docker runtime=NOT_RUN; Docker simulation={docker_simulation.get('simulation_status','ERROR')}; OCI preflight={oci_preflight.get('readiness_status','ERROR')}")
    return 0 if ok else 1

if __name__=='__main__':sys.exit(main())
