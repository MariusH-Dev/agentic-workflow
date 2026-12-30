"""Tests fuer tools/gh_tracker.py mit falschem gh (nie das echte GitHub)."""
import json, os, unittest

from helpers import CONFIG, Env, FAKE_GH_TRACKER, ROOT, jload, jlines, read, write_exe

TRACKER = os.path.join(ROOT, "tools", "gh_tracker.py")

SPEC = "# Demo-Story\n\nAls Nutzer will ich X.\n"
T1 = "# Erstes Ticket\n\n**Blocked by:** None\n**Status:** ready-for-agent\n\nTun.\n"
T2 = "# Zweites Ticket\n\n**Blocked by:** 01\n**Status:** ready-for-agent\n\nDanach.\n"
BUG = "# Absturz beim Speichern\n\n**Blocked by:** None\n**Status:** ready-for-agent\n"
PROJECT = {"id": "PVT_7", "fields": [
    {"id": "F_title", "name": "Title", "type": "ProjectV2Field"},
    {"id": "F_status", "name": "Status", "type": "ProjectV2SingleSelectField",
     "options": [{"id": "O_todo", "name": "Todo"}, {"id": "O_prog", "name": "In Progress"},
                 {"id": "O_done", "name": "Done"}]}]}
SCOPE_ERR = ("error: your authentication token is missing required scopes [project read:project]\n"
             "To request it, run:  gh auth refresh -s project")


class Base(Env):
    tracker = "github"
    project = None

    def setUp(self):
        super().setUp()
        write_exe(os.path.join(self.bin, "gh"), FAKE_GH_TRACKER)
        self.ght = os.path.join(self.tmp, "ght-state.json")
        self.gh_log = self.env["FAKE_GH_LOG"]
        self.env["FAKE_GHT_STATE"] = self.ght
        self.add_repo_config("app", 'name = "app"\nbase = "main"\nbranch_prefix = "feat/"\ngithub = "o/app"\n')
        self.sp = os.path.join(self.root, "demo")
        os.makedirs(self.sp)
        with open(os.path.join(self.sp, "space.json"), "w") as f:
            json.dump({"slug": "demo", "profile": "feature",
                       "repos": {"app": {"branch": "feat/demo", "base": "main"}}}, f)

    def write_config(self):
        prof = f'tracker           = "{self.tracker}"'
        if self.project:
            prof += f"\ngithub_project    = {self.project}"
        text = CONFIG.format(root=self.root, warn=self.warn).replace(
            '[profiles.feature]\ntracker           = "local"', "[profiles.feature]\n" + prof, 1)
        with open(self.cfg_path, "w") as f:
            f.write(text + self.repos_toml)

    def story_space(self):
        self.write(self.sp, "spec.md", SPEC)
        self.write(self.sp, "tickets/01-erstes.md", T1)
        self.write(self.sp, "tickets/02-zweites.md", T2)

    def gh_state(self):
        return jload(self.ght) if os.path.exists(self.ght) else {}

    def gh_set(self, **kw):
        st = self.gh_state()
        st.update(kw)
        with open(self.ght, "w") as f:
            json.dump(st, f)

    def gh_calls(self, *prefix):
        return [c for c in jlines(self.gh_log) if c[:len(prefix)] == list(prefix)]

    def clear_gh_log(self):
        if os.path.exists(self.gh_log):
            os.remove(self.gh_log)

    def tr(self, *args, expect=0):
        code, data, r = self.run_cli(TRACKER, *args)
        self.assertEqual(code, expect, f"{args}: stdout={r.stdout} stderr={r.stderr}")
        return data

    def mapping(self):
        return jload(os.path.join(self.sp, "tracker.json"))

    def issue(self, n):
        return self.gh_state()["issues"][str(n)]


class Labels(Base):
    def test_idempotent(self):
        self.gh_set(labels=["story"])
        out = self.tr("labels", "app")
        self.assertEqual(len(out["angelegt"]), 5)
        self.assertNotIn("story", out["angelegt"])
        self.assertEqual(self.tr("labels", "app")["angelegt"], [])
        self.assertEqual(len(self.gh_calls("label", "create")), 5)
        self.assertEqual(self.gh_calls("label", "create")[0][3:5], ["-R", "o/app"])

    def test_repo_without_github(self):
        self.add_repo_config("other", 'name = "other"\n')
        out = self.tr("labels", "other", expect=2)
        self.assertIn("github", out["fehler"])


