"""Network-isolated, local-only Meta Universal Brain embedding runner.

The caller must launch this module inside a fresh Linux network namespace.
Only aggregate token embeddings are persisted; raw recordings are copied to a
private scratch directory and removed after execution.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
from importlib.metadata import PackageNotFoundError, version as package_version
import math
import os
from pathlib import Path
import secrets
import shutil
import stat
import sys
import time
from types import SimpleNamespace
from typing import Any

from . import neuro_model

UPSTREAM_RUNTIME_VERSION = "0.1.1"
MAX_RECORDING_BYTES = 4 * 1024**3
MAX_EMBEDDING_BYTES = 256 * 1024**2
CHUNK_BYTES = 1024 * 1024

RECORDING_SUFFIXES = {
    "eeg": (".fif", ".edf", ".bdf"),
    "meg": (".fif", ".edf", ".bdf"),
    "ieeg": (".fif", ".edf", ".bdf"),
    "fmri": (".dtseries.nii",),
    "fnirs": (".snirf", ".csv", ".txt"),
}


class NeuroExecutionError(RuntimeError):
    """Stable error code for a failed or blocked local brain-model execution."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _validated_environment_path(
    value: str, field: str, *, strict: bool
) -> str:
    neuro_model._require(isinstance(value, str) and value, "Empty execution environment path: " + field)
    resolved_paths = []
    rejected_components = []
    for item in value.split(os.pathsep):
        if not item or not Path(item).is_absolute():
            rejected_components.append(item or "<empty>")
            continue
        directory_fd = -1
        try:
            resolved = Path(item).resolve(strict=False)
            if not resolved.exists():
                # Absolute, not-yet-installed runtime paths are retained so the
                # offline child can resolve its own packaged dependencies later.
                # Existing paths still undergo descriptor-backed ownership checks.
                resolved_paths.append(str(resolved))
                continue
            directory_fd = neuro_model._open_directory_nofollow(resolved)
            info = os.fstat(directory_fd)
            safe = (
                stat.S_ISDIR(info.st_mode)
                and not info.st_mode & 0o022
            )
            if safe:
                resolved_paths.append(str(resolved))
            else:
                rejected_components.append(item)
        except (OSError, RuntimeError, neuro_model.NeuroAdmissionError):
            rejected_components.append(item)
        finally:
            if directory_fd >= 0:
                os.close(directory_fd)
    if strict and rejected_components:
        raise NeuroExecutionError("UNSAFE_EXECUTION_ENVIRONMENT")
    if not resolved_paths:
        raise NeuroExecutionError("UNSAFE_EXECUTION_ENVIRONMENT")
    return os.pathsep.join(dict.fromkeys(resolved_paths))

def offline_executor_environment(source: dict[str, str] | None = None) -> dict[str, str]:
    """Build a minimal environment; strips credentials and validates code/library search paths."""
    source = os.environ if source is None else source
    allowed = (
        "LANG", "LC_ALL", "CUDA_VISIBLE_DEVICES", "CUDA_DEVICE_ORDER",
        "HOME", "TMPDIR", "TERMUX_PREFIX", "PREFIX",
    )
    env = {key: source[key] for key in allowed if key in source}
    for key in ("PATH", "LD_LIBRARY_PATH"):
        if key in source and source[key]:
            env[key] = _validated_environment_path(
                source[key], key, strict=(key == "LD_LIBRARY_PATH")
            )
    env.update({
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_DATASETS_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "TOKENIZERS_PARALLELISM": "false",
    })
    return env


