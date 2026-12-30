"""capture.py: gate, decision, snapshot, preflight, install-hook.

Alle Quellen (Claude-Projekte, Codex-Sitzungen, Beweisarchiv) liegen im temp-Ordner;
Transkripte sind synthetisch. Testwerte fuer Geheimnisse werden zusammengesetzt.
"""
import datetime, gzip, hashlib, json, os, stat, unittest

from helpers import CaptureEnv, iso, jload, jlines, read
import capture

AT = "@"
GH = "".join(("ghp_", "A1b2C3d4" * 5))
MAIL = "bob.k" + AT + "firma-mail.de"
HOME = "/" + "Users/alice"
NA = "nicht verfügbar"


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def ago(**kw):
    return datetime.datetime.now().astimezone() - datetime.timedelta(**kw)


def claude_lines(cwd, ts, prompt, answer, model="claude-test-1", version="9.9.9", tool_input=None):
    t = iso(ts)
    base = {"cwd": cwd, "sessionId": "s1", "version": version, "timestamp": t}
    return [
        {**base, "type": "user", "uuid": "u1", "message": {"role": "user", "content": prompt}},
        {**base, "type": "assistant", "uuid": "a1",
         "message": {"model": model, "role": "assistant", "content": [
             {"type": "thinking", "thinking": "nachdenken", "signature": "sig"},
             {"type": "text", "text": answer}]}},
        {**base, "type": "assistant", "uuid": "a2",
         "message": {"model": model, "role": "assistant", "content": [
             {"type": "tool_use", "id": "tu1", "name": "Bash", "input": tool_input or {"command": "ls"}}]}},
        {**base, "type": "user", "uuid": "u2",
         "message": {"role": "user", "content": [
             {"type": "tool_result", "tool_use_id": "tu1", "content": "ausgabe-xyz", "is_error": True}]}},
    ]


def codex_lines(cwd, ts, prompt, answer, model="codex-test-2", version="0.77.0"):
    t = iso(ts)
    return [
        {"timestamp": t, "type": "session_meta", "payload": {"id": "c1", "timestamp": t, "cwd": cwd,
                                                             "cli_version": version, "originator": "codex"}},
        {"timestamp": t, "type": "turn_context", "payload": {"cwd": cwd, "model": model}},
        {"timestamp": t, "type": "response_item", "payload": {"type": "message", "role": "user",
                                                              "content": [{"type": "input_text", "text": prompt}]}},
        {"timestamp": t, "type": "response_item", "payload": {"type": "custom_tool_call", "status": "completed",
                                                              "call_id": "k1", "name": "apply_patch",
                                                              "input": "*** Begin Patch"}},
        {"timestamp": t, "type": "response_item", "payload": {"type": "custom_tool_call_output", "call_id": "k1",
                                                              "output": [{"type": "text", "text": "ok"}]}},
        {"timestamp": t, "type": "response_item", "payload": {"type": "function_call", "call_id": "k2",
                                                              "name": "shell", "arguments": "{\"cmd\": \"ls\"}"}},
        {"timestamp": t, "type": "response_item", "payload": {"type": "message", "role": "assistant",
                                                              "content": [{"type": "output_text", "text": answer}]}},
    ]


