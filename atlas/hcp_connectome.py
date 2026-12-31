"""HCP-MMP connectome contracts, graph harmonics, spatial DINT bias and delay history.

The module is standard-library-only. It validates a local, provenance-bearing
connectome document; builds a symmetric normalized graph Laplacian; validates a
caller-provided harmonic eigensystem; and implements a small Jacobi eigensolver for
deterministic fixtures (up to 64 nodes).

For the 454-node production atlas, a pinned symmetric eigensolver must be supplied
through the solver port. This module never fabricates HCP tractography or an eigenbasis.
"""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import asdict, dataclass
import hashlib
import json
import math
import re
from typing import Any, Callable, Mapping, Sequence

CONNECTOME_SCHEMA = "omega.hcp_connectome.v1"
HARMONIC_SCHEMA = "omega.hcp_harmonics.v1"
SPATIAL_BIAS_SCHEMA = "omega.dint_spatial_bias.v1"
SPATIAL_BIAS_LAYOUT = "omega.super_brain.dint_bias_layout.v1"

HCP_MMP1_CORTICAL_NODES = 360
SUPER_BRAIN_PDF_CORTICAL_NODES = 407
SUPER_BRAIN_CORTICAL_EXTENSION_NODES = (
    SUPER_BRAIN_PDF_CORTICAL_NODES - HCP_MMP1_CORTICAL_NODES
)
HCP_SUBCORTICAL_NODES = 47
HCP_MMP1_PLUS_SUBCORTICAL_NODE_COUNT = HCP_MMP1_CORTICAL_NODES + HCP_SUBCORTICAL_NODES
HCP_NODE_COUNT = SUPER_BRAIN_PDF_CORTICAL_NODES + HCP_SUBCORTICAL_NODES
HCP_HARMONICS = 256
DINT_HEADS = 64
LEGENDRE_LMAX = 4
DINT_BIAS_FEATURES = HCP_HARMONICS + LEGENDRE_LMAX
AXONAL_VELOCITY_M_PER_S = 8.0
LONG_RANGE_THRESHOLD_MM = 90.0
LONG_RANGE_DELAY_MIN_MS = 2.0
LONG_RANGE_DELAY_MAX_MS = 18.0
GAMMA_LOCAL_DELAY_MS = 2.0
MAX_CONNECTOME_EDGES = HCP_NODE_COUNT * (HCP_NODE_COUNT - 1) // 2
MAX_REFERENCE_EIGENSOLVER_NODES = 64


class HCPConnectomeError(ValueError):
    """Invalid connectome, harmonic basis, spatial prior or delay-history state."""


def _finite(value: Any, field: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(float(value)):
        raise HCPConnectomeError(f"{field} must be a finite number")
    return float(value)


def _positive(value: Any, field: str) -> float:
    result = _finite(value, field)
    if result <= 0.0:
        raise HCPConnectomeError(f"{field} must be positive")
    return result


def _sha256(value: Any, field: str) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-fA-F]{64}", value) is None:
        raise HCPConnectomeError(f"{field} must be a 64-character SHA-256 hex digest")
    return value.lower()


def _canonical_sha256(document: Mapping[str, Any]) -> str:
    try:
        encoded = json.dumps(
            document, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        raise HCPConnectomeError("Connectome document is not canonical JSON data") from exc
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class ConnectomeNode:
    node_id: int
    label: str
    kind: str
    mni_mm: tuple[float, float, float]
    source_group: str | None = None


@dataclass(frozen=True)
class ConnectomeEdge:
    source: int
    target: int
    weight: float
    distance_mm: float


@dataclass(frozen=True)
class ConnectomeProvenance:
    atlas_id: str
    atlas_version: str
    atlas_core_sha256: str | None
    cortical_extension: str | None
    cortical_extension_sha256: str | None
    subcortical_extension: str
    subcortical_extension_sha256: str | None
    tractography_pipeline: str
    coordinate_space: str
    source_artifact_sha256: str


@dataclass(frozen=True)
class HCPConnectome:
    nodes: tuple[ConnectomeNode, ...]
    edges: tuple[ConnectomeEdge, ...]
    degrees: tuple[float, ...]
    provenance: ConnectomeProvenance
    payload_sha256: str

    @property
    def node_count(self) -> int:
        return len(self.nodes)

    @property
    def cortical_node_count(self) -> int:
        return sum(node.kind == "cortical" for node in self.nodes)

    @property
    def subcortical_node_count(self) -> int:
        return sum(node.kind == "subcortical" for node in self.nodes)


@dataclass(frozen=True)
class HarmonicBasis:
    eigenvalues: tuple[float, ...]
    eigenvectors: tuple[tuple[float, ...], ...]
    solver_id: str
    basis_sha256: str
    solver_artifact_sha256: str | None = None

    @property
    def node_count(self) -> int:
        return len(self.eigenvectors)

    @property
    def harmonic_count(self) -> int:
        return len(self.eigenvalues)


@dataclass(frozen=True)
class DelayRecord:
    source: int
    target: int
    weight: float
    distance_mm: float
    delay_ms: float
    delay_class: str


@dataclass(frozen=True)
class NormalizedLaplacian:
    connectome: HCPConnectome

    @property
    def node_count(self) -> int:
        return self.connectome.node_count

    def matvec(self, vector: Sequence[float]) -> list[float]:
        values = _numeric_vector(vector, "laplacian vector", self.node_count)
        result = list(values)
        for edge in self.connectome.edges:
            scale = edge.weight / (
                math.sqrt(self.connectome.degrees[edge.source])
                * math.sqrt(self.connectome.degrees[edge.target])
            )
            result[edge.source] -= scale * values[edge.target]
            result[edge.target] -= scale * values[edge.source]
        return result

    def dense(self) -> list[list[float]]:
        size = self.node_count
        result = [[0.0] * size for _ in range(size)]
        for node in range(size):
            result[node][node] = 1.0
        for edge in self.connectome.edges:
            scale = edge.weight / (
                math.sqrt(self.connectome.degrees[edge.source])
                * math.sqrt(self.connectome.degrees[edge.target])
            )
            result[edge.source][edge.target] -= scale
            result[edge.target][edge.source] -= scale
        return result


def _numeric_vector(values: Sequence[Any], field: str, expected_length: int | None = None) -> list[float]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise HCPConnectomeError(f"{field} must be a numeric sequence")
    result = [_finite(value, field) for value in values]
    if expected_length is not None and len(result) != expected_length:
        raise HCPConnectomeError(f"{field} must have exactly {expected_length} values")
    return result


def _numeric_matrix(values: Sequence[Sequence[Any]], field: str, *,
                    rows: int | None = None, columns: int | None = None) -> list[list[float]]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence) or not values:
        raise HCPConnectomeError(f"{field} must be a non-empty matrix")
    result = [_numeric_vector(row, f"{field} row", columns) for row in values]
    if rows is not None and len(result) != rows:
        raise HCPConnectomeError(f"{field} must have exactly {rows} rows")
    observed_columns = len(result[0])
    if observed_columns == 0 or any(len(row) != observed_columns for row in result):
        raise HCPConnectomeError(f"{field} must be rectangular and non-empty")
    return result


