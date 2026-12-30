#!/usr/bin/env python3
"""Spaces fuer den Entwicklungs-Workflow: anlegen, Agenten in Herdr, Kontext, Recycling, Abbau.

  space.py stage1   <slug> [--no-handoff] [--no-agents]
  space.py stage2   <slug> <repo>... [--dec PATH] [--base BRANCH [--base-story ID]] [--no-handoff] [--no-agents]
  space.py solo     <repo> <slug> [--review] [--no-agents]
  space.py context  <slug> [--agent NAME]
  space.py recycle  <slug> <rolle>
  space.py teardown <slug> [--force]
  space.py list     [--all]
  space.py status   <slug>

Vertrag: docs/space-tool.md. Antwort JSON auf stdout; Exit 0 Erfolg, 1 verweigert
(`abbruch`, `probleme`), 2 Aufruffehler. Konfiguration config/workflow.toml bzw.
WORKFLOW_CONFIG.
"""
import argparse, datetime, json, os, re, shutil, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wfconfig  # noqa: E402

ROOT = wfconfig.ROOT
SCRIPTS = os.path.join(ROOT, "scripts")
TOOLS = os.path.dirname(os.path.abspath(__file__))
AGENT_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
CODEX_PLACEHOLDER = "Bereit. Warte auf den nächsten Review-Brief. Antworte nur mit OK."
CONTEXT_PATTERNS = [  # (Muster, used aus n)
    (re.compile(r"(\d+)% context left", re.I), lambda n: 100 - n),
    (re.compile(r"Context left until auto-compact: (\d+)%", re.I), lambda n: 100 - n),
    (re.compile(r"(\d+)% used", re.I), lambda n: n),  # deckt auch "context: n% used"
    (re.compile(r"ctx[: ]+(\d+)%", re.I), lambda n: n),
]
BUSY_RETRIES, BUSY_DELAY = 20, 0.5
START_TIMEOUT_MS, WAIT_TIMEOUT_MS = 30000, 120000


# --- Ausgabe ---------------------------------------------------------------

class Refused(Exception):
    def __init__(self, probleme, **extra):
        self.probleme, self.extra = probleme, extra


class Usage(Exception):
    pass


def emit(obj, code=0):
    print(json.dumps(obj, indent=2, ensure_ascii=False))
    sys.exit(code)


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


# --- Zustand ---------------------------------------------------------------

def cfg_root(cfg):
    return os.path.expanduser(wfconfig.layout(cfg, "worktree_root", "~/Dev/.worktrees"))


def space_dir(cfg, slug):
    if not SLUG_RE.fullmatch(slug):
        raise Usage(f"Ungueltiger Slug: {slug!r}")
    return os.path.join(cfg_root(cfg), slug)


def load_state(path):
    with open(os.path.join(path, "space.json"), encoding="utf-8") as f:
        return json.load(f)


def save_state(path, state):
    """Atomar: temporaere Datei plus rename."""
    target = os.path.join(path, "space.json")
    tmp = f"{target}.tmp{os.getpid()}"
    with open(tmp, "x", encoding="utf-8") as f:
        os.fchmod(f.fileno(), 0o600)
        json.dump(state, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, target)


def event(state, cmd, detail=None):
    state["events"].append({"at": now(), "cmd": cmd, "detail": detail or {}})


def open_state(cfg, slug):
    path = space_dir(cfg, slug)
    if not os.path.exists(os.path.join(path, "space.json")):
        raise Refused([f"Kein Space {slug} unter {path}"])
    return path, load_state(path)


def all_spaces(cfg, archived=False):
    """(pfad, state) aller offenen Spaces, mit archived auch .archive/."""
    root = cfg_root(cfg)
    dirs = [root] + ([os.path.join(root, ".archive")] if archived else [])
    out = []
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            p = os.path.join(d, name)
            if name.startswith(".") or not os.path.isfile(os.path.join(p, "space.json")):
                continue
            try:
                out.append((p, load_state(p)))
            except (OSError, ValueError):
                continue
    return out


def new_state(slug, profile, stage, index):
    return {"schema": 1, "slug": slug, "profile": profile, "stage": stage, "created": now(),
            "space_index": index, "workspace_id": None, "repos": {}, "agents": {},
            "dec": None, "events": [], "closed": None}


