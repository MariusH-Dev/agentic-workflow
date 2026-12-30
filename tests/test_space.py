"""Tests fuer tools/space.py mit falschem herdr, gh und docker."""
import json, os, re, unittest

from helpers import Env, jload, jlines, read
import space


APP = '''
name          = "app"
checkout      = "{checkout}"
base          = "main"
fetch         = {fetch}
branch_prefix = "feat/"
agent_key     = "app"
check         = "make test"
seed_link     = [".env"]
ports         = {{ web = 5173, api = 5000 }}
run           = ["dev --port {{web}} --api {{api}}"]
notes         = ["Regel X"]
'''


class Base(Env):
    def setUp(self):
        super().setUp()
        self.app = self.make_repo("app")
        self.write(self.app, ".env", "DEMO=1\n")  # nicht getrackter Seed
        self.add_repo_config("app", APP.format(checkout=self.app, fetch="false"))

    def stage2_space(self, slug="demo", *extra):
        self.space("stage1", slug, "--no-handoff")
        return self.space("stage2", slug, "app", "--no-handoff", *extra)


class Stage1(Base):
    def test_creates_space_and_herdr(self):
        out = self.space("stage1", "demo")
        path = os.path.join(self.root, "demo")
        st = self.state("demo")
        self.assertEqual((st["profile"], st["stage"], st["space_index"], st["schema"]), ("feature", 1, 0, 1))
        self.assertEqual(st["workspace_id"], out["workspace_id"])
        self.assertIsNone(st["closed"])
        self.assertEqual(st["events"][0]["cmd"], "stage1")
        ctx = read(os.path.join(path, "CONTEXT.md"))
        self.assertIn("# demo", ctx)
        self.assertIn("Profil: feature", ctx)
        create = self.calls("workspace", "create")[0]
        self.assertEqual(create[2:], ["--cwd", path, "--label", "demo", "--no-focus"])
        self.assertEqual(self.calls("tab", "rename")[0][3], "Plan")
        start = self.calls("agent", "start")[0]
        self.assertEqual(start[2:6], ["demo-orch", "--kind", "claude", "--pane"])
        self.assertEqual(st["agents"]["orch"]["name"], "demo-orch")
        self.assertEqual(self.calls("agent", "prompt"), [["agent", "prompt", "demo-orch", "/feature demo"]])
        self.assertFalse(os.path.exists(path + "/space.json.tmp"))

    def test_no_handoff_and_no_agents(self):
        self.space("stage1", "a", "--no-handoff")
        self.assertEqual(len(self.calls("agent", "start")), 1)
        self.assertEqual(self.calls("agent", "prompt"), [])
        self.clear_log()
        self.space("stage1", "b", "--no-agents")
        self.assertEqual(self.calls("agent"), [])
        self.assertEqual(len(self.calls("workspace", "create")), 1)
        self.assertEqual(self.state("b")["agents"], {})
        self.assertEqual(self.state("b")["space_index"], 1)

    def test_refuses_duplicate(self):
        self.space("stage1", "demo", "--no-agents")
        out = self.space("stage1", "demo", "--no-agents", expect=1)
        self.assertTrue(out["abbruch"])
        self.assertTrue(any("existiert" in p for p in out["probleme"]))

    def test_refuses_open_workspace(self):
        self.herdr_set(workspaces=[{"workspace_id": "w9", "label": "taken"}])
        out = self.space("stage1", "taken", expect=1)
        self.assertTrue(any("Workspace" in p for p in out["probleme"]))
        self.assertFalse(os.path.exists(os.path.join(self.root, "taken")))

    def test_warning_threshold(self):
        self.warn = 2
        self.write_config()
        self.assertNotIn("warnung", self.space("stage1", "a", "--no-agents"))
        out = self.space("stage1", "b", "--no-agents")
        self.assertIn("warnung", out)
        self.assertTrue(os.path.exists(os.path.join(self.root, "b", "space.json")))

    def test_busy_pane_retry_and_not_ready(self):
        self.herdr_set(busy={"demo-orch": 1})
        self.space("stage1", "demo")
        self.assertEqual(len(self.calls("agent", "start")), 2)
        self.assertEqual(len(self.calls("agent", "prompt")), 1)
        self.herdr_set(not_ready=["late-orch"])
        out = self.space("stage1", "late")
        self.assertTrue(any("agent_not_ready" in w for w in out["warnungen"]))
        self.assertFalse(any(c[2] == "late-orch" for c in self.calls("agent", "prompt")))

    def test_long_slug_agent_name(self):
        slug = "1234-ein-wirklich-sehr-langer-feature-slug"
        self.space("stage1", slug, "--no-handoff")
        self.assertRegex(self.state(slug)["agents"]["orch"]["name"], r"^[a-z][a-z0-9_-]{0,31}$")

    def test_bad_slug_is_usage_error(self):
        self.space("stage1", "../x", expect=2)


