"""Versioned Model Mesh contracts and bounded provider adapters.

The module is deliberately stdlib-only.  Adapters accept an injected transport,
which makes local and offline verification deterministic without claiming that a
third-party runtime or a remote account is live.  POST-like generation is never
retried automatically; an idempotency key only makes an explicit replay safe.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import threading
import time
from typing import Any, Callable, Mapping

CONTRACT_SCHEMA = "omega.model_mesh.adapter_contract.v1"
MANIFEST_SCHEMA = "omega.model_mesh.model_manifest.v1"
HEALTH_STATES = frozenset({"UNKNOWN", "READY", "DEGRADED", "OFFLINE", "BLOCKED", "ERROR"})
LOCALITIES = frozenset({"local", "remote"})
TRUST_DOMAINS = frozenset({"local", "trusted", "untrusted"})
COST_CLASSES = frozenset({"FREE_LOCAL", "FREE_TIER", "PAID", "UNKNOWN"})
PRIVACY_CLASSES = frozenset({"local_only", "trusted_only", "any"})
FORMATS = frozenset({"gguf", "safetensors", "onnx", "pytorch", "unknown"})
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/@+-]{0,255}\Z")


class ModelMeshError(ValueError):
    """Invalid contract, unsafe admission, or provider execution failure."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ModelMeshError(message)


def canonical_bytes(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=True, allow_nan=False).encode("ascii")
    except (TypeError, ValueError, RecursionError) as exc:
        raise ModelMeshError("Value is not canonical JSON") from exc