def free_index(cfg):
    used = {s.get("space_index") for _, s in all_spaces(cfg) if not s.get("closed")}
    i = 0
    while i in used:
        i += 1
    return i


def warn_spaces(cfg, profile):
    limit = wfconfig.layout(cfg, "warn_spaces")
    n = sum(1 for _, s in all_spaces(cfg) if not s.get("closed") and s.get("profile") == profile) + 1
    if limit and n >= limit:
        return f"{n} offene Spaces im Profil {profile} (Warnschwelle {limit})"
    return None


def skeleton(path, slug, profile):
    ctx = os.path.join(path, "CONTEXT.md")
    if not os.path.exists(ctx):
        with open(ctx, "w", encoding="utf-8") as f:
            f.write(f"# {slug}\n\nProfil: {profile}\n")


# --- Agentennamen -------------------------------------------------------------

def agent_name(slug, suffix):
    """<slug>-<suffix>, passend zu [a-z][a-z0-9_-]{0,31}; der Slug wird gekuerzt."""
    clean = lambda s: re.sub(r"-{2,}", "-", re.sub(r"[^a-z0-9_-]+", "-", s.lower())).strip("-")
    suffix = clean(suffix)[:20] or "a"
    head = clean(slug)
    if not head or not head[0].isalpha():
        head = "s" + head
    head = head[:31 - len(suffix)].rstrip("-_") or "s"
    name = f"{head}-{suffix}"
    assert AGENT_RE.match(name), name
    return name


# --- Herdr --------------------------------------------------------------------

class HerdrError(Exception):
    def __init__(self, args, stderr):
        super().__init__(f"herdr {' '.join(args[:3])}: {stderr.strip()[:300]}")
        self.stderr = stderr


def herdr(*args):
    try:
        r = subprocess.run(["herdr", *args], capture_output=True, text=True)
    except FileNotFoundError:
        raise HerdrError(list(args), "herdr nicht gefunden")
    if r.returncode != 0:
        raise HerdrError(list(args), r.stderr or r.stdout)
    try:
        return json.loads(r.stdout).get("result", {}) if r.stdout.strip() else {}
    except ValueError:
        return {"text": r.stdout}


def workspace_labels():
    return {w.get("label"): w.get("workspace_id") for w in herdr("workspace", "list").get("workspaces", [])}


def start_agent(name, kind, pane, warnungen):
    """Startet einen Agenten; wartet, solange das frische Pane noch bootet. Gibt bereit zurueck."""
    for _ in range(BUSY_RETRIES):
        try:
            herdr("agent", "start", name, "--kind", kind, "--pane", pane, "--timeout", str(START_TIMEOUT_MS))
            return True
        except HerdrError as e:
            if "agent_pane_busy" in e.stderr:
                time.sleep(BUSY_DELAY)
                continue
            if "agent_not_ready" in e.stderr:
                warnungen.append(f"{name}: agent_not_ready (Rechteabfrage im Harness?)")
                return False
            raise
    warnungen.append(f"{name}: Pane blieb belegt (agent_pane_busy)")
    return False


def prompt(target, text, wait=False):
    args = ["agent", "prompt", target, text]
    if wait:
        args += ["--wait", "--timeout", str(WAIT_TIMEOUT_MS)]
    return herdr(*args)


def agent_status(name):
    res = herdr("agent", "get", name)
    return (res.get("agent") or res).get("status", "unknown")


def screen_text(res):
    """Alle Zeichenketten der Antwort, damit das genaue Format von agent read egal ist."""
    if isinstance(res, str):
        return res
    if isinstance(res, dict):
        return "\n".join(screen_text(v) for v in res.values())
    if isinstance(res, list):
        return "\n".join(screen_text(v) for v in res)
    return ""


# --- Git ------------------------------------------------------------------------

def git(cwd, *args, check=True):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise Refused([f"git {' '.join(args)}: {r.stderr.strip()}"])
    return r.stdout.strip() if check else r


def ref_exists(cwd, ref):
    return git(cwd, "rev-parse", "--verify", "--quiet", ref, check=False).returncode == 0


def has_remote(cwd):
    return bool(git(cwd, "remote", check=False).stdout.strip())


