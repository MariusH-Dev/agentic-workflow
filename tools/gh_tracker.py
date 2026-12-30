#!/usr/bin/env python3
"""GitHub-Tracker: Spec, Tickets und Bug eines Spaces als Issues, PR je Story und Repo.

  gh_tracker.py labels   <repo-key>
  gh_tracker.py publish  <slug> <repo-key>
  gh_tracker.py status   <slug> <NN|story|bug> <ready-for-agent|claimed|resolved>
  gh_tracker.py pr       <slug> <repo-key> --title TEXT --body-file PATH [--draft]
  gh_tracker.py pr-state <slug> <repo-key>
  gh_tracker.py sync     <slug> <repo-key>

Vertrag: docs/github-tracker.md. Antwort JSON auf stdout; Exit 0 Erfolg, 1 verweigert
(`abbruch`, `probleme`), 2 Aufruffehler. Nur ueber `gh`; merged nie, pusht nie.
Zuordnung in <space>/tracker.json (atomar geschrieben); jeder Lauf ist wiederholbar.
"""
import argparse, json, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wfconfig  # noqa: E402
import redact  # noqa: E402
from space import Refused, Usage, emit, repo_cfg, space_dir  # noqa: E402

STATUSES = ("ready-for-agent", "claimed", "resolved")
PROJECT_STATUS = {"ready-for-agent": "Todo", "claimed": "In Progress", "resolved": "Done"}
LABELS = {  # Name: (Farbe, Beschreibung)
    "story": ("5319e7", "Story (spec.md eines Spaces)"),
    "ticket": ("1d76db", "Task einer Story"),
    "bug": ("d73a4a", "Bug (bugs/<slug>.md)"),
    "status:ready-for-agent": ("c5def5", "bereit fuer einen Agenten"),
    "status:claimed": ("fbca04", "in Arbeit"),
    "status:resolved": ("0e8a16", "erledigt"),
}
SCOPE_RE = re.compile(r"missing required scopes?|INSUFFICIENT_SCOPES|requires? (one of )?the following scopes", re.I)
TICKET_RE = re.compile(r"^(\d{2,})-.*\.md$")
STATUS_LINE = re.compile(r"^\*\*Status:\*\*[ \t]*(.*?)[ \t]*$", re.M)
BLOCKED_LINE = re.compile(r"^\*\*Blocked by:\*\*[ \t]*(.*?)[ \t]*$", re.M)
REPO_RE = re.compile(r"^[\w.-]+/[\w.-]+$")


# --- gh ---------------------------------------------------------------------------

class GhError(Exception):
    def __init__(self, cmd, rc, stderr):
        self.cmd, self.rc, self.stderr = cmd, rc, redact.redact_text(stderr or "")
        text = self.stderr.strip()[:400] or f"exit {rc}"
        super().__init__(f"gh {' '.join(cmd[:3])}: {text}")

    @property
    def scope_missing(self):
        return bool(SCOPE_RE.search(self.stderr))


def gh(*args, stdin=None, ok=(0,)):
    try:
        r = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True)
    except FileNotFoundError:
        raise GhError(list(args), 127, "gh nicht gefunden")
    if r.returncode not in ok:
        raise GhError(list(args), r.returncode, r.stderr or r.stdout)
    return r.stdout


def ghj(*args, **kw):
    out = gh(*args, **kw)
    try:
        return json.loads(out) if out.strip() else None
    except ValueError:
        raise GhError(list(args), 0, f"keine JSON-Antwort: {out[:200]}")


# --- Lauf: Space, Zuordnung, Probleme ---------------------------------------------