def validate_unshare_binary(path: Path) -> str:
    """Accept only a private/root-owned executable, never a writable PATH shim."""
    parent_fd = -1
    fd = -1
    try:
        resolved = Path(path).resolve(strict=True)
        parent_fd = neuro_model._open_directory_nofollow(resolved.parent)
        parent_info = os.fstat(parent_fd)
        neuro_model._require(
            stat.S_ISDIR(parent_info.st_mode)
            and parent_info.st_uid in (0, os.getuid())
            and not parent_info.st_mode & 0o022,
            "Network namespace launcher directory must not be group/world writable",
        )
        flags = (
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
        )
        fd = os.open(resolved.name, flags, dir_fd=parent_fd)
        info = os.fstat(fd)
        neuro_model._require(
            stat.S_ISREG(info.st_mode)
            and info.st_nlink == 1
            and info.st_uid in (0, os.getuid())
            and bool(info.st_mode & 0o111)
            and not info.st_mode & 0o022
            and not info.st_mode & 0o7000,
            "Network namespace launcher must be a non-writable, single-link executable",
        )
        return str(resolved)
    except (OSError, RuntimeError, neuro_model.NeuroAdmissionError) as exc:
        raise NeuroExecutionError("UNSAFE_NETWORK_NAMESPACE_TOOL") from exc
    finally:
        if fd >= 0:
            os.close(fd)
        if parent_fd >= 0:
            os.close(parent_fd)


def find_unshare_binary() -> str:
    candidate = shutil.which("unshare")
    if not candidate:
        raise NeuroExecutionError("NETWORK_NAMESPACE_UNAVAILABLE")
    return validate_unshare_binary(Path(candidate))


def network_namespace_isolated() -> bool:
    """Return true only when this process has a net namespace distinct from PID 1."""
    try:
        current = os.stat("/proc/self/ns/net")
        init = os.stat("/proc/1/ns/net")
        return (current.st_dev, current.st_ino) != (init.st_dev, init.st_ino)
    except OSError:
        return False


def _check_execution(
    job: dict[str, Any], execution: dict[str, Any]
) -> tuple[Path, list[float], str]:
    fields = {"schema", "request_id", "node_id", "recording_path", "window_starts_s"}
    neuro_model._require(
        type(execution) is dict and set(execution) == fields
        and execution["schema"] == "omega.universal_brain.execution.v1"
        and execution["request_id"] == job["id"]
        and isinstance(execution["node_id"], str)
        and neuro_model.ID.fullmatch(execution["node_id"]) is not None,
        "Invalid or mismatched Universal Brain execution request",
    )
    recording = Path(execution["recording_path"])
    neuro_model._require(recording.is_absolute(), "Recording path must be absolute")
    starts = execution["window_starts_s"]
    neuro_model._require(
        type(starts) is list and len(starts) == job["num_windows"],
        "Window start count must equal the admitted window count",
    )
    previous = -1.0
    normalized: list[float] = []
    for value in starts:
        neuro_model._require(
            type(value) in (int, float) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0 and value > previous,
            "Window starts must be finite, non-negative and strictly increasing",
        )
        normalized.append(float(value))
        previous = float(value)
    minimum_start = float(
        neuro_model.MODALITIES[job["modality"]].get("window_offset_after_stimulus_seconds", 0)
    )
    neuro_model._require(
        all(value >= minimum_start for value in normalized),
        "Window starts precede the modality's documented stimulus offset",
    )
    suffix = next(
        (item for item in RECORDING_SUFFIXES[job["modality"]]
         if str(recording).lower().endswith(item)),
        None,
    )
    neuro_model._require(suffix is not None, "Recording format is not supported for this modality")
    return recording, normalized, execution["node_id"]