def load_hcp_connectome_document(
    payload: Mapping[str, Any],
    *,
    expected_cortical_nodes: int = SUPER_BRAIN_PDF_CORTICAL_NODES,
    expected_subcortical_nodes: int = HCP_SUBCORTICAL_NODES,
    max_edges: int = MAX_CONNECTOME_EDGES,
) -> HCPConnectome:
    """Parse and validate a local undirected tractography connectome JSON document.

    The payload stores each undirected edge once (source < target). The source artifact
    digest is a provenance claim and format-checked here; it is independently verified
    only when the original tractography artifact is supplied to a separate verifier.
    """
    if not isinstance(payload, Mapping):
        raise HCPConnectomeError("Connectome payload must be a JSON object")
    if payload.get("schema") != CONNECTOME_SCHEMA:
        raise HCPConnectomeError("Unsupported connectome schema")
    if type(expected_cortical_nodes) is not int or expected_cortical_nodes <= 0:
        raise HCPConnectomeError("expected_cortical_nodes must be a positive integer")
    if type(expected_subcortical_nodes) is not int or expected_subcortical_nodes < 0:
        raise HCPConnectomeError("expected_subcortical_nodes must be a non-negative integer")
    if expected_cortical_nodes >= HCP_MMP1_CORTICAL_NODES:
        if expected_cortical_nodes not in (
            HCP_MMP1_CORTICAL_NODES, SUPER_BRAIN_PDF_CORTICAL_NODES
        ):
            raise HCPConnectomeError(
                "Production cortical profiles are 360 standard HCP-MMP1.0 or 407 with a custom 47-node extension"
            )
        if expected_subcortical_nodes != HCP_SUBCORTICAL_NODES:
            raise HCPConnectomeError(
                "Production HCP/Super-Brain profiles require exactly 47 subcortical nodes"
            )
    if type(max_edges) is not int or not 1 <= max_edges <= MAX_CONNECTOME_EDGES:
        raise HCPConnectomeError(f"max_edges must be within 1..{MAX_CONNECTOME_EDGES:,}")

    provenance_payload = payload.get("provenance")
    if not isinstance(provenance_payload, Mapping):
        raise HCPConnectomeError("Connectome provenance is required")
    required_provenance = (
        "atlas_id", "atlas_version", "subcortical_extension",
        "tractography_pipeline", "coordinate_space", "source_artifact_sha256",
    )
    for key in required_provenance:
        if not isinstance(provenance_payload.get(key), str) or not provenance_payload[key].strip():
            raise HCPConnectomeError(f"provenance.{key} is required")
    if provenance_payload["atlas_id"] != "HCP-MMP1.0":
        raise HCPConnectomeError("atlas_id must identify HCP-MMP1.0")
    if not provenance_payload["coordinate_space"].upper().startswith("MNI"):
        raise HCPConnectomeError("coordinate_space must be an MNI coordinate space")

    node_payload = payload.get("nodes")
    if isinstance(node_payload, (str, bytes)) or not isinstance(node_payload, Sequence):
        raise HCPConnectomeError("nodes must be an array")
    expected_nodes = expected_cortical_nodes + expected_subcortical_nodes
    if len(node_payload) != expected_nodes:
        raise HCPConnectomeError(
            f"Expected {expected_nodes} atlas nodes, received {len(node_payload)}"
        )

    atlas_core_sha256 = provenance_payload.get("atlas_core_sha256")
    if expected_cortical_nodes >= HCP_MMP1_CORTICAL_NODES:
        if atlas_core_sha256 is None:
            raise HCPConnectomeError(
                "An atlas_core_sha256 is required for production HCP/Super-Brain profiles"
            )
        atlas_core_sha256 = _sha256(atlas_core_sha256, "atlas_core_sha256")
    elif atlas_core_sha256 is not None:
        atlas_core_sha256 = _sha256(atlas_core_sha256, "atlas_core_sha256")

    subcortical_extension_sha256 = provenance_payload.get("subcortical_extension_sha256")
    if expected_cortical_nodes >= HCP_MMP1_CORTICAL_NODES:
        if subcortical_extension_sha256 is None:
            raise HCPConnectomeError(
                "A subcortical_extension_sha256 is required for production HCP/Super-Brain profiles"
            )
        subcortical_extension_sha256 = _sha256(
            subcortical_extension_sha256, "subcortical_extension_sha256"
        )
    elif subcortical_extension_sha256 is not None:
        subcortical_extension_sha256 = _sha256(
            subcortical_extension_sha256, "subcortical_extension_sha256"
        )

    cortical_extension = provenance_payload.get("cortical_extension")
    cortical_extension_sha256 = provenance_payload.get("cortical_extension_sha256")
    if expected_cortical_nodes == HCP_MMP1_CORTICAL_NODES:
        if cortical_extension is not None or cortical_extension_sha256 is not None:
            raise HCPConnectomeError(
                "The standard 360-region HCP-MMP1.0 profile cannot carry a custom cortical extension"
            )
    elif expected_cortical_nodes > HCP_MMP1_CORTICAL_NODES:
        if not isinstance(cortical_extension, str) or not cortical_extension.strip():
            raise HCPConnectomeError(
                "A custom cortical_extension is required above the 360-region HCP-MMP1.0 core"
            )
        if cortical_extension_sha256 is None:
            raise HCPConnectomeError(
                "A custom cortical_extension_sha256 is required for the cortical extension"
            )
        cortical_extension_sha256 = _sha256(
            cortical_extension_sha256, "cortical_extension_sha256"
        )
    elif cortical_extension is not None:
        if not isinstance(cortical_extension, str) or not cortical_extension.strip():
            raise HCPConnectomeError("cortical_extension must be a non-empty string when supplied")
        if cortical_extension_sha256 is None:
            raise HCPConnectomeError(
                "cortical_extension_sha256 is required whenever cortical_extension is supplied"
            )
        cortical_extension_sha256 = _sha256(
            cortical_extension_sha256, "cortical_extension_sha256"
        )
    elif cortical_extension_sha256 is not None:
        raise HCPConnectomeError("cortical_extension_sha256 cannot be supplied without cortical_extension")

    provenance = ConnectomeProvenance(
        atlas_id=provenance_payload["atlas_id"],
        atlas_version=provenance_payload["atlas_version"],
        atlas_core_sha256=atlas_core_sha256,
        cortical_extension=cortical_extension,
        cortical_extension_sha256=cortical_extension_sha256,
        subcortical_extension=provenance_payload["subcortical_extension"],
        subcortical_extension_sha256=subcortical_extension_sha256,
        tractography_pipeline=provenance_payload["tractography_pipeline"],
        coordinate_space=provenance_payload["coordinate_space"],
        source_artifact_sha256=_sha256(
            provenance_payload["source_artifact_sha256"], "source_artifact_sha256"
        ),
    )

    if expected_nodes > HCP_NODE_COUNT:
        raise HCPConnectomeError(f"Expected node count cannot exceed HCP atlas size {HCP_NODE_COUNT}")
    if len(node_payload) != expected_nodes:
        raise HCPConnectomeError(
            f"Expected {expected_nodes} atlas nodes, received {len(node_payload)}"
        )
    nodes: list[ConnectomeNode] = []
    observed_ids: set[int] = set()
    for item in node_payload:
        if not isinstance(item, Mapping):
            raise HCPConnectomeError("Each node must be an object")
        node_id = item.get("id")
        if type(node_id) is not int or not 0 <= node_id < expected_nodes:
            raise HCPConnectomeError("Node ids must be contiguous integers in atlas range")
        if node_id in observed_ids:
            raise HCPConnectomeError("Duplicate node id")
        observed_ids.add(node_id)
        label = item.get("label")
        kind = item.get("kind")
        source_group = item.get("source_group")
        if not isinstance(label, str) or not label.strip():
            raise HCPConnectomeError("Node label must be non-empty")
        if kind not in ("cortical", "subcortical"):
            raise HCPConnectomeError("Node kind must be cortical or subcortical")
        if expected_cortical_nodes >= HCP_MMP1_CORTICAL_NODES:
            expected_kind = (
                "cortical" if node_id < expected_cortical_nodes else "subcortical"
            )
            if kind != expected_kind:
                raise HCPConnectomeError(
                    "Production node IDs must place cortical nodes before subcortical nodes"
                )
            if node_id < HCP_MMP1_CORTICAL_NODES:
                expected_source_group = "HCP-MMP1.0"
            elif node_id < expected_cortical_nodes:
                expected_source_group = "custom_cortical_extension"
            else:
                expected_source_group = "subcortical_extension"
            if source_group != expected_source_group:
                raise HCPConnectomeError(
                    f"Production node {node_id} must have source_group={expected_source_group}"
                )
        elif source_group is not None and (
            not isinstance(source_group, str) or not source_group.strip()
        ):
            raise HCPConnectomeError("source_group must be a non-empty string when supplied")
        coordinate = _numeric_vector(item.get("mni_mm", ()), f"nodes[{node_id}].mni_mm", 3)
        if math.hypot(*coordinate) <= 1e-9:
            raise HCPConnectomeError("MNI coordinate cannot be the zero vector for spherical priors")
        nodes.append(ConnectomeNode(node_id, label, kind, tuple(coordinate), source_group))
    if observed_ids != set(range(expected_nodes)):
        raise HCPConnectomeError("Node ids must cover the complete contiguous atlas range")
    nodes.sort(key=lambda node: node.node_id)
    cortical_count = sum(node.kind == "cortical" for node in nodes)
    subcortical_count = sum(node.kind == "subcortical" for node in nodes)
    if cortical_count != expected_cortical_nodes or subcortical_count != expected_subcortical_nodes:
        raise HCPConnectomeError(
            f"Expected {expected_cortical_nodes} cortical and {expected_subcortical_nodes} subcortical nodes"
        )

    edge_payload = payload.get("edges")
    if isinstance(edge_payload, (str, bytes)) or not isinstance(edge_payload, Sequence) or not edge_payload:
        raise HCPConnectomeError("edges must be a non-empty array")
    if len(edge_payload) > max_edges:
        raise HCPConnectomeError("Connectome edge count exceeds configured limit")
    edges: list[ConnectomeEdge] = []
    edge_keys: set[tuple[int, int]] = set()
    degrees = [0.0] * expected_nodes
    for item in edge_payload:
        if not isinstance(item, Mapping):
            raise HCPConnectomeError("Each edge must be an object")
        source, target = item.get("source"), item.get("target")
        if type(source) is not int or type(target) is not int:
            raise HCPConnectomeError("Edge endpoints must be integer node ids")
        if not 0 <= source < expected_nodes or not 0 <= target < expected_nodes:
            raise HCPConnectomeError("Edge endpoint is outside the atlas")
        if source == target:
            raise HCPConnectomeError("Self-loops are not accepted in the tractography connectome")
        if source > target:
            raise HCPConnectomeError("Undirected edge must be stored once with source < target")
        key = (source, target)
        if key in edge_keys:
            raise HCPConnectomeError("Duplicate undirected edge")
        edge_keys.add(key)
        weight = _positive(item.get("weight"), "edge weight")
        distance = _positive(item.get("distance_mm"), "edge distance_mm")
        edges.append(ConnectomeEdge(source, target, weight, distance))
        degrees[source] += weight
        degrees[target] += weight

    if any(not math.isfinite(degree) for degree in degrees):
        raise HCPConnectomeError("Connectome weighted degree overflowed")
    isolated = [index for index, degree in enumerate(degrees) if degree <= 0.0]
    if isolated:
        raise HCPConnectomeError(
            f"Connectome has {len(isolated)} isolated atlas nodes; first isolated id={isolated[0]}"
        )
    edges.sort(key=lambda edge: (edge.source, edge.target))
    canonical_document = dict(payload)
    canonical_document.pop("payload_sha256", None)
    payload_sha = _canonical_sha256(canonical_document)
    declared_payload_sha = payload.get("payload_sha256")
    if declared_payload_sha is not None and _sha256(
        declared_payload_sha, "payload_sha256"
    ) != payload_sha:
        raise HCPConnectomeError("payload_sha256 does not match canonical connectome JSON")
    return HCPConnectome(
        nodes=tuple(nodes),
        edges=tuple(edges),
        degrees=tuple(degrees),
        provenance=provenance,
        payload_sha256=payload_sha,
    )