def add_exclude(wt, entry):
    p = git(wt, "rev-parse", "--git-path", "info/exclude")
    p = p if os.path.isabs(p) else os.path.join(wt, p)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    text = open(p, encoding="utf-8").read() if os.path.exists(p) else ""
    if entry not in text.splitlines():
        with open(p, "a", encoding="utf-8") as f:
            f.write(("\n" if text and not text.endswith("\n") else "") + entry + "\n")
    return p


# --- Worktree je Repo ----------------------------------------------------------

def repo_cfg(cfg, key):
    repo = cfg.get("repos", {}).get(key)
    if repo is None:
        raise Usage(f"Repo {key!r} fehlt unter [repos] in {wfconfig.config_path()}")
    return repo


def assign_ports(cfg, repo, index, taken):
    step = wfconfig.layout(cfg, "port_step", 100)
    reserved = set(wfconfig.layout(cfg, "reserved_ports", []))
    out = {}
    for name, port in (repo.get("ports") or {}).items():
        p = port + (index + 1) * step
        while p in reserved or p in taken:
            p += 1
        taken.add(p)
        out[name] = p
    return out


def ports_in_use(cfg, slug):
    return {p for _, s in all_spaces(cfg) if not s.get("closed") and s.get("slug") != slug
            for r in s.get("repos", {}).values() for p in (r.get("ports") or {}).values()}


def seed(repo, checkout, wt, notes):
    """Seeds verlinken bzw. klonen und in info/exclude eintragen, damit sie nie committet werden."""
    for rel in repo.get("seed_link", []) + repo.get("seed_clone", []):
        add_exclude(wt, "/" + rel.strip("/"))
    for rel in repo.get("seed_link", []):
        src, dst = os.path.join(checkout, rel), os.path.join(wt, rel)
        if os.path.lexists(dst) or not os.path.exists(src):
            notes.append(f"seed_link {rel}: {'vorhanden' if os.path.lexists(dst) else 'Quelle fehlt'}")
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.symlink(src, dst)
    for rel in repo.get("seed_clone", []):
        src, dst = os.path.join(checkout, rel), os.path.join(wt, rel)
        if os.path.lexists(dst) or not os.path.exists(src):
            notes.append(f"seed_clone {rel}: {'vorhanden' if os.path.lexists(dst) else 'Quelle fehlt'}")
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if subprocess.run(["cp", "-cR", src, dst], capture_output=True).returncode != 0:
            if os.path.isdir(src):
                shutil.copytree(src, dst, symlinks=True)
            else:
                shutil.copy2(src, dst)


def local_md(slug, key, entry, repo, profile, agents):
    ports = entry["ports"]
    sub = lambda s: re.sub(r"\{(\w+)\}", lambda m: str(ports.get(m.group(1), m.group(0))), s)
    as_list = lambda v: [v] if isinstance(v, str) else list(v or [])
    lines = [f"# {slug} · {key}", "",
             "Lokale Anweisungen dieses Worktrees, ueber info/exclude ausgeblendet.", "",
             "- Gedaechtnis des Space: `../CONTEXT.md`, zuerst lesen",
             f"- Branch `{entry['branch']}`, Basis `{entry['base']}`"
             + (f", gestapelt auf `{entry['stacked_on']['branch']}`" if entry.get("stacked_on") else ""),
             f"- Profil `{profile}`; Worker `{agents[0]}` arbeitet hier"
             + (f", Reviewer `{agents[1]}` liest nur und aendert keinen Code" if agents[1] else ""),
             "- Committe lokal, pushe nie."]
    if ports:
        lines += ["", "## Ports", ""] + [f"- {n}: {p}" for n, p in ports.items()]
    runs = repo.get("run")
    runs = list(runs.values()) if isinstance(runs, dict) else as_list(runs)
    if runs:
        lines += ["", "## Starten", ""] + [f"- `{sub(r)}`" for r in runs]
    if repo.get("check"):
        lines += ["", "## Pruefen", "", f"- `{repo['check']}`"]
    if repo.get("notes"):
        lines += ["", "## Regeln", ""] + [f"- {n}" for n in as_list(repo["notes"])]
    return "\n".join(lines) + "\n"


