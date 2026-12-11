# OCI runtime preflight — Server

## Purpose

tools/oci_runtime_preflight.py is the first gate in Docker/OCI qualification. It checks, without changing the host, whether the Docker CLI can reach a Linux daemon, whether the daemon reports a supported cgroup version and a registered default OCI runtime, and whether the Docker Compose plugin is executable.

The result has deliberately narrow semantics:

- READY: CLI, daemon metadata, Linux host, cgroup metadata, default OCI runtime and Compose preconditions are present.
- BLOCKED: at least one prerequisite is missing, invalid or inaccessible. Do not proceed to the container-start gate.
- A WARN (for rootless Docker on cgroup v2) is not a failure, but it does not imply cgroup delegation or successful container creation.

READY is not an OCI runtime E2E pass. Only a later, isolated container-start probe can demonstrate that the daemon can create and run a container with the required restrictions.

## Run

From the repository root:

    python3 tools/oci_runtime_preflight.py
    python3 tools/oci_runtime_preflight.py --json
    python3 tools/oci_runtime_preflight.py --timeout 12 --json

Exit codes: 0 = READY, 2 = BLOCKED, and argparse's standard nonzero code = invalid arguments.

## Checks

1. Docker CLI is present on PATH.
2. docker info --format '{{json .}}' succeeds and returns bounded JSON metadata.
3. The daemon reports a usable server version and OSType=linux.
4. The daemon reports cgroup v1 or v2 and a cgroup driver.
5. The daemon's default runtime exists in its runtime registry.
6. docker compose version succeeds.
7. Rootless Docker must report cgroup v2 for this project's qualification profile; this remains a warning until a real create/start probe confirms user-service delegation.

Only fixed argument arrays are executed; no shell is invoked. Daemon stdout is parsed but not copied into the report. Stderr, environment values and daemon endpoints are not emitted. A remote Docker endpoint is classified as remote without printing its hostname or URL. A named/default context whose endpoint cannot be inferred from environment variables is explicitly marked unresolved.

## Non-mutation and safety boundary

This preflight does not run docker run, docker create, docker rm, docker pull, docker compose up, or any arbitrary image entrypoint. It does not write cgroup files, mount filesystems, enter namespaces, alter Docker contexts, change daemon configuration, or weaken security controls. The only Docker requests are read-only daemon metadata and the local Compose plugin version.

The preflight does not prove that the daemon can create containers, that cgroup controllers are delegated, that images boot, that health checks pass, or that FTPS/SFTP/SMB protocols interoperate. Those are subsequent qualification gates and must retain separate evidence.

## Test

    python3 -m unittest discover -s tests -p 'test_oci_runtime_preflight.py' -v

Tests use an injected command runner and synthetic daemon metadata. They do not require Docker, a daemon, root privileges, writable cgroups, network access or namespace creation.