def connected_components(connectome: HCPConnectome) -> list[list[int]]:
    adjacency: list[list[int]] = [[] for _ in range(connectome.node_count)]
    for edge in connectome.edges:
        adjacency[edge.source].append(edge.target)
        adjacency[edge.target].append(edge.source)
    seen: set[int] = set()
    components: list[list[int]] = []
    for start in range(connectome.node_count):
        if start in seen:
            continue
        queue = [start]
        seen.add(start)
        component = []
        cursor = 0
        while cursor < len(queue):
            node = queue[cursor]
            cursor += 1
            component.append(node)
            for neighbor in adjacency[node]:
                if neighbor not in seen:
                    seen.add(neighbor)
                    queue.append(neighbor)
        components.append(sorted(component))
    return sorted(components, key=lambda group: group[0])


def normalized_laplacian(connectome: HCPConnectome) -> NormalizedLaplacian:
    """L = I - D^(-1/2) W D^(-1/2) for the validated symmetric graph."""
    if len(connectome.degrees) != connectome.node_count or any(value <= 0 for value in connectome.degrees):
        raise HCPConnectomeError("Connectome degrees are invalid")
    return NormalizedLaplacian(connectome)


def normalized_laplacian_dense(connectome: HCPConnectome) -> list[list[float]]:
    return normalized_laplacian(connectome).dense()