def db_create(cfg, slug, repo, wt, notes, empty=False):
    db = repo["db"]
    settings = os.path.join(wt, os.path.expanduser(db["settings"]))
    sys.path.insert(0, SCRIPTS)
    from space_db import conn_from_settings  # liest nur die Verbindungszeichenfolge
    _, c = conn_from_settings(settings, db["key"])
    target = f"{c.get('database') or c.get('initial catalog')}_{re.sub(r'[^A-Za-z0-9_]', '_', slug)}"
    args = ["--engine", db["engine"], "--container", db["container"], "--settings", settings,
            "--key", db["key"], "--target", target] + (["--empty"] if empty else [])
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "space_db.py"), "create", *args],
                       capture_output=True, text=True)
    if r.returncode != 0:
        notes.append(f"space_db create: {(r.stderr or r.stdout).strip()[:300]}")
    return {"engine": db["engine"], "container": db["container"], "settings": settings,
            "key": db["key"], "name": target, "created": r.returncode == 0}


def make_worktree(cfg, path, slug, key, profile, state, base_override=None, base_story=None, reviewer=True,
                  db_empty=False):
    """Worktree, Seeds, Ports, CLAUDE.local.md, Overlay, DB. Gibt (repo-eintrag, notes)."""
    repo = repo_cfg(cfg, key)
    notes = []
    checkout = os.path.expanduser(repo["checkout"])
    name = repo.get("name", key)
    wt = os.path.join(path, name)
    branch = f"{repo.get('branch_prefix', '')}{slug}"
    base = repo.get("base", "main")
    if repo.get("fetch"):
        git(checkout, "fetch", "origin")
    start = base_override or base
    if not base_override and repo.get("fetch") and ref_exists(checkout, f"origin/{base}"):
        start = f"origin/{base}"
    if os.path.exists(os.path.join(wt, ".git")):
        notes.append(f"Worktree {wt} vorhanden, uebernommen")
    elif ref_exists(checkout, f"refs/heads/{branch}"):
        git(checkout, "worktree", "add", wt, branch)
        notes.append(f"Branch {branch} vorhanden, ausgecheckt")
    else:
        git(checkout, "worktree", "add", "-b", branch, wt, start)
    stacked = None
    if base_override:
        stacked = {"branch": base_override, "story": base_story,
                   "commit": git(wt, "merge-base", branch, base_override)}
    seed(repo, checkout, wt, notes)
    entry = {"name": name, "worktree": wt, "branch": branch, "base": base,
             "ports": assign_ports(cfg, repo, state["space_index"], ports_in_use(cfg, slug)),
             "db": None, "stacked_on": stacked}
    akey = repo.get("agent_key", key)
    rev = agent_name(slug, f"{akey}-rev") if reviewer else None
    with open(os.path.join(wt, "CLAUDE.local.md"), "w", encoding="utf-8") as f:
        f.write(local_md(slug, key, entry, repo, profile, (agent_name(slug, akey), rev)))
    add_exclude(wt, "/CLAUDE.local.md")
    if wfconfig.value(cfg, "agent_docs", repo, profile) == "overlay":
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "overlay.py"), "link", wt],
                           capture_output=True, text=True)
        if r.returncode != 0:
            notes.append(f"overlay link: {(r.stdout or r.stderr).strip()[:300]}")
    # Preflight vor jedem Commit: Secrets, PII, Medien, Groesse (tools/capture.py)
    r = subprocess.run([sys.executable, os.path.join(TOOLS, "capture.py"), "install-hook", wt],
                       capture_output=True, text=True)
    if r.returncode != 0:
        notes.append(f"preflight-hook: {(r.stdout or r.stderr).strip()[:300]}")
    if repo.get("db"):
        entry["db"] = db_create(cfg, slug, repo, wt, notes, db_empty)
    return entry, notes


# --- Kommandos ------------------------------------------------------------------

def refuse_existing(path, slug):
    probleme = []
    if os.path.exists(os.path.join(path, "space.json")):
        probleme.append(f"Space {slug} existiert schon: {path}")
    if slug in workspace_labels():
        probleme.append(f"Herdr-Workspace {slug} ist schon offen")
    if probleme:
        raise Refused(probleme)