class AgentNames(unittest.TestCase):
    def test_sanitize(self):
        rx = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
        self.assertEqual(space.agent_name("demo", "orch"), "demo-orch")
        cases = [("Mein_Feature.Ü-Test", "app"), ("123-start", "orch"), ("x" * 80, "app-rev"),
                 ("a--b--", "lb-rev"), ("---", "orch"), ("feature-mit-sehr-langem-namen-ueber-alles", "backend-rev")]
        for slug, sfx in cases:
            name = space.agent_name(slug, sfx)
            self.assertRegex(name, rx, (slug, sfx))
            self.assertTrue(name.endswith("-" + sfx), name)
        self.assertEqual(len(space.agent_name("x" * 80, "app-rev")), 32)
        self.assertTrue(space.agent_name("123-start", "orch").startswith("s"))


class Stage2(Base):
    def test_materializes(self):
        lib = self.make_repo("lib")
        self.add_repo_config("lib", f'checkout = "{lib}"\nagent_key = "lb"\n')
        self.space("stage1", "demo", "--no-handoff")
        self.clear_log()
        out = self.space("stage2", "demo", "app", "lib", "--dec", "dec/12.md")
        path = os.path.join(self.root, "demo")
        st = self.state("demo")
        self.assertEqual(st["stage"], 2)
        self.assertEqual(st["dec"], os.path.abspath("dec/12.md"))
        app = st["repos"]["app"]
        wt = os.path.join(path, "app")
        self.assertEqual((app["worktree"], app["branch"], app["base"]), (wt, "feat/demo", "main"))
        self.assertEqual(self.git(wt, "branch", "--show-current"), "feat/demo")
        self.assertIsNone(app["stacked_on"])
        self.assertEqual(st["repos"]["lib"]["branch"], "demo")
        # Ports: Index 0 -> +100, 5273 reserviert -> 5274
        self.assertEqual(app["ports"], {"web": 5274, "api": 5100})
        # Seed
        self.assertTrue(os.path.islink(os.path.join(wt, ".env")))
        # CLAUDE.local.md und exclude
        local = read(os.path.join(wt, "CLAUDE.local.md"))
        for s in ("feat/demo", "../CONTEXT.md", "5274", "dev --port 5274 --api 5100", "make test",
                  "Regel X", "pushe nie", "demo-app-rev"):
            self.assertIn(s, local)
        exclude = self.git(wt, "rev-parse", "--git-path", "info/exclude")
        exclude = exclude if os.path.isabs(exclude) else os.path.join(wt, exclude)
        self.assertIn("/CLAUDE.local.md", read(exclude).splitlines())
        self.assertIn("/.env", read(exclude).splitlines())
        self.assertEqual(self.git(wt, "status", "--porcelain"), "")
        # Agenten
        ag = st["agents"]
        self.assertEqual((ag["app"]["name"], ag["app"]["kind"], ag["app"]["role"]), ("demo-app", "claude", "worker"))
        self.assertEqual((ag["app-rev"]["name"], ag["app-rev"]["kind"]), ("demo-app-rev", "codex"))
        self.assertEqual(ag["lb"]["name"], "demo-lb")
        self.assertEqual(ag["lb-rev"]["repo"], "lib")
        self.assertIn("orch", ag)
        labels = [c[c.index("--label") + 1] for c in self.calls("tab", "create")]
        self.assertEqual(labels, ["Build", "Review"])
        self.assertEqual(len(self.calls("pane", "split")), 2)
        starts = {c[2]: c[4] for c in self.calls("agent", "start")}
        self.assertEqual(starts, {"demo-app": "claude", "demo-lb": "claude",
                                  "demo-app-rev": "codex", "demo-lb-rev": "codex"})
        self.assertEqual(self.calls("agent", "prompt"), [["agent", "prompt", "demo-orch", "/feature demo"]])
        self.assertEqual(st["events"][-1]["cmd"], "stage2")
        self.assertEqual(out["stage"], 2)

    def test_space_index_offset(self):
        self.space("stage1", "first", "--no-agents")
        self.space("stage1", "demo", "--no-handoff")
        self.space("stage2", "demo", "app", "--no-agents")
        self.assertEqual(self.state("demo")["repos"]["app"]["ports"], {"web": 5373, "api": 5200})

    def test_stacked_base(self):
        self.git(self.app, "checkout", "-q", "-b", "pred")
        self.commit(self.app, "pred.py", "y = 2\n")
        tip = self.git(self.app, "rev-parse", "pred")
        self.git(self.app, "checkout", "-q", "main")
        self.stage2_space("demo", "--base", "pred", "--base-story", "12")
        app = self.state("demo")["repos"]["app"]
        self.assertEqual(app["stacked_on"], {"branch": "pred", "story": "12", "commit": tip})
        self.assertEqual(app["base"], "main")
        self.assertEqual(self.git(app["worktree"], "rev-parse", "HEAD"), tip)

    def test_refuses_not_stage1(self):
        self.stage2_space()
        out = self.space("stage2", "demo", "app", expect=1)
        self.assertTrue(out["abbruch"])
        self.space("solo", "app", "fix", "--no-agents")
        self.space("stage2", "fix", "app", expect=1)
        self.space("stage2", "missing", "app", expect=1)

    def test_unknown_repo(self):
        self.space("stage1", "demo", "--no-agents")
        self.space("stage2", "demo", "nope", expect=2)

    def test_adopts_existing_worktree(self):
        self.space("stage1", "demo", "--no-agents")
        self.git(self.app, "worktree", "add", "-q", "-b", "feat/demo", os.path.join(self.root, "demo", "app"))
        out = self.space("stage2", "demo", "app", "--no-agents")
        self.assertTrue(any("uebernommen" in n for n in out["notes"]))

    def test_overlay_and_db(self):
        ov = os.path.join(self.tmp, "overlays", "app")
        self.write(ov, "GLOSSARY.md", "# Glossar\n")
        self.commit(self.app, "appsettings.json",
                    json.dumps({"ConnectionStrings": {"Default": "Host=x;Database=appdb;Username=u"}}))
        self.repos_toml = self.repos_toml.replace('notes         = ["Regel X"]',
            'notes = ["Regel X"]\nagent_docs = "overlay"\n'
            'db = { engine = "postgres", container = "pg", settings = "appsettings.json", key = "Default" }')
        self.write_config()
        self.stage2_space()
        app = self.state("demo")["repos"]["app"]
        self.assertTrue(os.path.islink(os.path.join(app["worktree"], "GLOSSARY.md")))
        self.assertEqual(app["db"]["name"], "appdb_demo")
        self.assertTrue(app["db"]["created"])
        docker = jlines(self.env["FAKE_DOCKER_LOG"])
        self.assertTrue(any("createdb" in c and "appdb_demo" in c for c in docker))
        # teardown loescht die DB
        self.space("teardown", "demo")
        docker = jlines(self.env["FAKE_DOCKER_LOG"])
        self.assertTrue(any(any("DROP DATABASE" in x for x in c) for c in docker))


