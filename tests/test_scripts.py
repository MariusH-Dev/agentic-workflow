"""Tests fuer scripts/pr_size.py und scripts/overlay.py mit config/workflow.toml."""
import json, os, unittest

from helpers import Env, ROOT, read

PR_SIZE = os.path.join(ROOT, "scripts", "pr_size.py")
OVERLAY = os.path.join(ROOT, "scripts", "overlay.py")


class Scripts(Env):
    def setUp(self):
        super().setUp()
        self.app = self.make_repo("app")
        self.add_repo_config("app", f'checkout = "{self.app}"\nbase = "main"\n')

    def worktree(self, profile):
        """<space>/app mit 100 Zeilen Code; space.json nur, wenn profile gesetzt ist."""
        space = os.path.join(self.tmp, "spaces", profile or "ohne")
        os.makedirs(space)
        if profile:
            with open(os.path.join(space, "space.json"), "w") as f:
                json.dump({"schema": 1, "profile": profile, "repos": {}}, f)
        wt = os.path.join(space, "app")
        self.git(self.app, "worktree", "add", "-q", "-b", f"b-{profile}", wt)
        self.commit(wt, "src/code.py", "x = 1\n" * 100)
        self.commit(wt, "tests/test_code.py", "y = 1\n" * 30)
        return wt

    def pr_size(self, wt, *args):
        code, data, r = self.run_cli(PR_SIZE, wt, *args)
        self.assertEqual(code, 0, r.stderr)
        return data

    def test_pr_size_solo_budget(self):
        out = self.pr_size(self.worktree("solo"), "--tickets", "2")
        self.assertEqual((out["profil"], out["repo"], out["basis"]), ("solo", "app", "main"))
        self.assertEqual((out["budget_zeilen"], out["budget_tickets"]), (60, 1))
        self.assertEqual(out["zeilen"]["code"], 100)
        self.assertEqual(out["zeilen"]["tests"], 30)
        self.assertTrue(out["ueber_budget"])

    def test_pr_size_feature_budget(self):
        out = self.pr_size(self.worktree("feature"), "--tickets", "2")
        self.assertEqual((out["profil"], out["budget_zeilen"], out["budget_tickets"]), ("feature", 800, 5))
        self.assertFalse(out["ueber_budget"])

    def test_pr_size_defaults_without_space(self):
        out = self.pr_size(self.worktree(None))
        self.assertEqual((out["profil"], out["budget_zeilen"]), (None, 800))

    def test_pr_size_repo_overrides_profile(self):
        self.repos_toml += "pr_budget_lines = 120\n"
        self.write_config()
        out = self.pr_size(self.worktree("solo"))
        self.assertEqual((out["budget_zeilen"], out["budget_tickets"]), (120, 1))
        self.assertFalse(out["ueber_budget"])

    def test_overlay_link_status_commit(self):
        self.repos_toml += 'agent_docs = "overlay"\n'
        self.write_config()
        self.write(os.path.join(self.tmp, "overlays", "app"), "GLOSSARY.md", "# Glossar\n")
        wt = self.worktree("feature")
        code, out, r = self.run_cli(OVERLAY, "link", wt)
        self.assertEqual(code, 0, r.stderr)
        self.assertEqual((out["repo"], out["profile"], out["linked"]), ("app", "feature", ["GLOSSARY.md"]))
        self.assertIn("/GLOSSARY.md", read(out["exclude"]))
        _, st, _ = self.run_cli(OVERLAY, "status", wt)
        self.assertEqual(st["paths"]["GLOSSARY.md"], "link")
        _, out, _ = self.run_cli(OVERLAY, "commit", wt)
        self.assertEqual(out["copied"], ["GLOSSARY.md"])
        self.assertIn("config/workflow.toml", out["next"])
        self.assertFalse(os.path.islink(os.path.join(wt, "GLOSSARY.md")))

    def test_overlay_committed_default(self):
        wt = self.worktree("solo")
        code, out, _ = self.run_cli(OVERLAY, "link", wt)
        self.assertEqual(code, 0)
        self.assertEqual((out["agent_docs"], out["linked"]), ("committed", []))

    def test_overlay_unknown_repo(self):
        other = self.make_repo("other")
        code, _, r = self.run_cli(OVERLAY, "status", other)
        self.assertNotEqual(code, 0)
        self.assertIn("repo_not_in_config", r.stderr)


class RealConfig(unittest.TestCase):
    def test_parses(self):
        import tomllib
        with open(os.path.join(ROOT, "config", "workflow.toml"), "rb") as f:
            cfg = tomllib.load(f)
        self.assertEqual(cfg["profiles"]["solo"]["pr_budget_tickets"], 1)
        self.assertEqual(cfg["layout"]["context_threshold"], 40)
        self.assertIsInstance(cfg["repos"], dict)


if __name__ == "__main__":
    unittest.main()
