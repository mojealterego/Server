import hashlib
import math
import unittest

from atlas.hcp_connectome import (
    AXONAL_VELOCITY_M_PER_S,
    DINT_BIAS_FEATURES,
    DINT_HEADS,
    GAMMA_LOCAL_DELAY_MS,
    HCPConnectomeError,
    HCP_HARMONICS,
    HarmonicBasis,
    HCP_NODE_COUNT,
    LONG_RANGE_DELAY_MAX_MS,
    LONG_RANGE_DELAY_MIN_MS,
    DelayHistoryBuffer,
    build_dint_spatial_bias,
    build_hcp_harmonics,
    connected_components,
    connectome_report,
    delay_records,
    load_hcp_connectome_document,
    normalized_laplacian,
    normalized_laplacian_dense,
    validate_harmonic_basis,
    zero_dint_spatial_coefficients,
)


def make_document(
    *,
    node_count=4,
    cortical_count=2,
    edges=None,
    node_kinds=None,
):
    if node_kinds is None:
        node_kinds = ["cortical"] * cortical_count + [
            "subcortical"
        ] * (node_count - cortical_count)
    coordinates = [
        [10.0, 0.0, 0.0],
        [10.0, 10.0, 0.0],
        [0.0, 0.0, 10.0],
        [-10.0, 0.0, 0.0],
    ]
    nodes = [
        {
            "id": index,
            "label": f"ROI-{index:03d}",
            "kind": node_kinds[index],
            "source_group": (
                "HCP-MMP1.0" if index < min(cortical_count, 360)
                else "custom_cortical_extension" if index < cortical_count
                else "subcortical_extension"
            ),
            "mni_mm": coordinates[index % len(coordinates)],
        }
        for index in range(node_count)
    ]
    if edges is None:
        edges = [
            {"source": 0, "target": 1, "weight": 1.0, "distance_mm": 100.0},
            {"source": 1, "target": 2, "weight": 2.0, "distance_mm": 50.0},
            {"source": 2, "target": 3, "weight": 1.5, "distance_mm": 120.0},
        ]
    return {
        "schema": "omega.hcp_connectome.v1",
        "provenance": {
            "atlas_id": "HCP-MMP1.0",
            "atlas_version": "1.0",
            "atlas_core_sha256": hashlib.sha256(b"HCP-MMP1.0-core-fixture").hexdigest(),
            "cortical_extension": "Super-Brain-custom-cortical-extension-fixture",
            "cortical_extension_sha256": hashlib.sha256(b"cortical-extension-fixture").hexdigest(),
            "subcortical_extension": "HCP-subcortical-47-v1",
            "subcortical_extension_sha256": hashlib.sha256(b"subcortical-extension-fixture").hexdigest(),
            "tractography_pipeline": "local-probabilistic-tractography-v1",
            "coordinate_space": "MNI152NLin6Asym",
            "source_artifact_sha256": hashlib.sha256(b"local-fixture").hexdigest(),
        },
        "nodes": nodes,
        "edges": edges,
    }


def load_fixture():
    return load_hcp_connectome_document(
        make_document(), expected_cortical_nodes=2, expected_subcortical_nodes=2
    )


