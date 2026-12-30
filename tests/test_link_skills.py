"""Install the real skills into an isolated home, preserving unrelated installations."""

import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "link-skills.sh"


class LinkSkills(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="skill links ")
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.claude = self.home / ".claude" / "skills"
        self.codex = self.home / ".agents" / "skills"

    def invoke(self, *args, success=True):
        result = subprocess.run(
            [SCRIPT, *args],
            env={"PATH": os.environ["PATH"], "HOME": str(self.home)},
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)

    def test_round_trip_and_removed_skill(self):
        self.invoke()
        obsolete = self.claude / "retired"
        obsolete.symlink_to(ROOT / "skills" / "retired")
        self.invoke()
        self.assertFalse(obsolete.is_symlink())
        skills = {path.parent.name: path.parent for path in (ROOT / "skills").glob("*/SKILL.md")}
        self.assertIn("review", skills)
        for dest in (self.claude, self.codex):
            self.assertEqual({link.name: link.readlink() for link in dest.iterdir()}, skills)
        self.invoke("--unlink")
        self.invoke("--unlink")
        for dest in (self.claude, self.codex):
            self.assertFalse(list(dest.iterdir()))

    def test_foreign_links_survive_both_operations(self):
        self.codex.mkdir(parents=True)
        other = self.home / "other"
        other.mkdir()
        (self.codex / "review").symlink_to(other)
        (self.codex / "pr").symlink_to(other / "missing")
        self.invoke(success=False)
        self.assertFalse(self.claude.exists())
        self.invoke("--unlink")
        self.assertEqual((self.codex / "review").readlink(), other)
        self.assertEqual((self.codex / "pr").readlink(), other / "missing")

    def test_existing_directory_blocks_both_installs(self):
        (self.codex / "review").mkdir(parents=True)
        self.invoke(success=False)
        self.assertFalse(self.claude.exists())
        self.assertEqual(list(self.codex.iterdir()), [self.codex / "review"])

    def test_unlink_before_install_creates_no_directories(self):
        self.invoke("--unlink")
        self.assertFalse(list(self.home.iterdir()))

    def test_misspelled_argument_does_not_install(self):
        self.invoke("--unlik", success=False)
        self.assertFalse(list(self.home.iterdir()))