def delay_records(
    connectome: HCPConnectome,
    *,
    axon_velocity_m_per_s: float = AXONAL_VELOCITY_M_PER_S,
    long_range_threshold_mm: float = LONG_RANGE_THRESHOLD_MM,
    minimum_long_range_delay_ms: float = LONG_RANGE_DELAY_MIN_MS,
    maximum_long_range_delay_ms: float = LONG_RANGE_DELAY_MAX_MS,
) -> list[DelayRecord]:
    """Convert millimetre tractography length to physical conduction delay in ms.

    Because 1 mm / (1 m/s) numerically equals 1 ms, tau_ms = distance_mm / v_m_per_s.
    The source classifies >90 mm connections as long-range and specifies 2..18 ms.
    The gamma-local 2 ms delay is a separate oscillator-pool constant.
    """
    velocity = _positive(axon_velocity_m_per_s, "axon_velocity_m_per_s")
    threshold = _positive(long_range_threshold_mm, "long_range_threshold_mm")
    lower = _positive(minimum_long_range_delay_ms, "minimum_long_range_delay_ms")
    upper = _positive(maximum_long_range_delay_ms, "maximum_long_range_delay_ms")
    if lower > upper:
        raise HCPConnectomeError("Long-range delay interval is inverted")
    records = []
    for edge in connectome.edges:
        delay = edge.distance_mm / velocity
        kind = "long_range" if edge.distance_mm > threshold else "non_long_range"
        if kind == "long_range" and not lower <= delay <= upper:
            raise HCPConnectomeError(
                f"Long-range edge {edge.source}-{edge.target} has {delay:.6f} ms; expected {lower}..{upper} ms"
            )
        records.append(DelayRecord(
            edge.source, edge.target, edge.weight, edge.distance_mm, delay, kind
        ))
    return records