class HCPConnectomeIngestionTests(unittest.TestCase):
    def test_loads_valid_undirected_connectome_and_computes_content_hash(self):
        connectome = load_fixture()
        self.assertEqual(connectome.node_count, 4)
        self.assertEqual(connectome.cortical_node_count, 2)
        self.assertEqual(connectome.subcortical_node_count, 2)
        self.assertEqual(len(connectome.edges), 3)
        self.assertEqual(len(connectome.payload_sha256), 64)
        self.assertEqual(connectome.degrees, (1.0, 3.0, 3.5, 1.5))

    def test_connectome_report_contains_atlas_topology_delay_and_provenance(self):
        report = connectome_report(load_fixture())
        self.assertEqual(report["status"], "CONNECTOME_PREFLIGHT_PASS")
        self.assertEqual(report["atlas"]["nodes"], 4)
        self.assertEqual(report["topology"]["connected_components"], 1)
        self.assertEqual(report["delays"]["long_range_edges"], 2)
        self.assertEqual(report["delays"]["gamma_local_delay_ms"], GAMMA_LOCAL_DELAY_MS)
        self.assertFalse(report["provenance"]["source_artifact_hash_verified"])

    def test_standard_hcp_mmp1_core_is_360_cortical_plus_47_subcortical(self):
        node_count = 360 + 47
        node_kinds = ["cortical"] * 360 + ["subcortical"] * 47
        edges = [
            {"source": index, "target": index + 1,
             "weight": 1.0, "distance_mm": 10.0}
            for index in range(node_count - 1)
        ]
        document = make_document(
            node_count=node_count,
            cortical_count=360,
            node_kinds=node_kinds,
            edges=edges,
        )
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=360, expected_subcortical_nodes=47
            )
        document["provenance"].pop("cortical_extension")
        document["provenance"].pop("cortical_extension_sha256")
        missing_core_pin = dict(document)
        missing_core_pin["provenance"] = dict(document["provenance"])
        missing_core_pin["provenance"].pop("atlas_core_sha256")
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                missing_core_pin, expected_cortical_nodes=360, expected_subcortical_nodes=47
            )
        connectome = load_hcp_connectome_document(
            document, expected_cortical_nodes=360, expected_subcortical_nodes=47
        )
        self.assertEqual(connectome.node_count, 407)
        self.assertEqual(connectome.cortical_node_count, 360)
        self.assertEqual(connectome.subcortical_node_count, 47)
        self.assertEqual(connectome.nodes[0].source_group, "HCP-MMP1.0")
        self.assertEqual(connectome.nodes[360].source_group, "subcortical_extension")
        report = connectome_report(connectome)
        self.assertEqual(report["atlas"]["profile"], "HCP-MMP1.0-360")
        self.assertEqual(
            report["atlas"]["atlas_core_sha256"],
            document["provenance"]["atlas_core_sha256"],
        )
        self.assertFalse(report["atlas"]["atlas_core_hash_verified"])
        self.assertEqual(
            report["atlas"]["internal_node_id_layout"]["standard_hcp_mmp1"], [0, 359]
        )
        self.assertIsNone(
            report["atlas"]["internal_node_id_layout"]["custom_cortical_extension"]
        )
        self.assertEqual(
            report["atlas"]["internal_node_id_layout"]["subcortical_extension"], [360, 406]
        )
        self.assertEqual(
            report["atlas"]["pdf_cortical_count_reconciliation"],
            "STANDARD_360_CORE; PDF_407_REQUIRES_47_CUSTOM_CORTICAL_NODES",
        )
        self.assertEqual(report["provenance"]["cortical_extension_hash_verified"], False)

    def test_pdf_407_cortical_profile_requires_custom_extension_and_sha256(self):
        node_count = 407 + 47
        node_kinds = ["cortical"] * 407 + ["subcortical"] * 47
        edges = [
            {"source": index, "target": index + 1,
             "weight": 1.0, "distance_mm": 10.0}
            for index in range(node_count - 1)
        ]
        document = make_document(
            node_count=node_count,
            cortical_count=407,
            node_kinds=node_kinds,
            edges=edges,
        )
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=406, expected_subcortical_nodes=47
            )
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=407, expected_subcortical_nodes=46
            )
        document["provenance"].pop("cortical_extension")
        document["provenance"].pop("cortical_extension_sha256")
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(document)

        document["provenance"]["cortical_extension_sha256"] = hashlib.sha256(
            b"Super-Brain-Cortex-47-v1"
        ).hexdigest()
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(document)
        document["provenance"]["cortical_extension"] = "Super-Brain-Cortex-47-v1"
        document["provenance"]["cortical_extension_sha256"] = hashlib.sha256(
            b"Super-Brain-Cortex-47-v1"
        ).hexdigest()
        connectome = load_hcp_connectome_document(document)
        self.assertEqual(connectome.node_count, 454)
        self.assertEqual(connectome.cortical_node_count, 407)
        self.assertEqual(connectome.nodes[359].source_group, "HCP-MMP1.0")
        self.assertEqual(connectome.nodes[360].source_group, "custom_cortical_extension")
        self.assertEqual(connectome.nodes[406].source_group, "custom_cortical_extension")
        self.assertEqual(connectome.nodes[407].source_group, "subcortical_extension")
        self.assertEqual(connectome.provenance.cortical_extension, "Super-Brain-Cortex-47-v1")
        report = connectome_report(connectome)
        self.assertEqual(report["atlas"]["cortical_extension_nodes"], 47)
        self.assertEqual(report["atlas"]["profile"], "HCP-MMP1.0-360+CUSTOM-CORTICAL-EXTENSION")
        self.assertEqual(
            report["atlas"]["internal_node_id_layout"]["custom_cortical_extension"], [360, 406]
        )
        self.assertEqual(
            report["atlas"]["internal_node_id_layout"]["subcortical_extension"], [407, 453]
        )
        self.assertEqual(
            report["atlas"]["pdf_cortical_count_reconciliation"],
            "CUSTOM_47_CORTICAL_EXTENSION_PRESENT",
        )
        self.assertEqual(
            report["provenance"]["cortical_extension_sha256"],
            document["provenance"]["cortical_extension_sha256"],
        )
        self.assertFalse(report["provenance"]["cortical_extension_hash_verified"])
        self.assertFalse(report["provenance"]["subcortical_extension_hash_verified"])
        self.assertEqual(
            report["provenance"]["subcortical_extension_sha256"],
            document["provenance"]["subcortical_extension_sha256"],
        )

    def test_payload_sha256_is_verified_when_declared(self):
        document = make_document()
        connectome = load_hcp_connectome_document(
            document, expected_cortical_nodes=2, expected_subcortical_nodes=2
        )
        document["payload_sha256"] = connectome.payload_sha256
        accepted = load_hcp_connectome_document(
            document, expected_cortical_nodes=2, expected_subcortical_nodes=2
        )
        self.assertEqual(accepted.payload_sha256, connectome.payload_sha256)
        document["payload_sha256"] = "0" * 64
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=2, expected_subcortical_nodes=2
            )

    def test_rejects_wrong_schema_and_wrong_atlas_identity(self):
        document = make_document()
        document["schema"] = "omega.other.v1"
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=2, expected_subcortical_nodes=2
            )
        document = make_document()
        document["provenance"]["atlas_id"] = "unknown-atlas"
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=2, expected_subcortical_nodes=2
            )

    def test_rejects_missing_or_malformed_provenance_digest(self):
        document = make_document()
        del document["provenance"]["source_artifact_sha256"]
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=2, expected_subcortical_nodes=2
            )
        document = make_document()
        document["provenance"]["source_artifact_sha256"] = "not-a-digest"
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=2, expected_subcortical_nodes=2
            )

        production = make_document(
            node_count=454,
            cortical_count=407,
            node_kinds=["cortical"] * 407 + ["subcortical"] * 47,
            edges=[
                {"source": index, "target": index + 1,
                 "weight": 1.0, "distance_mm": 10.0}
                for index in range(453)
            ],
        )
        del production["provenance"]["subcortical_extension_sha256"]
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(production)
        production["provenance"]["subcortical_extension_sha256"] = "invalid"
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(production)

    def test_rejects_non_mni_coordinate_space(self):
        document = make_document()
        document["provenance"]["coordinate_space"] = "voxel-index"
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=2, expected_subcortical_nodes=2
            )

    def test_rejects_node_count_larger_than_hcp_atlas_bound(self):
        node_count = HCP_NODE_COUNT + 1
        kinds = ["cortical"] * 407 + ["subcortical"] * (node_count - 407)
        document = make_document(
            node_count=node_count,
            cortical_count=407,
            node_kinds=kinds,
        )
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(document)

    def test_rejects_production_node_source_group_mismatch(self):
        node_count = 360 + 47
        node_kinds = ["cortical"] * 360 + ["subcortical"] * 47
        edges = [
            {"source": index, "target": index + 1,
             "weight": 1.0, "distance_mm": 10.0}
            for index in range(node_count - 1)
        ]
        document = make_document(
            node_count=node_count,
            cortical_count=360,
            node_kinds=node_kinds,
            edges=edges,
        )
        document["provenance"].pop("cortical_extension")
        document["provenance"].pop("cortical_extension_sha256")
        document["nodes"][12]["source_group"] = "custom_cortical_extension"
        with self.assertRaisesRegex(HCPConnectomeError, "source_group=HCP-MMP1.0"):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=360, expected_subcortical_nodes=47
            )

    def test_rejects_node_count_kind_and_id_mismatches(self):
        document = make_document()
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=3, expected_subcortical_nodes=2
            )
        document = make_document()
        document["nodes"][0]["kind"] = "unknown"
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=2, expected_subcortical_nodes=2
            )
        document = make_document()
        document["nodes"][0]["id"] = 1
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=2, expected_subcortical_nodes=2
            )

    def test_rejects_zero_mni_vector_and_inconsistent_node_labels(self):
        document = make_document()
        document["nodes"][0]["mni_mm"] = [0.0, 0.0, 0.0]
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=2, expected_subcortical_nodes=2
            )
        document = make_document()
        document["nodes"][0]["label"] = ""
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=2, expected_subcortical_nodes=2
            )

    def test_rejects_duplicate_reverse_or_self_edges(self):
        document = make_document(edges=[
            {"source": 0, "target": 1, "weight": 1.0, "distance_mm": 10.0},
            {"source": 1, "target": 0, "weight": 1.0, "distance_mm": 10.0},
            {"source": 1, "target": 2, "weight": 1.0, "distance_mm": 10.0},
            {"source": 2, "target": 3, "weight": 1.0, "distance_mm": 10.0},
        ])
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=2, expected_subcortical_nodes=2
            )
        document = make_document(edges=[
            {"source": 0, "target": 0, "weight": 1.0, "distance_mm": 10.0},
        ])
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=2, expected_subcortical_nodes=2
            )

    def test_rejects_invalid_weights_distances_endpoints_and_isolates(self):
        invalid_edges = [
            [{"source": 0, "target": 1, "weight": 0.0, "distance_mm": 10.0}],
            [{"source": 0, "target": 1, "weight": -1.0, "distance_mm": 10.0}],
            [{"source": 0, "target": 1, "weight": 1.0, "distance_mm": 0.0}],
            [{"source": 0, "target": 4, "weight": 1.0, "distance_mm": 10.0}],
        ]
        for edges in invalid_edges:
            with self.subTest(edges=edges):
                with self.assertRaises(HCPConnectomeError):
                    load_hcp_connectome_document(
                        make_document(edges=edges),
                        expected_cortical_nodes=2,
                        expected_subcortical_nodes=2,
                    )

    def test_rejects_graph_with_an_isolated_atlas_node(self):
        document = make_document(edges=[
            {"source": 0, "target": 1, "weight": 1.0, "distance_mm": 10.0},
            {"source": 1, "target": 2, "weight": 1.0, "distance_mm": 10.0},
        ])
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=2, expected_subcortical_nodes=2
            )

    def test_rejects_weighted_degree_overflow(self):
        document = make_document(edges=[
            {"source": 0, "target": 1, "weight": 1e308, "distance_mm": 10.0},
            {"source": 0, "target": 2, "weight": 1e308, "distance_mm": 10.0},
            {"source": 1, "target": 2, "weight": 1.0, "distance_mm": 10.0},
            {"source": 2, "target": 3, "weight": 1.0, "distance_mm": 10.0},
        ])
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=2, expected_subcortical_nodes=2
            )

    def test_rejects_oversized_edge_list(self):
        document = make_document(edges=[
            {"source": 0, "target": 1, "weight": 1.0, "distance_mm": 10.0},
            {"source": 1, "target": 2, "weight": 1.0, "distance_mm": 10.0},
            {"source": 2, "target": 3, "weight": 1.0, "distance_mm": 10.0},
        ])
        with self.assertRaises(HCPConnectomeError):
            load_hcp_connectome_document(
                document, expected_cortical_nodes=2, expected_subcortical_nodes=2,
                max_edges=2,
            )

    def test_connected_components_are_reported_without_hiding_disconnected_graph(self):
        document = make_document(edges=[
            {"source": 0, "target": 1, "weight": 1.0, "distance_mm": 10.0},
            {"source": 2, "target": 3, "weight": 1.0, "distance_mm": 10.0},
        ])
        connectome = load_hcp_connectome_document(
            document, expected_cortical_nodes=2, expected_subcortical_nodes=2
        )
        self.assertEqual(
            [len(group) for group in connected_components(connectome)],
            [2, 2],
        )


