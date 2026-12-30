#!/usr/bin/env python3
"""Overlay fuer Agentendoku: GLOSSARY.md, docs/adr/, CODING_STANDARDS.md, docs/agents/.

  overlay.py link   <worktree>   Symlinks aus overlays/<repo>/ an die Standardpfade des
                                 Worktrees legen und in info/exclude eintragen
  overlay.py commit <worktree>   Symlinks durch Kopien ersetzen, exclude-Eintraege entfernen;
                                 danach agent_docs im Profil auf "committed" setzen
  overlay.py status <worktree>   zeigen, was verlinkt, kopiert oder fehlend ist

Das Repo wird am Haupt-Checkout erkannt: der gemeinsame Git-Ordner des Worktrees
muss der .git-Ordner eines checkout unter [repos] in config/workflow.toml
(WORKFLOW_CONFIG) sein. agent_docs loest Repo -> Profil (space.json im
Elternordner) -> [defaults] auf; bei "committed" tut link nichts und sagt es.
Antworten in JSON.
"""
import json, os, subprocess, sys, shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import wfconfig  # noqa: E402
OVERLAYS = os.environ.get("WORKFLOW_OVERLAYS") or os.path.join(ROOT, "overlays")  # Tests
PATHS = ["GLOSSARY.md", "CODING_STANDARDS.md", "docs/adr", "docs/agents"]
MARK_BEGIN, MARK_END = "# >>> workflow overlay", "# <<< workflow overlay"

def git(wt, *args):
    return subprocess.run(["git", "-C", wt, *args], check=True, capture_output=True, text=True).stdout.strip()

def find_repo(wt):
    cfg = wfconfig.load()
    rname, repo = wfconfig.repo_for_worktree(cfg, wt)
    if rname is None:
        raise SystemExit(json.dumps({"error": "repo_not_in_config", "common_dir": wfconfig.common_dir(wt)}))
    space = wfconfig.space_of_worktree(wt)
    pname = space.get("profile") if space else None
    flags = {k: wfconfig.value(cfg, k, repo, pname) for k in ("agent_docs", "pr_template")}
    return pname, rname, {**repo, **flags}

def exclude_file(wt):
    p = git(wt, "rev-parse", "--git-path", "info/exclude")
    return p if os.path.isabs(p) else os.path.join(wt, p)

def write_exclude(wt, add):
    path = exclude_file(wt); os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = open(path).read().splitlines() if os.path.exists(path) else []
    if MARK_BEGIN in lines:
        a, b = lines.index(MARK_BEGIN), lines.index(MARK_END); lines = lines[:a] + lines[b + 1:]
    if add:
        lines += [MARK_BEGIN] + ["/" + p for p in PATHS] + [MARK_END]
    open(path, "w").write("\n".join(lines).rstrip("\n") + "\n")
    return path

def link(wt):
    pname, rname, repo = find_repo(wt)
    if repo.get("agent_docs") != "overlay":
        return {"repo": rname, "profile": pname, "agent_docs": repo["agent_docs"], "linked": [], "note": "agent_docs ist committed, nichts verlinkt"}
    src_root = os.path.join(OVERLAYS, rname)
    if not os.path.isdir(src_root):
        raise SystemExit(json.dumps({"error": "overlay_missing", "expected": src_root}))
    linked, skipped = [], []
    for rel in PATHS:
        src, dst = os.path.join(src_root, rel), os.path.join(wt, rel)
        if not os.path.exists(src):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.islink(dst):
            os.unlink(dst)
        elif os.path.exists(dst):
            skipped.append({"path": rel, "reason": "existiert im Worktree als echte Datei oder Ordner"}); continue
        os.symlink(src, dst); linked.append(rel)
    excl = write_exclude(wt, True)
    return {"repo": rname, "profile": pname, "agent_docs": "overlay", "linked": linked, "skipped": skipped, "exclude": excl}

def commit(wt):
    pname, rname, repo = find_repo(wt)
    copied = []
    for rel in PATHS:
        dst = os.path.join(wt, rel)
        if os.path.islink(dst):
            target = os.path.realpath(dst); os.unlink(dst)
            (shutil.copytree if os.path.isdir(target) else shutil.copy2)(target, dst); copied.append(rel)
    excl = write_exclude(wt, False)
    ignored = []
    for rel in copied:
        r = subprocess.run(["git", "-C", wt, "check-ignore", "-v", rel if os.path.isfile(os.path.join(wt, rel)) else os.path.join(rel, "README.md")], capture_output=True, text=True)
        if r.returncode == 0:
            ignored.append({"path": rel, "rule": r.stdout.strip()})
    out = {"repo": rname, "profile": pname, "copied": copied, "exclude": excl,
           "next": f'agent_docs = "committed" unter [repos.{rname}] in config/workflow.toml setzen, dann git add und committen'}
    if ignored:
        out["ignored_by_repo"] = ignored
        out["next"] += "; die .gitignore des Repos ignoriert diese Pfade, vorher Ausnahmen (!Pfad) eintragen oder git add -f"
    return out

def status(wt):
    pname, rname, repo = find_repo(wt)
    out = {}
    for rel in PATHS:
        dst = os.path.join(wt, rel)
        out[rel] = "link" if os.path.islink(dst) else ("real" if os.path.exists(dst) else "missing")
    return {"repo": rname, "profile": pname, "agent_docs": repo.get("agent_docs"), "paths": out}

if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("link", "commit", "status"):
        print(__doc__); sys.exit(2)
    wt = os.path.abspath(os.path.expanduser(sys.argv[2]))
    print(json.dumps({"link": link, "commit": commit, "status": status}[sys.argv[1]](wt), indent=2, ensure_ascii=False))