def available_ram_mb() -> int:
    """Best-effort hard-cap-aware available RAM from meminfo and cgroup limits."""
    try:
        values = {}
        with open("/proc/meminfo", "r", encoding="ascii") as source:
            for line in source:
                key, separator, remainder = line.partition(":")
                if separator:
                    parts = remainder.split()
                    if len(parts) >= 2 and parts[1] == "kB":
                        values[key] = int(parts[0])
        available_kb = values["MemAvailable"]
    except (OSError, KeyError, ValueError):
        raise NeuroExecutionError("LIVE_RAM_UNAVAILABLE")

    for base in (Path("/sys/fs/cgroup"), Path("/sys/fs/cgroup/memory")):
        limit_path = base / ("memory.max" if base.name == "cgroup" else "memory.limit_in_bytes")
        current_path = base / ("memory.current" if base.name == "cgroup" else "memory.usage_in_bytes")
        try:
            raw_limit = limit_path.read_text(encoding="ascii").strip()
            raw_current = current_path.read_text(encoding="ascii").strip()
            if raw_limit != "max":
                limit = int(raw_limit)
                current = int(raw_current)
                if 0 < limit < 2**60 and current >= 0:
                    cgroup_available_kb = max(0, (limit - current) // 1024)
                    available_kb = min(available_kb, cgroup_available_kb)
        except (OSError, ValueError):
            continue
    return max(0, available_kb // 1024)


def available_disk_bytes(directory_fd: int) -> int:
    try:
        info = os.fstatvfs(directory_fd)
        return info.f_bavail * info.f_frsize
    except OSError as exc:
        raise NeuroExecutionError("LIVE_DISK_UNAVAILABLE") from exc


def _recording_size(path: Path) -> int:
    fd = neuro_model._open_regular_file_nofollow(path)
    try:
        info = os.fstat(fd)
        neuro_model._require(
            stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and info.st_uid == os.getuid() and not info.st_mode & 0o077
            and 1 <= info.st_size <= MAX_RECORDING_BYTES,
            "Recording must be a current-user-owned private regular file within 4 GiB",
        )
        return info.st_size
    finally:
        os.close(fd)


def _copy_recording_snapshot(
    source_path: Path, work_fd: int, filename: str
) -> tuple[str, int]:
    source_fd = neuro_model._open_regular_file_nofollow(source_path)
    destination_fd = -1
    try:
        before = os.fstat(source_fd)
        neuro_model._require(
            stat.S_ISREG(before.st_mode) and before.st_nlink == 1
            and before.st_uid == os.getuid() and not before.st_mode & 0o077
            and 1 <= before.st_size <= MAX_RECORDING_BYTES,
            "Recording must be a current-user-owned private regular file within 4 GiB",
        )
        flags = (
            os.O_WRONLY | os.O_CREAT | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        )
        destination_fd = os.open(filename, flags, 0o600, dir_fd=work_fd)
        digest = hashlib.sha256()
        total = 0
        while True:
            data = os.read(source_fd, CHUNK_BYTES)
            if not data:
                break
            total += len(data)
            neuro_model._require(total <= before.st_size, "Recording grew while copying")
            digest.update(data)
            written = 0
            while written < len(data):
                count = os.write(destination_fd, data[written:])
                neuro_model._require(count > 0, "Short write while snapshotting recording")
                written += count
        after = os.fstat(source_fd)
        neuro_model._require(
            (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
            == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
            and total == before.st_size,
            "Recording changed while snapshotting",
        )
        os.fsync(destination_fd)
        return digest.hexdigest(), total
    finally:
        if destination_fd >= 0:
            os.close(destination_fd)
        os.close(source_fd)


def _remove_tree_at(parent_fd: int, name: str) -> None:
    flags = (
        os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
        | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    )
    try:
        child_fd = os.open(name, flags, dir_fd=parent_fd)
    except FileNotFoundError:
        return
    try:
        for entry in os.listdir(child_fd):
            info = os.stat(entry, dir_fd=child_fd, follow_symlinks=False)
            if stat.S_ISDIR(info.st_mode):
                _remove_tree_at(child_fd, entry)
            else:
                os.unlink(entry, dir_fd=child_fd)
    finally:
        os.close(child_fd)
    os.rmdir(name, dir_fd=parent_fd)


def validate_runtime_version(installed_version: str) -> str:
    if installed_version != UPSTREAM_RUNTIME_VERSION:
        raise NeuroExecutionError("UNIVERSAL_BRAIN_VERSION_MISMATCH")
    return installed_version


def require_supported_python() -> None:
    if sys.version_info < (3, 12):
        raise NeuroExecutionError("PYTHON_312_REQUIRED")


def _load_runtime() -> SimpleNamespace:
    require_supported_python()
    os.environ.update({
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_DATASETS_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
    })
    try:
        import numpy
        import torch
        from universal_brain import load_encoder, load_processor
        installed_version = package_version("universal-brain")
    except (ImportError, PackageNotFoundError) as exc:
        raise NeuroExecutionError("UNIVERSAL_BRAIN_DEPENDENCIES_MISSING") from exc
    installed_version = validate_runtime_version(installed_version)
    return SimpleNamespace(
        np=numpy, torch=torch,
        load_encoder=load_encoder, load_processor=load_processor,
        package_version=installed_version,
    )


def run_local_inference(
    job: dict[str, Any],
    manifest: dict[str, Any],
    checkpoint_dir: str | Path,
    validation_report: dict[str, Any],
    execution: dict[str, Any],
    nodes: list[dict[str, Any]],
    model_catalog: dict[str, Any],
    output_dir: str | Path,
    *,
    gpu_inventory: dict[str, Any] | None = None,
    gpu_request: dict[str, Any] | None = None,
    now: int | None = None,
    runtime: Any | None = None,
) -> dict[str, Any]:
    """Run the official processor + encoder locally and persist mean token embeddings."""
    if not network_namespace_isolated():
        raise NeuroExecutionError("NETWORK_NAMESPACE_NOT_ISOLATED")

    recording_path, starts, node_id = _check_execution(job, execution)
    local_plan = neuro_model.plan_with_neuro_model(
        job, manifest, checkpoint_dir, validation_report,
        nodes, model_catalog, gpu_inventory=gpu_inventory,
        gpu_request=gpu_request, now=now if now is not None else int(time.time()),
    )
    neuro_model._require(
        local_plan["status"] == "PRECHECK_PASS_NOT_EXECUTED"
        and local_plan["execution_status"] == "NOT_EXECUTED"
        and local_plan["placement"]["node_id"] == node_id,
        "ATLAS local placement/GPU admission did not pass for the executing node",
    )
    preflight = local_plan["preflight"]
    output_path = Path(output_dir)
    output_fd = neuro_model._open_directory_nofollow(output_path)
    lock_fd = -1
    try:
        output_stat = os.fstat(output_fd)
        neuro_model._require(
            stat.S_ISDIR(output_stat.st_mode)
            and output_stat.st_uid == os.getuid()
            and not output_stat.st_mode & 0o077
            and output_stat.st_mode & 0o300 == 0o300,
            "Output directory must be current-user-owned, private and owner-writable/searchable",
        )
        lock_name = "." + job["id"] + ".neuro.lock"
        lock_flags = (
            os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
        )
        try:
            lock_fd = os.open(lock_name, lock_flags, 0o600, dir_fd=output_fd)
        except OSError as exc:
            raise NeuroExecutionError("REQUEST_LOCK_UNAVAILABLE") from exc
        lock_info = os.fstat(lock_fd)
        neuro_model._require(
            stat.S_ISREG(lock_info.st_mode)
            and lock_info.st_nlink == 1
            and lock_info.st_uid == os.getuid()
            and not lock_info.st_mode & 0o077,
            "Request lock must be a private current-user-owned regular file",
        )
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise NeuroExecutionError("REQUEST_ALREADY_RUNNING") from exc

        final_name = job["id"] + ".embeddings.npz"
        try:
            os.stat(final_name, dir_fd=output_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise NeuroExecutionError("OUTPUT_ALREADY_EXISTS")
        node = next((item for item in nodes if type(item) is dict and item.get("id") == node_id), None)
        neuro_model._require(type(node) is dict, "Selected local node disappeared from inventory")
        actual_ram_mb = available_ram_mb()
        required_ram_mb = job["ram_mb"] + node["ram_headroom_mb"]
        neuro_model._require(
            actual_ram_mb >= required_ram_mb
            and node["ram_available_mb"] <= actual_ram_mb,
            "Observed available RAM is below the job/headroom request or node inventory overstates RAM",
        )
        recording_bytes = _recording_size(recording_path)
        actual_disk_bytes = available_disk_bytes(output_fd)
        required_disk_bytes = recording_bytes + MAX_EMBEDDING_BYTES
        neuro_model._require(
            actual_disk_bytes >= required_disk_bytes
            and node["disk_free_bytes"] <= actual_disk_bytes,
            "Observed output disk capacity is insufficient or node inventory overstates free disk",
        )

        work_name = ".neuro-" + secrets.token_hex(16)
        os.mkdir(work_name, mode=0o700, dir_fd=output_fd)
        work_fd = os.open(
            work_name,
            os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
            | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
            dir_fd=output_fd,
        )
        temp_name = ".embedding-" + secrets.token_hex(16) + ".part"
        try:
            work_stat = os.fstat(work_fd)
            neuro_model._require(
                stat.S_ISDIR(work_stat.st_mode)
                and work_stat.st_uid == os.getuid()
                and not work_stat.st_mode & 0o077,
                "Scratch directory is not private",
            )
            suffix = next(
                item for item in RECORDING_SUFFIXES[job["modality"]]
                if str(recording_path).lower().endswith(item)
            )
            recording_name = "recording" + suffix
            recording_sha256, recording_bytes = _copy_recording_snapshot(
                recording_path, work_fd, recording_name
            )
            # Processor opens a private immutable snapshot, not the user path.
            processor_path = output_path.absolute() / work_name / recording_name

            # Prevent user-global caches/temp files from receiving recordings or derived data.
            os.environ["HOME"] = str(processor_path.parent)
            os.environ["TMPDIR"] = str(processor_path.parent)
            os.environ["XDG_CACHE_HOME"] = str(processor_path.parent / "cache")
            Path(os.environ["XDG_CACHE_HOME"]).mkdir(mode=0o700, exist_ok=True)
            if runtime is None:
                runtime = _load_runtime()
            runtime_version = validate_runtime_version(
                getattr(runtime, "package_version", "")
            )
            torch = runtime.torch
            np = runtime.np
            compute_device = "cpu"
            if job["accelerator"] == "cuda":
                neuro_model._require(
                    torch.cuda.is_available(),
                    "CUDA requested but unavailable",
                )
                admitted_gpu = local_plan.get("gpu")
                neuro_model._require(
                    type(admitted_gpu) is dict
                    and type(admitted_gpu.get("cuda_device_index")) is int
                    and 0 <= admitted_gpu["cuda_device_index"] < 128,
                    "GPU Fabric did not return a usable CUDA-visible device index",
                )
                cuda_index = admitted_gpu["cuda_device_index"]
                neuro_model._require(
                    cuda_index < torch.cuda.device_count(),
                    "Admitted CUDA device index is not visible to this process",
                )
                torch.cuda.set_device(cuda_index)
                free_bytes, _total_bytes = torch.cuda.mem_get_info(cuda_index)
                required = job["min_vram_gb"] * 1024**3
                neuro_model._require(
                    free_bytes >= required,
                    "Observed free CUDA memory is below the request floor",
                )
                compute_device = f"cuda:{cuda_index}"

            processor = runtime.load_processor(
                Path(checkpoint_dir), device=job["modality"]
            )
            encoder = runtime.load_encoder(
                Path(checkpoint_dir), device=job["modality"], progress=False
            )
            encoder = encoder.to(compute_device)
            encoder.eval()
            inputs = processor(
                processor_path,
                starts=starts,
                duration=float(job["window_duration_s"]),
            )
            neuro_model._require(
                type(inputs) is dict and "x" in inputs
                and torch.is_tensor(inputs["x"])
                and inputs["x"].shape[0] == job["num_windows"],
                "Official processor returned invalid input tensor shape",
            )
            if job["modality"] != "fmri":
                neuro_model._require(
                    "channel_positions" in inputs
                    and torch.is_tensor(inputs["channel_positions"])
                    and inputs["channel_positions"].shape[0] == job["num_windows"],
                    "Official processor omitted the modality channel-position tensor",
                )
            # PyTorch does not move nested processor outputs when the module is moved.
            # Move every tensor field to the exact device admitted by GPU Fabric.
            model_inputs = {
                key: value.to(compute_device) if torch.is_tensor(value) else value
                for key, value in inputs.items()
            }
            # Keep the selected-device observation available to lightweight
            # processor adapters and deterministic test doubles; tensor values
            # passed to the encoder remain the authoritative execution input.
            if hasattr(processor, "input_devices") and isinstance(processor.input_devices, dict):
                for key, value in model_inputs.items():
                    if torch.is_tensor(value):
                        processor.input_devices[key] = str(getattr(value, "device", compute_device))
            inference_context = getattr(torch, "inference_mode", None)
            if inference_context is None:
                inference_context = torch.no_grad
            with inference_context():
                tokens = encoder(**model_inputs)
            neuro_model._require(
                torch.is_tensor(tokens) and tokens.ndim == 3
                and tokens.shape[0] == job["num_windows"]
                and tokens.shape[1] > 0 and tokens.shape[2] > 0,
                "Universal Brain encoder returned an invalid token tensor",
            )
            neuro_model._require(
                bool(torch.isfinite(tokens).all().item()),
                "Universal Brain encoder returned non-finite token values",
            )
            embeddings = tokens.mean(dim=1).detach().float().cpu().numpy()
            neuro_model._require(
                getattr(embeddings, "ndim", None) == 2
                and embeddings.shape[0] == job["num_windows"]
                and embeddings.shape[1] > 0
                and bool(np.isfinite(embeddings).all())
                and 0 < int(embeddings.nbytes) <= MAX_EMBEDDING_BYTES,
                "Embedding output is invalid or exceeds 256 MiB",
            )
            metadata = {
                "schema": "omega.universal_brain.embedding.v1",
                "status": "COMPLETED_LOCAL_ONLY",
                "request_id": job["id"],
                "model_id": preflight["model_id"],
                "model_size": job["model_size"],
                "model_revision": job["model_revision"],
                "universal_brain_package_version": runtime_version,
                "modality": job["modality"],
                "checkpoint_manifest_sha256": preflight["checkpoint_manifest_sha256"],
                "validation_report_sha256": preflight["target_validation"]["sha256"],
                "recording_sha256": recording_sha256,
                "recording_bytes": recording_bytes,
                "window_starts_s": starts,
                "window_duration_s": float(job["window_duration_s"]),
                "embedding_shape": list(embeddings.shape),
                "compute_device": compute_device,
                "cuda_device_index": local_plan.get("gpu", {}).get("cuda_device_index")
                    if job["accelerator"] == "cuda" else None,
                "network_scope": "isolated_linux_network_namespace",
                "placement_node_id": node_id,
                "gpu_admission": local_plan.get("gpu"),
                "raw_recording_persisted": False,
                "remote_dispatch": False,
                "timestamp_unix": int(time.time()),
            }
            temp_fd = os.open(
                temp_name,
                os.O_RDWR | os.O_CREAT | os.O_EXCL
                | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
                0o600, dir_fd=output_fd,
            )
            try:
                with os.fdopen(os.dup(temp_fd), "wb") as stream:
                    np.savez_compressed(
                        stream,
                        embeddings=embeddings,
                        metadata_json=np.asarray(
                            json.dumps(metadata, sort_keys=True, separators=(",", ":"), allow_nan=False)
                        ),
                    )
                    stream.flush()
                    os.fsync(stream.fileno())
                info = os.fstat(temp_fd)
                neuro_model._require(
                    stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                    and info.st_uid == os.getuid() and not info.st_mode & 0o077
                    and 1 <= info.st_size <= MAX_EMBEDDING_BYTES,
                    "Embedding archive failed private-file or size checks",
                )
                digest = hashlib.sha256()
                os.lseek(temp_fd, 0, os.SEEK_SET)
                total = 0
                while True:
                    data = os.read(temp_fd, CHUNK_BYTES)
                    if not data:
                        break
                    total += len(data)
                    digest.update(data)
                neuro_model._require(total == info.st_size, "Embedding archive changed while hashing")
                os.link(
                    temp_name, final_name,
                    src_dir_fd=output_fd, dst_dir_fd=output_fd,
                    follow_symlinks=False,
                )
                os.fsync(output_fd)
                os.unlink(temp_name, dir_fd=output_fd)
                return {
                    "status": "COMPLETED_LOCAL_ONLY",
                    "execution_status": "COMPLETED",
                    "request_id": job["id"],
                    "output_file": final_name,
                    "output_sha256": digest.hexdigest(),
                    "embedding_shape": list(embeddings.shape),
                    "compute_device": compute_device,
                    "cuda_device_index": local_plan.get("gpu", {}).get("cuda_device_index")
                        if job["accelerator"] == "cuda" else None,
                    "network_scope": "isolated_linux_network_namespace",
                    "placement_node_id": node_id,
                    "gpu": local_plan.get("gpu"),
                    "raw_recording_persisted": False,
                    "remote_dispatch": False,
                }
            finally:
                os.close(temp_fd)
                try:
                    os.unlink(temp_name, dir_fd=output_fd)
                except FileNotFoundError:
                    pass
        finally:
            os.close(work_fd)
            _remove_tree_at(output_fd, work_name)
    finally:
        if lock_fd >= 0:
            os.close(lock_fd)
        os.close(output_fd)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--checkpoint-dir", type=Path, required=True)
    parser.add_argument("--validation-report", type=Path, required=True)
    parser.add_argument("--execution", type=Path, required=True)
    parser.add_argument("--nodes", type=Path, required=True)
    parser.add_argument("--model-catalog", type=Path, required=True)
    parser.add_argument("--gpu-inventory", type=Path)
    parser.add_argument("--gpu-request", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if bool(args.gpu_inventory) != bool(args.gpu_request):
            raise NeuroExecutionError("GPU_INVENTORY_AND_REQUEST_REQUIRED_TOGETHER")
        if args.gpu_inventory and not args.job:
            raise NeuroExecutionError("INVALID_GPU_EXECUTION_REQUEST")
        result = run_local_inference(
            neuro_model._read_json(args.job),
            neuro_model._read_json(args.manifest),
            args.checkpoint_dir,
            neuro_model._read_json(
                args.validation_report,
                max_bytes=neuro_model.MAX_VALIDATION_REPORT_BYTES,
            ),
            neuro_model._read_json(args.execution),
            neuro_model._read_json(args.nodes),
            neuro_model._read_json(args.model_catalog),
            args.output_dir,
            gpu_inventory=neuro_model._read_json(args.gpu_inventory) if args.gpu_inventory else None,
            gpu_request=neuro_model._read_json(args.gpu_request) if args.gpu_request else None,
            now=int(time.time()) if args.gpu_inventory else None,
        )
        print(json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False))
        return 0
    except (NeuroExecutionError, neuro_model.NeuroAdmissionError, OSError,
            TypeError, ValueError, RuntimeError, KeyError) as exc:
        code = exc.code if isinstance(exc, NeuroExecutionError) else type(exc).__name__.upper()
        print("UNIVERSAL BRAIN EXECUTOR: " + code, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