class GateDecision(CaptureEnv):
    def setUp(self):
        super().setUp()
        self.path, self.wt = self.make_space("gd")

    def test_gate_appends_in_order(self):
        self.capture("gate", "gd", "G1", "pass", "--by", "mensch", "--note", "ok")
        self.capture("gate", "gd", "G13", "fail", "--by", "skript", "--evidence", self.wt)
        out = self.capture("gate", "gd", "G7", "skip", "--by", "agent", "--evidence", "/fehlt/nicht")
        self.assertTrue(out["hinweise"])
        st = self.state("gd")
        self.assertEqual([(g["gate"], g["ergebnis"], g["by"]) for g in st["gates"]],
                         [("G1", "pass", "mensch"), ("G13", "fail", "skript"), ("G7", "skip", "agent")])
        self.assertEqual(st["gates"][1]["evidence"], self.wt)
        self.assertEqual(st["gates"][0]["note"], "ok")
        self.assertEqual(st["events"][0]["cmd"], "stage1", "bestehende Felder bleiben")
        self.assertFalse([f for f in os.listdir(self.path) if ".tmp" in f], "kein Rest der atomaren Speicherung")

    def test_private_values_are_removed_from_notes_before_storage(self):
        self.capture("gate", "gd", "G1", "pass", "--by", "agent", "--note", GH)
        self.capture("decision", "gd", "--topic", MAIL, "--text", GH)
        state = os.path.join(self.path, "space.json")
        self.assertNotIn(GH, read(state))
        self.assertNotIn(MAIL, read(state))
        self.assertEqual(stat.S_IMODE(os.stat(state).st_mode), 0o600)

    def test_invalid_gate_rejected(self):
        for g in ("G0", "G14", "g1", "X"):
            out = self.capture("gate", "gd", g, "pass", "--by", "mensch", expect=2)
            self.assertIn("fehler", out)
        self.capture("gate", "gd", "G1", "maybe", "--by", "mensch", expect=2)
        self.capture("gate", "gd", "G1", "pass", "--by", "roboter", expect=2)
        self.assertNotIn("gates", self.state("gd"))

    def test_unknown_space(self):
        out = self.capture("gate", "nix", "G1", "pass", "--by", "mensch", expect=1)
        self.assertTrue(out["abbruch"])

    def test_decision(self):
        self.capture("decision", "gd", "--topic", "Schnitt", "--text", "Zwei Stories, wörtlich so.", "--gate", "G3")
        self.capture("decision", "gd", "--topic", "Push", "--text", "Ja, pushen.")
        self.capture("decision", "gd", "--topic", "x", "--text", "y", "--gate", "G99", expect=2)
        ds = self.state("gd")["decisions"]
        self.assertEqual([(d["topic"], d["text"], d["gate"]) for d in ds],
                         [("Schnitt", "Zwei Stories, wörtlich so.", "G3"), ("Push", "Ja, pushen.", None)])