class Solo(Base):
    def test_single_stage(self):
        out = self.space("solo", "app", "fix1")
        st = self.state("fix1")
        self.assertEqual((st["profile"], st["stage"]), ("solo", "single"))
        self.assertIn("Profil: solo", read(os.path.join(self.root, "fix1", "CONTEXT.md")))
        self.assertEqual(self.git(st["repos"]["app"]["worktree"], "branch", "--show-current"), "feat/fix1")
        self.assertEqual(list(st["agents"]), ["app"])
        self.assertEqual(st["agents"]["app"]["name"], "fix1-app")
        self.assertEqual(self.calls("tab", "rename")[0][3], "Fix")
        self.assertEqual(self.calls("pane", "split"), [])
        self.assertEqual(self.calls("agent", "prompt"), [])
        create = self.calls("workspace", "create")[0]
        self.assertEqual(create[3], st["repos"]["app"]["worktree"])
        self.assertNotIn("-rev", read(os.path.join(st["repos"]["app"]["worktree"], "CLAUDE.local.md")))
        self.assertEqual(out["workspace_id"], st["workspace_id"])

    def test_review(self):
        self.space("solo", "app", "fix2", "--review")
        ag = self.state("fix2")["agents"]
        self.assertEqual((ag["app-rev"]["name"], ag["app-rev"]["kind"], ag["app-rev"]["role"]),
                         ("fix2-app-rev", "codex", "reviewer"))
        split = self.calls("pane", "split")[0]
        self.assertIn("right", split)

    def test_refuses_duplicate(self):
        self.space("solo", "app", "fix", "--no-agents")
        self.space("solo", "app", "fix", "--no-agents", expect=1)