def sha256(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def _text(value: Any, field: str, *, max_length: int = 256) -> str:
    _require(isinstance(value, str) and 1 <= len(value) <= max_length and
             IDENT.fullmatch(value) is not None, f"Invalid {field}")
    return value


def validate_model_manifest(manifest: Mapping[str, Any]) -> dict[str, Any]:
    fields = {
        "schema", "canonical_source", "revision", "sha256", "license_spdx",
        "lineage", "tokenizer", "format", "quantization", "tensor_layout",
        "context_limit", "memory_estimate_bytes", "allowed_use",
    }
    _require(isinstance(manifest, Mapping) and set(manifest) == fields,
             "Invalid model manifest fields")
    _require(manifest["schema"] == MANIFEST_SCHEMA, "Unsupported model manifest schema")
    _text(manifest["canonical_source"], "canonical_source", max_length=1024)
    _text(manifest["revision"], "revision")
    _require(isinstance(manifest["sha256"], str) and SHA256.fullmatch(manifest["sha256"]),
             "Model manifest sha256 must be a hexadecimal digest")
    _require(isinstance(manifest["license_spdx"], str) and 1 <= len(manifest["license_spdx"]) <= 128,
             "Invalid SPDX license")
    for field in ("lineage", "tokenizer", "quantization", "tensor_layout", "allowed_use"):
        _require(isinstance(manifest[field], str) and 1 <= len(manifest[field]) <= 512,
                 f"Invalid model manifest {field}")
    _require(manifest["format"] in FORMATS, "Unsupported model format")
    for field in ("context_limit", "memory_estimate_bytes"):
        _require(type(manifest[field]) is int and manifest[field] > 0,
                 f"Invalid model manifest {field}")
    return dict(manifest)


def validate_adapter_contract(contract: Mapping[str, Any]) -> dict[str, Any]:
    fields = {
        "schema", "provider_id", "model_id", "runtime_id", "api_version",
        "capabilities", "locality", "trust_domain", "cost_class", "privacy_class",
        "limits", "timeout_seconds", "cancellation", "idempotency",
    }
    _require(isinstance(contract, Mapping) and set(contract) == fields,
             "Invalid adapter contract fields")
    _require(contract["schema"] == CONTRACT_SCHEMA, "Unsupported adapter contract schema")
    for field in ("provider_id", "model_id", "runtime_id", "api_version"):
        _text(contract[field], field)
    _require(isinstance(contract["capabilities"], list) and 1 <= len(contract["capabilities"])
             <= 32 and all(isinstance(item, str) and IDENT.fullmatch(item) for item in contract["capabilities"]),
             "Invalid capability set")
    _require(contract["locality"] in LOCALITIES, "Invalid locality")
    _require(contract["trust_domain"] in TRUST_DOMAINS, "Invalid trust domain")
    _require(contract["cost_class"] in COST_CLASSES, "Invalid cost class")
    _require(contract["privacy_class"] in PRIVACY_CLASSES, "Invalid privacy class")
    limits = contract["limits"]
    _require(isinstance(limits, Mapping) and set(limits) == {
        "max_context_tokens", "max_output_tokens", "max_request_bytes", "max_concurrency"
    }, "Invalid adapter limits")
    for field in limits:
        _require(type(limits[field]) is int and limits[field] > 0, f"Invalid adapter limit {field}")
    _require(type(contract["timeout_seconds"]) is int and 1 <= contract["timeout_seconds"] <= 3600,
             "Invalid adapter timeout")
    for field in ("cancellation", "idempotency"):
        _require(type(contract[field]) is bool, f"Invalid adapter {field} flag")
    if contract["locality"] == "local":
        _require(contract["trust_domain"] == "local", "Local adapter must use local trust domain")
    return dict(contract)


@dataclass(frozen=True)
class Health:
    state: str
    checked_at: int
    detail: str


class CircuitBreaker:
    def __init__(self, *, threshold: int = 3, cooldown_seconds: float = 5.0) -> None:
        _require(type(threshold) is int and threshold > 0, "Invalid circuit threshold")
        self.threshold = threshold
        self.cooldown_seconds = cooldown_seconds
        self.failures = 0
        self.opened_at: float | None = None

    def allow(self) -> bool:
        if self.opened_at is None:
            return True
        if time.monotonic() - self.opened_at >= self.cooldown_seconds:
            self.opened_at = None
            self.failures = 0
            return True
        return False

    def success(self) -> None:
        self.failures = 0
        self.opened_at = None

    def failure(self) -> None:
        self.failures += 1
        if self.failures >= self.threshold:
            self.opened_at = time.monotonic()


Transport = Callable[[dict[str, Any], float], dict[str, Any]]


class ModelAdapter:
    """Common bounded adapter with health, idempotency and cancellation gates."""

    def __init__(self, contract: Mapping[str, Any], manifest: Mapping[str, Any],
                 transport: Transport, *, remote_consent: bool = False,
                 allowlist: tuple[str, ...] = ()) -> None:
        self.contract = validate_adapter_contract(contract)
        self.manifest = validate_model_manifest(manifest)
        _require(self.manifest["context_limit"] >= self.contract["limits"]["max_context_tokens"],
                 "Adapter context limit exceeds model manifest")
        if self.contract["locality"] == "remote":
            _require(remote_consent, "Remote adapter requires explicit opt-in consent")
            _require(allowlist, "Remote adapter requires a non-empty endpoint allowlist")
        self.transport = transport
        self.health = Health("UNKNOWN", 0, "not probed")
        self.breaker = CircuitBreaker()
        self._results: dict[str, str] = {}
        self._lock = threading.Lock()
        self._active: set[str] = set()

    def probe(self) -> Health:
        try:
            reply = self.transport({"op": "health", "provider": self.contract["provider_id"]},
                                   float(self.contract["timeout_seconds"]))
            _require(isinstance(reply, Mapping), "Provider health response must be an object")
            state = reply.get("state", "READY")
            _require(state in HEALTH_STATES and state != "UNKNOWN", "Invalid provider health state")
            self.health = Health(state, time.time_ns(), str(reply.get("detail", ""))[:512])
            self.breaker.success()
        except Exception as exc:
            self.breaker.failure()
            self.health = Health("OFFLINE" if isinstance(exc, TimeoutError) else "ERROR",
                                 time.time_ns(), type(exc).__name__)
        return self.health

    def _validate_prompt(self, prompt: str, max_tokens: int) -> None:
        _require(isinstance(prompt, str) and 1 <= len(prompt.encode("utf-8")) <=
                 self.contract["limits"]["max_request_bytes"], "Prompt exceeds request bound")
        _require(type(max_tokens) is int and 1 <= max_tokens <=
                 min(self.contract["limits"]["max_output_tokens"], self.manifest["context_limit"]),
                 "Output token request exceeds adapter bound")

    def generate(self, prompt: str, *, idempotency_key: str, max_tokens: int = 128,
                 privacy: str = "local_only") -> str:
        self._validate_prompt(prompt, max_tokens)
        _require(isinstance(idempotency_key, str) and SHA256.fullmatch(idempotency_key),
                 "idempotency_key must be a SHA-256 digest")
        _require(privacy in PRIVACY_CLASSES, "Invalid request privacy class")
        if self.contract["privacy_class"] == "local_only":
            _require(privacy == "local_only", "Local-only adapter cannot serve broader privacy scope")
        with self._lock:
            if idempotency_key in self._results:
                return self._results[idempotency_key]
            _require(idempotency_key not in self._active, "Duplicate in-flight idempotency key")
            _require(self.breaker.allow(), "Provider circuit is open")
            self._active.add(idempotency_key)
        try:
            reply = self.transport({"op": "generate", "prompt": prompt,
                                    "max_tokens": max_tokens,
                                    "model": self.contract["model_id"],
                                    "idempotency_key": idempotency_key},
                                   float(self.contract["timeout_seconds"]))
            _require(isinstance(reply, Mapping) and isinstance(reply.get("text"), str),
                     "Provider response must contain text")
            text = reply["text"]
            _require(0 < len(text.encode("utf-8")) <= 2 * 1024 * 1024,
                     "Provider response exceeds output bound")
            with self._lock:
                if self.contract["idempotency"]:
                    self._results[idempotency_key] = text
                self.breaker.success()
            return text
        except Exception:
            self.breaker.failure()
            raise
        finally:
            with self._lock:
                self._active.discard(idempotency_key)

    def cancel(self, idempotency_key: str) -> bool:
        _require(self.contract["cancellation"], "Provider does not advertise cancellation")
        reply = self.transport({"op": "cancel", "idempotency_key": idempotency_key},
                               float(self.contract["timeout_seconds"]))
        return bool(isinstance(reply, Mapping) and reply.get("cancelled") is True)


def deterministic_transport(provider: str, *, fail_health: bool = False) -> Transport:
    """Return a deterministic transport for contract and fault-injection tests."""
    calls: dict[str, int] = {"health": 0, "generate": 0, "cancel": 0,
                             "inventory": 0, "diagnostics": 0}

    def transport(request: dict[str, Any], timeout: float) -> dict[str, Any]:
        del timeout
        op = request.get("op")
        if op not in calls:
            raise ModelMeshError("Unsupported simulator operation")
        calls[op] += 1
        if op == "health":
            if fail_health:
                raise TimeoutError("simulated provider timeout")
            return {"state": "READY", "detail": f"deterministic:{provider}"}
        if op == "cancel":
            return {"cancelled": True}
        if op == "inventory":
            return {"models": [{"name": "model-q4:latest", "digest": "sha256:" + "1" * 64,
                                 "size": 64 * 1024 * 1024}], "queue": {"running": 0, "pending": 0}}
        if op == "diagnostics":
            return {"execution_provider": "CPUExecutionProvider",
                    "operators": {"MatMul": "supported", "Add": "supported"},
                    "unsupported": []}
        return {"text": f"[{provider}] {request['prompt']}"}

    transport.calls = calls  # type: ignore[attr-defined]
    return transport


def default_contract(provider: str, model: str, runtime: str, *, locality: str = "local",
                     cost_class: str = "FREE_LOCAL") -> dict[str, Any]:
    return {
        "schema": CONTRACT_SCHEMA, "provider_id": provider, "model_id": model,
        "runtime_id": runtime, "api_version": "v1", "capabilities": ["generate", "health", "cancel"],
        "locality": locality, "trust_domain": "local" if locality == "local" else "trusted",
        "cost_class": cost_class, "privacy_class": "local_only" if locality == "local" else "trusted_only",
        "limits": {"max_context_tokens": 4096, "max_output_tokens": 1024,
                   "max_request_bytes": 32768, "max_concurrency": 4},
        "timeout_seconds": 30, "cancellation": True, "idempotency": True,
    }


def default_manifest(model: str, *, fmt: str = "gguf") -> dict[str, Any]:
    del model
    return {
        "schema": MANIFEST_SCHEMA, "canonical_source": "local://deterministic-simulator",
        "revision": "sim-v1", "sha256": "0" * 64, "license_spdx": "NOASSERTION",
        "lineage": "operator-supplied-simulator", "tokenizer": "sim-tokenizer-v1",
        "format": fmt, "quantization": "none", "tensor_layout": "operator-declared",
        "context_limit": 4096, "memory_estimate_bytes": 64 * 1024 * 1024,
        "allowed_use": "local testing only",
    }


class LlamaCppAdapter(ModelAdapter):
    def stream(self, prompt: str, *, idempotency_key: str, max_tokens: int = 128,
               privacy: str = "local_only") -> list[str]:
        text = self.generate(prompt, idempotency_key=idempotency_key,
                             max_tokens=max_tokens, privacy=privacy)
        return text.split(" ")


class OllamaAdapter(ModelAdapter):
    def inventory(self) -> dict[str, Any]:
        reply = self.transport({"op": "inventory", "provider": "ollama"},
                               float(self.contract["timeout_seconds"]))
        _require(isinstance(reply, Mapping) and isinstance(reply.get("models"), list),
                 "Ollama inventory response is invalid")
        for item in reply["models"]:
            _require(isinstance(item, Mapping) and isinstance(item.get("name"), str)
                     and isinstance(item.get("digest"), str)
                     and SHA256.fullmatch(item["digest"].removeprefix("sha256:")),
                     "Ollama inventory entry is not digest pinned")
        queue = reply.get("queue", {})
        _require(isinstance(queue, Mapping) and all(type(queue.get(key)) is int and queue[key] >= 0
                 for key in ("running", "pending")), "Ollama queue state is invalid")
        return dict(reply)


class OpenAICompatibleAdapter(ModelAdapter):
    def __init__(self, *args: Any, endpoint: str = "https://api.example.test/v1",
                 allowlist: tuple[str, ...] = (), tls: bool = True, **kwargs: Any) -> None:
        super().__init__(*args, allowlist=allowlist, **kwargs)
        self.endpoint = validate_remote_endpoint(endpoint, allowlist, tls=tls)
        self.tls = tls


class TransformersAdapter(ModelAdapter):
    def __init__(self, *args: Any, cache_dir: Path | None = None, offline: bool = True,
                 revision: str | None = None, **kwargs: Any) -> None:
        _require(offline, "Transformers adapter refuses implicit network downloads")
        _require(revision is None or bool(SHA256.fullmatch(revision)),
                 "Transformers revision must be an immutable commit SHA")
        super().__init__(*args, **kwargs)
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self.revision = revision

    def cache_ready(self) -> bool:
        return self.cache_dir is not None and self.cache_dir.is_dir()


class OnnxRuntimeAdapter(ModelAdapter):
    def diagnostics(self) -> dict[str, Any]:
        reply = self.transport({"op": "diagnostics", "provider": "onnxruntime"},
                               float(self.contract["timeout_seconds"]))
        _require(isinstance(reply, Mapping) and isinstance(reply.get("execution_provider"), str)
                 and isinstance(reply.get("unsupported"), list),
                 "ONNX diagnostics response is invalid")
        return dict(reply)


def redact_auth_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """Keep diagnostics safe: credentials never enter logs or error payloads."""
    return {str(key): ("<redacted>" if str(key).lower() in {
        "authorization", "proxy-authorization", "x-api-key", "api-key"
    } else str(value)) for key, value in headers.items()}


def validate_remote_endpoint(endpoint: str, allowlist: tuple[str, ...], *, tls: bool = True) -> str:
    _require(isinstance(endpoint, str) and endpoint.startswith("https://") if tls else
             isinstance(endpoint, str) and endpoint.startswith("http://"),
             "Remote endpoint must use the required transport scheme")
    host = endpoint.split("/", 3)[2].split(":", 1)[0].lower()
    _require(host and host in {item.lower() for item in allowlist},
             "Remote endpoint is not in the explicit allowlist")
    return endpoint


def exponential_backoff(attempt: int, *, base_seconds: float = 0.1,
                        cap_seconds: float = 5.0) -> float:
    _require(type(attempt) is int and attempt >= 0, "Invalid retry attempt")
    return min(cap_seconds, base_seconds * (2 ** attempt))


def adapter_inventory() -> dict[str, str]:
    """Qualified status inventory; names alone never imply hardware availability."""
    return {
        "llama.cpp": "SIMULATED_LOCAL_QUALIFIED",
        "ollama": "SIMULATED_LOCAL_QUALIFIED",
        "openai-compatible": "SIMULATED_REMOTE_OPT_IN_QUALIFIED",
        "transformers-hf": "CONTRACT_ONLY_NOT_IMPLEMENTED",
        "onnxruntime": "CONTRACT_ONLY_NOT_IMPLEMENTED",
        "mlx": "NOT_IMPLEMENTED",
        "executorch": "NOT_IMPLEMENTED",
        "qualcomm-qnn": "NOT_IMPLEMENTED",
        "intel-lava": "NOT_IMPLEMENTED",
    }


def stage_cache(cache: Path, manifest: Mapping[str, Any], payload: bytes,
                *, ttl_seconds: int = 86400) -> dict[str, Any]:
    """Atomically stage a content-addressed model artifact with a bounded TTL."""
    checked = validate_model_manifest(manifest)
    _require(type(payload) is bytes and 0 < len(payload) <= checked["memory_estimate_bytes"],
             "Model payload exceeds manifest bound")
    _require(type(ttl_seconds) is int and 1 <= ttl_seconds <= 31 * 86400,
             "Invalid model cache TTL")
    digest = hashlib.sha256(payload).hexdigest()
    _require(digest == checked["sha256"], "Model payload SHA-256 does not match manifest")
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    if cache.is_symlink():
        raise ModelMeshError("Model cache cannot be a symlink")
    target = cache / digest
    if target.exists():
        _require(target.is_file(), "Model cache entry is not a regular file")
        return {"status": "ALREADY_PRESENT", "sha256": digest, "expires_at": int(time.time()) + ttl_seconds}
    temporary = cache / ("." + digest + ".staging")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(temporary, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return {"status": "STAGED", "sha256": digest, "expires_at": int(time.time()) + ttl_seconds}
