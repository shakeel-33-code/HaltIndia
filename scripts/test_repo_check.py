from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from repo_check import _unpinned_action_refs


class RepositoryContractEnvTests(unittest.TestCase):
    def test_untracked_env_is_allowed_but_tracked_env_is_detected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            (root / ".env").write_text("LOCAL_ONLY=yes\n", encoding="utf-8")

            untracked = subprocess.run(
                ["git", "ls-files", "--error-unmatch", "--", ".env"],
                cwd=root,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self.assertNotEqual(untracked.returncode, 0)

            subprocess.run(["git", "add", ".env"], cwd=root, check=True)
            tracked = subprocess.run(
                ["git", "ls-files", "--error-unmatch", "--", ".env"],
                cwd=root,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self.assertEqual(tracked.returncode, 0)

    def test_mutable_github_action_refs_are_rejected(self) -> None:
        text = "steps:\n  - uses: actions/checkout@v4\n"
        self.assertEqual(_unpinned_action_refs(text), ["actions/checkout@v4"])

    def test_immutable_github_action_refs_and_local_actions_are_allowed(self) -> None:
        sha = "11d5960a326750d5838078e36cf38b85af677262"
        text = f"steps:\n  - uses: actions/checkout@{sha}\n  - uses: ./local-action\n"
        self.assertEqual(_unpinned_action_refs(text), [])


if __name__ == "__main__":
    unittest.main()