class NormalizedLaplacianAndHarmonicTests(unittest.TestCase):
    def test_normalized_laplacian_matches_i_minus_symmetric_normalization(self):
        connectome = load_fixture()
        dense = normalized_laplacian_dense(connectome)
        self.assertEqual(len(dense), 4)
        self.assertEqual([dense[i][i] for i in range(4)], [1.0] * 4)
        self.assertAlmostEqual(dense[0][1], -1.0 / (3.0 ** 0.5))
        self.assertAlmostEqual(dense[1][0], dense[0][1])
        vector = [1.0, 0.0, 0.0, 0.0]
        self.assertEqual(normalized_laplacian(connectome).matvec(vector),
                         [dense[row][0] for row in range(4)])

    def test_reference_jacobi_builds_orthonormal_harmonics_for_small_graph(self):
        connectome = load_fixture()
        basis = build_hcp_harmonics(connectome, harmonic_count=4)
        self.assertEqual(basis.node_count, 4)
        self.assertEqual(basis.harmonic_count, 4)
        self.assertEqual(basis.solver_id, "stdlib-cyclic-jacobi-reference")
        validation = validate_harmonic_basis(
            normalized_laplacian(connectome),
            basis.eigenvalues,
            basis.eigenvectors,
            expected_harmonics=4,
        )
        self.assertTrue(validation["valid"])
        self.assertLess(validation["max_orthogonality_error"], 1e-10)
        self.assertLess(validation["max_eigenpair_residual_l2"], 1e-10)

    def test_harmonic_validation_rejects_nonorthogonal_vectors(self):
        connectome = load_fixture()
        with self.assertRaises(HCPConnectomeError):
            validate_harmonic_basis(
                normalized_laplacian(connectome),
                [0.0, 1.0],
                [[1.0, 1.0], [1.0, 1.0], [0.0, 0.0], [0.0, 0.0]],
                expected_harmonics=2,
            )

    def test_harmonic_validation_rejects_non_eigenvectors(self):
        connectome = load_fixture()
        with self.assertRaises(HCPConnectomeError):
            validate_harmonic_basis(
                normalized_laplacian(connectome),
                [0.0],
                [[1.0], [0.0], [0.0], [0.0]],
                expected_harmonics=1,
            )

    def test_harmonic_validation_rejects_out_of_range_eigenvalues_and_bad_order(self):
        connectome = load_fixture()
        valid = build_hcp_harmonics(connectome, harmonic_count=4)
        with self.assertRaises(HCPConnectomeError):
            validate_harmonic_basis(
                normalized_laplacian(connectome),
                [-0.1],
                [[1.0], [0.0], [0.0], [0.0]],
                expected_harmonics=1,
            )
        with self.assertRaises(HCPConnectomeError):
            validate_harmonic_basis(
                normalized_laplacian(connectome),
                [valid.eigenvalues[-1], valid.eigenvalues[0]],
                [[valid.eigenvectors[row][-1], valid.eigenvectors[row][0]]
                 for row in range(4)],
                expected_harmonics=2,
            )

    def test_production_454_node_basis_requires_explicit_pinned_solver(self):
        node_count = HCP_NODE_COUNT
        kinds = ["cortical"] * 407 + ["subcortical"] * 47
        edges = [
            {"source": index, "target": index + 1,
             "weight": 1.0, "distance_mm": 10.0}
            for index in range(node_count - 1)
        ]
        document = make_document(
            node_count=node_count, cortical_count=407,
            node_kinds=kinds, edges=edges,
        )
        connectome = load_hcp_connectome_document(document)
        with self.assertRaises(HCPConnectomeError):
            build_hcp_harmonics(connectome, harmonic_count=HCP_HARMONICS)

        solver_called = False

        def unpinned_solver(_laplacian, _count):
            nonlocal solver_called
            solver_called = True
            return [], []

        with self.assertRaises(HCPConnectomeError):
            build_hcp_harmonics(
                connectome,
                harmonic_count=HCP_HARMONICS,
                solver=unpinned_solver,
                solver_id="test-eigensolver/1.0",
            )
        with self.assertRaises(HCPConnectomeError):
            build_hcp_harmonics(
                connectome,
                harmonic_count=HCP_HARMONICS,
                solver=unpinned_solver,
                solver_id="test-eigensolver/1.0",
                solver_artifact_sha256="not-a-sha256",
            )
        self.assertFalse(solver_called)

        forged_basis = HarmonicBasis(
            eigenvalues=tuple(0.0 for _ in range(HCP_HARMONICS)),
            eigenvectors=tuple(
                tuple(1.0 if row == column else 0.0 for column in range(HCP_HARMONICS))
                for row in range(node_count)
            ),
            solver_id="",
            basis_sha256="0" * 64,
        )
        with self.assertRaises(HCPConnectomeError):
            build_dint_spatial_bias(
                connectome,
                forged_basis,
                [0],
                zero_dint_spatial_coefficients(),
            )