class Context(Base):
    def test_patterns(self):
        p = space.parse_context
        self.assertEqual(p("Opus · 12% context left"), 88)
        self.assertEqual(p("Context left until auto-compact: 30%"), 70)
        self.assertEqual(p("context: 45% used"), 45)
        self.assertEqual(p("CONTEXT 45% USED"), 45)
        self.assertEqual(p("token usage 17% used"), 17)
        self.assertEqual(p("ctx: 33%"), 33)
        self.assertEqual(p("ctx 7%"), 7)
        self.assertIsNone(p("nichts hier, 50 Prozent"))
        self.assertEqual(p("10% used\n...\n80% context left"), 20)

    def test_cli(self):
        self.space("stage1", "demo", "--no-handoff")
        self.herdr_set(screen="bla\n  58% context left  \n")
        out = self.space("context", "demo")
        self.assertEqual(out, {"agent": "demo-orch", "used_percent": 42, "threshold": 40,
                               "over": True, "quelle": "bildschirm"})
        self.assertEqual(self.calls("agent", "read")[0], ["agent", "read", "demo-orch", "--source", "visible"])
        self.assertEqual(self.state("demo")["events"][-1]["detail"], {"agent": "demo-orch", "used_percent": 42})
        self.herdr_set(screen="leer")
        out = self.space("context", "demo", "--agent", "demo-x")
        self.assertIsNone(out["used_percent"])
        self.assertIsNone(out["over"])
        self.assertIn("hinweis", out)

    def test_default_worker_in_solo(self):
        self.space("solo", "app", "fix")
        self.herdr_set(screen="ctx: 10%")
        out = self.space("context", "fix")
        self.assertEqual((out["agent"], out["over"]), ("fix-app", False))


class Recycle(Base):
    def test_claude_worker(self):
        self.stage2_space()
        self.clear_log()
        out = self.space("recycle", "demo", "app")
        prompts = self.calls("agent", "prompt")
        self.assertEqual(prompts[0][:4], ["agent", "prompt", "demo-app", "/clear"])
        self.assertIn("--wait", prompts[0])
        self.assertIn(os.path.join(self.root, "demo", "app"), prompts[1][3])
        self.assertIn("../CONTEXT.md", prompts[1][3])
        self.assertEqual(out["kind"], "claude")
        self.assertEqual(self.state("demo")["events"][-1]["detail"],
                         {"agent": "demo-app", "rolle": "app", "kind": "claude"})

    def test_codex_reviewer(self):
        self.stage2_space()
        self.clear_log()
        self.space("recycle", "demo", "app-rev")
        prompts = self.calls("agent", "prompt")
        self.assertEqual([p[3] for p in prompts], ["/new", space.CODEX_PLACEHOLDER])
        self.assertIn("--wait", prompts[0])

    def test_orchestrator(self):
        self.space("stage1", "demo", "--no-handoff")
        self.herdr_set(agents={"demo-orch": "done"})
        self.space("recycle", "demo", "orch")
        self.assertEqual([p[3] for p in self.calls("agent", "prompt")], ["/clear", "/feature demo"])

    def test_orchestrator_bug_space(self):
        self.space("stage1", "demo", "--no-handoff")
        ctx = os.path.join(self.root, "demo", "CONTEXT.md")
        with open(ctx, "a", encoding="utf-8") as f:
            f.write("\nBug: 7\n")
        self.herdr_set(agents={"demo-orch": "idle"})
        self.space("recycle", "demo", "orch")
        self.assertEqual([p[3] for p in self.calls("agent", "prompt")], ["/clear", "/bugfix demo"])

    def test_refuses_busy(self):
        self.stage2_space()
        self.herdr_set(agents={"demo-app": "working"})
        self.clear_log()
        out = self.space("recycle", "demo", "app", expect=1)
        self.assertIn("working", out["probleme"][0])
        self.assertEqual(self.calls("agent", "prompt"), [])
        self.space("recycle", "demo", "nope", expect=1)


