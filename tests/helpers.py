"""Testumgebung: temporaere Konfiguration, Git-Repos und falsche herdr/gh/docker auf PATH.

Nichts hier beruehrt ~/Dev/.worktrees, die echte Herdr-Session oder echte Repos.
"""
import json, os, shutil, subprocess, sys, tempfile, textwrap, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPACE = os.path.join(ROOT, "tools", "space.py")
sys.path.insert(0, os.path.join(ROOT, "tools"))

FAKE_HERDR = r'''
import json, os, sys
state_path, log_path = os.environ["FAKE_HERDR_STATE"], os.environ["FAKE_HERDR_LOG"]
st = json.load(open(state_path)) if os.path.exists(state_path) else {}
st.setdefault("n", 0); st.setdefault("workspaces", []); st.setdefault("agents", {})
args = sys.argv[1:]
with open(log_path, "a") as f:
    f.write(json.dumps(args) + "\n")
def nid(p):
    st["n"] += 1
    return f"{p}{st['n']}"
def out(res):
    json.dump(st, open(state_path, "w")); print(json.dumps({"result": res})); sys.exit(0)
def err(code):
    json.dump(st, open(state_path, "w"))
    sys.stderr.write(json.dumps({"error": {"code": code, "message": code}})); sys.exit(1)
def opt(name):
    return args[args.index(name) + 1] if name in args else None
cmd = args[:2]
if cmd == ["workspace", "list"]:
    out({"workspaces": st["workspaces"]})
if cmd == ["workspace", "create"]:
    w = nid("w"); st["workspaces"].append({"workspace_id": w, "label": opt("--label")})
    out({"workspace": {"workspace_id": w}, "tab": {"tab_id": nid(w + ":t")}, "root_pane": {"pane_id": nid(w + ":p")}})
if cmd == ["workspace", "close"]:
    st["workspaces"] = [w for w in st["workspaces"] if w["workspace_id"] != args[2]]; out({})
if cmd == ["tab", "create"]:
    out({"tab": {"tab_id": nid("t")}, "root_pane": {"pane_id": nid("p")}})
if cmd == ["tab", "rename"]:
    out({})
if cmd == ["pane", "split"]:
    out({"pane": {"pane_id": nid("p")}})
if cmd == ["agent", "start"]:
    name = args[2]
    if st.get("busy", {}).get(name, 0) > 0:
        st["busy"][name] -= 1; err("agent_pane_busy")
    if name in st.get("not_ready", []):
        err("agent_not_ready")
    st["agents"].setdefault(name, "idle"); out({"agent": {"name": name}})
if cmd == ["agent", "prompt"]:
    out({})
if cmd == ["agent", "get"]:
    out({"agent": {"name": args[2], "status": st["agents"].get(args[2], "unknown")}})
if cmd == ["agent", "read"]:
    out({"agent": args[2], "text": st.get("screen", "")})
if cmd == ["agent", "list"]:
    out({"agents": [{"name": n, "status": s} for n, s in st["agents"].items()]})
err("unknown_command")
'''

FAKE_GH = r'''
import json, os, sys
with open(os.environ["FAKE_GH_LOG"], "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
state = os.environ.get("FAKE_GH_STATE", "")
if not state:
    sys.stderr.write("no pull requests found"); sys.exit(1)
print(json.dumps({"state": state}))
'''

FAKE_DOCKER = r'''
import json, os, sys
with open(os.environ["FAKE_DOCKER_LOG"], "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
'''

CONFIG = '''
[defaults]
agent_docs        = "committed"
pr_template       = "matt"
release_branch    = "main"
pr_budget_lines   = 800
pr_budget_tickets = 5

[layout]
worktree_root     = "{root}"
port_step         = 100
warn_spaces       = {warn}
reserved_ports    = [5273]
context_threshold = 40

[profiles.feature]
tracker           = "local"
orchestrator_kind = "claude"
worker_kind       = "claude"
reviewer_kind     = "codex"

[profiles.solo]
tracker           = "local"
worker_kind       = "claude"
reviewer_kind     = "codex"
pr_budget_lines   = 60
pr_budget_tickets = 1

[repos]
'''


def jload(path):
    with open(path) as f:
        return json.load(f)


def jlines(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(l) for l in f]


def read(path):
    with open(path) as f:
        return f.read()


def write_exe(path, body):
    with open(path, "w") as f:
        f.write(f"#!{sys.executable}\n{body}")
    os.chmod(path, 0o755)