def connectome_report(connectome: HCPConnectome) -> dict[str, Any]:
    delays = delay_records(connectome)
    components = connected_components(connectome)
    degrees = connectome.degrees
    long_range = [record for record in delays if record.delay_class == "long_range"]
    return {
        "schema": CONNECTOME_SCHEMA,
        "status": "CONNECTOME_PREFLIGHT_PASS",
        "atlas": {
            "id": connectome.provenance.atlas_id,
            "version": connectome.provenance.atlas_version,
            "atlas_core_sha256": connectome.provenance.atlas_core_sha256,
            "atlas_core_hash_verified": False,
            "nodes": connectome.node_count,
            "standard_hcp_mmp1_cortical_nodes": HCP_MMP1_CORTICAL_NODES,
            "cortical_nodes_in_connectome": connectome.cortical_node_count,
            "cortical_extension_nodes": max(
                0, connectome.cortical_node_count - HCP_MMP1_CORTICAL_NODES
            ),
            "subcortical_nodes": connectome.subcortical_node_count,
            "profile": (
                "HCP-MMP1.0-360"
                if connectome.cortical_node_count == HCP_MMP1_CORTICAL_NODES
                else "HCP-MMP1.0-360+CUSTOM-CORTICAL-EXTENSION"
                if connectome.cortical_node_count > HCP_MMP1_CORTICAL_NODES
                else "FIXTURE_SUBSET_NOT_PRODUCTION_ATLAS"
            ),
            "pdf_declared_cortical_nodes": SUPER_BRAIN_PDF_CORTICAL_NODES,
            "pdf_cortical_count_reconciliation": (
                "STANDARD_360_CORE; PDF_407_REQUIRES_47_CUSTOM_CORTICAL_NODES"
                if connectome.cortical_node_count == HCP_MMP1_CORTICAL_NODES
                else "CUSTOM_47_CORTICAL_EXTENSION_PRESENT"
                if connectome.cortical_node_count == SUPER_BRAIN_PDF_CORTICAL_NODES
                else "CUSTOM_CORTICAL_EXTENSION_COUNT_DIFFERS_FROM_PDF"
                if connectome.cortical_node_count > HCP_MMP1_CORTICAL_NODES
                else "FIXTURE_SUBSET_NOT_PRODUCTION_ATLAS"
            ),
            "internal_node_id_layout": {
                "zero_based": True,
                "standard_hcp_mmp1": (
                    [0, HCP_MMP1_CORTICAL_NODES - 1]
                    if connectome.cortical_node_count >= HCP_MMP1_CORTICAL_NODES
                    else None
                ),
                "custom_cortical_extension": (
                    [HCP_MMP1_CORTICAL_NODES, SUPER_BRAIN_PDF_CORTICAL_NODES - 1]
                    if connectome.cortical_node_count == SUPER_BRAIN_PDF_CORTICAL_NODES
                    else None
                ),
                "subcortical_extension": (
                    [connectome.cortical_node_count, connectome.node_count - 1]
                    if connectome.cortical_node_count >= HCP_MMP1_CORTICAL_NODES
                    else None
                ),
                "fixture_node_layout": (
                    None if connectome.cortical_node_count >= HCP_MMP1_CORTICAL_NODES
                    else "FIXTURE_SUBSET_NOT_PRODUCTION_ATLAS"
                ),
                "roi_tensor_index_uses_node_id": True,
            },
        },
        "topology": {
            "undirected_edges": len(connectome.edges),
            "connected_components": len(components),
            "component_sizes": [len(component) for component in components],
            "isolated_nodes": 0,
            "degree_min": min(degrees),
            "degree_max": max(degrees),
            "degree_mean": sum(degrees) / len(degrees),
        },
        "delays": {
            "axon_velocity_m_per_s": AXONAL_VELOCITY_M_PER_S,
            "long_range_threshold_mm_exclusive": LONG_RANGE_THRESHOLD_MM,
            "long_range_edges": len(long_range),
            "long_range_delay_min_ms": min((item.delay_ms for item in long_range), default=None),
            "long_range_delay_max_ms": max((item.delay_ms for item in long_range), default=None),
            "gamma_local_delay_ms": GAMMA_LOCAL_DELAY_MS,
        },
        "provenance": {
            "tractography_pipeline": connectome.provenance.tractography_pipeline,
            "coordinate_space": connectome.provenance.coordinate_space,
            "atlas_core_sha256": connectome.provenance.atlas_core_sha256,
            "atlas_core_hash_verified": False,
            "source_artifact_sha256": connectome.provenance.source_artifact_sha256,
            "cortical_extension": connectome.provenance.cortical_extension,
            "cortical_extension_sha256": connectome.provenance.cortical_extension_sha256,
            "cortical_extension_hash_verified": False,
            "subcortical_extension_sha256": connectome.provenance.subcortical_extension_sha256,
            "subcortical_extension_hash_verified": False,
            "payload_sha256": connectome.payload_sha256,
            "source_artifact_hash_verified": False,
        },
        "spectral_basis": {
            "operator": "L = I - D^(-1/2) W D^(-1/2)",
            "target_harmonics": HCP_HARMONICS,
            "basis_orthonormality_required": True,
            "basis_status": "NOT_PROVIDED",
        },
    }


def _jacobi_symmetric_eigenpairs(
    matrix: Sequence[Sequence[float]],
    *,
    eigenpair_count: int,
    tolerance: float = 1e-12,
    max_sweeps: int = 128,
) -> tuple[list[float], list[list[float]]]:
    """Cyclic Jacobi eigensolver for small deterministic reference fixtures."""
    rows = _numeric_matrix(matrix, "jacobi matrix")
    size = len(rows)
    if any(len(row) != size for row in rows):
        raise HCPConnectomeError("Jacobi eigensolver requires a square matrix")
    if size > MAX_REFERENCE_EIGENSOLVER_NODES:
        raise HCPConnectomeError(
            f"Reference Jacobi solver is limited to {MAX_REFERENCE_EIGENSOLVER_NODES} nodes"
        )
    if type(eigenpair_count) is not int or not 1 <= eigenpair_count <= size:
        raise HCPConnectomeError("eigenpair_count is outside matrix dimension")
    tol = _positive(tolerance, "Jacobi tolerance")
    if type(max_sweeps) is not int or not 1 <= max_sweeps <= 4096:
        raise HCPConnectomeError("max_sweeps must be an integer in 1..4096")
    for row in range(size):
        for column in range(row + 1, size):
            if abs(rows[row][column] - rows[column][row]) > tol:
                raise HCPConnectomeError("Jacobi matrix must be symmetric")

    a = [list(row) for row in rows]
    vectors = [[1.0 if row == column else 0.0 for column in range(size)]
               for row in range(size)]
    converged = False
    for _sweep in range(max_sweeps):
        maximum_off_diagonal = max(
            abs(a[row][column])
            for row in range(size)
            for column in range(row + 1, size)
        ) if size > 1 else 0.0
        if maximum_off_diagonal <= tol:
            converged = True
            break
        for p in range(size - 1):
            for q in range(p + 1, size):
                apq = a[p][q]
                if abs(apq) <= tol:
                    continue
                tau = (a[q][q] - a[p][p]) / (2.0 * apq)
                if tau == 0.0:
                    tangent = 1.0
                else:
                    tangent = math.copysign(
                        1.0 / (abs(tau) + math.sqrt(1.0 + tau * tau)), tau
                    )
                cosine = 1.0 / math.sqrt(1.0 + tangent * tangent)
                sine = tangent * cosine
                app, aqq = a[p][p], a[q][q]
                a[p][p] = app - tangent * apq
                a[q][q] = aqq + tangent * apq
                a[p][q] = 0.0
                a[q][p] = 0.0
                for index in range(size):
                    if index != p and index != q:
                        aip, aiq = a[index][p], a[index][q]
                        new_ip = cosine * aip - sine * aiq
                        new_iq = sine * aip + cosine * aiq
                        a[index][p] = a[p][index] = new_ip
                        a[index][q] = a[q][index] = new_iq
                    vip, viq = vectors[index][p], vectors[index][q]
                    vectors[index][p] = cosine * vip - sine * viq
                    vectors[index][q] = sine * vip + cosine * viq
    if not converged:
        maximum_off_diagonal = max(
            abs(a[row][column])
            for row in range(size)
            for column in range(row + 1, size)
        ) if size > 1 else 0.0
        if maximum_off_diagonal > tol * 10.0:
            raise HCPConnectomeError("Jacobi eigensolver did not converge within sweep budget")

    order = sorted(range(size), key=lambda index: (a[index][index], index))[:eigenpair_count]
    eigenvalues = [a[index][index] for index in order]
    eigenvectors = [[vectors[row][index] for index in order] for row in range(size)]
    return eigenvalues, eigenvectors