class Teardown(Base):
    def wt(self):
        return os.path.join(self.root, "demo", "app")

    def assert_archived(self, ws):
        archive = os.path.join(self.root, ".archive", "demo")
        self.assertFalse(os.path.exists(os.path.join(self.root, "demo")))
        st = jload(os.path.join(archive, "space.json"))
        self.assertIsNotNone(st["closed"])
        self.assertEqual(st["events"][-1]["cmd"], "teardown")
        self.assertTrue(os.path.exists(os.path.join(archive, "CONTEXT.md")))
        self.assertFalse(os.path.exists(os.path.join(archive, "app")))
        self.assertEqual(self.calls("workspace", "close"), [["workspace", "close", ws]])
        self.assertNotIn(self.wt(), self.git(self.app, "worktree", "list"))
        return st

    def test_refuses_dirty(self):
        self.stage2_space()
        self.write(self.wt(), "neu.txt", "x")
        out = self.space("teardown", "demo", expect=1)
        self.assertEqual(len(out["probleme"]), 1)
        self.assertIn("uncommittet", out["probleme"][0])
        self.assertTrue(os.path.isdir(self.wt()))

    def test_refuses_unmerged(self):
        self.stage2_space()
        self.commit(self.wt())
        out = self.space("teardown", "demo", expect=1)
        self.assertTrue(any("nicht in main gemergt" in p for p in out["probleme"]))
        self.assertEqual(self.calls("workspace", "close"), [])

    def test_merged(self):
        self.stage2_space()
        ws = self.state("demo")["workspace_id"]
        self.commit(self.wt())
        self.git(self.app, "merge", "-q", "feat/demo")
        out = self.space("teardown", "demo")
        st = self.assert_archived(ws)
        self.assertEqual([(g["gate"], g["ergebnis"], g["by"]) for g in st["gates"]], [("G13", "pass", "skript")])
        self.assertEqual(self.git(self.app, "branch", "--list", "feat/demo"), "")
        self.assertTrue(os.path.exists(os.path.join(self.app, ".env")))  # Seed-Quelle bleibt
        self.assertEqual(out["probleme"], [])

    def test_force(self):
        self.stage2_space()
        ws = self.state("demo")["workspace_id"]
        self.commit(self.wt())
        self.write(self.wt(), "dreck.txt", "x")
        out = self.space("teardown", "demo", "--force")
        self.assertEqual(len(out["probleme"]), 2)
        st = self.assert_archived(ws)
        self.assertEqual(st["gates"][-1]["ergebnis"], "skip")
        self.assertIn("--force", st["gates"][-1]["note"])
        self.assertEqual(self.git(self.app, "branch", "--list", "feat/demo").strip("* "), "feat/demo")

    def test_stage1_only(self):
        self.space("stage1", "demo", "--no-agents")
        self.space("teardown", "demo")
        self.assertTrue(os.path.exists(os.path.join(self.root, ".archive", "demo", "space.json")))

    def test_remote_squash_and_unpushed(self):
        self.add_origin(self.app)
        self.repos_toml = self.repos_toml.replace("fetch         = false", "fetch         = true")
        self.write_config()
        self.stage2_space()
        self.commit(self.wt())
        self.git(self.wt(), "push", "-q", "origin", "feat/demo")
        self.git(self.app, "merge", "-q", "--squash", "feat/demo")
        self.git(self.app, "commit", "-q", "-m", "squash")
        # ohne PR-Status: nicht gemergt
        out = self.space("teardown", "demo", expect=1)
        self.assertTrue(any("gemergt" in p for p in out["probleme"]))
        # ungepushter Commit
        self.env["FAKE_GH_STATE"] = "MERGED"
        self.commit(self.wt(), "spaet.py", "z = 3\n")
        out = self.space("teardown", "demo", expect=1)
        self.assertEqual(len(out["probleme"]), 1)
        self.assertIn("ungepusht", out["probleme"][0])
        self.git(self.wt(), "push", "-q", "origin", "feat/demo")
        self.space("teardown", "demo")
        self.assertEqual(self.git(self.app, "branch", "--list", "feat/demo"), "")
        gh = jlines(self.env["FAKE_GH_LOG"])
        self.assertEqual(gh[-1], ["pr", "view", "feat/demo", "--json", "state"])


class ListStatus(Base):
    def test_list_and_status(self):
        self.stage2_space()
        self.space("solo", "app", "fix", "--no-agents")
        spaces = {s["slug"]: s for s in self.space("list")["spaces"]}
        self.assertEqual(set(spaces), {"demo", "fix"})
        self.assertEqual((spaces["demo"]["profile"], spaces["demo"]["stage"]), ("feature", 2))
        self.assertEqual(spaces["demo"]["branches"], ["feat/demo"])
        self.assertEqual(spaces["fix"]["stage"], "single")
        self.herdr_set(agents={"demo-app": "working"})
        st = self.space("status", "demo")
        self.assertEqual(st["space"]["slug"], "demo")
        self.assertEqual(st["live"]["app"]["status"], "working")
        self.space("teardown", "fix")
        self.assertEqual([s["slug"] for s in self.space("list")["spaces"]], ["demo"])
        all_ = {s["slug"]: s for s in self.space("list", "--all")["spaces"]}
        self.assertIsNotNone(all_["fix"]["closed"])
        self.assertIsNotNone(self.space("status", "fix")["space"]["closed"])


if __name__ == "__main__":
    unittest.main()