class Run:
    def __init__(self, cfg, slug, repo_key=None, need_space=True):
        self.cfg, self.slug = cfg, slug
        self.path = space_dir(cfg, slug) if slug else None
        if need_space and not os.path.isdir(self.path):
            raise Refused([f"Kein Space {slug} unter {self.path}"])
        self.space = {}
        if self.path and os.path.isfile(os.path.join(self.path, "space.json")):
            with open(os.path.join(self.path, "space.json"), encoding="utf-8") as f:
                self.space = json.load(f)
        self.profile = self.space.get("profile")
        self.repo_key = repo_key
        self.repo_conf = repo_cfg(cfg, repo_key) if repo_key else {}
        self.repo = self.repo_conf.get("github") if repo_key else None
        if repo_key and not (isinstance(self.repo, str) and REPO_RE.match(self.repo)):
            raise Usage(f"[repos.{repo_key}] braucht github = \"owner/name\" (ist {self.repo!r})")
        self.tr = self.load_tracker()
        self.probleme, self.hinweise, self.scopes = [], [], set()

    # tracker.json
    def tracker_path(self):
        return os.path.join(self.path, "tracker.json")

    def load_tracker(self):
        base = {"repo": None, "story": None, "tickets": {}, "bug": None, "pr": {}, "project_items": {},
                "ids": {}, "project": None}
        if self.path and os.path.isfile(self.tracker_path()):
            with open(self.tracker_path(), encoding="utf-8") as f:
                base.update(json.load(f))
        return base

    def save(self):
        write_atomic(self.tracker_path(), json.dumps(self.tr, indent=2, ensure_ascii=False) + "\n")

    def bind_repo(self):
        """Issues eines Spaces liegen in genau einem Repo."""
        if self.tr.get("repo") and self.tr["repo"] != self.repo:
            raise Refused([f"tracker.json gehoert zu {self.tr['repo']}, nicht {self.repo}"])
        if not self.tr.get("repo"):
            self.tr["repo"] = self.repo
            self.save()

    def require_github(self):
        tracker = wfconfig.value(self.cfg, "tracker", self.repo_conf, self.profile, "local")
        if tracker != "github":
            raise Refused([f"Tracker ist {tracker!r}, nicht \"github\" (Profil {self.profile})"])

    # Zuordnung
    def get(self, key):
        return self.tr["tickets"].get(key) if key not in ("story", "bug") else self.tr.get(key)

    def put(self, key, number):
        if key in ("story", "bug"):
            self.tr[key] = number
        else:
            self.tr["tickets"][key] = number
        self.save()

    # Fehler sammeln statt abbrechen; Wiederholung holt den Rest nach
    def step(self, what, fn, *a, **kw):
        try:
            return fn(*a, **kw)
        except GhError as e:
            if e.scope_missing:
                scope = "project" if e.cmd[:1] == ["project"] else "repo"
                if scope not in self.scopes:
                    self.probleme.append(f"fehlender_scope: {scope} ({what}): {e.stderr.strip()[:300]}"
                                         f" -> gh auth refresh -s {scope}")
                self.scopes.add(scope)
            else:
                self.probleme.append(f"{what}: {e}")
            return None

    def result(self, out):
        if self.hinweise:
            out["hinweise"] = self.hinweise
        if self.probleme:
            if self.scopes:
                out["fehlender_scope"] = sorted(self.scopes)
            raise Refused(self.probleme, **out)
        return out


def write_atomic(target, text):
    tmp = f"{target}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, target)


# --- Lokale Dateien -----------------------------------------------------------------

def marker(slug, key):
    return f"<!-- wf:{slug}:{key} -->"