def _basis_sha256(eigenvalues: Sequence[float], eigenvectors: Sequence[Sequence[float]]) -> str:
    digest = hashlib.sha256()
    for value in eigenvalues:
        digest.update((format(_finite(value, "eigenvalue"), ".17g") + "\n").encode("ascii"))
    for row in eigenvectors:
        for value in row:
            digest.update((format(_finite(value, "eigenvector"), ".17g") + "\n").encode("ascii"))
    return digest.hexdigest()


def validate_harmonic_basis(
    laplacian: NormalizedLaplacian,
    eigenvalues: Sequence[float],
    eigenvectors: Sequence[Sequence[float]],
    *,
    expected_harmonics: int = HCP_HARMONICS,
    orthogonality_tolerance: float = 1e-6,
    residual_tolerance: float = 1e-6,
) -> dict[str, Any]:
    """Verify UᵀU=I and L U = U Λ for caller-generated graph harmonics."""
    if type(expected_harmonics) is not int or not 1 <= expected_harmonics <= laplacian.node_count:
        raise HCPConnectomeError("expected_harmonics is outside graph dimension")
    values = _numeric_vector(eigenvalues, "eigenvalues", expected_harmonics)
    vectors = _numeric_matrix(
        eigenvectors, "eigenvectors",
        rows=laplacian.node_count, columns=expected_harmonics,
    )
    ortho_tol = _positive(orthogonality_tolerance, "orthogonality_tolerance")
    residual_tol = _positive(residual_tolerance, "residual_tolerance")
    for index, value in enumerate(values):
        if value < -residual_tol or value > 2.0 + residual_tol:
            raise HCPConnectomeError(f"Normalized Laplacian eigenvalue {index} is outside [0,2]")
        if index and value + residual_tol < values[index - 1]:
            raise HCPConnectomeError("Harmonic eigenvalues must be sorted ascending")

    max_orthogonality_error = 0.0
    for left in range(expected_harmonics):
        for right in range(left, expected_harmonics):
            dot = sum(row[left] * row[right] for row in vectors)
            target = 1.0 if left == right else 0.0
            error = abs(dot - target)
            max_orthogonality_error = max(max_orthogonality_error, error)
    if max_orthogonality_error > ortho_tol:
        raise HCPConnectomeError(
            f"Harmonic vectors are not orthonormal; max error={max_orthogonality_error:.3e}"
        )

    maximum_residual = 0.0
    for column, eigenvalue in enumerate(values):
        vector = [row[column] for row in vectors]
        applied = laplacian.matvec(vector)
        residual = math.sqrt(sum(
            (applied[index] - eigenvalue * vector[index]) ** 2
            for index in range(laplacian.node_count)
        ))
        maximum_residual = max(maximum_residual, residual)
    if maximum_residual > residual_tol:
        raise HCPConnectomeError(
            f"Harmonic eigenpair residual exceeds tolerance; max={maximum_residual:.3e}"
        )
    return {
        "valid": True,
        "node_count": laplacian.node_count,
        "harmonic_count": expected_harmonics,
        "eigenvalue_min": min(values),
        "eigenvalue_max": max(values),
        "max_orthogonality_error": max_orthogonality_error,
        "max_eigenpair_residual_l2": maximum_residual,
        "basis_sha256": _basis_sha256(values, vectors),
    }


def build_hcp_harmonics(
    connectome: HCPConnectome,
    *,
    harmonic_count: int = HCP_HARMONICS,
    solver: Callable[[NormalizedLaplacian, int], tuple[Sequence[float], Sequence[Sequence[float]]]] | None = None,
    solver_id: str | None = None,
    solver_artifact_sha256: str | None = None,
) -> HarmonicBasis:
    """Build/validate graph harmonics. Large graph eigensolvers are injected explicitly."""
    laplacian = normalized_laplacian(connectome)
    if type(harmonic_count) is not int or not 1 <= harmonic_count <= connectome.node_count:
        raise HCPConnectomeError("harmonic_count is outside graph dimension")
    if solver is None:
        if connectome.node_count > MAX_REFERENCE_EIGENSOLVER_NODES:
            raise HCPConnectomeError(
                "454-node HCP graph requires a pinned symmetric eigensolver through the solver port"
            )
        values, vectors = _jacobi_symmetric_eigenpairs(
            laplacian.dense(), eigenpair_count=harmonic_count
        )
        chosen_solver_id = "stdlib-cyclic-jacobi-reference"
    else:
        if not isinstance(solver_id, str) or not solver_id.strip():
            raise HCPConnectomeError("Injected spectral solver must have a stable solver_id")
        if solver_artifact_sha256 is None:
            raise HCPConnectomeError("Injected spectral solver must provide a pinned artifact SHA-256")
        pinned_solver_sha = _sha256(solver_artifact_sha256, "solver_artifact_sha256")
        values, vectors = solver(laplacian, harmonic_count)
        chosen_solver_id = solver_id.strip()
    validation = validate_harmonic_basis(
        laplacian, values, vectors, expected_harmonics=harmonic_count
    )
    canonical_values = tuple(_finite(value, "eigenvalue") for value in values)
    canonical_vectors = tuple(
        tuple(_finite(value, "eigenvector") for value in row) for row in vectors
    )
    return HarmonicBasis(
        eigenvalues=canonical_values,
        eigenvectors=canonical_vectors,
        solver_id=chosen_solver_id,
        basis_sha256=validation["basis_sha256"],
        solver_artifact_sha256=(
            pinned_solver_sha if solver is not None else None
        ),
    )