class Publish(Base):
    def setUp(self):
        super().setUp()
        self.story_space()

    def creates(self):
        return self.gh_calls("api", "-X", "POST", "repos/o/app/issues")

    def test_private_ticket_stops_entire_batch_before_gh(self):
        address = "person" + "@" + "team.invalid"
        self.write(self.sp, "tickets/03-private.md", "# Contact\n" + address)
        result = self.tr("publish", "demo", "app", expect=1)
        self.assertIn("email", str(result))
        self.assertNotIn(address, str(result))
        self.assertEqual(jlines(self.gh_log), [])

    def test_creates_once_then_updates(self):
        out = self.tr("publish", "demo", "app")
        self.assertEqual(out["angelegt"], ["story", "01", "02"])
        m = self.mapping()
        story, t1, t2 = m["story"], m["tickets"]["01"], m["tickets"]["02"]
        self.assertEqual(m["repo"], "o/app")
        s = self.issue(story)
        self.assertEqual(s["title"], "Demo-Story")
        self.assertEqual(s["labels"], ["story"])
        self.assertIn("<!-- wf:demo:story -->", s["body"])
        self.assertEqual(sorted(self.issue(t1)["labels"]), ["status:ready-for-agent", "ticket"])
        self.assertIn("<!-- wf:demo:02 -->", self.issue(t2)["body"])
        self.assertFalse(any(n.startswith("tracker.json.tmp") for n in os.listdir(self.sp)))

        self.clear_gh_log()
        out = self.tr("publish", "demo", "app")
        self.assertEqual((out["angelegt"], out["aktualisiert"]), ([], {}))
        self.assertEqual(self.creates(), [])
        self.assertEqual(self.gh_calls("issue", "edit"), [])
        self.assertEqual(len(self.gh_state()["issues"]), 3)

        self.write(self.sp, "tickets/02-zweites.md", T2.replace("Danach.", "Danach, genauer."))
        self.clear_gh_log()
        out = self.tr("publish", "demo", "app")
        self.assertEqual(out["aktualisiert"], {"02": ["body"]})
        edits = self.gh_calls("issue", "edit")
        self.assertEqual(len(edits), 1)
        self.assertEqual(edits[0][2], str(t2))
        self.assertIn("Danach, genauer.", self.issue(t2)["body"])
        self.assertEqual(self.creates(), [])

    def test_sub_issues_use_rest_id(self):
        self.tr("publish", "demo", "app")
        m = self.mapping()
        story, t1, t2 = m["story"], m["tickets"]["01"], m["tickets"]["02"]
        posts = self.gh_calls("api", "-X", "POST", f"repos/o/app/issues/{story}/sub_issues")
        self.assertEqual([p[4:] for p in posts],
                         [["-F", f"sub_issue_id={1000 + t1}"], ["-F", f"sub_issue_id={1000 + t2}"]])
        self.assertEqual(self.gh_state()["sub"][str(story)], [t1, t2])
        self.clear_gh_log()
        self.tr("publish", "demo", "app")
        self.assertEqual(self.gh_calls("api", "-X", "POST"), [])

    def test_blocked_by_uses_rest_id(self):
        self.tr("publish", "demo", "app")
        m = self.mapping()
        t1, t2 = m["tickets"]["01"], m["tickets"]["02"]
        posts = self.gh_calls("api", "-X", "POST", f"repos/o/app/issues/{t2}/dependencies/blocked_by")
        self.assertEqual([p[4:] for p in posts], [["-F", f"issue_id={1000 + t1}"]])
        self.assertEqual(self.gh_state()["deps"], {str(t2): [t1]})
        self.assertEqual(self.gh_calls("api", "-X", "POST", f"repos/o/app/issues/{t1}/dependencies/blocked_by"), [])

    def test_resolved_ticket_is_closed(self):
        self.write(self.sp, "tickets/01-erstes.md", T1.replace("ready-for-agent", "resolved"))
        self.tr("publish", "demo", "app")
        t1 = self.mapping()["tickets"]["01"]
        self.assertEqual(self.issue(t1)["state"], "CLOSED")
        self.assertEqual(self.gh_calls("issue", "close")[0][2:], [str(t1), "-R", "o/app", "--reason", "completed"])

    def test_lost_mapping_recovered_by_marker(self):
        self.tr("publish", "demo", "app")
        before = self.mapping()
        os.remove(os.path.join(self.sp, "tracker.json"))
        self.clear_gh_log()
        out = self.tr("publish", "demo", "app")
        self.assertEqual(out["angelegt"], [])
        self.assertEqual(out["wiedergefunden"], ["story", "01", "02"])
        self.assertEqual(self.creates(), [])
        self.assertEqual(self.mapping()["tickets"], before["tickets"])
        search = self.gh_calls("issue", "list")[0]
        self.assertIn('"wf:demo:story" in:body', search)
        self.assertEqual(search[search.index("--json") + 1], "number,id,body")

    def test_refused_for_local_tracker(self):
        self.tracker = "local"
        self.write_config()
        out = self.tr("publish", "demo", "app", expect=1)
        self.assertIn("local", out["probleme"][0])
        self.assertEqual(jlines(self.gh_log), [])

    def test_other_repo_refused(self):
        self.tr("publish", "demo", "app")
        self.add_repo_config("lib", 'name = "lib"\ngithub = "o/lib"\n')
        out = self.tr("publish", "demo", "lib", expect=1)
        self.assertIn("o/app", out["probleme"][0])