def read_text(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def title_of(text, fallback):
    m = re.search(r"^#[ \t]+(.+?)[ \t]*#*[ \t]*$", text, re.M)
    return m.group(1).strip() if m else fallback


def status_of(text):
    m = STATUS_LINE.search(text)
    if not m:
        return None
    v = m.group(1).strip().strip("`*").strip()
    return v if v in STATUSES else None


def blockers_of(text):
    m = BLOCKED_LINE.search(text)
    if not m:
        return []
    return [n.zfill(2) for n in re.findall(r"\d+", m.group(1))]


def local_items(run):
    """[(key, kind, pfad)]: story oder bug zuerst, dann Tickets nach Nummer."""
    items = []
    spec = os.path.join(run.path, "spec.md")
    bugs = os.path.join(run.path, "bugs")
    if os.path.isfile(spec):
        items.append(("story", "story", spec))
    elif os.path.isdir(bugs):
        names = sorted(n for n in os.listdir(bugs) if n.endswith(".md"))
        pick = f"{run.slug}.md" if f"{run.slug}.md" in names else (names[0] if names else None)
        if pick:
            items.append(("bug", "bug", os.path.join(bugs, pick)))
    tdir = os.path.join(run.path, "tickets")
    if os.path.isdir(tdir):
        for n in sorted(os.listdir(tdir)):
            m = TICKET_RE.match(n)
            if m:
                items.append((m.group(1), "ticket", os.path.join(tdir, n)))
    return items


def item_data(run, key, kind, path):
    if os.path.islink(path) or os.path.islink(os.path.dirname(path)):
        raise Refused([f"{key}: Keine verlinkten Texte an GitHub senden"])
    text = read_text(path)
    fallback = os.path.splitext(os.path.basename(path))[0]
    status = status_of(text) or ("ready-for-agent" if kind == "ticket" else None)
    # Den Status fuehrt das Label; im Body wuerde die Zeile nach jedem `status` abweichen.
    shown = re.sub(r"\n{3,}", "\n\n", STATUS_LINE.sub("", text)).rstrip("\n")
    body = shown + "\n\n" + marker(run.slug, key) + "\n"
    return {"key": key, "kind": kind, "path": path, "title": title_of(text, fallback),
            "body": body, "status": status, "blocked_by": blockers_of(text) if kind != "story" else []}


def norm(body):
    return (body or "").replace("\r\n", "\n").strip()


def strip_marker(body):
    return re.sub(r"\s*<!-- wf:[^>]*-->\s*$", "", norm(body)).strip()


def set_local_status(path, value):
    text = read_text(path)
    line = f"**Status:** {value}"
    if STATUS_LINE.search(text):
        new = STATUS_LINE.sub(line, text, count=1)
    elif BLOCKED_LINE.search(text):
        new = BLOCKED_LINE.sub(lambda m: m.group(0) + "\n" + line, text, count=1)
    else:
        lines = text.split("\n", 1)
        new = lines[0] + "\n\n" + line + ("\n" + lines[1] if len(lines) > 1 else "\n")
    if new != text:
        write_atomic(path, new)
    return new != text


# --- Issues -------------------------------------------------------------------------

def issue_url(repo, n):
    return f"https://{os.environ.get('GH_HOST') or 'github.com'}/{repo}/issues/{n}"


def search_marker(run, key):
    """Nummer des Issues mit dem Marker; mehrere Treffer: das kleinste, mit Hinweis."""
    m = marker(run.slug, key)
    res = ghj("issue", "list", "-R", run.repo, "--search", f'"wf:{run.slug}:{key}" in:body',
              "--state", "all", "--json", "number,id,body", "--limit", "50") or []
    hits = sorted(i["number"] for i in res if m in (i.get("body") or ""))
    if len(hits) > 1:
        run.hinweise.append(f"{key}: mehrere Issues mit Marker {hits}, genommen #{hits[0]}")
    return hits[0] if hits else None


def db_id(run, n):
    """REST-ID (Zahl) des Issues; Sub-Issues und Abhaengigkeiten brauchen sie statt der Nummer."""
    ids = run.tr.setdefault("ids", {})
    if str(n) not in ids:
        ids[str(n)] = ghj("api", f"repos/{run.repo}/issues/{n}")["id"]
        run.save()
    return ids[str(n)]


def view(run, n):
    return ghj("issue", "view", str(n), "-R", run.repo, "--json", "number,title,body,labels,state")


def label_names(issue):
    return {l["name"] for l in issue.get("labels") or []}


def wanted_labels(kind, status):
    return {kind} | ({f"status:{status}"} if status else set())


def create_issue(run, it):
    payload = {"title": it["title"], "body": it["body"], "labels": sorted(wanted_labels(it["kind"], it["status"]))}
    res = ghj("api", "-X", "POST", f"repos/{run.repo}/issues", "--input", "-", stdin=json.dumps(payload))
    run.tr.setdefault("ids", {})[str(res["number"])] = res["id"]
    run.put(it["key"], res["number"])
    return res["number"]


def apply_state(run, n, state, status):
    if status == "resolved" and state == "OPEN":
        gh("issue", "close", str(n), "-R", run.repo, "--reason", "completed")
        return "geschlossen"
    if status and status != "resolved" and state == "CLOSED":
        gh("issue", "reopen", str(n), "-R", run.repo)
        return "wieder geoeffnet"
    return None


def update_issue(run, n, it):
    """Titel, Body, Labels angleichen; nur wenn etwas abweicht."""
    cur = view(run, n)
    args, changed = ["issue", "edit", str(n), "-R", run.repo], []
    stdin = None
    if cur.get("title") != it["title"]:
        args += ["--title", it["title"]]; changed.append("titel")
    if norm(cur.get("body")) != norm(it["body"]):
        args += ["--body-file", "-"]; stdin = it["body"]; changed.append("body")
    have = label_names(cur)
    want = wanted_labels(it["kind"], it["status"])
    for l in sorted(want - have):
        args += ["--add-label", l]; changed.append(f"+{l}")
    if it["status"]:
        for l in sorted(l for l in have if l.startswith("status:") and l not in want):
            args += ["--remove-label", l]; changed.append(f"-{l}")
    if changed:
        gh(*args, stdin=stdin)
    st = apply_state(run, n, cur.get("state"), it["status"])
    if st:
        changed.append(st)
    return changed


def ensure_labels(run):
    have = {l["name"] for l in ghj("label", "list", "-R", run.repo, "--json", "name", "--limit", "500") or []}
    created = []
    for name, (color, desc) in LABELS.items():
        if name not in have:
            gh("label", "create", name, "-R", run.repo, "--color", color, "--description", desc)
            created.append(name)
    return created


# --- Project --------------------------------------------------------------------------

def project_number(run):
    n = wfconfig.value(run.cfg, "github_project", run.repo_conf, run.profile)
    return int(n) if n not in (None, "", 0) else None


def project_meta(run):
    num, owner = project_number(run), run.repo.split("/")[0]
    c = run.tr.get("project") or {}
    if c.get("number") == num and c.get("owner") == owner and c.get("id") and c.get("field_id"):
        return c
    pid = ghj("project", "view", str(num), "--owner", owner, "--format", "json")["id"]
    fields = (ghj("project", "field-list", str(num), "--owner", owner, "--format", "json", "--limit", "100")
              or {}).get("fields", [])
    f = next((f for f in fields if f.get("name") == "Status"), None)
    if not f:
        run.probleme.append(f"Project {owner}/{num}: kein Feld Status")
        return None
    c = {"owner": owner, "number": num, "id": pid, "field_id": f["id"],
         "options": {o["name"]: o["id"] for o in f.get("options") or []}}
    run.tr["project"] = c
    run.save()
    return c


def project_set(run, n, status):
    """Issue als Item ins Project, Feld Status setzen. Ohne github_project nichts."""
    if project_number(run) is None or "project" in run.scopes or getattr(run, "project_off", False):
        return None
    meta = run.step("project", project_meta, run)
    if not meta:
        run.project_off = True  # Fehler einmal melden, nicht je Issue
        return None
    items = run.tr.setdefault("project_items", {})
    if str(n) not in items:
        res = run.step(f"project item-add #{n}", ghj, "project", "item-add", str(meta["number"]),
                       "--owner", meta["owner"], "--url", issue_url(run.repo, n), "--format", "json")
        if not res:
            return None
        items[str(n)] = res["id"]
        run.save()
    if not status:
        return items[str(n)]
    name = PROJECT_STATUS[status]
    opt = meta["options"].get(name)
    if not opt:
        run.probleme.append(f"Project {meta['owner']}/{meta['number']}: Status-Option {name!r} fehlt")
        return None
    run.step(f"project item-edit #{n}", gh, "project", "item-edit", "--id", items[str(n)],
             "--field-id", meta["field_id"], "--project-id", meta["id"], "--single-select-option-id", opt)
    return items[str(n)]


# --- Verknuepfungen -------------------------------------------------------------------

def link_sub_issues(run, parent, children):
    have = {i["number"] for i in ghj("api", f"repos/{run.repo}/issues/{parent}/sub_issues?per_page=100") or []}
    added = []
    for c in children:
        if c not in have:
            gh("api", "-X", "POST", f"repos/{run.repo}/issues/{parent}/sub_issues",
               "-F", f"sub_issue_id={db_id(run, c)}")
            added.append(c)
    return added


def link_blocked_by(run, n, blockers):
    have = {i["number"] for i in
            ghj("api", f"repos/{run.repo}/issues/{n}/dependencies/blocked_by?per_page=100") or []}
    added = []
    for b in blockers:
        if b not in have:
            gh("api", "-X", "POST", f"repos/{run.repo}/issues/{n}/dependencies/blocked_by",
               "-F", f"issue_id={db_id(run, b)}")
            added.append(b)
    return added


# --- Kommandos --------------------------------------------------------------------------

def cmd_labels(cfg, a):
    run = Run(cfg, None, a.repo, need_space=False)
    created = run.step("labels", ensure_labels, run)
    return run.result({"repo": run.repo, "angelegt": created or []})


def check_public_text(label, *parts):
    """Stop before any remote write. Report rules and line numbers only."""
    findings = redact.scan_text("\n".join(parts))
    if findings:
        issues = [f"{label}, Zeile {line}: {rule}" for line, rule in findings]
        raise Refused(["Vor der Veroeffentlichung bereinigen", *issues])


def cmd_publish(cfg, a):
    run = Run(cfg, a.slug, a.repo)
    run.require_github()
    items = [item_data(run, *i) for i in local_items(run)]
    if not items or items[0]["kind"] not in ("story", "bug"):
        raise Refused([f"Weder spec.md noch bugs/*.md in {run.path}"])
    for item in items:
        check_public_text(item["key"], item["title"], item["body"])
    run.bind_repo()
    run.step("labels", ensure_labels, run)
    out = {"repo": run.repo, "angelegt": [], "aktualisiert": {}, "wiedergefunden": [],
           "sub_issues": [], "blocked_by": {}, "project": {}}
    nums = {}
    for it in items:
        key = it["key"]
        n = run.get(key)
        if n is None:
            n = run.step(f"suche {key}", search_marker, run, key)
            if n is not None:
                run.put(key, n)
                out["wiedergefunden"].append(key)
        if n is None:
            n = run.step(f"anlegen {key}", create_issue, run, it)
            if n is None:
                continue
            out["angelegt"].append(key)
            run.step(f"zustand {key}", apply_state, run, n, "OPEN", it["status"])
        else:
            changed = run.step(f"aktualisieren {key}", update_issue, run, n, it)
            if changed:
                out["aktualisiert"][key] = changed
        nums[key] = n
        if project_set(run, n, it["status"]):
            out["project"][key] = run.tr["project_items"][str(n)]
    parent = nums.get(items[0]["key"])
    tickets = [it for it in items if it["kind"] == "ticket" and it["key"] in nums]
    if parent and tickets:
        added = run.step("sub_issues", link_sub_issues, run, parent, [nums[t["key"]] for t in tickets])
        out["sub_issues"] = [t["key"] for t in tickets if nums[t["key"]] in (added or [])]
    for t in tickets:
        missing = [b for b in t["blocked_by"] if b not in nums]
        if missing:
            run.probleme.append(f"{t['key']}: Blocked by {missing} ohne Issue")
        bl = [nums[b] for b in t["blocked_by"] if b in nums]
        if bl:
            added = run.step(f"blocked_by {t['key']}", link_blocked_by, run, nums[t["key"]], bl)
            if added:
                out["blocked_by"][t["key"]] = added
    out["zuordnung"] = {"story": run.tr["story"], "bug": run.tr["bug"], "tickets": run.tr["tickets"]}
    return run.result(out)


def cmd_status(cfg, a):
    if a.wert not in STATUSES:
        raise Usage(f"Status {a.wert!r}: erlaubt {', '.join(STATUSES)}")
    run = Run(cfg, a.slug)
    key = a.ziel if a.ziel in ("story", "bug") else a.ziel.zfill(2)
    if not re.match(r"^(story|bug|\d{2,})$", key):
        raise Usage(f"Ziel {a.ziel!r}: NN, story oder bug")
    if not run.tr.get("repo"):
        raise Refused([f"Keine tracker.json in {run.path}; zuerst publish oder sync"])
    run.repo = run.tr["repo"]
    run.repo_conf = next((r for r in cfg.get("repos", {}).values() if r.get("github") == run.repo), {})
    run.require_github()
    item = next((i for i in local_items(run) if i[0] == key), None)
    n = run.get(key)
    if n is None:
        raise Refused([f"{key}: kein Issue zugeordnet; zuerst publish oder sync"])
    out = {"repo": run.repo, "issue": n, "status": a.wert}

    def labels_and_state():
        cur = view(run, n)
        have = label_names(cur)
        args = ["issue", "edit", str(n), "-R", run.repo]
        want = f"status:{a.wert}"
        if want not in have:
            args += ["--add-label", want]
        args += [x for l in sorted(have) if l.startswith("status:") and l != want for x in ("--remove-label", l)]
        if len(args) > 5:
            gh(*args)
        return apply_state(run, n, cur.get("state"), a.wert)

    st = run.step(f"status #{n}", labels_and_state)
    if st:
        out["zustand"] = st
    if project_set(run, n, a.wert):
        out["project_item"] = run.tr["project_items"][str(n)]
    if item:
        out["lokal"] = os.path.relpath(item[2], run.path)
        out["lokal_geaendert"] = set_local_status(item[2], a.wert)
    else:
        run.hinweise.append(f"{key}: keine lokale Datei")
    return run.result(out)


def ref(run, n):
    return f"#{n}" if run.tr.get("repo") in (None, run.repo) else f"{run.tr['repo']}#{n}"


def pr_body(run, body):
    """Haengt Closes #<story|bug> und die Ticketliste an, wenn sie fehlen."""
    add = []
    anchor = run.tr.get("story") or run.tr.get("bug")
    if anchor:
        r = ref(run, anchor)
        if not re.search(rf"(?i)\b(close[sd]?|fix(e[sd])?|resolve[sd]?)\s+{re.escape(r)}(?!\d)", body):
            add.append(f"Closes {r}")
    m = marker(run.slug, "tickets")
    tickets = sorted(run.tr.get("tickets", {}).items())
    if tickets and m not in body:
        titles = {i[0]: item_data(run, *i)["title"] for i in local_items(run) if i[1] == "ticket"}
        add += ["", m, "Tickets:"] + [f"- {ref(run, n)} {titles.get(k, k)}" for k, n in tickets]
    return body.rstrip("\n") + ("\n\n" + "\n".join(add).strip("\n") if add else "") + "\n"


def branch_base(run):
    r = (run.space.get("repos") or {}).get(run.repo_key) or {}
    branch = r.get("branch") or f"{run.repo_conf.get('branch_prefix', '')}{run.slug}"
    base = r.get("base") or run.repo_conf.get("base") or "main"
    return branch, base


def find_pr(run, branch):
    prs = ghj("pr", "list", "-R", run.repo, "--head", branch, "--state", "all",
              "--json", "number,state,url,isDraft", "--limit", "20") or []
    return sorted(prs, key=lambda p: -p["number"])


def cmd_pr(cfg, a):
    run = Run(cfg, a.slug, a.repo)
    if os.path.islink(a.body_file):
        raise Refused(["--body-file darf kein symbolischer Link sein"])
    try:
        body = read_text(a.body_file)
    except OSError as e:
        raise Usage(f"--body-file: {e}")
    branch, base = branch_base(run)
    body = pr_body(run, body)
    check_public_text("PR", a.title, body)
    prs = run.step("pr list", find_pr, run, branch)
    if prs is None:
        return run.result({})
    open_ = next((p for p in prs if p["state"] == "OPEN"), None)
    out = {"repo": run.repo, "branch": branch, "base": base}
    if open_:
        n = open_["number"]
        run.step(f"pr edit #{n}", gh, "pr", "edit", str(n), "-R", run.repo, "--title", a.title,
                 "--body-file", "-", stdin=body)
        out.update(pr=n, aktion="aktualisiert", url=open_.get("url"))
        if a.draft and not open_.get("isDraft"):
            run.hinweise.append("--draft gilt nur beim Anlegen; bestehender PR bleibt, wie er ist")
    elif any(p["state"] == "MERGED" for p in prs):
        m = next(p for p in prs if p["state"] == "MERGED")
        raise Refused([f"PR #{m['number']} fuer {branch} ist schon gemergt"], pr=m["number"])
    else:
        args = ["pr", "create", "-R", run.repo, "--head", branch, "--base", base, "--title", a.title,
                "--body-file", "-"] + (["--draft"] if a.draft else [])
        url = run.step("pr create", gh, *args, stdin=body)
        if url is None:
            return run.result(out)
        m = re.search(r"/pull/(\d+)", url)
        n = int(m.group(1)) if m else None
        out.update(pr=n, aktion="angelegt", url=url.strip().splitlines()[-1] if url.strip() else None)
    if out.get("pr") and run.tr["pr"].get(run.repo_key) != out["pr"]:
        run.tr["pr"][run.repo_key] = out["pr"]
        run.save()
    return run.result(out)


def checks(run, n):
    out = gh("pr", "checks", str(n), "-R", run.repo, "--json", "name,state,bucket,link", ok=(0, 1, 8))
    try:
        return json.loads(out) if out.strip() else []
    except ValueError:
        return []


def cmd_pr_state(cfg, a):
    run = Run(cfg, a.slug, a.repo)
    n = run.tr.get("pr", {}).get(a.repo)
    if n is None:
        branch, _ = branch_base(run)
        prs = run.step("pr list", find_pr, run, branch)
        if not prs:
            if prs is not None:
                run.probleme.append(f"Kein PR fuer {branch}")
            return run.result({"repo": run.repo})
        n = next((p for p in prs if p["state"] == "OPEN"), prs[0])["number"]
    v = run.step(f"pr view #{n}", ghj, "pr", "view", str(n), "-R", run.repo, "--json",
                 "number,state,isDraft,reviewDecision,url,title")
    if v is None:
        return run.result({"repo": run.repo, "pr": n})
    cs = run.step(f"pr checks #{n}", checks, run, n) or []
    summary = {}
    for c in cs:
        b = c.get("bucket") or "unbekannt"
        summary[b] = summary.get(b, 0) + 1
    return run.result({"repo": run.repo, "pr": n, "state": v.get("state"), "draft": v.get("isDraft"),
                       "review": v.get("reviewDecision") or None, "url": v.get("url"),
                       "checks": cs, "checks_summe": summary})


def cmd_sync(cfg, a):
    run = Run(cfg, a.slug, a.repo)
    run.require_github()
    run.bind_repo()
    out = {"repo": run.repo, "wiedergefunden": [], "fehlt": [], "abweichungen": []}
    for i in local_items(run):
        it = item_data(run, *i)
        key = it["key"]
        n = run.get(key)
        cur = None
        if n is not None:
            try:
                cur = view(run, n)
            except GhError as e:
                run.hinweise.append(f"{key}: #{n} nicht lesbar ({e}), suche Marker")
                n = None
        if n is None:
            n = run.step(f"suche {key}", search_marker, run, key)
            if n is None:
                out["fehlt"].append(key)
                continue
            run.put(key, n)
            out["wiedergefunden"].append(key)
            cur = run.step(f"view {key}", view, run, n)
            if cur is None:
                continue
        diff = []
        if cur.get("title") != it["title"]:
            diff.append({"feld": "titel", "lokal": it["title"], "github": cur.get("title")})
        if strip_marker(cur.get("body")) != strip_marker(it["body"]):
            diff.append({"feld": "body"})
        gh_status = sorted(l[7:] for l in label_names(cur) if l.startswith("status:"))
        if it["status"] and gh_status != [it["status"]]:
            diff.append({"feld": "status", "lokal": it["status"], "github": gh_status})
        if it["status"] and (cur.get("state") == "CLOSED") != (it["status"] == "resolved"):
            diff.append({"feld": "zustand", "lokal": it["status"], "github": cur.get("state")})
        for d in diff:
            out["abweichungen"].append({"item": key, "issue": n, **d})
    branch, _ = branch_base(run)
    prs = run.step("pr list", find_pr, run, branch) or []
    open_ = next((p for p in prs if p["state"] == "OPEN"), None)
    if open_ and run.tr["pr"].get(a.repo) != open_["number"]:
        run.tr["pr"][a.repo] = open_["number"]
        run.save()
        out["pr"] = open_["number"]
    out["zuordnung"] = {"story": run.tr["story"], "bug": run.tr["bug"], "tickets": run.tr["tickets"],
                        "pr": run.tr["pr"]}
    return run.result(out)


# --- CLI ----------------------------------------------------------------------------------

def parser():
    ap = argparse.ArgumentParser(prog="gh_tracker.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("labels"); p.add_argument("repo")
    p = sub.add_parser("publish"); p.add_argument("slug"); p.add_argument("repo")
    p = sub.add_parser("status"); p.add_argument("slug"); p.add_argument("ziel"); p.add_argument("wert")
    p = sub.add_parser("pr"); p.add_argument("slug"); p.add_argument("repo")
    p.add_argument("--title", required=True); p.add_argument("--body-file", required=True)
    p.add_argument("--draft", action="store_true")
    p = sub.add_parser("pr-state"); p.add_argument("slug"); p.add_argument("repo")
    p = sub.add_parser("sync"); p.add_argument("slug"); p.add_argument("repo")
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        cfg = wfconfig.load()
    except (OSError, ValueError) as e:
        emit({"fehler": f"Konfiguration {wfconfig.config_path()}: {e}"}, 2)
    try:
        emit(globals()["cmd_" + a.cmd.replace("-", "_")](cfg, a))
    except Usage as e:
        emit({"fehler": str(e)}, 2)
    except Refused as e:
        emit({"abbruch": True, "probleme": e.probleme, **e.extra}, 1)
    except GhError as e:
        emit({"abbruch": True, "probleme": [str(e)]}, 1)


if __name__ == "__main__":
    main()
