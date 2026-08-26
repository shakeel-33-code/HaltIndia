#!/usr/bin/env python3
"""Repository-contract checks that require no third-party Python dependencies."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED = (
    "README.md", "CONTRIBUTING.md", "SECURITY.md", "THIRD_PARTY_NOTICES.md", ".env.example",
    "compose.yaml", "backend/pyproject.toml", "backend/src/nomadgrid/app.py", "backend/alembic.ini",
    "apps/api/README.md", "apps/web/package.json", "apps/web/src/app/page.tsx",
    "packages/api-client/package.json", "packages/api-client/src/generated/client.ts",
    "scripts/generate_api_client.py", "scripts/release_contract.py", "docs/BUILD_LOG.md",
    "docs/architecture/system-overview.md", "docs/architecture/domain-boundaries.md",
    "docs/architecture/data-flow.md", "docs/api/conventions.md", "docs/database/schema.md",
    "docs/database/migrations.md", "docs/security/threat-model.md",
    "docs/security/data-classification.md", "docs/runbooks/local-development.md",
    "docs/runbooks/deploy.md", "docs/runbooks/rollback.md", "docs/runbooks/database-restore.md",
    "docs/runbooks/production-experience-release.md", "docs/oss-inventory.md",
)

FORBIDDEN_TEMPORARY_FILES = (
    ".github/workflows/m18-fix.yml",
    ".github/workflows/m20-sync.yml",
    "scripts/m18_fix.py",
)

SUSPICIOUS_SECRET_PATTERNS = (
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
)
_ACTION_REF = re.compile(r"\buses:\s*([^\s#]+)")
_IMMUTABLE_ACTION = re.compile(r"^[^@\s]+@[0-9a-fA-F]{40}$")


def _tracked_files() -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    return [ROOT / item.decode() for item in result.stdout.split(b"\0") if item]


def _is_tracked(relative: str) -> bool:
    result = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", relative],
        cwd=ROOT,
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0


def _unpinned_action_refs(text: str) -> list[str]:
    refs: list[str] = []
    for match in _ACTION_REF.finditer(text):
        ref = match.group(1)
        if ref.startswith("./") or ref.startswith("docker://"):
            continue
        if not _IMMUTABLE_ACTION.fullmatch(ref):
            refs.append(ref)
    return refs


def main() -> int:
    errors: list[str] = []
    for relative in REQUIRED:
        if not (ROOT / relative).is_file():
            errors.append(f"missing required file: {relative}")

    for relative in FORBIDDEN_TEMPORARY_FILES:
        if _is_tracked(relative):
            errors.append(f"obsolete temporary milestone artifact is tracked: {relative}")

    if _is_tracked(".env"):
        errors.append(".env is Git-tracked; local environment files must never be committed")

    for path in _tracked_files():
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for pattern in SUSPICIOUS_SECRET_PATTERNS:
            if pattern.search(text):
                errors.append(f"possible committed secret in {path.relative_to(ROOT)}")
        relative = path.relative_to(ROOT)
        if relative.parts[:2] == (".github", "workflows") and relative.suffix in {".yml", ".yaml"}:
            for ref in _unpinned_action_refs(text):
                errors.append(f"mutable GitHub Action reference in {relative}: {ref}")

    if errors:
        print("Repository contract failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print(f"Repository contract passed ({len(REQUIRED)} required files verified).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