class Env(unittest.TestCase):
    """Basis: temp-Ordner, Konfiguration, falsche Binaries, Hilfen fuer Git und CLI."""

    warn = 6

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="space-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "worktrees")
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        write_exe(os.path.join(self.bin, "herdr"), FAKE_HERDR)
        write_exe(os.path.join(self.bin, "gh"), FAKE_GH)
        write_exe(os.path.join(self.bin, "docker"), FAKE_DOCKER)
        self.cfg_path = os.path.join(self.tmp, "workflow.toml")
        self.herdr_state = os.path.join(self.tmp, "herdr-state.json")
        self.herdr_log = os.path.join(self.tmp, "herdr-log.jsonl")
        gitcfg = os.path.join(self.tmp, "gitconfig")
        open(gitcfg, "w").close()
        self.env = {**os.environ,
                    "PATH": self.bin + os.pathsep + os.environ.get("PATH", ""),
                    "WORKFLOW_CONFIG": self.cfg_path,
                    "WORKFLOW_OVERLAYS": os.path.join(self.tmp, "overlays"),
                    "FAKE_HERDR_STATE": self.herdr_state, "FAKE_HERDR_LOG": self.herdr_log,
                    "FAKE_GH_LOG": os.path.join(self.tmp, "gh-log.jsonl"), "FAKE_GH_STATE": "",
                    "FAKE_DOCKER_LOG": os.path.join(self.tmp, "docker-log.jsonl"),
                    "GIT_CONFIG_GLOBAL": gitcfg, "GIT_CONFIG_NOSYSTEM": "1"}
        self.repos_toml = ""
        self.write_config()

    # Konfiguration
    def write_config(self):
        with open(self.cfg_path, "w") as f:
            f.write(CONFIG.format(root=self.root, warn=self.warn) + self.repos_toml)

    def add_repo_config(self, key, body):
        self.repos_toml += f"\n[repos.{key}]\n" + textwrap.dedent(body)
        self.write_config()

    # Herdr-Zustand
    def herdr_set(self, **kw):
        st = jload(self.herdr_state) if os.path.exists(self.herdr_state) else {}
        st.update(kw)
        with open(self.herdr_state, "w") as f:
            json.dump(st, f)

    def herdr_calls(self):
        return jlines(self.herdr_log)

    def calls(self, *prefix):
        return [c for c in self.herdr_calls() if c[:len(prefix)] == list(prefix)]

    def clear_log(self):
        if os.path.exists(self.herdr_log):
            os.remove(self.herdr_log)

    # Git
    def git(self, cwd, *args):
        r = subprocess.run(["git", "-C", cwd, "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                           capture_output=True, text=True, env=self.env)
        if r.returncode != 0:
            raise AssertionError(f"git {args}: {r.stderr}")
        return r.stdout.strip()

    def make_repo(self, name, files=None):
        path = os.path.join(self.tmp, "src", name)
        os.makedirs(path)
        self.git(path, "init", "-q", "-b", "main")
        for rel, text in (files or {"README.md": "hallo\n"}).items():
            self.write(path, rel, text)
        self.git(path, "add", "-A")
        self.git(path, "commit", "-q", "-m", "init")
        return path

    def add_origin(self, repo):
        bare = repo + ".git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", bare], check=True, env=self.env)
        self.git(repo, "remote", "add", "origin", bare)
        self.git(repo, "push", "-q", "origin", "main")
        return bare

    def commit(self, wt, rel="code.py", text="x = 1\n", msg="change"):
        self.write(wt, rel, text)
        self.git(wt, "add", "-A")
        self.git(wt, "commit", "-q", "-m", msg)

    @staticmethod
    def write(base, rel, text):
        p = os.path.join(base, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)

    # CLI
    def run_cli(self, script, *args):
        r = subprocess.run([sys.executable, script, *args], capture_output=True, text=True, env=self.env)
        try:
            data = json.loads(r.stdout) if r.stdout.strip() else None
        except ValueError:
            data = None
        return r.returncode, data, r

    def space(self, *args, expect=0):
        code, data, r = self.run_cli(SPACE, *args)
        self.assertEqual(code, expect, f"{args}: stdout={r.stdout} stderr={r.stderr}")
        return data

    def state(self, slug):
        return jload(os.path.join(self.root, slug, "space.json"))


# --- falsches gh fuer tools/gh_tracker.py: kleiner GitHub-Zustand in FAKE_GHT_STATE ---