def cmd_stage1(cfg, a):
    path = space_dir(cfg, a.slug)
    refuse_existing(path, a.slug)
    warnung = warn_spaces(cfg, "feature")
    os.makedirs(path, mode=0o700, exist_ok=True)
    state = new_state(a.slug, "feature", 1, free_index(cfg))
    skeleton(path, a.slug, "feature")
    save_state(path, state)
    warnungen = []
    ws = herdr("workspace", "create", "--cwd", path, "--label", a.slug, "--no-focus")
    state["workspace_id"] = ws["workspace"]["workspace_id"]
    herdr("tab", "rename", ws["tab"]["tab_id"], "Plan")
    pane = ws["root_pane"]["pane_id"]
    if not a.no_agents:
        name, kind = agent_name(a.slug, "orch"), wfconfig.value(cfg, "orchestrator_kind", None, "feature", "claude")
        ready = start_agent(name, kind, pane, warnungen)
        state["agents"]["orch"] = {"name": name, "kind": kind, "role": "orchestrator", "pane": pane}
        if ready and not a.no_handoff:
            prompt(name, f"/feature {a.slug}")
    event(state, "stage1", {"no_handoff": a.no_handoff, "no_agents": a.no_agents, "warnungen": warnungen})
    save_state(path, state)
    out = {"slug": a.slug, "space": path, "space_index": state["space_index"],
           "workspace_id": state["workspace_id"], "agents": state["agents"], "warnungen": warnungen}
    if warnung:
        out["warnung"] = warnung
    return out


def add_tab(ws_id, label, items):
    """Tab mit einem Pane je (cwd); weitere Panes rechts. Gibt Pane-IDs."""
    t = herdr("tab", "create", "--workspace", ws_id, "--cwd", items[0], "--label", label, "--no-focus")
    panes = [t["root_pane"]["pane_id"]]
    for cwd in items[1:]:
        panes.append(herdr("pane", "split", panes[-1], "--direction", "right", "--cwd", cwd,
                           "--no-focus")["pane"]["pane_id"])
    return panes


def cmd_stage2(cfg, a):
    path, state = open_state(cfg, a.slug)
    if state.get("stage") != 1 or state.get("closed"):
        raise Refused([f"Space {a.slug} ist nicht in Stufe 1 (stage {state.get('stage')!r})"])
    if a.base_story and not a.base:
        raise Usage("--base-story nur mit --base")
    for key in a.repos:
        repo_cfg(cfg, key)
    notes, warnungen = [], []
    for key in a.repos:
        entry, n = make_worktree(cfg, path, a.slug, key, "feature", state, a.base, a.base_story,
                                 db_empty=a.db_empty)
        state["repos"][key] = entry
        notes += n
    state["stage"] = 2
    state["dec"] = os.path.abspath(os.path.expanduser(a.dec)) if a.dec else None
    if not a.no_agents:
        wk = wfconfig.value(cfg, "worker_kind", None, "feature", "claude")
        rk = wfconfig.value(cfg, "reviewer_kind", None, "feature", "codex")
        keys = [(k, cfg["repos"][k].get("agent_key", k)) for k in a.repos]
        wts = [state["repos"][k]["worktree"] for k in a.repos]
        for label, kind, role, sfx in (("Build", wk, "worker", ""), ("Review", rk, "reviewer", "-rev")):
            panes = add_tab(state["workspace_id"], label, wts)
            for (key, akey), pane in zip(keys, panes):
                name = agent_name(a.slug, akey + sfx)
                start_agent(name, kind, pane, warnungen)
                state["agents"][akey + sfx] = {"name": name, "kind": kind, "role": role, "repo": key, "pane": pane}
        orch = state["agents"].get("orch")
        if orch and not a.no_handoff:
            prompt(orch["name"], stepper(path, a.slug))
    event(state, "stage2", {"repos": a.repos, "base": a.base, "notes": notes, "warnungen": warnungen})
    save_state(path, state)
    return {"slug": a.slug, "stage": 2, "repos": state["repos"], "agents": state["agents"],
            "notes": notes, "warnungen": warnungen}


