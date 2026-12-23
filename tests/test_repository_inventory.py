from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.repository_inventory import InventoryError, _tracked_files, _write_new, analyze_files


class RepositoryInventoryTests(unittest.TestCase):
    def test_extracts_public_classes_functions_and_methods(self):
        result = analyze_files({
            "atlas/__init__.py": "",
            "atlas/core.py": (
                "class engine:\n"
                "    def run(self):\n"
                "        return 1\n"
                "def public_api():\n"
                "    return 2\n"
                "def _private_api():\n"
                "    return 3\n"
            ),
        })
        names = {(item["qualified_name"], item["kind"]) for item in result["public_symbols"]}
        self.assertIn(("engine", "class"), names)
        self.assertIn(("engine.run", "method"), names)
        self.assertIn(("public_api", "function"), names)
        self.assertNotIn(("_private_api", "function"), names)

    def test_classifies_async_methods_even_for_lowercase_classes(self):
        result = analyze_files({
            "atlas/core.py": (
                "class engine:\n"
                "    async def execute(self):\n"
                "        return True\n"
                "    async def nested_factory(self):\n"
                "        async def inner():\n"
                "            return False\n"
                "        return inner\n"
            )
        })
        kinds = {item["qualified_name"]: item["kind"] for item in result["public_symbols"]}
        self.assertEqual(kinds["engine.execute"], "method")
        self.assertEqual(kinds["engine.nested_factory"], "method")
        self.assertEqual(kinds["engine.nested_factory.inner"], "function")

    def test_resolves_absolute_and_relative_internal_imports(self):
        result = analyze_files({
            "atlas/__init__.py": "",
            "atlas/core.py": "import atlas.storage\nfrom . import helper\nfrom .storage import save\n",
            "atlas/storage.py": "def save():\n    pass\n",
            "atlas/helper.py": "VALUE = 1\n",
        })
        edges = {(item["from"], item["to"]) for item in result["internal_imports"]}
        self.assertIn(("atlas.core", "atlas.storage"), edges)
        self.assertIn(("atlas.core", "atlas.helper"), edges)

    def test_detects_argparse_flags_and_subcommands(self):
        result = analyze_files({
            "tools/cli.py": (
                "import argparse\n"
                "parser = argparse.ArgumentParser(prog='sample')\n"
                "parser.add_argument('--root')\n"
                "sub = parser.add_subparsers()\n"
                "sub.add_parser('verify')\n"
            )
        })
        self.assertEqual(result["summary"]["cli_files"], 1)
        self.assertEqual(result["summary"]["cli_subcommands"], 1)
        self.assertEqual(result["cli"][0]["commands"][0]["name"], "verify")
        self.assertEqual(result["cli"][0]["arguments"][0]["options"], ["--root"])

    def test_detects_decorated_http_routes(self):
        result = analyze_files({
            "atlas/api.py": (
                "class Router:\n"
                "    def post(self, path):\n"
                "        return lambda fn: fn\n"
                "router = Router()\n"
                "@router.post('/jobs')\n"
                "def submit():\n"
                "    return None\n"
            )
        })
        self.assertEqual(result["summary"]["api_routes"], 1)
        route = result["api_routes"][0]
        self.assertEqual((route["method"], route["path"], route["function"]),
                         ("POST", "/jobs", "submit"))

    def test_discovers_test_functions_and_test_methods(self):
        result = analyze_files({
            "atlas/core.py": "def execute():\n    return True\n",
            "tests/test_core.py": (
                "import unittest\n"
                "from atlas.core import execute\n"
                "class CoreTests(unittest.TestCase):\n"
                "    def test_execute(self):\n"
                "        self.assertTrue(execute())\n"
                "def test_free_function():\n"
                "    assert execute()\n"
            ),
        })
        self.assertEqual(result["summary"]["test_files"], 1)
        self.assertEqual(result["summary"]["test_cases"], 2)
        self.assertEqual(len(result["tests_by_imported_module"]["atlas.core"]), 1)

    def test_reports_syntax_errors_without_aborting_other_files(self):
        result = analyze_files({
            "atlas/broken.py": "def broken(:\n",
            "atlas/good.py": "def healthy():\n    return True\n",
        })
        self.assertEqual(result["summary"]["python_syntax_errors"], 1)
        self.assertEqual(result["python_syntax_errors"][0]["path"], "atlas/broken.py")
        self.assertEqual(result["summary"]["public_symbols"], 1)

    def test_rejects_traversal_paths(self):
        with self.assertRaises(InventoryError):
            analyze_files({"../outside.py": "pass\n"})

    def test_file_fingerprints_are_deterministic(self):
        source = {"README.md": "hello\n", "atlas/core.py": "VALUE = 1\n"}
        first = analyze_files(source)
        second = analyze_files(dict(reversed(list(source.items()))))
        self.assertEqual(first["files"], second["files"])
        self.assertEqual(first["summary"], second["summary"])

    def test_binary_assets_are_hashed_without_utf8_decoding(self):
        result = analyze_files({"samples/model.onnx": b"\x00\xff\x10"})
        self.assertEqual(result["summary"]["files"], 1)
        self.assertEqual(result["summary"]["python_syntax_errors"], 0)
        self.assertEqual(
            result["files"][0]["sha256"],
            "2da45f2cd1f9c8e69a67abf7a6b26c282533d0a7686787a9533265418680d4d2",
        )

    @unittest.skipUnless(os.name == "posix" and shutil.which("git"), "requires POSIX and git")
    def test_reads_only_git_tracked_regular_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_bytes(b"tracked bytes")
            subprocess.run(["git", "init", "-q", str(root)], check=True, timeout=10)
            subprocess.run(["git", "-C", str(root), "add", "README.md"], check=True, timeout=10)
            self.assertEqual(_tracked_files(root), {"README.md": b"tracked bytes"})

    @unittest.skipUnless(os.name == "posix" and shutil.which("git"), "requires POSIX and git")
    def test_refuses_tracked_symlinks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "target.txt").write_text("target", encoding="utf-8")
            (root / "linked.txt").symlink_to(root / "target.txt")
            subprocess.run(["git", "init", "-q", str(root)], check=True, timeout=10)
            subprocess.run(["git", "-C", str(root), "add", "target.txt", "linked.txt"], check=True, timeout=10)
            with self.assertRaises(InventoryError):
                _tracked_files(root)

    @unittest.skipUnless(os.name == "posix" and shutil.which("git"), "requires POSIX and git")
    def test_refuses_tracked_hardlinks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "first.bin").write_bytes(b"same inode")
            os.link(root / "first.bin", root / "second.bin")
            subprocess.run(["git", "init", "-q", str(root)], check=True, timeout=10)
            subprocess.run(["git", "-C", str(root), "add", "first.bin", "second.bin"], check=True, timeout=10)
            with self.assertRaises(InventoryError):
                _tracked_files(root)

    @unittest.skipUnless(os.name == "posix", "requires POSIX no-follow directory descriptors")
    def test_write_new_is_atomic_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "nested" / "inventory.json"
            _write_new(target, '{"ok":true}\n')
            self.assertEqual(target.read_text(encoding="utf-8"), '{"ok":true}\n')
            with self.assertRaises(InventoryError):
                _write_new(target, '{"changed":true}\n')
            self.assertEqual(target.read_text(encoding="utf-8"), '{"ok":true}\n')

    def test_extracts_versioned_schema_ids_and_indexes_cross_file_usage(self):
        result = analyze_files({
            "atlas/core.py": 'SCHEMA = "omega.atlas.sample.v1"\n',
            "catalog/manifest.json": '{"schema":"omega.catalog.sample.v2"}\n',
            "docs/CONTRACTS.md": "`omega.atlas.sample.v1` and `server.repository_inventory.v1`\\n",
            "tests/test_contract.py": 'VALUE = "omega.atlas.sample.v1"\n',
        })
        self.assertEqual(result["summary"]["unique_schema_ids"], 3)
        self.assertEqual(result["summary"]["schema_ids_in_multiple_files"], 1)
        self.assertEqual(
            result["schema_id_index"]["omega.atlas.sample.v1"],
            [
                {"file": "atlas/core.py", "line": 1},
                {"file": "docs/CONTRACTS.md", "line": 1},
                {"file": "tests/test_contract.py", "line": 1},
            ],
        )
        self.assertIn("omega.catalog.sample.v2", result["schema_id_index"])
        self.assertIn("server.repository_inventory.v1", result["schema_id_index"])

    def test_counts_documentation_schema_and_shell_files(self):
        result = analyze_files({
            "docs/ARCHITECTURE.md": "# Architecture\n",
            "catalog/manifest.json": "{}\n",
            "vps/start.sh": "exit 0\n",
        })
        self.assertEqual(result["summary"]["documentation_files"], 1)
        self.assertEqual(result["summary"]["schema_or_config_files"], 1)
        self.assertEqual(result["summary"]["shell_scripts"], 1)


    def test_extracts_click_and_typer_commands_and_options(self):
        result = analyze_files({
            "tools/cli.py": (
                "import click\n"
                "@click.command()\n"
                "@click.option('--region')\n"
                "def sync():\n"
                "    return None\n"
                "app = object()\n"
                "@app.command('serve')\n"
                "def start_server():\n"
                "    return None\n"
            ),
        })
        cli = result["cli"][0]
        commands = {(item["name"], item["kind"]) for item in cli["commands"]}
        self.assertIn(("sync", "command"), commands)
        self.assertIn(("serve", "command"), commands)
        self.assertTrue(any(
            item["options"] == ["--region"] and item["kind"] == "option"
            for item in cli["arguments"]
        ))

    def test_detects_api_route_methods_and_websocket_routes(self):
        result = analyze_files({
            "atlas/api.py": (
                "router = object()\n"
                "@router.api_route('/items', methods=['GET', 'POST'])\n"
                "async def items():\n"
                "    return None\n"
                "@router.websocket('/socket')\n"
                "async def socket():\n"
                "    return None\n"
            ),
        })
        self.assertEqual(result["summary"]["api_routes"], 2)
        by_path = {item["path"]: item for item in result["api_routes"]}
        self.assertEqual(by_path["/items"]["methods"], ["GET", "POST"])
        self.assertEqual(by_path["/socket"]["method"], "WEBSOCKET")

    def test_rejects_duplicate_normalized_paths_and_windows_paths(self):
        with self.assertRaises(InventoryError):
            analyze_files({
                "atlas//core.py": "VALUE = 1\n",
                "atlas/core.py": "VALUE = 2\n",
            })
        with self.assertRaises(InventoryError):
            analyze_files({"C:\\\\outside.py": "VALUE = 1\n"})
        with self.assertRaises(InventoryError):
            analyze_files({"atlas\\\\core.py": "VALUE = 1\n"})


    @unittest.skipUnless(os.name == "posix", "requires POSIX no-follow directory descriptors")
    def test_write_new_refuses_symlinked_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            real_parent = root / "real"
            real_parent.mkdir()
            linked_parent = root / "linked"
            linked_parent.symlink_to(real_parent, target_is_directory=True)
            target = linked_parent / "inventory.json"
            with self.assertRaises(InventoryError):
                _write_new(target, '{"ok":true}\\n')
            self.assertFalse((real_parent / "inventory.json").exists())

    def test_write_new_rejects_parent_traversal(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "nested" / ".." / "outside" / "inventory.json"
            with self.assertRaises(InventoryError):
                _write_new(target, '{"ok":true}\\n')
            self.assertFalse((Path(directory) / "outside").exists())


    def test_resolves_relative_imports_from_package_initializers(self):
        result = analyze_files({
            "atlas/__init__.py": "from . import core\\n",
            "atlas/core.py": "def execute():\\n    return True\\n",
            "atlas/sub/__init__.py": "from .. import core\\n",
        })
        edges = {(item["from"], item["to"]) for item in result["internal_imports"]}
        self.assertIn(("atlas", "atlas.core"), edges)
        self.assertIn(("atlas.sub", "atlas"), edges)
        self.assertNotIn(("atlas", "atlas"), edges)


    def test_rejects_non_text_file_values(self):
        with self.assertRaises(InventoryError):
            analyze_files({"atlas/invalid.py": object()})


if __name__ == "__main__":
    unittest.main()