class Status(Base):
    def setUp(self):
        super().setUp()
        self.story_space()
        self.tr("publish", "demo", "app")
        self.t1 = self.mapping()["tickets"]["01"]

    def test_claim_and_resolve(self):
        out = self.tr("status", "demo", "01", "claimed")
        self.assertEqual(out["issue"], self.t1)
        self.assertEqual(sorted(self.issue(self.t1)["labels"]), ["status:claimed", "ticket"])
        edit = self.gh_calls("issue", "edit")[-1]
        self.assertIn("--remove-label", edit)
        self.assertIn("**Status:** claimed", read(os.path.join(self.sp, "tickets/01-erstes.md")))

        self.tr("status", "demo", "1", "resolved")
        i = self.issue(self.t1)
        self.assertEqual((sorted(i["labels"]), i["state"]), (["status:resolved", "ticket"], "CLOSED"))
        text = read(os.path.join(self.sp, "tickets/01-erstes.md"))
        self.assertIn("**Status:** resolved", text)
        self.assertNotIn("claimed", text)

        self.clear_gh_log()
        self.tr("status", "demo", "01", "resolved")
        self.assertEqual(self.gh_calls("issue", "edit") + self.gh_calls("issue", "close"), [])

        self.tr("status", "demo", "01", "claimed")
        self.assertEqual(self.issue(self.t1)["state"], "OPEN")

    def test_bad_value_and_unknown(self):
        self.tr("status", "demo", "01", "done", expect=2)
        out = self.tr("status", "demo", "09", "claimed", expect=1)
        self.assertIn("09", out["probleme"][0])