def cmd_solo(cfg, a):
    repo = repo_cfg(cfg, a.repo)
    path = space_dir(cfg, a.slug)
    refuse_existing(path, a.slug)
    warnung = warn_spaces(cfg, "solo")
    os.makedirs(path, mode=0o700, exist_ok=True)
    state = new_state(a.slug, "solo", "single", free_index(cfg))
    skeleton(path, a.slug, "solo")
    entry, notes = make_worktree(cfg, path, a.slug, a.repo, "solo", state, reviewer=a.review,
                                  db_empty=a.db_empty)
    state["repos"][a.repo] = entry
    save_state(path, state)
    warnungen = []
    ws = herdr("workspace", "create", "--cwd", entry["worktree"], "--label", a.slug, "--no-focus")
    state["workspace_id"] = ws["workspace"]["workspace_id"]
    herdr("tab", "rename", ws["tab"]["tab_id"], "Fix")
    if not a.no_agents:
        akey = repo.get("agent_key", a.repo)
        pane = ws["root_pane"]["pane_id"]
        roles = [("worker", wfconfig.value(cfg, "worker_kind", repo, "solo", "claude"), akey, pane)]
        if a.review:
            rpane = herdr("pane", "split", pane, "--direction", "right", "--cwd", entry["worktree"],
                          "--no-focus")["pane"]["pane_id"]
            roles.append(("reviewer", wfconfig.value(cfg, "reviewer_kind", repo, "solo", "codex"), akey + "-rev", rpane))
        for role, kind, rkey, p in roles:
            name = agent_name(a.slug, rkey)
            start_agent(name, kind, p, warnungen)
            state["agents"][rkey] = {"name": name, "kind": kind, "role": role, "repo": a.repo, "pane": p}
    event(state, "solo", {"repo": a.repo, "review": a.review, "notes": notes, "warnungen": warnungen})
    save_state(path, state)
    out = {"slug": a.slug, "space": path, "repos": state["repos"], "agents": state["agents"],
           "workspace_id": state["workspace_id"], "notes": notes, "warnungen": warnungen}
    if warnung:
        out["warnung"] = warnung
    return out


def parse_context(text):
    """Letzte Fuellstandsangabe im Text als used-Prozent, sonst None."""
    best = None
    for rx, used in CONTEXT_PATTERNS:
        for m in rx.finditer(text):
            if best is None or m.start() > best[0]:
                best = (m.start(), used(int(m.group(1))))
    return best[1] if best else None


def default_agent(state):
    agents = state.get("agents", {})
    if "orch" in agents:
        return agents["orch"]["name"]
    workers = [x for x in agents.values() if x.get("role") == "worker"]
    if not workers:
        raise Refused(["Space hat keine Agenten"])
    return workers[0]["name"]


def cmd_context(cfg, a):
    path, state = open_state(cfg, a.slug)
    name = a.agent or default_agent(state)
    used = parse_context(screen_text(herdr("agent", "read", name, "--source", "visible")))
    threshold = wfconfig.layout(cfg, "context_threshold", 40)
    out = {"agent": name, "used_percent": used, "threshold": threshold,
           "over": None if used is None else used > threshold, "quelle": "bildschirm"}
    if used is None:
        out["hinweis"] = "Keine Fuellstandsangabe auf dem Bildschirm erkannt"
    event(state, "context", {"agent": name, "used_percent": used})
    save_state(path, state)
    return out


def stepper(path, slug):
    """Bug-Spaces (Zeile `Bug:` in der CONTEXT.md) fuehrt /bugfix, alle anderen /feature."""
    ctx = os.path.join(path, "CONTEXT.md")
    text = open(ctx, encoding="utf-8").read() if os.path.exists(ctx) else ""
    skill = "bugfix" if re.search(r"^Bug:", text, re.M) else "feature"
    return f"/{skill} {slug}"


def briefing(path, state, role, agent):
    slug = state["slug"]
    if role == "orchestrator":
        return stepper(path, slug)
    r = state["repos"].get(agent.get("repo"), {})
    if role == "reviewer":
        return (f"Du bist Reviewer im Space {slug}, Worktree {r.get('worktree')}, Branch {r.get('branch')}. "
                "Lies ../CONTEXT.md. Du aenderst keinen Code. Warte auf den naechsten Review-Brief.")
    return (f"Du bist Worker im Space {slug}. Worktree {r.get('worktree')}, Branch {r.get('branch')}. "
            "Lies ../CONTEXT.md und CLAUDE.local.md. Committe lokal, pushe nie. Warte auf deinen Auftrag.")