class DelayAndHistoryTests(unittest.TestCase):
    def test_physical_delay_uses_millimetres_and_m_per_second(self):
        records = delay_records(load_fixture())
        by_pair = {(item.source, item.target): item for item in records}
        self.assertAlmostEqual(by_pair[(0, 1)].delay_ms, 12.5)
        self.assertAlmostEqual(by_pair[(2, 3)].delay_ms, 15.0)
        self.assertEqual(by_pair[(1, 2)].delay_class, "non_long_range")
        self.assertEqual(AXONAL_VELOCITY_M_PER_S, 8.0)
        self.assertEqual(LONG_RANGE_DELAY_MIN_MS, 2.0)
        self.assertEqual(LONG_RANGE_DELAY_MAX_MS, 18.0)

    def test_long_range_edge_outside_physical_delay_window_is_rejected(self):
        document = make_document(edges=[
            {"source": 0, "target": 1, "weight": 1.0, "distance_mm": 150.0},
            {"source": 1, "target": 2, "weight": 1.0, "distance_mm": 50.0},
            {"source": 2, "target": 3, "weight": 1.0, "distance_mm": 10.0},
        ])
        with self.assertRaises(HCPConnectomeError):
            delay_records(load_hcp_connectome_document(
                document, expected_cortical_nodes=2, expected_subcortical_nodes=2
            ))

    def test_delay_history_linearly_interpolates_complex_states(self):
        history = DelayHistoryBuffer(2, maximum_delay_ms=18.0)
        history.append(0.0, [0.0 + 0.0j, 1.0 + 0.0j])
        history.append(10.0, [10.0 + 10.0j, 11.0 + 0.0j])
        history.append(20.0, [20.0 + 20.0j, 21.0 + 0.0j])
        value = history.read_edge(0, 1, at_timestamp_ms=20.0, delay_ms=15.0)
        self.assertEqual(value, 5.0 + 5.0j)
        self.assertEqual(history.snapshot()["frame_count"], 3)

    def test_delay_history_returns_exact_sample_without_interpolation(self):
        history = DelayHistoryBuffer(1)
        history.append(1.0, [2.0])
        history.append(2.0, [4.0])
        self.assertEqual(history.read_node(0, at_timestamp_ms=2.0, delay_ms=1.0), 2.0 + 0.0j)

    def test_delay_history_rejects_node_count_above_hcp_graph_limit(self):
        with self.assertRaises(HCPConnectomeError):
            DelayHistoryBuffer(HCP_NODE_COUNT + 1)

    def test_delay_history_rejects_frame_capacity_above_memory_limit(self):
        with self.assertRaises(HCPConnectomeError):
            DelayHistoryBuffer(1, maximum_frames=4097)

    def test_delay_history_rejects_delay_above_physical_long_range_bound(self):
        with self.assertRaises(HCPConnectomeError):
            DelayHistoryBuffer(1, maximum_delay_ms=18.0001)

    def test_delay_history_rejects_nonmonotonic_timestamps_and_state_shape(self):
        history = DelayHistoryBuffer(2)
        history.append(0.0, [0.0, 1.0])
        with self.assertRaises(HCPConnectomeError):
            history.append(0.0, [0.0, 1.0])
        with self.assertRaises(HCPConnectomeError):
            history.append(1.0, [0.0])

    def test_delay_history_rejects_nonfinite_state_and_unknown_node(self):
        history = DelayHistoryBuffer(1)
        with self.assertRaises(HCPConnectomeError):
            history.append(0.0, [complex(float("inf"), 0.0)])
        history.append(0.0, [0.0])
        history.append(1.0, [1.0])
        with self.assertRaises(HCPConnectomeError):
            history.read_node(1, at_timestamp_ms=1.0, delay_ms=0.5)

    def test_delay_history_rejects_underflow_future_and_excess_delay(self):
        history = DelayHistoryBuffer(1, maximum_delay_ms=18.0)
        history.append(10.0, [1.0])
        history.append(11.0, [2.0])
        with self.assertRaises(HCPConnectomeError):
            history.read_node(0, at_timestamp_ms=11.0, delay_ms=2.0)
        with self.assertRaises(HCPConnectomeError):
            history.read_node(0, at_timestamp_ms=11.0, delay_ms=19.0)
        with self.assertRaises(HCPConnectomeError):
            history.read_node(0, at_timestamp_ms=12.0, delay_ms=0.0)

    def test_delay_history_evicts_old_frames_with_bounded_capacity(self):
        history = DelayHistoryBuffer(1, maximum_delay_ms=5.0, maximum_frames=4)
        for timestamp in range(12):
            history.append(float(timestamp), [float(timestamp)])
        self.assertLessEqual(history.frame_count, 4)
        self.assertGreaterEqual(history.snapshot()["oldest_timestamp_ms"], 6.0)


