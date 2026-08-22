#!/usr/bin/env python3
"""Fail fast when required Milestone 0 development tools are missing or unsupported."""

from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Tool:
    name: str
    command: tuple[str, ...]
    required: bool = True


def run(tool: Tool) -> tuple[bool, str]:
    executable = shutil.which(tool.command[0])
    if executable is None:
        return False, "not found"
    result = subprocess.run(tool.command, capture_output=True, text=True, check=False)
    output = (result.stdout or result.stderr).strip().splitlines()
    return result.returncode == 0, output[0] if output else "available"


def main() -> int:
    if sys.version_info < (3, 13):
        print(f"FAIL python: need >=3.13, found {sys.version.split()[0]}")
        return 1

    print(f"OK   python: {sys.version.split()[0]}")
    tools = (
        Tool("node", ("node", "--version")),
        Tool("pnpm", ("pnpm", "--version")),
        Tool("docker", ("docker", "--version")),
        Tool("docker-compose", ("docker", "compose", "version")),
    )
    failed = False
    for tool in tools:
        ok, version = run(tool)
        print(f"{'OK  ' if ok else 'FAIL'} {tool.name}: {version}")
        failed = failed or (tool.required and not ok)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