def _legendre_p1_to_p4(cosine: float) -> tuple[float, float, float, float]:
    value = max(-1.0, min(1.0, _finite(cosine, "spherical cosine")))
    square = value * value
    cube = square * value
    fourth = square * square
    return (
        value,
        (3.0 * square - 1.0) / 2.0,
        (5.0 * cube - 3.0 * value) / 2.0,
        (35.0 * fourth - 30.0 * square + 3.0) / 8.0,
    )


def zero_dint_spatial_coefficients(
    *,
    heads: int = DINT_HEADS,
    harmonics: int = HCP_HARMONICS,
) -> list[list[float]]:
    """Create zero-initialized Server-v1 spatial coefficients for the DINT adapter."""
    if type(heads) is not int or not 1 <= heads <= 256:
        raise HCPConnectomeError("heads must be in 1..256")
    if type(harmonics) is not int or not 1 <= harmonics <= HCP_NODE_COUNT:
        raise HCPConnectomeError("harmonics is outside the atlas dimension")
    return [[0.0] * (harmonics + LEGENDRE_LMAX) for _ in range(heads)]


def build_dint_spatial_bias(
    connectome: HCPConnectome,
    harmonic_basis: HarmonicBasis,
    roi_ids: Sequence[int],
    head_coefficients: Sequence[Sequence[float]],
    *,
    heads: int = DINT_HEADS,
    harmonics: int = HCP_HARMONICS,
) -> dict[str, Any]:
    """Compose [heads, sequence, sequence] HCP+Legendre bias for DINT.

    Explicit Server-v1 packing (the PDF specifies shape (64,260) but not its packing):
      coefficients[0:256] = weighted HCP graph-harmonic pair products U[i,m]U[j,m]
      coefficients[256:260] = spherical Legendre P1..P4 of the MNI-coordinate cosine.

    P0 is omitted because a per-query constant added to every key cancels in softmax.
    The generated bias is returned separately; the caller explicitly chooses whether
    to pass it as DINT signal_bias, differential_bias, or another documented path.
    """
    if harmonic_basis.node_count != connectome.node_count:
        raise HCPConnectomeError("Harmonic basis node count does not match connectome")
    if harmonic_basis.harmonic_count != harmonics:
        raise HCPConnectomeError("Harmonic basis width does not match configured harmonics")
    if connectome.node_count > MAX_REFERENCE_EIGENSOLVER_NODES:
        if not isinstance(harmonic_basis.solver_id, str) or not harmonic_basis.solver_id.strip():
            raise HCPConnectomeError("Production harmonic basis requires a stable solver_id")
        if harmonic_basis.solver_artifact_sha256 is None:
            raise HCPConnectomeError("Production harmonic basis requires solver artifact SHA-256")
        _sha256(harmonic_basis.solver_artifact_sha256, "solver_artifact_sha256")
    basis_validation = validate_harmonic_basis(
        normalized_laplacian(connectome),
        harmonic_basis.eigenvalues,
        harmonic_basis.eigenvectors,
        expected_harmonics=harmonics,
    )
    if basis_validation["basis_sha256"] != harmonic_basis.basis_sha256:
        raise HCPConnectomeError("Harmonic basis digest does not match validated eigenvectors")
    if type(heads) is not int or heads <= 0:
        raise HCPConnectomeError("heads must be positive")
    ids = []
    if isinstance(roi_ids, (str, bytes)) or not isinstance(roi_ids, Sequence) or not roi_ids:
        raise HCPConnectomeError("roi_ids must be a non-empty token sequence")
    for value in roi_ids:
        if type(value) is not int or not 0 <= value < connectome.node_count:
            raise HCPConnectomeError("roi_ids contain an invalid atlas node")
        ids.append(value)
    coefficients = _numeric_matrix(
        head_coefficients, "head_coefficients",
        rows=heads, columns=harmonics + LEGENDRE_LMAX,
    )
    coordinates = [connectome.nodes[node_id].mni_mm for node_id in ids]
    unit_coordinates = []
    for coordinate in coordinates:
        norm = math.hypot(*coordinate)
        if norm <= 1e-9:
            raise HCPConnectomeError("MNI coordinates cannot be normalized")
        unit_coordinates.append(tuple(value / norm for value in coordinate))
    sequence = len(ids)
    basis = harmonic_basis.eigenvectors
    bias = [[[0.0] * sequence for _ in range(sequence)] for _ in range(heads)]
    hcp_kernel = [[0.0] * sequence for _ in range(sequence)]
    legendre_features = [[[0.0] * LEGENDRE_LMAX for _ in range(sequence)]
                         for _ in range(sequence)]
    for left in range(sequence):
        left_roi = ids[left]
        left_coordinate = unit_coordinates[left]
        for right in range(sequence):
            right_roi = ids[right]
            right_coordinate = unit_coordinates[right]
            cosine = sum(a * b for a, b in zip(left_coordinate, right_coordinate))
            legendre = _legendre_p1_to_p4(cosine)
            legendre_features[left][right] = list(legendre)
            hcp_product = [
                basis[left_roi][index] * basis[right_roi][index]
                for index in range(harmonics)
            ]
            hcp_kernel[left][right] = sum(hcp_product)
            for head in range(heads):
                hcp_component = sum(
                    coefficients[head][index] * hcp_product[index]
                    for index in range(harmonics)
                )
                legendre_component = sum(
                    coefficients[head][harmonics + index] * legendre[index]
                    for index in range(LEGENDRE_LMAX)
                )
                total = hcp_component + legendre_component
                if not math.isfinite(total):
                    raise HCPConnectomeError("DINT spatial bias became nonfinite")
                bias[head][left][right] = total
    return {
        "schema": SPATIAL_BIAS_SCHEMA,
        "layout": SPATIAL_BIAS_LAYOUT,
        "coefficient_layout": {
            "hcp_harmonics": [0, harmonics],
            "legendre_degrees": [1, LEGENDRE_LMAX],
            "feature_count": harmonics + LEGENDRE_LMAX,
            "p0_omitted_because": "P0_OMITTED_QUERY_ROW_CONSTANT_CANCELED_BY_SOFTMAX",
            "source_pdf_shape": [DINT_HEADS, DINT_BIAS_FEATURES],
            "source_mapping_status": "SERVER_V1_CONVENTION_PDF_DOES_NOT_DEFINE_260_COEFFICIENT_PACKING",
        },
        "heads": heads,
        "sequence_length": sequence,
        "bias": bias,
        "hcp_kernel": hcp_kernel,
        "legendre_features_p1_to_p4": legendre_features,
        "symmetry": "symmetric_before_dint_causal_mask",
        "connectome_payload_sha256": connectome.payload_sha256,
        "harmonic_basis_sha256": harmonic_basis.basis_sha256,
        "harmonic_solver_id": harmonic_basis.solver_id,
        "solver_artifact_sha256": harmonic_basis.solver_artifact_sha256,
        "solver_artifact_hash_verified": False,
        "scope": "SPATIAL_PRIOR_ADAPTER_ONLY_NOT_TRAINED_OR_BIOLOGICALLY_CALIBRATED",
    }


