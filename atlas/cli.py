#!/usr/bin/env python3
"""OMEGA-X ATLAS command line interface; Python stdlib only, Termux-compatible."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
from typing import Any
from . import audit, dint_calibration, hcp_artifacts, hcp_connectome, hcp_spectral, merkle, neuro_model, planner, remote, runner, super_brain, modality_contracts, dint_routing, server_ultra
from .neuro_executor import NeuroExecutionError, find_unshare_binary, offline_executor_environment

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = ROOT / 'catalog' / 'model_roles.json'


def _absolute_cli_path(path: Path) -> str:
    path = Path(path)
    return str(path if path.is_absolute() else Path.cwd() / path)


def _read_json(path: Path, *, max_bytes: int = 8 * 1024 * 1024) -> Any:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > max_bytes:
        raise ValueError('Missing, symlinked or oversized JSON input')
    return json.loads(path.read_text(encoding='utf-8'))


def _read_private_json(path: Path, *, max_bytes: int = 64 * 1024 * 1024) -> Any:
    """Read owner-private JSON through a no-follow file descriptor."""
    fd = neuro_model._open_regular_file_nofollow(Path(path))
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError('Private JSON input must be a regular file')
        if before.st_uid != os.getuid() or before.st_nlink != 1 or before.st_mode & 0o077:
            raise ValueError('Private JSON input must be user-owned, single-link and mode 0600 or stricter')
        if before.st_size <= 0 or before.st_size > max_bytes:
            raise ValueError('Private JSON input is empty or oversized')
        chunks = []
        total = 0
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes or total > before.st_size:
                raise ValueError('Private JSON input grew beyond its declared size')
            chunks.append(chunk)
        after = os.fstat(fd)
        before_identity = (
            before.st_dev, before.st_ino, before.st_size,
            before.st_mtime_ns, before.st_ctime_ns,
        )
        after_identity = (
            after.st_dev, after.st_ino, after.st_size,
            after.st_mtime_ns, after.st_ctime_ns,
        )
        if before_identity != after_identity or total != before.st_size:
            raise ValueError('Private JSON input changed while being read')
    finally:
        os.close(fd)

    def reject_duplicate_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate JSON object key refused')
            result[key] = value
        return result

    def reject_non_finite(value):
        raise ValueError('Non-finite JSON constant refused: ' + value)

    try:
        return json.loads(
            b''.join(chunks).decode('utf-8'),
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=reject_non_finite,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError('Private JSON input is not valid UTF-8 JSON') from exc


def _write_json(path: Path, data: Any) -> None:
    if path.is_symlink() or path.exists():
        raise FileExistsError(f'Refusing to overwrite {path}')
    if not path.parent.is_dir() or path.parent.is_symlink():
        raise ValueError('Unsafe output directory')
    encoded = (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode('utf-8')
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(encoded)
            f.flush()
            os.fsync(f.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _verify_hcp_artifact_manifest(path: Path) -> dict[str, Any]:
    """Verify every declared source and catalog before accepting an HCP artifact set."""
    document = _read_json(path, max_bytes=8 * 1024 * 1024)
    if not isinstance(document, dict):
        raise ValueError('HCP artifact-set manifest root must be an object')
    if document.get('schema') != 'omega.hcp_artifact_set_request.v1':
        raise ValueError('Unsupported HCP artifact-set manifest schema')
    include_custom = document.get('include_custom_cortical_extension')
    if type(include_custom) is not bool:
        raise ValueError('include_custom_cortical_extension must be a boolean')
    artifact_entries = document.get('artifacts')
    if not isinstance(artifact_entries, dict):
        raise ValueError('HCP artifact manifest must contain an artifacts object')
    expected_ids = {
        'hcp-mmp1.0-cortical-core',
        'super-brain-subcortical-extension',
    }
    if include_custom:
        expected_ids.update({
            'super-brain-custom-cortical-extension',
            'hcp-tractography-454-connectome',
        })
    if set(artifact_entries) != expected_ids:
        raise ValueError('HCP artifact manifest entries do not match the selected profile')

    requirements = {item.artifact_id: item for item in hcp_artifacts.ARTIFACT_REQUIREMENTS}
    verified = {}
    base = path.parent
    for artifact_id in sorted(expected_ids):
        entry = artifact_entries[artifact_id]
        if not isinstance(entry, dict):
            raise ValueError(f'Artifact manifest entry {artifact_id} must be an object')
        required_fields = {
            'artifact_path', 'region_catalog_path',
            'artifact_sha256', 'catalog_sha256',
        }
        if set(entry) != required_fields:
            raise ValueError(f'Artifact manifest entry {artifact_id} has unknown or missing fields')
        if not isinstance(entry['artifact_path'], str) or not isinstance(entry['region_catalog_path'], str):
            raise ValueError(f'Artifact paths for {artifact_id} must be strings')
        artifact_path = Path(entry['artifact_path'])
        catalog_path = Path(entry['region_catalog_path'])
        if not artifact_path.is_absolute():
            artifact_path = base / artifact_path
        if not catalog_path.is_absolute():
            catalog_path = base / catalog_path
        verified[artifact_id] = hcp_artifacts.verify_artifact_bundle(
            requirements[artifact_id],
            artifact_path,
            catalog_path,
            expected_artifact_sha256=entry['artifact_sha256'],
            expected_catalog_sha256=entry['catalog_sha256'],
        )
    profile = hcp_artifacts.verify_artifact_set(
        verified, include_custom_cortical_extension=include_custom
    )
    profile['artifact_set_manifest'] = str(path)
    profile['verified_artifacts'] = {
        artifact_id: {
            'role': verified[artifact_id].role,
            'region_count': verified[artifact_id].region_count,
            'artifact_sha256': verified[artifact_id].sha256,
            'catalog_sha256': verified[artifact_id].catalog_sha256,
            'size_bytes': verified[artifact_id].size_bytes,
            'region_labels': list(verified[artifact_id].region_labels),
        }
        for artifact_id in sorted(verified)
    }
    return profile


def _key(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise audit.AuditError('Missing HMAC key')
    if path.stat().st_mode & 0o077:
        raise audit.AuditError('HMAC key permissions must be 0600')
    key = path.read_bytes()
    if len(key) != 32:
        raise audit.AuditError('HMAC key must be exactly 32 bytes')
    return key


def doctor(directory: Path, catalog: dict[str, dict]) -> dict:
    planner.validate_catalog(catalog)
    directory = Path(directory)
    if not directory.is_dir():
        return {'status': 'MODEL_DIRECTORY_MISSING', 'directory': str(directory), 'items': []}
    found = {}
    for p in directory.iterdir():
        if p.is_file() and not p.is_symlink():
            found[p.name] = p.stat().st_size
    entries = []
    for model_id, info in sorted(catalog.items()):
        name = info.get('filename', '')
        actual = found.get(name)
        status = 'MISSING' if actual is None else ('SIZE_MATCH_METADATA_ONLY' if actual == info['bytes'] else 'SIZE_MISMATCH')
        entries.append({'model_id': model_id, 'filename': name, 'status': status,
                        'expected_bytes': info['bytes'], 'actual_bytes': actual,
                        'lineage_verified': bool(info.get('lineage_verified', False))})
    return {'status': 'INVENTORIED', 'directory': str(directory), 'items': entries,
            'size_matches': sum(e['status'] == 'SIZE_MATCH_METADATA_ONLY' for e in entries),
            'warning': 'Matching name and size do not establish hash, lineage, compatibility or executability.'}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='OMEGA-X ATLAS: verifiable model logistics and compute placement')
    sub = parser.add_subparsers(dest='command', required=True)
    inv = sub.add_parser('inventory', help='Compare local model files with Drive metadata')
    inv.add_argument('--model-dir', type=Path, required=True)
    inv.add_argument('--catalog', type=Path, default=DEFAULT_CATALOG)
    p = sub.add_parser('plan', help='Deterministic, privacy-aware placement plan')
    p.add_argument('--tasks', type=Path, required=True)
    p.add_argument('--nodes', type=Path, required=True)
    p.add_argument('--catalog', type=Path, default=DEFAULT_CATALOG)
    m = sub.add_parser('manifest', help='Hash large model by chunks and write Merkle manifest')
    m.add_argument('source', type=Path)
    m.add_argument('output', type=Path)
    m.add_argument('--chunk-mib', type=int, default=4)
    rm = sub.add_parser('remote-manifest', help='Stream model from configured Rclone remote, without saving weights')
    rm.add_argument('remote')
    rm.add_argument('output', type=Path)
    rm.add_argument('--expected-bytes', type=int, required=True)
    rm.add_argument('--expected-sha256')
    rm.add_argument('--chunk-mib', type=int, default=4)
    rm.add_argument('--timeout', type=int, default=3600)
    sr = sub.add_parser('stage-remote', help='Fetch only missing blocks using Rclone cat ranges')
    sr.add_argument('remote')
    sr.add_argument('destination', type=Path)
    sr.add_argument('manifest', type=Path)
    sr.add_argument('--chunk-timeout', type=int, default=120)
    v = sub.add_parser('verify-model', help='Verify every byte against Merkle manifest')
    v.add_argument('file', type=Path)
    v.add_argument('manifest', type=Path)
    s = sub.add_parser('stage', help='Resume and verify local/mounted model staging')
    s.add_argument('source', type=Path)
    s.add_argument('destination', type=Path)
    s.add_argument('manifest', type=Path)
    keygen = sub.add_parser('audit-keygen', help='Create local 0600 HMAC key (never package it)')
    keygen.add_argument('key', type=Path)
    attest = sub.add_parser('attest', help='Append authenticated execution record')
    attest.add_argument('--log', type=Path, required=True)
    attest.add_argument('--key', type=Path, required=True)
    attest.add_argument('--record', type=Path, required=True)
    attest.add_argument('--output', type=Path)
    verify = sub.add_parser('verify-audit', help='Verify hash chain and HMAC')
    verify.add_argument('--log', type=Path, required=True)
    verify.add_argument('--key', type=Path, required=True)
    verify.add_argument('--outputs', action='store_true')
    verify.add_argument('--expected-head', help='Previously anchored audit chain head (detects truncation)')
    np = sub.add_parser('neuro-plan', help='Validate a local Universal Brain checkpoint and propose local-only ATLAS placement')
    np.add_argument('--job', type=Path, required=True)
    np.add_argument('--manifest', type=Path, required=True)
    np.add_argument('--checkpoint-dir', type=Path, required=True)
    np.add_argument('--validation-report', type=Path, required=True)
    np.add_argument('--nodes', type=Path, required=True)
    np.add_argument('--model-catalog', type=Path, required=True)
    np.add_argument('--gpu-inventory', type=Path)
    np.add_argument('--gpu-request', type=Path)
    np.add_argument('--now', type=int)
    nr = sub.add_parser('neuro-run', help='Run one local-only Universal Brain embedding job in an isolated network namespace')
    nr.add_argument('--job', type=Path, required=True)
    nr.add_argument('--manifest', type=Path, required=True)
    nr.add_argument('--checkpoint-dir', type=Path, required=True)
    nr.add_argument('--validation-report', type=Path, required=True)
    nr.add_argument('--execution', type=Path, required=True)
    nr.add_argument('--nodes', type=Path, required=True)
    nr.add_argument('--model-catalog', type=Path, required=True)
    nr.add_argument('--gpu-inventory', type=Path)
    nr.add_argument('--gpu-request', type=Path)
    nr.add_argument('--output-dir', type=Path, required=True)
    nr.add_argument('--timeout', type=int, default=1800)
    sb = sub.add_parser('super-brain-spec', help='Print the research-only Super-Brain architecture contract')
    sb.add_argument('--variant', choices=tuple(super_brain.VARIANTS), default='sb-ultra')
    sb.add_argument('--storage-mode', choices=('all', 'bf16', 'fp8', 'int4', 'biomix-4.7'), default='all')
    sb.add_argument('--fast-precision-bits', type=int, default=16)
    sb.add_argument('--output', type=Path)
    sbs = sub.add_parser('super-brain-sim', help='Run deterministic CPU reference simulations for Super-Brain operators')
    sbs.add_argument('--output', type=Path)
    mc = sub.add_parser('modality-contract', help='Print the versioned nine-group Super-Brain modality input contract')
    mc.add_argument('--output', type=Path)
    mv = sub.add_parser('modality-validate', help='Validate a modality stream descriptor without opening recording bytes')
    mv.add_argument('--descriptor', type=Path, required=True)
    mv.add_argument('--parent-fnirs', type=Path, help='Required parent fNIRS descriptor for virtual_short_channel_scr')
    mv.add_argument('--output', type=Path)
    hcp = sub.add_parser('hcp-preflight', help='Validate a local HCP-MMP1.0 tractography connectome and physical delay profile')
    hcp.add_argument('--connectome', type=Path, required=True)
    hcp.add_argument('--output', type=Path)
    hcp.add_argument('--cortical-nodes', type=int, default=hcp_connectome.HCP_MMP1_CORTICAL_NODES)
    hcp.add_argument('--subcortical-nodes', type=int, default=hcp_connectome.HCP_SUBCORTICAL_NODES)
    hcp.add_argument('--max-edges', type=int, default=hcp_connectome.MAX_CONNECTOME_EDGES)
    har = sub.add_parser('hcp-artifact-requirements', help='Print hash-pinned HCP artifact staging requirements')
    har.add_argument('--output', type=Path)
    has = sub.add_parser('hcp-artifact-set', help='Verify independently pinned HCP atlases, extensions and tractography source')
    has.add_argument('--manifest', type=Path, required=True)
    has.add_argument('--output', type=Path, required=True)
    hh = sub.add_parser('hcp-harmonics', help='Compute and validate 256 sparse symmetric graph harmonics for the verified 454-node profile')
    hh.add_argument('--connectome', type=Path, required=True)
    hh.add_argument('--artifact-manifest', type=Path, required=True)
    hh.add_argument('--output', type=Path, required=True)
    hh.add_argument('--cortical-nodes', type=int, default=hcp_connectome.SUPER_BRAIN_PDF_CORTICAL_NODES)
    hh.add_argument('--subcortical-nodes', type=int, default=hcp_connectome.HCP_SUBCORTICAL_NODES)
    hh.add_argument('--harmonics', type=int, default=hcp_connectome.HCP_HARMONICS)
    hh.add_argument('--tolerance', type=float, default=1e-9)
    hh.add_argument('--max-edges', type=int, default=hcp_connectome.MAX_CONNECTOME_EDGES)
    dc = sub.add_parser('dint-calibrate', help='Fit the explicit 64x260 DINT Server-v1 coefficient interface from supervised local data')
    dc.add_argument('--dataset', type=Path, required=True)
    dc.add_argument('--output', type=Path, required=True)
    dc.add_argument('--regularization', type=float, help='Legacy v1 only; v2 selects from the dataset candidate list')
    drp = sub.add_parser('dint-routing-policy', help='Print the safe default and experimental DINT spatial-bias routes')
    drr = sub.add_parser('dint-route-plan', help='Prepare explicit experimental signal/differential bias arguments')
    drr.add_argument('--route', choices=dint_routing.ROUTES, required=True)
    drr.add_argument('--bias', type=Path, help='Validated HCP spatial-bias JSON; required for non-disabled routes')
    drr.add_argument('--output', type=Path)
    sus = sub.add_parser('server-ultra-spec', help='Print the Server Ultra architecture manifest')
    sus.add_argument('--output', type=Path)
    sup = sub.add_parser('server-ultra-plan', help='Plan private, zero-cost-aware CPU/GPU/NPU/LLM placement')
    sup.add_argument('--workloads', type=Path, required=True)
    sup.add_argument('--resources', type=Path, required=True)
    sup.add_argument('--output', type=Path)
    run = sub.add_parser('run-local', help='Call a verified local llama-server ID and audit output')
    run.add_argument('--prompt-file', type=Path, required=True)
    run.add_argument('--output', type=Path, required=True)
    run.add_argument('--model-id', required=True)
    run.add_argument('--url', default='http://127.0.0.1:8082')
    run.add_argument('--log', type=Path, required=True)
    run.add_argument('--key', type=Path, required=True)
    run.add_argument('--max-tokens', type=int, default=256)
    run.add_argument('--timeout', type=int, default=90)
    args = parser.parse_args(argv)
    try:
        if args.command == 'inventory':
            result = doctor(args.model_dir, _read_json(args.catalog))
        elif args.command == 'plan':
            result = planner.plan(_read_json(args.tasks), _read_json(args.nodes), _read_json(args.catalog))
        elif args.command == 'neuro-run':
            if type(args.timeout) is not int or not 1 <= args.timeout <= 86400:
                raise ValueError('Neuro execution timeout must be 1..86400 seconds')
            unshare = find_unshare_binary()
            child_args = [
                sys.executable, '-m', 'atlas.neuro_executor',
                '--job', _absolute_cli_path(args.job), '--manifest', _absolute_cli_path(args.manifest),
                '--checkpoint-dir', _absolute_cli_path(args.checkpoint_dir),
                '--validation-report', _absolute_cli_path(args.validation_report),
                '--execution', _absolute_cli_path(args.execution),
                '--nodes', _absolute_cli_path(args.nodes), '--model-catalog', _absolute_cli_path(args.model_catalog),
                '--output-dir', _absolute_cli_path(args.output_dir),
            ]
            if args.gpu_inventory:
                child_args.extend(['--gpu-inventory', _absolute_cli_path(args.gpu_inventory)])
            if args.gpu_request:
                child_args.extend(['--gpu-request', _absolute_cli_path(args.gpu_request)])
            env = offline_executor_environment(dict(os.environ))
            proc = subprocess.Popen(
                [unshare, '--net', '--', *child_args],
                cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, start_new_session=True,
            )
            try:
                stdout, stderr = proc.communicate(timeout=args.timeout)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    proc.communicate(timeout=2)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    proc.communicate()
                print('UNIVERSAL BRAIN EXECUTOR: EXECUTION_TIMEOUT', file=sys.stderr)
                return 2
            if proc.returncode != 0:
                if stderr:
                    print(stderr[-2000:], file=sys.stderr)
                return 2 if proc.returncode == 2 else 1
            print(stdout, end='')
            return 0
        elif args.command == 'neuro-plan':
            if bool(args.gpu_inventory) != bool(args.gpu_request) or bool(args.gpu_inventory) != bool(args.now):
                raise ValueError('GPU inventory, GPU request and --now must be supplied together')
            result = neuro_model.plan_with_neuro_model(
                neuro_model._read_json(args.job),
                neuro_model._read_json(args.manifest),
                args.checkpoint_dir,
                neuro_model._read_json(args.validation_report),
                neuro_model._read_json(args.nodes),
                neuro_model._read_json(args.model_catalog),
                gpu_inventory=neuro_model._read_json(args.gpu_inventory) if args.gpu_inventory else None,
                gpu_request=neuro_model._read_json(args.gpu_request) if args.gpu_request else None,
                now=args.now,
            )
        elif args.command == 'super-brain-spec':
            result = super_brain.architecture_manifest(args.variant)
            modes = (
                ('bf16', 'fp8', 'int4', 'biomix-4.7')
                if args.storage_mode == 'all' and args.variant == 'sb-ultra'
                else ('bf16', 'fp8', 'int4') if args.storage_mode == 'all'
                else (args.storage_mode,)
            )
            result['storage_estimates'] = {
                mode: super_brain.estimate_weight_storage_bytes(
                    args.variant, mode=mode, fast_precision_bits=args.fast_precision_bits
                ) for mode in modes
            }
            if args.output:
                _write_json(args.output, result)
        elif args.command == 'super-brain-sim':
            result = super_brain.run_reference_simulations()
            if args.output:
                _write_json(args.output, result)
        elif args.command == 'modality-contract':
            result = modality_contracts.modality_contract_manifest()
            if args.output:
                _write_json(args.output, result)
        elif args.command == 'modality-validate':
            descriptor = _read_json(args.descriptor, max_bytes=4 * 1024 * 1024)
            parent = (
                _read_json(args.parent_fnirs, max_bytes=4 * 1024 * 1024)
                if args.parent_fnirs else None
            )
            result = modality_contracts.validate_stream_descriptor(
                descriptor, parent_fnirs=parent
            )
            if args.output:
                _write_json(args.output, result)
        elif args.command == 'hcp-preflight':
            if type(args.cortical_nodes) is not int or args.cortical_nodes <= 0:
                raise ValueError('HCP cortical node count must be positive')
            if type(args.subcortical_nodes) is not int or args.subcortical_nodes < 0:
                raise ValueError('HCP subcortical node count must be non-negative')
            connectome = hcp_connectome.load_hcp_connectome_document(
                _read_json(args.connectome, max_bytes=64 * 1024 * 1024),
                expected_cortical_nodes=args.cortical_nodes,
                expected_subcortical_nodes=args.subcortical_nodes,
                max_edges=args.max_edges,
            )
            result = hcp_connectome.connectome_report(connectome)
            if args.output:
                _write_json(args.output, result)
        elif args.command == 'hcp-artifact-requirements':
            result = hcp_artifacts.artifact_requirements_manifest()
            if args.output:
                _write_json(args.output, result)
        elif args.command == 'hcp-artifact-set':
            result = _verify_hcp_artifact_manifest(args.manifest)
            _write_json(args.output, result)
        elif args.command == 'hcp-harmonics':
            if args.cortical_nodes != hcp_connectome.SUPER_BRAIN_PDF_CORTICAL_NODES:
                raise ValueError('This production command requires 407 cortical nodes: 360 standard + 47 custom')
            if args.subcortical_nodes != hcp_connectome.HCP_SUBCORTICAL_NODES:
                raise ValueError('This production command requires exactly 47 subcortical nodes')
            artifact_profile = _verify_hcp_artifact_manifest(args.artifact_manifest)
            if artifact_profile.get('total_regions') != hcp_connectome.HCP_NODE_COUNT:
                raise ValueError('Verified artifact profile does not match the 454-node Super-Brain graph')
            connectome = hcp_connectome.load_hcp_connectome_document(
                _read_json(args.connectome, max_bytes=64 * 1024 * 1024),
                expected_cortical_nodes=args.cortical_nodes,
                expected_subcortical_nodes=args.subcortical_nodes,
                max_edges=args.max_edges,
            )
            binding_report = hcp_artifacts.verify_connectome_artifact_binding(
                connectome, artifact_profile
            )
            components = hcp_connectome.connected_components(connectome)
            if len(components) != 1:
                raise ValueError('Production harmonic generation requires one connected component')
            solver = hcp_spectral.create_scipy_eigsh_solver(tolerance=args.tolerance)
            basis, report = hcp_spectral.build_production_harmonic_basis(
                connectome, solver=solver, harmonic_count=args.harmonics
            )
            result = {
                'schema': 'omega.hcp_harmonics_run.v1',
                **report,
                'profile': artifact_profile,
                'connectome_source_binding': binding_report,
                'connectome_sha256': connectome.payload_sha256,
                'connectome_components': len(components),
                'basis': {
                    'eigenvalues': list(basis.eigenvalues),
                    'eigenvectors': [list(row) for row in basis.eigenvectors],
                },
            }
            _write_json(args.output, result)
        elif args.command == 'dint-calibrate':
            result = dint_calibration.calibrate_dint_coefficients(
                _read_private_json(args.dataset, max_bytes=64 * 1024 * 1024),
                regularization=args.regularization,
            )
            _write_json(args.output, result)
        elif args.command == 'dint-routing-policy':
            result = dint_routing.dint_routing_contract_manifest()
        elif args.command == 'dint-route-plan':
            if args.route != 'disabled' and args.bias is None:
                raise ValueError('Non-disabled DINT routes require --bias')
            if args.route != 'disabled' and args.output is None:
                raise ValueError('Experimental DINT routes require --output to avoid printing a large bias matrix')
            bias = _read_private_json(args.bias, max_bytes=256 * 1024 * 1024) if args.bias else None
            prepared = dint_routing.prepare_dint_bias_arguments(bias, route=args.route)
            if args.output:
                _write_json(args.output, prepared)
            signal_bias = prepared.get('signal_bias')
            differential_bias = prepared.get('differential_bias')
            result = {
                'route': prepared['route'],
                'status': prepared['status'],
                'production_accepted': prepared['production_accepted'],
                'signal_bias_shape': (
                    [len(signal_bias), len(signal_bias[0]), len(signal_bias[0][0])]
                    if signal_bias is not None else None
                ),
                'differential_bias_shape': (
                    [len(differential_bias), len(differential_bias[0]), len(differential_bias[0][0])]
                    if differential_bias is not None else None
                ),
                'full_arguments_written': str(args.output) if args.output else None,
            }
        elif args.command == 'server-ultra-spec':
            result = server_ultra.architecture_manifest()
            if args.output:
                _write_json(args.output, result)
        elif args.command == 'server-ultra-plan':
            workloads = _read_private_json(args.workloads, max_bytes=8 * 1024 * 1024)
            resources = _read_private_json(args.resources, max_bytes=8 * 1024 * 1024)
            result = server_ultra.plan_compute(workloads, resources)
            if args.output:
                _write_json(args.output, result)
        elif args.command == 'manifest':
            result = merkle.make_manifest(args.source, chunk_size=args.chunk_mib * 1024 * 1024)
            _write_json(args.output, result)
        elif args.command == 'remote-manifest':
            result = remote.make_remote_manifest(args.remote, args.expected_bytes, chunk_size=args.chunk_mib * 1024 * 1024, timeout=args.timeout)
            if args.expected_sha256 and result['sha256'] != args.expected_sha256.lower():
                raise ValueError('Remote model SHA-256 differs from expected hash')
            _write_json(args.output, result)
        elif args.command == 'stage-remote':
            result = remote.stage_remote(args.remote, args.destination, _read_json(args.manifest))
        elif args.command == 'verify-model':
            ok = merkle.verify_file(args.file, _read_json(args.manifest))
            result = {'verified': ok}
            if not ok:
                print(json.dumps(result), file=sys.stderr)
                return 1
        elif args.command == 'stage':
            result = merkle.stage_file(args.source, args.destination, _read_json(args.manifest))
        elif args.command == 'audit-keygen':
            audit.create_key(args.key)
            result = {'created': True, 'path': str(args.key), 'mode': '0600'}
        elif args.command == 'attest':
            result = audit.append_record(args.log, _key(args.key), _read_json(args.record, max_bytes=16384), output=args.output)
        elif args.command == 'run-local':
            if args.prompt_file.is_symlink() or not args.prompt_file.is_file() or args.prompt_file.stat().st_size > 32768:
                raise ValueError('Unsafe prompt file')
            result = runner.run_local_chat(args.prompt_file.read_text(encoding='utf-8'), args.output, args.model_id, args.url, args.log, _key(args.key), max_tokens=args.max_tokens, timeout=args.timeout)
        elif args.command == 'verify-audit':
            result = audit.verify_log(args.log, _key(args.key), verify_outputs=args.outputs, expected_head=args.expected_head)
        else:
            parser.error('Unknown command')
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
        if args.command == 'neuro-plan':
            return 0 if result.get('status') == 'PRECHECK_PASS_NOT_EXECUTED' else 2
        if args.command == 'super-brain-sim':
            return 0 if result.get('status') == 'SIM_PASS' else 1
        return 0
    except (ValueError, OSError, TypeError, json.JSONDecodeError, RecursionError, NeuroExecutionError) as exc:
        print(f'ATLAS ERROR: {exc}', file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())