def cmd_recycle(cfg, a):
    path, state = open_state(cfg, a.slug)
    agent = state.get("agents", {}).get(a.rolle)
    if not agent:
        raise Refused([f"Keine Rolle {a.rolle!r}; vorhanden: {sorted(state.get('agents', {}))}"])
    status = agent_status(agent["name"])
    if status not in ("idle", "done"):
        raise Refused([f"{agent['name']} ist {status}, recycelt wird nur idle oder done"])
    if agent["kind"] == "codex":
        prompt(agent["name"], "/new", wait=True)
        prompt(agent["name"], CODEX_PLACEHOLDER, wait=True)
        sent = CODEX_PLACEHOLDER
    else:
        prompt(agent["name"], "/clear", wait=True)
        sent = briefing(path, state, agent["role"], agent)
        prompt(agent["name"], sent)
    event(state, "recycle", {"agent": agent["name"], "rolle": a.rolle, "kind": agent["kind"]})
    save_state(path, state)
    return {"agent": agent["name"], "rolle": a.rolle, "kind": agent["kind"], "vorher": status, "prompt": sent}


def gh_merged(checkout, branch, hinweise):
    try:
        r = subprocess.run(["gh", "pr", "view", branch, "--json", "state"], cwd=checkout,
                           capture_output=True, text=True)
    except FileNotFoundError:
        hinweise.append("gh nicht gefunden")
        return False
    try:
        return r.returncode == 0 and json.loads(r.stdout).get("state") == "MERGED"
    except ValueError:
        return False


def check_repo(key, r, hinweise):
    """Probleme eines Worktrees vor dem Abbau; setzt r['_merged']."""
    probleme, wt, branch = [], r["worktree"], r["branch"]
    checkout = wfconfig.common_dir(wt) if os.path.isdir(wt) else None
    checkout = os.path.dirname(checkout) if checkout else None
    r["_checkout"] = checkout
    if not checkout:
        hinweise.append(f"{key}: Worktree {wt} fehlt")
        r["_merged"] = False
        return probleme
    dirty = git(wt, "status", "--porcelain").splitlines()
    if dirty:
        probleme.append(f"{key}: uncommittet ({len(dirty)} Pfade)")
    remote = has_remote(checkout)
    merged = git(checkout, "merge-base", "--is-ancestor", branch, r["base"], check=False).returncode == 0
    if not merged and remote:
        merged = gh_merged(checkout, branch, hinweise)
    if not merged:
        probleme.append(f"{key}: Branch {branch} nicht in {r['base']} gemergt")
    if remote and ref_exists(checkout, f"refs/remotes/origin/{branch}"):
        ahead = git(checkout, "rev-list", "--count", f"origin/{branch}..{branch}")
        if ahead != "0":
            probleme.append(f"{key}: {ahead} Commits ungepusht")
    r["_merged"] = merged
    return probleme


def db_drop(r, hinweise):
    db = r["db"]
    args = ["--engine", db["engine"], "--container", db["container"], "--settings", db["settings"],
            "--key", db["key"], "--target", db["name"]]
    res = subprocess.run([sys.executable, os.path.join(SCRIPTS, "space_db.py"), "drop", *args],
                         capture_output=True, text=True)
    if res.returncode != 0:
        hinweise.append(f"space_db drop {db['name']}: {(res.stderr or res.stdout).strip()[:300]}")


