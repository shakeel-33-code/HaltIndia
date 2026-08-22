from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path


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


if __name__ == "__main__":
    unittest.main()