class Snapshot(CaptureEnv):
    def setUp(self):
        super().setUp()
        self.path, self.wt = self.make_space("demo.v2", repo_name="my app")
        self.write(self.path, "spec.md", f"# Spec\nKontakt {MAIL}\n")
        self.write(self.path, "tickets/01-a.md", "# Ticket 1\n")
        self.write(self.path, "review/01-r1.md", f"Befund in {HOME}/Dev/x\n")
        self.write(self.path, "pr-body.md", "PR\n")
        with open(os.path.join(self.path, "tracker.json"), "w") as f:
            json.dump({"repo": "o/r", "story": 12, "tickets": {"01": 13}, "bug": None, "pr": {"app": 14}}, f)
        os.makedirs(os.path.join(self.path, "handpruefung"))
        with open(os.path.join(self.path, "handpruefung", "klein.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"\0" * 100)
        with open(os.path.join(self.path, "handpruefung", "gross.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"\0" * (1024 * 1024 + 1))
        os.makedirs(os.path.join(self.path, "abnahme-2026-10-29"))
        with open(os.path.join(self.path, "abnahme-2026-10-29", "demo.mp4"), "wb") as f:
            f.write(b"\0\0\0\x18ftypmp42")
        self.commit(self.wt, msg=f"feat: erster Schritt von {MAIL}")
        self.capture("gate", "demo.v2", "G1", "pass", "--by", "mensch")
        self.capture("decision", "demo.v2", "--topic", "Freigabe", "--text", "Spec freigegeben.", "--gate", "G2")
        t = ago(minutes=30)
        # Orchestrator im Space-Ordner, Worker im Worktree, plus ein alter Eintrag vor dem Fenster
        tool_input = {"command": f"cat {HOME}/x"}
        tool_input["token"] = "zzz123"
        self.orch_file = self.claude_session(self.path, "orch.jsonl",
                                             claude_lines(self.path, ago(hours=3), "ALT-PROMPT", "alt")
                                             + claude_lines(self.path, t, "Plane bitte", "Plan steht",
                                                            tool_input=tool_input))
        self.worker_file = self.claude_session(self.wt, "worker.jsonl",
                                               claude_lines(self.wt, t, f"Baue es, Token {GH}", "Gebaut",
                                                            model="claude-test-2")
                                               + [{"type": "agent-name", "agentName": "demo.v2-app", "sessionId": "s1"}])
        # Subagent-Sitzung im Unterordner wird demselben Arbeitsverzeichnis zugeordnet
        self.sub_file = self.claude_session(self.wt, os.path.join("s1", "subagents", "agent-x.jsonl"),
                                            claude_lines(self.wt, t, "Unteraufgabe", "erledigt"))
        day = t.strftime("%Y/%m/%d")
        self.codex_file = self.codex_session(day, "rollout-a.jsonl", codex_lines(self.wt, t, "Review bitte", "LGTM"))
        self.codex_space = self.codex_session(day, "rollout-b.jsonl", codex_lines(self.path, t, "Frage", "Antwort"))
        self.codex_other = self.codex_session(day, "rollout-c.jsonl",
                                              codex_lines(os.path.join(self.tmp, "anderswo"), t, "FREMD", "fremd"))
        self.out = self.capture("snapshot", "demo.v2", "--phase", "plan", "--confirm-export", "--include-sessions")
        self.run_dir = self.out["ziel"]
        self.manifest = jload(os.path.join(self.run_dir, "manifest.json"))

    def src(self, name):
        hits = [s for s in self.manifest["sources"] if s["quelle"].endswith(name)]
        self.assertEqual(len(hits), 1, [s["quelle"] for s in self.manifest["sources"]])
        return hits[0]

    def test_run_id_and_layout(self):
        rid = self.out["run_id"]
        self.assertRegex(rid, r"^\d{8}-\d{6}-demo\.v2-plan$")
        for rel in ("manifest.json", "context.md", "space.json", "planning/spec.md", "planning/tickets/01-a.md",
                    "review-rounds/01-r1.md", "pr-body.md", "tracker.json",
                    "quality-gates.json", "human-decisions.md", "handoffs.md", "prompts-and-outputs.redacted.md",
                    "tool-events.redacted.jsonl"):
            self.assertTrue(os.path.exists(os.path.join(self.run_dir, rel)), rel)
        self.assertFalse(os.path.exists(os.path.join(self.run_dir, "evidence/handpruefung/gross.png")))
        self.assertFalse(os.path.exists(os.path.join(self.run_dir, "evidence/abnahme-2026-10-29/demo.mp4")))
        self.assertEqual(self.manifest["run_id"], rid)
        self.assertEqual(self.manifest["schema"], 1)
        self.assertEqual((self.manifest["slug"], self.manifest["phase"], self.manifest["profile"]),
                         ("demo.v2", "plan", "feature"))
        self.assertEqual(self.manifest["story"], 12)
        self.assertEqual(self.manifest["issues"], [12, 13])
        self.assertEqual(self.manifest["bug"], NA)
        self.assertEqual(self.manifest["pr"], {"app": 14})
        self.assertEqual([c["betreff"] for c in self.manifest["commits"]], ["feat: erster Schritt von <REDACTED:email>"])
        self.assertIn("start", self.manifest["window"])

    def test_space_state_records_capture(self):
        st = self.state("demo.v2")
        self.assertEqual(st["captures"][-1]["run_id"], self.out["run_id"])
        self.assertEqual(st["captures"][-1]["window"], self.manifest["window"])
        self.assertEqual(st["events"][-1]["cmd"], "snapshot")
        copy = jload(os.path.join(self.run_dir, "space.json"))
        self.assertEqual(copy["captures"][-1]["run_id"], self.out["run_id"])
        self.assertEqual([g["gate"] for g in jload(os.path.join(self.run_dir, "quality-gates.json"))], ["G1"])
        self.assertIn("Spec freigegeben.", read(os.path.join(self.run_dir, "human-decisions.md")))
        self.assertIn("`snapshot`", read(os.path.join(self.run_dir, "handoffs.md")))

    def test_transcripts_per_agent(self):
        tdir = os.path.join(self.run_dir, "transcripts")
        self.assertEqual(sorted(os.listdir(tdir)),
                         ["demo.v2-app-rev.redacted.jsonl", "demo.v2-app.redacted.jsonl",
                          "demo.v2-orch.redacted.jsonl", "unbekannt.redacted.jsonl"])
        orch = read(os.path.join(tdir, "demo.v2-orch.redacted.jsonl"))
        self.assertIn("Plane bitte", orch)
        self.assertNotIn("ALT-PROMPT", orch, "Eintrag vor dem Zeitfenster")
        worker = read(os.path.join(tdir, "demo.v2-app.redacted.jsonl"))
        self.assertNotIn(GH, worker)
        self.assertIn("<REDACTED:github>", worker)
        self.assertIn("Unteraufgabe", worker, "Subagent gehoert zum Agenten des Arbeitsverzeichnisses")
        self.assertIn("LGTM", read(os.path.join(tdir, "demo.v2-app-rev.redacted.jsonl")))
        unknown = read(os.path.join(tdir, "unbekannt.redacted.jsonl"))
        self.assertIn("Frage", unknown, "Codex im Space-Ordner: kein Codex-Agent dort")
        for f in os.listdir(tdir):
            self.assertNotIn("FREMD", read(os.path.join(tdir, f)))
            for line in read(os.path.join(tdir, f)).splitlines():
                json.loads(line)

    def test_agents_models(self):
        ag = {a["name"]: a for a in self.manifest["agents"]}
        self.assertCountEqual(ag["demo.v2-app"]["modell"], ["claude-test-2", "claude-test-1"])
        self.assertEqual(ag["demo.v2-app"]["version"], ["9.9.9"])
        self.assertEqual(ag["demo.v2-app-rev"]["modell"], ["codex-test-2"])
        self.assertEqual(ag["demo.v2-app-rev"]["version"], ["0.77.0"])
        self.assertEqual(ag["demo.v2-orch"]["rolle"], "orchestrator")
        self.assertEqual(ag["unbekannt"]["rolle"], "unbekannt")

    def test_sources_and_hashes(self):
        w = self.src("worker.jsonl")
        self.assertEqual(w["sha256_original"], sha(self.worker_file))
        self.assertEqual(w["sha256_repo"], sha(os.path.join(self.run_dir, w["ziel"])))
        self.assertEqual(w["status"], "bereinigt")
        self.assertIn("github", w["grund"])
        self.assertEqual(w["agent"], "demo.v2-app")
        spec = self.src("spec.md")
        self.assertEqual(spec["status"], "lokal")
        self.assertEqual(spec["regeln"], {"email": 1})
        self.assertEqual(spec["sha256_repo"], sha(os.path.join(self.run_dir, "planning/spec.md")))
        big = self.src("gross.png")
        self.assertEqual((big["status"], big["grund"], big["ziel"]), ("ausgelassen", "groesse", None))
        vid = self.src("demo.mp4")
        self.assertEqual((vid["status"], vid["grund"]), ("ausgelassen", "medien"))
        self.assertEqual(self.src("bugs")["status"], NA)
        self.assertNotIn("rollout-c.jsonl", json.dumps(self.manifest))
        self.assertGreaterEqual(self.manifest["redaction"]["treffer"]["github"], 1)
        self.assertIn("email", self.manifest["redaction"]["regeln"])

    def test_archive(self):
        arch = os.path.join(self.archive, self.out["run_id"])
        self.assertEqual(stat.S_IMODE(os.stat(self.archive).st_mode), 0o700)
        sums = {}
        for line in read(os.path.join(arch, "SHA256SUMS")).splitlines():
            h, p = line.split("  ", 1)
            sums[p] = h
        for d, ds, fs in os.walk(arch):
            self.assertEqual(stat.S_IMODE(os.stat(d).st_mode), 0o700, d)
            for f in fs:
                self.assertEqual(stat.S_IMODE(os.stat(os.path.join(d, f)).st_mode), 0o600, f)
        for p, h in sums.items():
            self.assertEqual(sha(os.path.join(arch, p)), h, p)
        self.assertNotIn("space/handpruefung/gross.png", sums)
        self.assertNotIn("space/handpruefung/klein.png", sums)
        self.assertEqual(self.src("klein.png")["grund"], "bild")
        self.assertNotIn("space/abnahme-2026-10-29/demo.mp4", sums)
        orch = next(p for p in sums if p.endswith("orch.jsonl"))
        self.assertNotIn("ALT-PROMPT", read(os.path.join(arch, orch)))
        orig = [p for p in sums if p.endswith("worker.jsonl")][0]
        self.assertEqual(sums[orig], sha(self.worker_file))
        self.assertIn(GH, read(os.path.join(arch, orig)), "Archiv enthaelt das Original")

    def test_redactions_jsonl(self):
        rows = jlines(os.path.join(self.run_dir, "redactions.jsonl"))
        by = {r["pfad"]: r for r in rows}
        self.assertTrue(all(r["run_id"] == self.out["run_id"] for r in rows))
        g = [r for r in rows if r["quelle"].endswith("gross.png")][0]
        self.assertEqual((g["grund"], g["anzahl"]), ("groesse", 0))
        self.assertTrue([r for r in rows if r["quelle"].endswith("demo.mp4") and r["grund"] == "medien"])
        self.assertEqual(by["planning/spec.md"]["regeln"], {"email": 1})
        self.assertNotIn(GH, json.dumps(rows))
        self.assertNotIn(MAIL, json.dumps(rows))

    def test_readable_and_tool_events(self):
        md = read(os.path.join(self.run_dir, "prompts-and-outputs.redacted.md"))
        self.assertIn("## demo.v2-app (claude, worker)", md)
        self.assertIn("Plan steht", md)
        self.assertIn("LGTM", md)
        self.assertNotIn("ausgabe-xyz", md, "keine Tool-Ausgaben")
        self.assertNotIn("nachdenken", md)
        self.assertNotIn(GH, md)
        ev = jlines(os.path.join(self.run_dir, "tool-events.redacted.jsonl"))
        bash = [e for e in ev if e["werkzeug"] == "Bash" and e["agent"] == "demo.v2-orch"][0]
        self.assertEqual(bash["status"], "fehler")
        self.assertNotIn("zzz123", bash["eingabe"])
        self.assertIn("~/x", bash["eingabe"])
        rev = {e["werkzeug"]: e["status"] for e in ev if e["agent"] == "demo.v2-app-rev"}
        self.assertEqual(rev, {"apply_patch": "ok", "shell": "offen"})

    def test_output_passes_preflight(self):
        out = self.capture("preflight", self.run_dir, "--repo", self.wt)
        self.assertEqual(out["funde"], [])

    def test_second_snapshot_window(self):
        t = datetime.datetime.now().astimezone()
        self.claude_session(self.wt, "worker.jsonl", claude_lines(self.wt, t, "Zweiter Auftrag", "fertig"))
        out2 = self.capture("snapshot", "demo.v2", "--phase", "build", "--confirm-export", "--include-sessions")
        self.assertNotEqual(out2["run_id"], self.out["run_id"])
        run2 = out2["ziel"]
        m2 = jload(os.path.join(run2, "manifest.json"))
        self.assertEqual(m2["window"]["start"], self.manifest["window"]["ende"])
        worker = read(os.path.join(run2, "transcripts", "demo.v2-app.redacted.jsonl"))
        self.assertIn("Zweiter Auftrag", worker)
        self.assertNotIn("Baue es", worker)
        self.assertFalse(os.path.exists(os.path.join(run2, "transcripts", "demo.v2-orch.redacted.jsonl")))
        orch = [a for a in m2["agents"] if a["name"] == "demo.v2-orch"][0]
        self.assertEqual((orch["modell"], orch["transkript"]), (NA, NA))
        self.assertEqual(len(self.state("demo.v2")["captures"]), 2)


class SnapshotEdges(CaptureEnv):
    def test_export_requires_confirmation(self):
        self.make_space("private")
        args = ("snapshot", "private", "--phase", "plan")
        self.capture(*args, expect=1)
        self.capture(*args, "--include-sessions", expect=1)
        self.assertFalse(os.path.exists(self.archive))
        self.assertFalse(self.state("private").get("captures"))

    def test_export_is_private_and_sessions_are_opt_in(self):
        path, wt = self.make_space("private")
        self.claude_session(wt, "private.jsonl", claude_lines(wt, ago(minutes=5), "private", "reply"))
        os.symlink(os.path.join(path, "CONTEXT.md"), os.path.join(path, "spec.md"))
        out = self.capture("snapshot", "private", "--phase", "plan", "--confirm-export")
        self.assertEqual(out["ziel"], os.path.join(self.archive, "runs", out["run_id"]))
        self.assertFalse(os.path.exists(os.path.join(wt, "docs", "agent-artifacts")))
        self.assertFalse(os.path.exists(os.path.join(out["ziel"], "transcripts")))
        self.assertFalse(os.path.exists(os.path.join(out["archiv"], "claude")))
        self.assertFalse(os.path.exists(os.path.join(out["archiv"], "space", "spec.md")))
        self.assertFalse(os.path.exists(os.path.join(out["ziel"], "planning", "spec.md")))
        manifest = jload(os.path.join(out["ziel"], "manifest.json"))
        self.assertFalse(any(s["art"] in ("claude", "codex") for s in manifest["sources"]))

    def test_archive_may_not_be_in_a_repository(self):
        self.make_space("private")
        repo = self.make_repo("public")
        self.env["WF_EVIDENCE_ARCHIVE"] = os.path.join(repo, "archive")
        self.capture("snapshot", "private", "--phase", "test", "--confirm-export", expect=1)
        self.assertFalse(os.path.exists(self.env["WF_EVIDENCE_ARCHIVE"]))

    def test_shared_archive_is_refused_without_chmod(self):
        self.make_space("private")
        os.makedirs(self.archive)
        os.chmod(self.archive, 0o755)
        self.capture("snapshot", "private", "--phase", "test", "--confirm-export", expect=1)
        self.assertEqual(stat.S_IMODE(os.stat(self.archive).st_mode), 0o755)

    def test_missing_sources(self):
        path, wt = self.make_space("leer")
        os.remove(os.path.join(path, "CONTEXT.md"))
        out = self.capture("snapshot", "leer", "--phase", "plan", "--confirm-export", "--include-sessions")
        m = jload(os.path.join(out["ziel"], "manifest.json"))
        na = {s["quelle"]: s for s in m["sources"] if s["status"] == NA}
        self.assertTrue(any(q.endswith("CONTEXT.md") for q in na))
        self.assertTrue([s for s in na.values() if s["art"] == "claude" and s["grund"]])
        self.assertTrue([s for s in na.values() if s["art"] == "codex" and s["grund"] == "Ordner fehlt"])
        self.assertTrue(all(a["modell"] == NA and a["transkript"] == NA for a in m["agents"]))
        self.assertEqual((m["story"], m["pr"]), (NA, NA))
        md = read(os.path.join(out["ziel"], "prompts-and-outputs.redacted.md"))
        self.assertIn(NA, md)

    def test_large_transcript_gzipped(self):
        path, wt = self.make_space("gross")
        t = ago(minutes=5)
        lines = claude_lines(wt, t, "x" * (3 * 1024 * 1024), "y")
        self.claude_session(wt, "big.jsonl", lines)
        out = self.capture("snapshot", "gross", "--phase", "build", "--confirm-export", "--include-sessions")
        tdir = os.path.join(out["ziel"], "transcripts")
        self.assertEqual(os.listdir(tdir), ["gross-app.redacted.jsonl.gz"])
        with gzip.open(os.path.join(tdir, "gross-app.redacted.jsonl.gz"), "rt") as f:
            self.assertEqual(len(f.read().splitlines()), 4)

    def test_no_worktree_refused(self):
        path, wt = self.make_space("ohne")
        st = self.state("ohne")
        st["repos"] = {}
        import space
        space.save_state(path, st)
        self.assertTrue(self.capture("snapshot", "ohne", "--phase", "plan", expect=1)["abbruch"])
        self.capture("snapshot", "leer2", "--phase", "plan", expect=1)
        self.capture("snapshot", "ohne", "--phase", "a/b", expect=2)

    def test_unknown_repo(self):
        self.make_space("rp")
        self.capture("snapshot", "rp", "--phase", "plan", "--repo", "nix", expect=2)

    def test_encode_cwd(self):
        self.assertEqual(capture.encode_cwd("/a/b.c/d e"), "-a-b-c-d-e")


class Preflight(CaptureEnv):
    def setUp(self):
        super().setUp()
        self.repo = self.make_repo("pf")

    def test_staged_reads_index_not_worktree(self):
        self.write(self.repo, "a.txt", f"key {GH}\n")
        self.git(self.repo, "add", "a.txt")
        self.write(self.repo, "a.txt", "sauber\n")
        code, data, r = self.run_cli(capture.__file__, "preflight", "--staged", "--repo", self.repo)
        self.assertEqual(code, 1, r.stdout)
        self.assertEqual([(f["datei"], f["zeile"], f["regel"]) for f in data["funde"]], [("a.txt", 1, "github")])
        self.assertNotIn(GH, r.stdout + r.stderr)
        self.git(self.repo, "add", "a.txt")
        self.assertEqual(self.capture("preflight", "--staged", "--repo", self.repo)["funde"], [])

    def test_staged_unstaged_file_ignored(self):
        self.write(self.repo, "b.txt", f"{MAIL}\n")
        self.assertEqual(self.capture("preflight", "--staged", "--repo", self.repo)["dateien"], 0)

    def test_paths_rules_and_no_values(self):
        self.write(self.repo, "c.md", f"ok\n{MAIL}\ncd {HOME}/x\nnoreply{AT}github.com\n")
        code, data, r = self.run_cli(capture.__file__, "preflight", os.path.join(self.repo, "c.md"), "--repo", self.repo)
        self.assertEqual(code, 1)
        self.assertEqual([(f["zeile"], f["regel"]) for f in data["funde"]], [(2, "email"), (3, "home_pfad")])
        self.assertNotIn(MAIL, r.stdout + r.stderr)
        self.assertNotIn("alice", r.stdout + r.stderr)

    def test_media_size_allowlist(self):
        with open(os.path.join(self.repo, "clip.mov"), "wb") as f:
            f.write(b"\0" * 10)
        with open(os.path.join(self.repo, "big.bin"), "wb") as f:
            f.write(b"\0" * (5 * 1024 * 1024 + 1))
        self.git(self.repo, "add", "-A")
        out = self.capture("preflight", "--staged", "--repo", self.repo, expect=1)
        self.assertEqual(sorted((f["datei"], f["regel"]) for f in out["funde"]),
                         [("big.bin", "groesse"), ("clip.mov", "medien")])
        self.write(self.repo, ".preflight-allow", "# Kommentar\n*.mov\nbig.bin\n")
        self.assertEqual(self.capture("preflight", "--staged", "--repo", self.repo)["funde"], [])

    def test_pipeline_finding_flagged(self):
        self.write(self.repo, "docs/agent-artifacts/runs/x/a.jsonl", json.dumps({"t": GH}) + "\n")
        self.git(self.repo, "add", "-A")
        out = self.capture("preflight", "--staged", "--repo", self.repo, expect=1)
        self.assertTrue(out["funde"][0]["pipeline"])
        self.assertIn("Pipeline-Fehler", out["probleme"][0])

    def test_corrupt_gzip_is_rejected(self):
        self.write(self.repo, "incomplete.gz", "not a gzip stream")
        out = self.capture("preflight", self.repo, "--repo", self.repo, expect=1)
        self.assertEqual(out["funde"][0]["regel"], "gzip_nicht_pruefbar")

    def test_gz_scanned(self):
        p = os.path.join(self.repo, "docs", "agent-artifacts", "t.jsonl.gz")
        os.makedirs(os.path.dirname(p))
        with gzip.open(p, "wt") as f:
            f.write(f"{GH}\n")
        out = self.capture("preflight", p, "--repo", self.repo, expect=1)
        self.assertEqual(out["funde"][0]["regel"], "github")

    def test_usage(self):
        self.capture("preflight", "--repo", self.repo, expect=2)
        self.capture("preflight", "--staged", "--repo", self.tmp, expect=2)
        self.capture("preflight", os.path.join(self.repo, "fehlt"), "--repo", self.repo, expect=2)


class InstallHook(CaptureEnv):
    def setUp(self):
        super().setUp()
        self.repo = self.make_repo("hk")
        self.wt = os.path.join(self.tmp, "wt-hk")
        self.git(self.repo, "worktree", "add", "-q", "-b", "f", self.wt, "main")
        self.hook = os.path.join(self.repo, ".git", "hooks", "pre-commit")

    def test_install_into_common_dir_idempotent(self):
        out = self.capture("install-hook", self.wt)
        self.assertEqual(os.path.realpath(out["hook"]), os.path.realpath(self.hook))
        self.assertEqual(out["status"], "installiert")
        self.assertTrue(os.access(self.hook, os.X_OK))
        self.assertIn("preflight --staged", read(self.hook))
        self.assertEqual(self.capture("install-hook", self.repo)["status"], "unveraendert")

    def test_hook_blocks_commit(self):
        self.capture("install-hook", self.wt)
        self.write(self.wt, "s.txt", f"{GH}\n")
        self.git(self.wt, "add", "s.txt")
        with self.assertRaises(AssertionError):
            self.git(self.wt, "commit", "-q", "-m", "x")
        self.write(self.wt, "s.txt", "sauber\n")
        self.git(self.wt, "add", "s.txt")
        self.git(self.wt, "commit", "-q", "-m", "x")

    def test_foreign_hook_refused(self):
        os.makedirs(os.path.dirname(self.hook), exist_ok=True)
        with open(self.hook, "w") as f:
            f.write("#!/bin/sh\necho fremd\n")
        out = self.capture("install-hook", self.wt, expect=1)
        self.assertTrue(out["abbruch"])
        self.assertEqual(read(self.hook), "#!/bin/sh\necho fremd\n")

    def test_not_a_repo(self):
        self.capture("install-hook", os.path.join(self.tmp, "bin"), expect=2)


if __name__ == "__main__":
    unittest.main()