def cmd_teardown(cfg, a):
    path, state = open_state(cfg, a.slug)
    hinweise, probleme = [], []
    repos = {k: dict(v) for k, v in state.get("repos", {}).items()}
    for key, r in repos.items():
        probleme += check_repo(key, r, hinweise)
    if probleme and not a.force:
        raise Refused(probleme, hinweise=hinweise)
    fehler, entfernt = [], []
    for key, r in repos.items():
        if r.get("db"):
            db_drop(r, hinweise)
        checkout = r["_checkout"]
        if not checkout:
            continue
        res = git(checkout, "worktree", "remove", "--force", r["worktree"], check=False)
        if res.returncode != 0:
            fehler.append(f"{key}: worktree remove: {res.stderr.strip()}")
            continue
        entfernt.append(r["worktree"])
        if r["_merged"]:
            git(checkout, "branch", "-D", r["branch"], check=False)
        else:
            hinweise.append(f"{key}: Branch {r['branch']} nicht gemergt, bleibt erhalten")
    if fehler:
        raise Refused(fehler, hinweise=hinweise, entfernt=entfernt)
    if state.get("workspace_id"):
        try:
            herdr("workspace", "close", state["workspace_id"])
        except HerdrError as e:
            hinweise.append(str(e))
    archive = os.path.join(cfg_root(cfg), ".archive")
    os.makedirs(archive, exist_ok=True)
    dest = os.path.join(archive, a.slug)
    if os.path.exists(dest):
        dest += "-" + datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    state["closed"] = now()
    # G13 steht im Zustand, bevor der Space ins Archiv wandert; capture.py findet ihn danach nicht mehr.
    state.setdefault("gates", []).append({
        "at": state["closed"], "gate": "G13", "ergebnis": "skip" if probleme else "pass", "by": "skript",
        "evidence": None, "note": ("--force trotz: " + "; ".join(probleme)) if probleme else None})
    event(state, "teardown", {"force": a.force, "probleme": probleme, "hinweise": hinweise})
    save_state(path, state)
    os.rename(path, dest)
    return {"slug": a.slug, "archiv": dest, "entfernt": entfernt, "probleme": probleme,
            "hinweise": hinweise, "force": a.force}


def summary(p, s):
    return {"slug": s.get("slug"), "profile": s.get("profile"), "stage": s.get("stage"),
            "repos": sorted(s.get("repos", {})),
            "branches": [r.get("branch") for r in s.get("repos", {}).values()],
            "path": p, "closed": s.get("closed")}


def cmd_list(cfg, a):
    return {"spaces": [summary(p, s) for p, s in all_spaces(cfg, a.all)]}


def cmd_status(cfg, a):
    path = space_dir(cfg, a.slug)
    if not os.path.exists(os.path.join(path, "space.json")):
        path = os.path.join(cfg_root(cfg), ".archive", a.slug)
    if not os.path.exists(os.path.join(path, "space.json")):
        raise Refused([f"Kein Space {a.slug}"])
    state = load_state(path)
    live, hinweis = {}, None
    try:
        listed = {x.get("name"): x for x in herdr("agent", "list").get("agents", [])}
        live = {k: listed.get(v["name"]) for k, v in state.get("agents", {}).items()}
    except HerdrError as e:
        hinweis = str(e)
    out = {"path": path, "space": state, "live": live}
    if hinweis:
        out["hinweis"] = hinweis
    return out


# --- CLI ------------------------------------------------------------------------

def parser():
    ap = argparse.ArgumentParser(prog="space.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("stage1"); p.add_argument("slug")
    p.add_argument("--no-handoff", action="store_true"); p.add_argument("--no-agents", action="store_true")
    p = sub.add_parser("stage2"); p.add_argument("slug"); p.add_argument("repos", nargs="+")
    p.add_argument("--dec"); p.add_argument("--base"); p.add_argument("--base-story")
    p.add_argument("--no-handoff", action="store_true"); p.add_argument("--no-agents", action="store_true")
    p.add_argument("--db-empty", action="store_true")
    p = sub.add_parser("solo"); p.add_argument("repo"); p.add_argument("slug")
    p.add_argument("--review", action="store_true"); p.add_argument("--no-agents", action="store_true")
    p.add_argument("--db-empty", action="store_true")
    p = sub.add_parser("context"); p.add_argument("slug"); p.add_argument("--agent")
    p = sub.add_parser("recycle"); p.add_argument("slug"); p.add_argument("rolle")
    p = sub.add_parser("teardown"); p.add_argument("slug"); p.add_argument("--force", action="store_true")
    p = sub.add_parser("list"); p.add_argument("--all", action="store_true")
    p = sub.add_parser("status"); p.add_argument("slug")
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        cfg = wfconfig.load()
    except (OSError, ValueError) as e:
        emit({"fehler": f"Konfiguration {wfconfig.config_path()}: {e}"}, 2)
    try:
        emit(globals()["cmd_" + a.cmd](cfg, a))
    except Usage as e:
        emit({"fehler": str(e)}, 2)
    except Refused as e:
        emit({"abbruch": True, "probleme": e.probleme, **e.extra}, 1)
    except HerdrError as e:
        emit({"abbruch": True, "probleme": [str(e)]}, 1)


if __name__ == "__main__":
    main()