FAKE_GH_TRACKER = r'''
import json, os, re, sys
sp, lp = os.environ["FAKE_GHT_STATE"], os.environ["FAKE_GH_LOG"]
st = json.load(open(sp)) if os.path.exists(sp) else {}
for k, v in {"n": 9, "issues": {}, "labels": [], "sub": {}, "deps": {}, "prs": [], "items": {},
             "item_edits": [], "fail": [], "checks": [], "checks_rc": 0, "project": None}.items():
    st.setdefault(k, v)
args = sys.argv[1:]
stdin = sys.stdin.read() if "-" in args else ""
with open(lp, "a") as f:
    f.write(json.dumps(args) + "\n")
def save():
    json.dump(st, open(sp, "w"))
def out(obj):
    save(); print(obj if isinstance(obj, str) else json.dumps(obj)); sys.exit(0)
def err(msg, rc=1):
    save(); sys.stderr.write(msg + "\n"); sys.exit(rc)
def opt(name):
    return args[args.index(name) + 1] if name in args else None
def opts(name):
    return [args[i + 1] for i, a in enumerate(args) if a == name]
for f in st["fail"]:
    if args[:len(f["prefix"])] == f["prefix"]:
        err(f["stderr"], f.get("rc", 1))
def issue(n):
    i = st["issues"].get(str(n))
    if not i:
        err("gh: Not Found (HTTP 404)")
    return i
def by_id(i):
    hit = [x for x in st["issues"].values() if x["id"] == i]
    if not hit:
        err("gh: Validation Failed (HTTP 422): unbekannte id " + str(i))
    return hit[0]
def field(name):
    v = next(x for x in opts("-F") if x.startswith(name + "="))
    return int(v.split("=", 1)[1])
def view(i):
    return {"number": i["number"], "title": i["title"], "body": i["body"], "state": i["state"],
            "labels": [{"name": l} for l in i["labels"]]}
cmd = args[:2]
if cmd == ["label", "list"]:
    out([{"name": l} for l in st["labels"]])
if cmd == ["label", "create"]:
    if args[2] in st["labels"]:
        err("label already exists")
    st["labels"].append(args[2]); out("")
if args[0] == "api":
    rest, path = args[1:], None
    while rest:
        a = rest.pop(0)
        if a in ("-X", "-F", "-f", "--input", "--jq"):
            rest.pop(0)
        elif not a.startswith("-"):
            path = a
    path = path.split("?")[0]
    method = opt("-X") or "GET"
    m = re.match(r"^repos/([^/]+/[^/]+)/issues(?:/(\d+))?(?:/(sub_issues|dependencies/blocked_by))?$", path)
    if not m:
        err("gh: Not Found (HTTP 404)")
    n, sub = m.group(2), m.group(3)
    if n is None and method == "POST":
        p = json.loads(stdin)
        st["n"] += 1; num = st["n"]
        st["issues"][str(num)] = {"number": num, "id": 1000 + num, "node_id": f"I_{num}", "title": p["title"],
                                  "body": p["body"], "labels": p.get("labels", []), "state": "OPEN"}
        out({"number": num, "id": 1000 + num, "node_id": f"I_{num}",
             "html_url": f"https://github.com/{m.group(1)}/issues/{num}"})
    i = issue(n)
    if sub is None:
        out({"number": i["number"], "id": i["id"], "node_id": i["node_id"]})
    key = "sub" if sub == "sub_issues" else "deps"
    have = st[key].setdefault(n, [])
    if method == "GET":
        out([{"number": c, "id": 1000 + c} for c in have])
    other = by_id(field("sub_issue_id" if key == "sub" else "issue_id"))
    if other["number"] in have:
        err("gh: Validation Failed (HTTP 422): already exists")
    have.append(other["number"]); out({"number": i["number"]})
if cmd == ["issue", "view"]:
    out(view(issue(args[2])))
if cmd == ["issue", "edit"]:
    i = issue(args[2])
    if opt("--title"):
        i["title"] = opt("--title")
    if opt("--body-file") == "-":
        i["body"] = stdin
    i["labels"] = [l for l in i["labels"] if l not in opts("--remove-label")] + opts("--add-label")
    out("")
if cmd == ["issue", "close"]:
    issue(args[2])["state"] = "CLOSED"; out("")
if cmd == ["issue", "reopen"]:
    issue(args[2])["state"] = "OPEN"; out("")
if cmd == ["issue", "list"]:
    q = re.search(r'"([^"]+)"', opt("--search")).group(1)
    out([{"number": i["number"], "id": i["node_id"], "body": i["body"]}
         for i in st["issues"].values() if q in i["body"]])
if cmd[0] == "project":
    if st["project"] is None:
        err("could not find project")
    if cmd[1] == "view":
        out({"id": st["project"]["id"], "number": int(args[2])})
    if cmd[1] == "field-list":
        out({"fields": st["project"]["fields"], "totalCount": len(st["project"]["fields"])})
    if cmd[1] == "item-add":
        u = opt("--url")
        st["items"].setdefault(u, f"PVTI_{len(st['items']) + 1}")
        out({"id": st["items"][u]})
    if cmd[1] == "item-edit":
        st["item_edits"].append({"id": opt("--id"), "field": opt("--field-id"), "project": opt("--project-id"),
                                 "option": opt("--single-select-option-id")})
        out({})
if cmd == ["pr", "list"]:
    out([{k: p[k] for k in ("number", "state", "url", "isDraft")} for p in st["prs"] if p["head"] == opt("--head")])
if cmd == ["pr", "create"]:
    st["n"] += 1; num = st["n"]
    url = f"https://github.com/{opt('-R')}/pull/{num}"
    st["prs"].append({"number": num, "state": "OPEN", "url": url, "isDraft": "--draft" in args,
                      "head": opt("--head"), "base": opt("--base"), "title": opt("--title"), "body": stdin,
                      "reviewDecision": ""})
    out(url)
def pr(n):
    return next(p for p in st["prs"] if p["number"] == int(n))
if cmd == ["pr", "edit"]:
    p = pr(args[2]); p["title"] = opt("--title"); p["body"] = stdin; out(p["url"])
if cmd == ["pr", "view"]:
    p = pr(args[2]); out({k: p[k] for k in ("number", "state", "isDraft", "reviewDecision", "url", "title")})
if cmd == ["pr", "checks"]:
    save(); print(json.dumps(st["checks"])); sys.exit(st["checks_rc"])
err("unbekannt: " + " ".join(args))
'''


