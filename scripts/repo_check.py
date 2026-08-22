#!/usr/bin/env python3
"""Repository-contract checks that require no third-party Python dependencies."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED = (
    "README.md", "CONTRIBUTING.md", "SECURITY.md", "THIRD_PARTY_NOTICES.md", ".env.example",
    "compose.yaml", "backend/pyproject.toml", "backend/src/nomadgrid/app.py", "backend/alembic.ini",
    "apps/api/README.md", "apps/web/package.json", "apps/web/src/app/page.tsx",
    "packages/api-client/package.json", "packages/api-client/src/generated/client.ts",
    "scripts/generate_api_client.py", "docs/BUILD_LOG.md", "docs/architecture/system-overview.md",
    "docs/architecture/domain-boundaries.md", "docs/architecture/data-flow.md", "docs/api/conventions.md",
    "docs/database/schema.md", "docs/database/migrations.md", "docs/security/threat-model.md",
    "docs/security/data-classification.md", "docs/runbooks/local-development.md", "docs/runbooks/deploy.md",
    "docs/runbooks/rollback.md", "docs/runbooks/database-restore.md", "docs/oss-inventory.md",
)

SUSPICIOUS_SECRET_PATTERNS = (
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
)


def main() -> int:
    errors: list[str] = []
    for relative in REQUIRED:
        if not (ROOT / relative).is_file():
            errors.append(f"missing required file: {relative}")

    if (ROOT / ".env").exists():
        errors.append(".env exists in the checkout; it must remain untracked")

    for path in ROOT.rglob("*"):
        if not path.is_file() or ".git" in path.parts or "node_modules" in path.parts or ".venv" in path.parts:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for pattern in SUSPICIOUS_SECRET_PATTERNS:
            if pattern.search(text):
                errors.append(f"possible committed secret in {path.relative_to(ROOT)}")

    if errors:
        print("Repository contract failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print(f"Repository contract passed ({len(REQUIRED)} required files verified).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
