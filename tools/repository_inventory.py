#!/usr/bin/env python3
"""Deterministic, offline source inventory for the Server repository.

The scanner reads tracked files from the current Git checkout and uses only the
Python standard library. It is an index, not a test runner or release attestation.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import secrets
import stat
from collections import Counter, defaultdict
from typing import Any


SCHEMA_ID_RE = re.compile(r"\b(?:omega|server)(?:[._-][A-Za-z0-9_-]+)*\.v[0-9]+\b")


class InventoryError(RuntimeError):
    """Raised when a trustworthy repository inventory cannot be produced."""


def _module_name(path: str) -> str | None:
    if not path.endswith(".py"):
        return None
    parts = list(Path(path).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts) or None


def _open_tracked_file(root: Path, parts: tuple[str, ...]) -> int:
    """Open a tracked file while refusing symlinks in every path component."""
    if (
        not parts
        or not hasattr(os, "supports_dir_fd")
        or os.open not in os.supports_dir_fd
        or not hasattr(os, "O_NOFOLLOW")
        or not hasattr(os, "O_DIRECTORY")
    ):
        raise InventoryError("Safe no-follow dir_fd file opening is not supported on this platform")
    directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    directory_flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    file_flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    file_flags |= getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
    directory_fd = -1
    try:
        directory_fd = os.open(root, directory_flags)
        for part in parts[:-1]:
            child_fd = os.open(part, directory_flags, dir_fd=directory_fd)
            os.close(directory_fd)
            directory_fd = child_fd
        return os.open(parts[-1], file_flags, dir_fd=directory_fd)
    except OSError as exc:
        raise InventoryError("Tracked path contains a symlink or cannot be opened safely") from exc
    finally:
        if directory_fd >= 0:
            os.close(directory_fd)


def _tracked_files(root: Path) -> dict[str, bytes]:
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise InventoryError("Repository root must be a directory")
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise InventoryError("Could not enumerate tracked files") from exc
    if result.returncode != 0:
        raise InventoryError("Root is not a readable Git checkout")
    files: dict[str, bytes] = {}
    total_bytes = 0
    max_file_bytes = 256 * 1024 * 1024
    max_total_bytes = 2 * 1024 * 1024 * 1024
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        try:
            rel = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise InventoryError("Tracked path is not valid UTF-8") from exc
        rel_path = Path(rel)
        if rel_path.is_absolute() or ".." in rel_path.parts or not rel_path.parts:
            raise InventoryError("Git returned an unsafe tracked path")
        fd = -1
        try:
            fd = _open_tracked_file(root, rel_path.parts)
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                raise InventoryError(f"Tracked entry is not a private regular file: {rel}")
            if before.st_size < 0 or before.st_size > max_file_bytes:
                raise InventoryError(f"Tracked file exceeds size limit: {rel}")
            chunks: list[bytes] = []
            consumed = 0
            while True:
                chunk = os.read(fd, min(1024 * 1024, max_file_bytes - consumed + 1))
                if not chunk:
                    break
                consumed += len(chunk)
                if consumed > max_file_bytes:
                    raise InventoryError(f"Tracked file grew beyond size limit: {rel}")
                chunks.append(chunk)
            after = os.fstat(fd)
            identity = lambda item: (item.st_dev, item.st_ino, item.st_size, item.st_mtime_ns, item.st_ctime_ns)
            if consumed != before.st_size or identity(before) != identity(after):
                raise InventoryError(f"Tracked file changed during inventory: {rel}")
            total_bytes += consumed
            if total_bytes > max_total_bytes:
                raise InventoryError("Repository content exceeds total inventory size limit")
            files[rel] = b"".join(chunks)
        except InventoryError:
            raise
        except OSError as exc:
            raise InventoryError(f"Cannot safely read tracked file: {rel}") from exc
        finally:
            if fd >= 0:
                os.close(fd)
    return files


def _internal_imports(
    tree: ast.AST,
    module: str,
    known: set[str],
    *,
    is_package_init: bool = False,
) -> list[str]:
    """Resolve absolute and relative references, including package __init__.py files."""
    package = module if is_package_init else module.rpartition(".")[0]
    found: set[str] = set()

    def add(candidate: str) -> None:
        if candidate in known:
            found.add(candidate)
            return
        parts = candidate.split(".")
        while len(parts) > 1:
            parts.pop()
            parent = ".".join(parts)
            if parent in known:
                found.add(parent)
                return

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".") if package else []
                remove = max(0, node.level - 1)
                if remove:
                    base = base[:-remove] if remove <= len(base) else []
                if node.module:
                    base.extend(node.module.split("."))
                candidate = ".".join(base)
            else:
                candidate = node.module or ""
            if candidate and candidate != module:
                add(candidate)
            for alias in node.names:
                if candidate:
                    add(candidate + "." + alias.name)
    return sorted(found)


class _SourceVisitor(ast.NodeVisitor):
    def __init__(self, path: str) -> None:
        self.path = path
        self.scope: list[str] = []
        self.scope_kinds: list[str] = []
        self.symbols: list[dict[str, Any]] = []
        self.cli_commands: list[dict[str, Any]] = []
        self.cli_arguments: list[dict[str, Any]] = []
        self.api_routes: list[dict[str, Any]] = []
        self.test_cases: list[dict[str, Any]] = []
        self.cli_detected = False

    def _symbol(self, name: str, kind: str, node: ast.AST) -> None:
        if name.startswith("_"):
            return
        qualified = ".".join([*self.scope, name])
        self.symbols.append({
            "name": name,
            "qualified_name": qualified,
            "kind": kind,
            "line": getattr(node, "lineno", 1),
        })

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._symbol(node.name, "class", node)
        self.scope.append(node.name)
        self.scope_kinds.append('class')
        self.generic_visit(node)
        self.scope_kinds.pop()
        self.scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        kind = "method" if self.scope_kinds and self.scope_kinds[-1] == "class" else "function"
        self._symbol(node.name, kind, node)
        if node.name.startswith("test_"):
            self.test_cases.append({
                "name": ".".join([*self.scope, node.name]),
                "line": node.lineno,
                "kind": "test_method" if self.scope else "test_function",
            })
        self._decorators(node)
        self.scope.append(node.name)
        self.scope_kinds.append('function')
        self.generic_visit(node)
        self.scope_kinds.pop()
        self.scope.pop()

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        kind = "method" if self.scope_kinds and self.scope_kinds[-1] == "class" else "function"
        self._symbol(node.name, kind, node)
        if node.name.startswith("test_"):
            self.test_cases.append({
                "name": ".".join([*self.scope, node.name]),
                "line": node.lineno,
                "kind": "test_method" if self.scope else "test_function",
            })
        self._decorators(node)
        self.scope.append(node.name)
        self.scope_kinds.append('function')
        self.generic_visit(node)
        self.scope_kinds.pop()
        self.scope.pop()

    def _decorators(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        for decorator in node.decorator_list:
            target = decorator.func if isinstance(decorator, ast.Call) else decorator
            if not isinstance(target, ast.Attribute):
                continue
            receiver = ast.unparse(target.value) if hasattr(ast, "unparse") else ""

            # FastAPI/Starlette/Flask-style static route declarations.
            route_attributes = {
                "get", "post", "put", "patch", "delete", "options", "head",
                "trace", "route", "api_route", "websocket", "websocket_route",
            }
            if target.attr in route_attributes:
                path = None
                if isinstance(decorator, ast.Call) and decorator.args:
                    first = decorator.args[0]
                    if isinstance(first, ast.Constant) and isinstance(first.value, str):
                        path = first.value
                if path is not None:
                    methods: list[str] = []
                    if target.attr in {"get", "post", "put", "patch", "delete", "options", "head", "trace"}:
                        methods = [target.attr.upper()]
                    elif isinstance(decorator, ast.Call):
                        for keyword in decorator.keywords:
                            if keyword.arg == "methods" and isinstance(keyword.value, (ast.List, ast.Tuple)):
                                methods = [
                                    item.value.upper()
                                    for item in keyword.value.elts
                                    if isinstance(item, ast.Constant) and isinstance(item.value, str)
                                ]
                    self.api_routes.append({
                        "receiver": receiver,
                        "method": target.attr.upper(),
                        "methods": methods,
                        "path": path,
                        "function": node.name,
                        "line": node.lineno,
                    })

            # Click/Typer-compatible decorators. Record declarations rather than
            # merely marking the file as a CLI, so the inventory exposes commands
            # and option/argument names that can be statically resolved.
            if receiver and target.attr in {"command", "group", "callback"}:
                explicit_name = None
                if isinstance(decorator, ast.Call) and decorator.args:
                    first = decorator.args[0]
                    if isinstance(first, ast.Constant) and isinstance(first.value, str):
                        explicit_name = first.value
                self.cli_commands.append({
                    "name": explicit_name or node.name.replace("_", "-"),
                    "kind": target.attr,
                    "framework": "click_typer_decorator",
                    "line": node.lineno,
                })
                self.cli_detected = True
            elif receiver and target.attr in {"option", "argument"}:
                names = []
                if isinstance(decorator, ast.Call):
                    names = [
                        value.value for value in decorator.args
                        if isinstance(value, ast.Constant) and isinstance(value.value, str)
                    ]
                if names:
                    self.cli_arguments.append({
                        "options": names,
                        "kind": target.attr,
                        "framework": "click_typer_decorator",
                        "line": node.lineno,
                    })
                    self.cli_detected = True
    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        if isinstance(func, ast.Attribute):
            if func.attr == "ArgumentParser":
                self.cli_detected = True
            elif func.attr == "add_parser" and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    self.cli_commands.append({"name": first.value, "line": node.lineno})
                    self.cli_detected = True
            elif func.attr == "add_argument":
                names = [
                    value.value for value in node.args
                    if isinstance(value, ast.Constant) and isinstance(value.value, str)
                ]
                if names:
                    self.cli_arguments.append({"options": names, "line": node.lineno})
                    self.cli_detected = True
        self.generic_visit(node)


def analyze_files(files: dict[str, Any]) -> dict[str, Any]:
    """Analyze an in-memory path-to-text mapping; deterministic and side-effect free."""
    normalized: dict[str, bytes] = {}
    for raw_path, text in files.items():
        if not isinstance(raw_path, str) or not raw_path or "\\" in raw_path:
            raise InventoryError("Inventory paths must use normalized repository-relative POSIX paths")
        if re.match(r"^[A-Za-z]:", raw_path):
            raise InventoryError("Drive-qualified inventory paths are not allowed")
        path = Path(raw_path)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise InventoryError("Unsafe path supplied to inventory analyzer")
        canonical_path = path.as_posix()
        if canonical_path in normalized:
            raise InventoryError("Duplicate normalized inventory path")
        if isinstance(text, str):
            normalized[canonical_path] = text.encode("utf-8")
        elif isinstance(text, bytes):
            normalized[canonical_path] = text
        else:
            raise InventoryError("Inventory values must be text or bytes")

    python_paths = sorted(path for path in normalized if path.endswith(".py"))
    modules = {name for path in python_paths if (name := _module_name(path))}
    files_by_area = Counter(path.split("/", 1)[0] if "/" in path else "[root]" for path in normalized)
    symbols: list[dict[str, Any]] = []
    imports: list[dict[str, str]] = []
    cli: list[dict[str, Any]] = []
    api: list[dict[str, Any]] = []
    tests: list[dict[str, Any]] = []
    syntax_errors: list[dict[str, Any]] = []
    schema_id_occurrences: list[dict[str, Any]] = []
    sources: list[dict[str, Any]] = []

    for path in sorted(normalized):
        text = normalized[path]
        raw = text
        sources.append({
            "path": path,
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        })
        try:
            decoded_text = text.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            decoded_text = None
        if decoded_text is not None:
            for match in SCHEMA_ID_RE.finditer(decoded_text):
                schema_id_occurrences.append({
                    "id": match.group(0),
                    "file": path,
                    "line": decoded_text.count("\n", 0, match.start()) + 1,
                })
        if not path.endswith(".py"):
            continue
        if decoded_text is None:
            syntax_errors.append({"path": path, "line": None, "message": "Python source is not UTF-8"})
            continue
        try:
            tree = ast.parse(decoded_text, filename=path)
        except SyntaxError as exc:
            syntax_errors.append({
                "path": path,
                "line": exc.lineno,
                "message": exc.msg,
            })
            continue
        module = _module_name(path) or path
        visitor = _SourceVisitor(path)
        visitor.visit(tree)
        symbols.extend({"file": path, **item} for item in visitor.symbols)
        api.extend({"file": path, **item} for item in visitor.api_routes)
        tests.extend({"file": path, **item} for item in visitor.test_cases)
        if visitor.cli_detected or visitor.cli_commands or visitor.cli_arguments:
            cli.append({
                "file": path,
                "commands": visitor.cli_commands,
                "arguments": visitor.cli_arguments,
            })
        for imported in _internal_imports(
            tree,
            module,
            modules,
            is_package_init=Path(path).name == "__init__.py",
        ):
            imports.append({"from": module, "to": imported, "file": path})

    test_files = sorted(
        path for path in python_paths
        if path.startswith("tests/") or Path(path).name.startswith("test_")
    )
    docs = sorted(
        path for path in normalized
        if Path(path).suffix.lower() in {".md", ".rst", ".adoc"}
    )
    schemas = sorted(
        path for path in normalized
        if Path(path).suffix.lower() in {".json", ".yaml", ".yml", ".toml"}
    )
    shells = sorted(path for path in normalized if Path(path).suffix.lower() in {".sh", ".bash"})
    schema_id_index: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for occurrence in schema_id_occurrences:
        schema_id_index[occurrence["id"]].append({
            "file": occurrence["file"],
            "line": occurrence["line"],
        })
    schema_id_index = {
        schema_id: sorted(locations, key=lambda item: (item["file"], item["line"]))
        for schema_id, locations in sorted(schema_id_index.items())
    }
    schema_ids_in_multiple_files = sum(
        1 for locations in schema_id_index.values()
        if len({item["file"] for item in locations}) > 1
    )
    tests_by_import: dict[str, list[str]] = defaultdict(list)
    for edge in imports:
        if edge["file"] in test_files:
            tests_by_import[edge["to"]].append(edge["file"])

    return {
        "schema": "server.repository_inventory.v1",
        "summary": {
            "files": len(normalized),
            "python_files": len(python_paths),
            "test_files": len(test_files),
            "documentation_files": len(docs),
            "schema_or_config_files": len(schemas),
            "shell_scripts": len(shells),
            "public_symbols": len(symbols),
            "internal_import_edges": len(imports),
            "cli_files": len(cli),
            "cli_subcommands": sum(len(item["commands"]) for item in cli),
            "api_routes": len(api),
            "test_cases": len(tests),
            "python_syntax_errors": len(syntax_errors),
            "schema_id_occurrences": len(schema_id_occurrences),
            "unique_schema_ids": len(schema_id_index),
            "schema_ids_in_multiple_files": schema_ids_in_multiple_files,
        },
        "files_by_area": dict(sorted(files_by_area.items())),
        "files": sources,
        "public_symbols": symbols,
        "internal_imports": imports,
        "cli": cli,
        "api_routes": api,
        "test_files": test_files,
        "test_cases": tests,
        "tests_by_imported_module": {
            key: sorted(set(value)) for key, value in sorted(tests_by_import.items())
        },
        "documentation": docs,
        "schemas_and_configuration": schemas,
        "schema_id_index": schema_id_index,
        "schema_id_occurrences": schema_id_occurrences,
        "shell_scripts": shells,
        "python_syntax_errors": syntax_errors,
        "limitations": [
            "Static analysis does not prove runtime reachability or behavioral correctness.",
            "Dynamic imports, generated routes, plugin registration and reflection may be absent from the index.",
            "Test file and import mappings are references, not proof that tests cover the corresponding behavior.",
            "No tests, services, networks, hardware or external providers are executed by this scanner.",
        ],
    }


def _write_new(path: Path, content: str) -> None:
    """Atomically publish a new output without following symlinked parents.

    Parent directories are created one component at a time through directory
    descriptors. The final file appears only after the complete temporary file
    has been fsynced and hard-linked into place; existing outputs are never
    replaced.
    """
    raw_path = Path(path)
    if not raw_path.is_absolute() and ".." in raw_path.parts:
        raise InventoryError("Output path traversal is not allowed")
    if "\\" in str(raw_path) or not raw_path.name or raw_path.name in {".", ".."}:
        raise InventoryError("Output path must use a normalized file name")
    target = raw_path if raw_path.is_absolute() else Path.cwd() / raw_path
    if ".." in target.parts:
        raise InventoryError("Output path traversal is not allowed")
    required = (os.open, os.mkdir, os.link, os.unlink)
    if (
        not all(operation in os.supports_dir_fd for operation in required)
        or not hasattr(os, "O_NOFOLLOW")
        or not hasattr(os, "O_DIRECTORY")
    ):
        raise InventoryError("Atomic no-follow output is not supported on this platform")

    directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    directory_flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    file_flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    file_flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)

    directory_fd = -1
    temporary_fd = -1
    temporary_name: str | None = None
    try:
        directory_fd = os.open(target.anchor, directory_flags)
        for component in target.parts[1:-1]:
            if component in {"", ".", ".."}:
                raise InventoryError("Output path contains an unsafe component")
            try:
                os.mkdir(component, 0o700, dir_fd=directory_fd)
            except FileExistsError:
                pass
            child_fd = os.open(component, directory_flags, dir_fd=directory_fd)
            os.close(directory_fd)
            directory_fd = child_fd

        for _ in range(32):
            candidate = f".inventory-{secrets.token_hex(12)}"
            try:
                temporary_fd = os.open(candidate, file_flags, 0o600, dir_fd=directory_fd)
                temporary_name = candidate
                break
            except FileExistsError:
                continue
        if temporary_fd < 0 or temporary_name is None:
            raise InventoryError("Could not allocate a unique inventory temporary file")

        data = content.encode("utf-8")
        view = memoryview(data)
        while view:
            written = os.write(temporary_fd, view)
            if written <= 0:
                raise InventoryError("Short write while creating inventory output")
            view = view[written:]
        os.fsync(temporary_fd)
        os.close(temporary_fd)
        temporary_fd = -1

        try:
            os.link(
                temporary_name,
                target.name,
                src_dir_fd=directory_fd,
                dst_dir_fd=directory_fd,
                follow_symlinks=False,
            )
        except FileExistsError as exc:
            raise InventoryError(f"Refusing to overwrite an existing output: {target}") from exc
        os.unlink(temporary_name, dir_fd=directory_fd)
        temporary_name = None
        os.fsync(directory_fd)
    except InventoryError:
        raise
    except OSError as exc:
        raise InventoryError(f"Could not safely publish inventory output: {target}") from exc
    finally:
        if temporary_fd >= 0:
            os.close(temporary_fd)
        if temporary_name is not None and directory_fd >= 0:
            try:
                os.unlink(temporary_name, dir_fd=directory_fd)
            except FileNotFoundError:
                pass
            except OSError:
                pass
        if directory_fd >= 0:
            os.close(directory_fd)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a deterministic offline repository inventory.")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--json-out", type=Path, help="Create a new JSON inventory file; never overwrite.")
    parser.add_argument("--markdown-out", type=Path, help="Create a new Markdown summary; never overwrite.")
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve(strict=True)
        inventory = analyze_files(_tracked_files(root))
        rendered = json.dumps(inventory, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        if args.json_out:
            json_path = args.json_out if args.json_out.is_absolute() else root / args.json_out
            _write_new(json_path, rendered)
        if args.markdown_out:
            markdown_path = args.markdown_out if args.markdown_out.is_absolute() else root / args.markdown_out
            summary = inventory["summary"]
            markdown = [
                "# Repository inventory",
                "",
                f"- Files: {summary['files']}",
                f"- Python files: {summary['python_files']}",
                f"- Test files: {summary['test_files']}",
                f"- Public symbols: {summary['public_symbols']}",
                f"- Internal import edges: {summary['internal_import_edges']}",
                f"- CLI files / subcommands: {summary['cli_files']} / {summary['cli_subcommands']}",
                f"- API routes: {summary['api_routes']}",
                f"- Test cases discovered: {summary['test_cases']}",
                f"- Python syntax errors: {summary['python_syntax_errors']}",
                f"- Unique schema IDs / occurrences: {summary['unique_schema_ids']} / {summary['schema_id_occurrences']}",
                "",
                "This is static source evidence only; it is not test or runtime qualification.",
                "",
            ]
            _write_new(markdown_path, "\n".join(markdown))
        print(rendered, end="")
        return 0
    except (InventoryError, OSError, ValueError) as exc:
        print(f"inventory: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