# --- Erfassung (capture.py, redact.py) ----------------------------------------------

CAPTURE = os.path.join(ROOT, "tools", "capture.py")
REDACT = os.path.join(ROOT, "tools", "redact.py")


def iso(dt):
    return dt.astimezone().isoformat(timespec="milliseconds")


class CaptureEnv(Env):
    """Env plus Quellen fuer capture.py: Claude-Projekte, Codex-Sitzungen, Beweisarchiv im temp-Ordner."""

    def setUp(self):
        super().setUp()
        self.claude = os.path.join(self.tmp, "home", ".claude", "projects")
        self.codex = os.path.join(self.tmp, "home", ".codex", "sessions")
        self.archive = os.path.join(self.tmp, "home", "Dev", ".agent-evidence-archive")
        self.env.update({"WF_CLAUDE_PROJECTS": self.claude, "WF_CODEX_SESSIONS": self.codex,
                         "WF_EVIDENCE_ARCHIVE": self.archive})

    def capture(self, *args, expect=0):
        code, data, r = self.run_cli(CAPTURE, *args)
        self.assertEqual(code, expect, f"{args}: stdout={r.stdout} stderr={r.stderr}")
        return data

    def make_space(self, slug, repo_name="app", created=None, agents=True):
        """Space-Ordner mit space.json, CONTEXT.md und einem Git-Worktree, ohne Herdr."""
        import datetime, space
        path = os.path.join(self.root, slug)
        os.makedirs(path)
        src = self.make_repo(repo_name.replace(" ", "_") + "-" + slug)
        wt = os.path.join(path, repo_name)
        self.git(src, "worktree", "add", "-q", "-b", slug, wt, "main")
        st = space.new_state(slug, "feature", 2, 0)
        st["created"] = iso(created or datetime.datetime.now() - datetime.timedelta(hours=1))
        st["repos"]["app"] = {"name": repo_name, "worktree": wt, "branch": slug, "base": "main",
                              "ports": {}, "db": None, "stacked_on": None}
        if agents:
            st["agents"] = {
                "orch": {"name": f"{slug}-orch", "kind": "claude", "role": "orchestrator", "pane": "w1:p1"},
                "app": {"name": f"{slug}-app", "kind": "claude", "role": "worker", "repo": "app", "pane": "w1:p2"},
                "app-rev": {"name": f"{slug}-app-rev", "kind": "codex", "role": "reviewer", "repo": "app",
                            "pane": "w1:p3"}}
        st["events"].append({"at": st["created"], "cmd": "stage1", "detail": {}})
        space.save_state(path, st)
        self.write(path, "CONTEXT.md", f"# {slug}\n\nProfil: feature\nStory: Beispielstory\n")
        return path, wt

    def claude_session(self, cwd, name, lines):
        import capture
        d = os.path.join(self.claude, capture.encode_cwd(cwd))
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "a") as f:
            for l in lines:
                f.write(json.dumps(l) + "\n")
        return p

    def codex_session(self, day, name, lines):
        d = os.path.join(self.codex, *day.split("/"))
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, name)
        with open(p, "a") as f:
            for l in lines:
                f.write(json.dumps(l) + "\n")
        return p
