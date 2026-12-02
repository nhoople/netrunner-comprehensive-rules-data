"""The release tag check (scripts/check_release_tags.py), which CI runs on the
real tags. Here it runs on throwaway repositories, so each case shows the
check failing on the break it guards. No network."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "check_release_tags", ROOT / "scripts" / "check_release_tags.py"
)
assert _spec and _spec.loader
check_release_tags = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_release_tags)
tags_off_branch = check_release_tags.tags_off_branch

ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, env=ENV, check=True, capture_output=True, text=True
    ).stdout.strip()


def commit(cwd: Path, message: str) -> str:
    (cwd / "file.txt").write_text(message)
    git(cwd, "add", "file.txt")
    git(cwd, "commit", "--quiet", "-m", message)
    return git(cwd, "rev-parse", "HEAD")


class ReleaseTagTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name)
        git(self.repo, "init", "--quiet", "--initial-branch=master")
        commit(self.repo, "first release")
        git(self.repo, "tag", "-a", "v26.01", "-m", "v26.01")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_passes_when_every_release_tag_is_on_master(self) -> None:
        commit(self.repo, "second release")
        git(self.repo, "tag", "v26.03")
        self.assertEqual(tags_off_branch(self.repo, "master", {}), [])

    def test_fails_a_tag_on_a_branch_head_master_never_merged(self) -> None:
        git(self.repo, "checkout", "--quiet", "-b", "claude/fix")
        head = commit(self.repo, "branch head")
        git(self.repo, "tag", "-a", "v26.02", "-m", "v26.02")
        git(self.repo, "checkout", "--quiet", "master")
        # The squash merge: the same change, as a different commit.
        commit(self.repo, "branch head (#1)")
        self.assertEqual(tags_off_branch(self.repo, "master", {}), [("v26.02", head)])

    def test_allows_a_known_tag_only_at_its_recorded_commit(self) -> None:
        git(self.repo, "checkout", "--quiet", "-b", "old")
        old = commit(self.repo, "old branch")
        git(self.repo, "tag", "v25.12")
        self.assertEqual(tags_off_branch(self.repo, "master", {"v25.12": old}), [])
        other = commit(self.repo, "moved")
        git(self.repo, "tag", "-f", "v25.12", other)
        self.assertEqual(tags_off_branch(self.repo, "master", {"v25.12": old}), [("v25.12", other)])

    def test_a_missing_branch_fails_rather_than_passes(self) -> None:
        with self.assertRaises(ValueError):
            tags_off_branch(self.repo, "origin/master", {})

    def test_knows_no_tag_off_master(self) -> None:
        # Adding a tag here needs Nathaniel's agreement in the PR.
        self.assertEqual(check_release_tags.KNOWN_OFF_MASTER, {})


if __name__ == "__main__":
    unittest.main()
