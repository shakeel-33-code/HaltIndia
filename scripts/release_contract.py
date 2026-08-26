#!/usr/bin/env python3
"""Detect release-gate drift without requiring third-party dependencies.

This guard keeps the executable acceptance path synchronized with the repository's
actual migration head and milestone integration tests. It deliberately does not
claim that those checks passed; it only proves that the gates are wired to run.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CI_PATH = ROOT / ".github" / "workflows" / "ci.yml"
MAKEFILE_PATH = ROOT / "Makefile"
MIGRATIONS_DIR = ROOT / "backend" / "alembic" / "versions"
TESTS_DIR = ROOT / "backend" / "tests"

_MILESTONE_TEST = re.compile(r"test_m(\d+)_integration\.py$")
_DOWN_REVISION = re.compile(
    r'^down_revision(?:\s*:\s*[^=]+)?\s*=\s*["\']([^"\']+)["\']', re.MULTILINE
)


def _milestone_tests() -> list[Path]:
    tests: list[tuple[int, Path]] = []
    for path in TESTS_DIR.glob("test_m*_integration.py"):
        match = _MILESTONE_TEST.fullmatch(path.name)
        if match:
            tests.append((int(match.group(1)), path))
    return [path for _, path in sorted(tests)]


def _migration_head() -> tuple[Path, str]:
    migrations = sorted(
        MIGRATIONS_DIR.glob("[0-9][0-9][0-9][0-9]_*.py"),
        key=lambda path: int(path.name.split("_", 1)[0]),
    )
    if not migrations:
        raise RuntimeError("no Alembic migrations found")
    head = migrations[-1]
    match = _DOWN_REVISION.search(head.read_text(encoding="utf-8"))
    if not match:
        raise RuntimeError(f"could not determine down_revision for {head.name}")
    return head, match.group(1)


def main() -> int:
    errors: list[str] = []
    ci = CI_PATH.read_text(encoding="utf-8")
    makefile = MAKEFILE_PATH.read_text(encoding="utf-8")

    milestone_tests = _milestone_tests()
    for path in milestone_tests:
        if path.name not in ci:
            errors.append(f"CI omits milestone integration test: {path.name}")

    head, predecessor = _migration_head()
    rollback_command = f"alembic downgrade {predecessor}"
    if rollback_command not in ci:
        errors.append(
            f"CI does not prove one-step rollback for migration head {head.name}: "
            f"expected `{rollback_command}`"
        )
    if rollback_command not in makefile:
        errors.append(
            f"local release gate does not prove one-step rollback for migration head {head.name}: "
            f"expected `{rollback_command}`"
        )

    required_ci = (
        "python scripts/repo_check.py",
        "python scripts/release_contract.py",
        "git diff --exit-code -- backend/uv.lock pnpm-lock.yaml packages/api-client/openapi.json packages/api-client/src/generated/client.ts",
        "ruff format --check",
        "ruff check",
        "mypy src",
        "pnpm --filter @nomadgrid/web e2e",
        "docker compose build api notification-worker notification-beat web",
    )
    for snippet in required_ci:
        if snippet not in ci:
            errors.append(f"CI release contract is missing: {snippet}")

    required_preflight = (
        "infra-status",
        "migrate",
        "migration-check",
        "api-client-check",
        "backend-check",
        "web-check",
        "web-e2e",
    )
    release_line = next(
        (line for line in makefile.splitlines() if line.startswith("release-preflight:")), ""
    )
    for target in required_preflight:
        if target not in release_line:
            errors.append(f"release-preflight omits required target: {target}")

    if errors:
        print("Release contract failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    latest_milestone = max(
        (int(_MILESTONE_TEST.fullmatch(path.name).group(1)) for path in milestone_tests),
        default=0,
    )
    print(
        "Release contract passed "
        f"(migration {head.name} -> {predecessor} rollback; M8-M{latest_milestone} tests wired)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