class DintSpatialBiasTests(unittest.TestCase):
    def setUp(self):
        self.connectome = load_fixture()
        self.basis = build_hcp_harmonics(self.connectome, harmonic_count=4)

    def test_zero_coefficients_have_source_shape_64_by_260(self):
        coefficients = zero_dint_spatial_coefficients()
        self.assertEqual(len(coefficients), DINT_HEADS)
        self.assertTrue(all(len(row) == DINT_BIAS_FEATURES for row in coefficients))
        self.assertEqual(DINT_BIAS_FEATURES, 260)
        self.assertEqual(HCP_HARMONICS, 256)

    def test_spatial_bias_layout_composes_hcp_and_legendre_p1_to_p4(self):
        coefficients = zero_dint_spatial_coefficients(heads=2, harmonics=4)
        # One P1 coefficient for head 0; no HCP term and no higher-order terms.
        coefficients[0][4] = 1.0
        result = build_dint_spatial_bias(
            self.connectome, self.basis, [0, 1, 2], coefficients,
            heads=2, harmonics=4,
        )
        self.assertEqual(result["schema"], "omega.dint_spatial_bias.v1")
        self.assertEqual(result["harmonic_solver_id"], "stdlib-cyclic-jacobi-reference")
        self.assertIsNone(result["solver_artifact_sha256"])
        self.assertFalse(result["solver_artifact_hash_verified"])
        self.assertEqual(result["coefficient_layout"]["feature_count"], 8)
        self.assertEqual(len(result["bias"]), 2)
        self.assertEqual(len(result["bias"][0]), 3)
        self.assertAlmostEqual(result["bias"][0][0][1], 1.0 / math.sqrt(2.0))
        self.assertAlmostEqual(result["bias"][0][1][0], result["bias"][0][0][1])
        self.assertEqual(result["bias"][1], [[0.0] * 3 for _ in range(3)])

    def test_spatial_bias_rejects_wrong_roi_count_and_coefficient_shape(self):
        coefficients = zero_dint_spatial_coefficients(heads=2, harmonics=4)
        with self.assertRaises(HCPConnectomeError):
            build_dint_spatial_bias(
                self.connectome, self.basis, [0, 9], coefficients,
                heads=2, harmonics=4,
            )
        with self.assertRaises(HCPConnectomeError):
            build_dint_spatial_bias(
                self.connectome, self.basis, [0, 1], [[0.0] * 7],
                heads=2, harmonics=4,
            )

    def test_spatial_bias_rejects_harmonic_basis_from_another_graph_size(self):
        coefficients = zero_dint_spatial_coefficients(heads=2, harmonics=4)
        wrong_basis = build_hcp_harmonics(
            self.connectome, harmonic_count=3
        )
        with self.assertRaises(HCPConnectomeError):
            build_dint_spatial_bias(
                self.connectome, wrong_basis, [0, 1], coefficients,
                heads=2, harmonics=4,
            )

    def test_spatial_bias_rejects_tampered_harmonic_basis_digest(self):
        coefficients = zero_dint_spatial_coefficients(heads=2, harmonics=4)
        tampered = HarmonicBasis(
            eigenvalues=self.basis.eigenvalues,
            eigenvectors=self.basis.eigenvectors,
            solver_id=self.basis.solver_id,
            basis_sha256="0" * 64,
            solver_artifact_sha256=self.basis.solver_artifact_sha256,
        )
        with self.assertRaises(HCPConnectomeError):
            build_dint_spatial_bias(
                self.connectome, tampered, [0, 1], coefficients,
                heads=2, harmonics=4,
            )

    def test_spatial_bias_marks_feature_packing_as_server_v1_convention(self):
        coefficients = zero_dint_spatial_coefficients(heads=2, harmonics=4)
        result = build_dint_spatial_bias(
            self.connectome, self.basis, [0, 1], coefficients,
            heads=2, harmonics=4,
        )
        layout = result["coefficient_layout"]
        self.assertEqual(layout["hcp_harmonics"], [0, 4])
        self.assertEqual(layout["legendre_degrees"], [1, 4])
        self.assertIn("SERVER_V1_CONVENTION", layout["source_mapping_status"])
        self.assertIn("P0_OMITTED", layout["p0_omitted_because"])


if __name__ == "__main__":
    unittest.main()