class DelayHistoryBuffer:
    """Bounded, timestamped complex-state history with linear interpolation."""

    def __init__(
        self,
        node_count: int,
        *,
        maximum_delay_ms: float = LONG_RANGE_DELAY_MAX_MS,
        maximum_frames: int = 4096,
    ) -> None:
        if type(node_count) is not int or not 1 <= node_count <= HCP_NODE_COUNT:
            raise HCPConnectomeError(f"node_count must be within 1..{HCP_NODE_COUNT}")
        if type(maximum_frames) is not int or not 2 <= maximum_frames <= 4096:
            raise HCPConnectomeError("maximum_frames must be within 2..4096")
        delay_limit = _positive(maximum_delay_ms, "maximum_delay_ms")
        if delay_limit > LONG_RANGE_DELAY_MAX_MS:
            raise HCPConnectomeError(
                f"maximum_delay_ms cannot exceed the physical contract {LONG_RANGE_DELAY_MAX_MS}"
            )
        self.node_count = node_count
        self.maximum_delay_ms = delay_limit
        self.maximum_frames = maximum_frames
        self._timestamps: list[float] = []
        self._states: list[tuple[complex, ...]] = []

    @property
    def frame_count(self) -> int:
        return len(self._timestamps)

    def append(self, timestamp_ms: float, states: Sequence[complex | float]) -> None:
        timestamp = _finite(timestamp_ms, "timestamp_ms")
        if self._timestamps and timestamp <= self._timestamps[-1]:
            raise HCPConnectomeError("Delay-history timestamps must be strictly increasing")
        if isinstance(states, (str, bytes)) or not isinstance(states, Sequence):
            raise HCPConnectomeError("states must be a numeric node vector")
        if len(states) != self.node_count:
            raise HCPConnectomeError("state vector size does not match node_count")
        frame = []
        for value in states:
            if type(value) not in (int, float, complex):
                raise HCPConnectomeError("oscillator states must be finite real/complex scalars")
            current = complex(value)
            if not math.isfinite(current.real) or not math.isfinite(current.imag):
                raise HCPConnectomeError("oscillator state contains a nonfinite value")
            frame.append(current)
        self._timestamps.append(timestamp)
        self._states.append(tuple(frame))
        if len(self._timestamps) > self.maximum_frames:
            remove_count = len(self._timestamps) - self.maximum_frames
            del self._timestamps[:remove_count]
            del self._states[:remove_count]
        cutoff = timestamp - self.maximum_delay_ms
        while len(self._timestamps) > 2 and self._timestamps[1] < cutoff:
            del self._timestamps[0]
            del self._states[0]

    def read_node(self, node_id: int, *, at_timestamp_ms: float, delay_ms: float) -> complex:
        if type(node_id) is not int or not 0 <= node_id < self.node_count:
            raise HCPConnectomeError("node_id is outside delay-history vector")
        query_time = _finite(at_timestamp_ms, "at_timestamp_ms")
        delay = _finite(delay_ms, "delay_ms")
        if delay < 0.0 or delay > self.maximum_delay_ms:
            raise HCPConnectomeError("Requested delay is outside retained physical history")
        if len(self._timestamps) < 2:
            raise HCPConnectomeError("At least two history frames are required for interpolation")
        target = query_time - delay
        if target < self._timestamps[0] - 1e-9:
            raise HCPConnectomeError("Delay-history underflow: requested sample has been evicted")
        if target > self._timestamps[-1] + 1e-9:
            raise HCPConnectomeError("Delay-history overflow: requested sample is in the future")
        index = bisect_left(self._timestamps, target)
        if index < len(self._timestamps) and abs(self._timestamps[index] - target) <= 1e-9:
            return self._states[index][node_id]
        if index == 0 or index >= len(self._timestamps):
            raise HCPConnectomeError("Cannot bracket requested delayed timestamp")
        left_time, right_time = self._timestamps[index - 1], self._timestamps[index]
        fraction = (target - left_time) / (right_time - left_time)
        left_value = self._states[index - 1][node_id]
        right_value = self._states[index][node_id]
        return left_value + fraction * (right_value - left_value)

    def read_edge(
        self,
        source: int,
        target: int,
        *,
        at_timestamp_ms: float,
        delay_ms: float,
    ) -> complex:
        if type(target) is not int or not 0 <= target < self.node_count:
            raise HCPConnectomeError("target node id is outside delay-history vector")
        return self.read_node(
            source, at_timestamp_ms=at_timestamp_ms, delay_ms=delay_ms
        )

    def snapshot(self) -> dict[str, Any]:
        return {
            "node_count": self.node_count,
            "frame_count": self.frame_count,
            "maximum_frames": self.maximum_frames,
            "maximum_delay_ms": self.maximum_delay_ms,
            "oldest_timestamp_ms": self._timestamps[0] if self._timestamps else None,
            "newest_timestamp_ms": self._timestamps[-1] if self._timestamps else None,
            "interpolation": "LINEAR_COMPLEX_STATE",
            "status": "LOCAL_DETERMINISTIC_DELAY_HISTORY",
        }