class Project(Base):
    project = 3

    def setUp(self):
        super().setUp()
        self.story_space()

    def test_items_and_status_field(self):
        self.gh_set(project=PROJECT)
        out = self.tr("publish", "demo", "app")
        self.assertEqual(len(out["project"]), 3)
        m = self.mapping()
        self.assertEqual(m["project"], {"owner": "o", "number": 3, "id": "PVT_7", "field_id": "F_status",
                                        "options": {"Todo": "O_todo", "In Progress": "O_prog", "Done": "O_done"}})
        add = self.gh_calls("project", "item-add")[0]
        self.assertEqual(add[2:6], ["3", "--owner", "o", "--url"])
        self.assertEqual(add[6], f"https://github.com/o/app/issues/{m['story']}")
        edits = self.gh_state()["item_edits"]  # Story ohne Status-Zeile: kein Feld
        self.assertEqual([e["option"] for e in edits], ["O_todo", "O_todo"])
        self.assertEqual(edits[0], {"id": m["project_items"][str(m["tickets"]["01"])], "field": "F_status",
                                    "project": "PVT_7", "option": "O_todo"})

        self.clear_gh_log()
        self.tr("publish", "demo", "app")
        self.assertEqual(self.gh_calls("project", "field-list") + self.gh_calls("project", "view")
                         + self.gh_calls("project", "item-add"), [])

        self.tr("status", "demo", "02", "claimed")
        self.assertEqual(self.gh_state()["item_edits"][-1]["option"], "O_prog")

    def test_missing_scope_reported(self):
        self.gh_set(project=PROJECT, fail=[{"prefix": ["project"], "stderr": SCOPE_ERR}])
        out = self.tr("publish", "demo", "app", expect=1)
        self.assertEqual(out["fehlender_scope"], ["project"])
        scope = [p for p in out["probleme"] if p.startswith("fehlender_scope")]
        self.assertEqual(len(scope), 1)
        self.assertIn("missing required scopes", scope[0])
        self.assertEqual(out["angelegt"], ["story", "01", "02"])
        self.assertEqual(len(self.gh_calls("project")), 1)  # nach dem ersten Fehler keine weiteren Versuche

        self.gh_set(fail=[{"prefix": ["project"], "stderr": "GraphQL: INSUFFICIENT_SCOPES"}])
        out = self.tr("status", "demo", "01", "claimed", expect=1)
        self.assertEqual(out["fehlender_scope"], ["project"])
        self.assertIn("**Status:** claimed", read(os.path.join(self.sp, "tickets/01-erstes.md")))

        self.gh_set(fail=[])
        self.tr("publish", "demo", "app")
        self.assertEqual(len(self.mapping()["project_items"]), 3)

    def test_other_error_is_not_scope(self):
        self.gh_set(project=None)
        out = self.tr("publish", "demo", "app", expect=1)
        self.assertNotIn("fehlender_scope", out)
        self.assertIn("could not find project", out["probleme"][0])
        self.assertEqual(len(out["probleme"]), 1)


class Pr(Base):
    def setUp(self):
        super().setUp()
        self.story_space()
        self.tr("publish", "demo", "app")
        self.m = self.mapping()
        self.body = os.path.join(self.tmp, "pr-body.md")
        self.write(self.tmp, "pr-body.md", "## Summary\n\nMacht X.\n")

    def pr(self, *extra, expect=0):
        return self.tr("pr", "demo", "app", "--title", "Demo", "--body-file", self.body, *extra, expect=expect)

    def test_private_body_is_refused_before_gh(self):
        self.clear_gh_log()
        self.write(self.tmp, "pr-body.md", "https://" + "claude.ai/chat" + "/private-entry")
        result = self.pr(expect=1)
        self.assertIn("sitzung", str(result))
        self.assertNotIn("private-entry", str(result))
        self.assertEqual(jlines(self.gh_log), [])

    def test_create_then_update(self):
        out = self.pr("--draft")
        self.assertEqual(out["aktion"], "angelegt")
        create = self.gh_calls("pr", "create")[0]
        self.assertEqual(create[2:8], ["-R", "o/app", "--head", "feat/demo", "--base", "main"])
        self.assertIn("--draft", create)
        p = self.gh_state()["prs"][0]
        story, t1, t2 = self.m["story"], self.m["tickets"]["01"], self.m["tickets"]["02"]
        self.assertIn(f"Closes #{story}", p["body"])
        self.assertIn(f"- #{t1} Erstes Ticket", p["body"])
        self.assertIn(f"- #{t2} Zweites Ticket", p["body"])
        self.assertEqual(self.mapping()["pr"], {"app": out["pr"]})

        self.write(self.tmp, "pr-body.md", p["body"])  # Body aus dem letzten Lauf
        out = self.pr()
        self.assertEqual((out["aktion"], out["pr"]), ("aktualisiert", p["number"]))
        self.assertEqual(len(self.gh_calls("pr", "create")), 1)
        body = self.gh_state()["prs"][0]["body"]
        self.assertEqual(body.count(f"Closes #{story}"), 1)
        self.assertEqual(body.count(f"#{t1} "), 1)

    def test_existing_closes_kept(self):
        self.write(self.tmp, "pr-body.md", f"Fixes #{self.m['story']}\n")
        self.pr()
        body = self.gh_state()["prs"][0]["body"]
        self.assertNotIn("Closes", body)
        self.assertIn("Tickets:", body)

    def test_merged_refused(self):
        self.gh_set(prs=[{"number": 50, "state": "MERGED", "url": "u", "isDraft": False, "head": "feat/demo"}])
        out = self.pr(expect=1)
        self.assertIn("gemergt", out["probleme"][0])
        self.assertEqual(self.gh_calls("pr", "create") + self.gh_calls("pr", "edit"), [])

    def test_pr_state(self):
        self.pr()
        self.gh_set(checks=[{"name": "ci", "state": "SUCCESS", "bucket": "pass"},
                            {"name": "lint", "state": "PENDING", "bucket": "pending"}], checks_rc=8)
        out = self.tr("pr-state", "demo", "app")
        self.assertEqual((out["state"], out["draft"], out["review"]), ("OPEN", False, None))
        self.assertEqual(out["checks_summe"], {"pass": 1, "pending": 1})

    def test_pr_state_without_pr(self):
        os.remove(os.path.join(self.sp, "tracker.json"))
        out = self.tr("pr-state", "demo", "app", expect=1)
        self.assertIn("feat/demo", out["probleme"][0])

    def test_never_merges(self):
        self.pr()
        self.tr("pr-state", "demo", "app")
        for c in jlines(self.gh_log):
            self.assertNotIn("merge", c[:2])
            self.assertNotIn("--auto", c)


