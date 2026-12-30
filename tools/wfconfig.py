"""Gemeinsamer Zugriff auf config/workflow.toml fuer space.py, pr_size.py und overlay.py.

Pfad ueberschreibbar mit der Umgebungsvariable WORKFLOW_CONFIG. Ein Wert wird
aufgeloest: Repo -> Profil -> [defaults].
"""
import json
import os
import subprocess
import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def config_path():
    path = os.environ.get("WORKFLOW_CONFIG")
    return os.path.expanduser(path) if path else os.path.join(ROOT, "config", "workflow.toml")


def load():
    with open(config_path(), "rb") as f:
        return tomllib.load(f)


def value(cfg, key, repo=None, profile=None, default=None):
    """Repo -> Profil -> [defaults] -> default."""
    for layer in (repo or {}, cfg.get("profiles", {}).get(profile or "", {}), cfg.get("defaults", {})):
        if key in layer:
            return layer[key]
    return default


def layout(cfg, key, default=None):
    return cfg.get("layout", {}).get(key, default)


def common_dir(wt):
    r = subprocess.run(["git", "-C", wt, "rev-parse", "--git-common-dir"], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(json.dumps({"error": "kein_git_worktree", "path": wt, "git": r.stderr.strip()}))
    c = r.stdout.strip()
    return os.path.realpath(c if os.path.isabs(c) else os.path.join(wt, c))


def repo_for_worktree(cfg, wt):
    """(key, repo) des Repos, dessen checkout den gemeinsamen Git-Ordner des Worktrees traegt."""
    common = common_dir(wt)
    for key, repo in cfg.get("repos", {}).items():
        checkout = os.path.realpath(os.path.expanduser(repo.get("checkout", "")))
        if os.path.join(checkout, ".git") == common:
            return key, repo
    return None, None


def space_of_worktree(wt):
    """space.json im Elternordner des Worktrees (<space>/<repo>), sonst None."""
    path = os.path.join(os.path.dirname(os.path.abspath(wt)), "space.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None