class Sync(Base):
    def setUp(self):
        super().setUp()
        self.story_space()

    def test_recovers_and_reports(self):
        self.tr("publish", "demo", "app")
        before = self.mapping()
        os.remove(os.path.join(self.sp, "tracker.json"))
        self.write(self.sp, "tickets/01-erstes.md", T1.replace("Tun.", "Anders tun.").replace("ready-for-agent", "claimed"))
        self.clear_gh_log()
        out = self.tr("sync", "demo", "app")
        self.assertEqual(out["wiedergefunden"], ["story", "01", "02"])
        self.assertEqual(self.mapping()["tickets"], before["tickets"])
        felder = sorted(d["feld"] for d in out["abweichungen"])
        self.assertEqual(felder, ["body", "status"])
        self.assertTrue(all(d["item"] == "01" for d in out["abweichungen"]))
        self.assertEqual(self.gh_calls("issue", "edit") + self.gh_calls("api", "-X", "POST"), [])
        self.assertIn("Anders tun.", read(os.path.join(self.sp, "tickets/01-erstes.md")))

    def test_missing_issue_listed(self):
        out = self.tr("sync", "demo", "app")
        self.assertEqual(out["fehlt"], ["story", "01", "02"])


class BugSpace(Base):
    def test_bug_issue_and_pr(self):
        self.write(self.sp, "bugs/demo.md", BUG)
        out = self.tr("publish", "demo", "app")
        self.assertEqual(out["angelegt"], ["bug"])
        m = self.mapping()
        b = self.issue(m["bug"])
        self.assertEqual(sorted(b["labels"]), ["bug", "status:ready-for-agent"])
        self.assertIn("<!-- wf:demo:bug -->", b["body"])
        self.assertIsNone(m["story"])
        self.tr("status", "demo", "bug", "resolved")
        self.assertEqual(self.issue(m["bug"])["state"], "CLOSED")
        self.assertIn("**Status:** resolved", read(os.path.join(self.sp, "bugs/demo.md")))
        self.write(self.tmp, "b.md", "Fix.\n")
        self.tr("pr", "demo", "app", "--title", "Fix", "--body-file", os.path.join(self.tmp, "b.md"))
        body = self.gh_state()["prs"][0]["body"]
        self.assertIn(f"Closes #{m['bug']}", body)
        self.assertNotIn("Tickets:", body)

    def test_empty_space_refused(self):
        out = self.tr("publish", "demo", "app", expect=1)
        self.assertIn("spec.md", out["probleme"][0])


if __name__ == "__main__":
    unittest.main()
