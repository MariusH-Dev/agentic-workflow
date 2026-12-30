#!/usr/bin/env python3
"""Groesse des naechsten PRs gegen das Budget des Profils.

  pr_size.py <worktree> [--base <ref>] [--tickets <n>]

Misst die committeten Aenderungen seit der Merge-Basis mit dem Basis-Branch und
teilt sie in Code, Tests, generierten Code und Doku. Gegen das Budget zaehlt nur
der Code (hinzugefuegte plus geloeschte Zeilen), weil Tests und Generiertes
anders gelesen werden. Basis und Budget kommen aus config/workflow.toml
(WORKFLOW_CONFIG): das Repo wird am gemeinsamen Git-Ordner des Worktrees unter
[repos] erkannt, das Profil an der space.json im Elternordner des Worktrees
(<space>/<repo>); ohne space.json gilt kein Profil. `pr_budget_lines` und
`pr_budget_tickets` loesen Repo -> Profil -> [defaults] auf. `--tickets` ist die
Zahl der Tasks dieser Story; das Skript kann sie nicht aus Git lesen. Antwort in
JSON, Exit-Code 0 auch ueber dem Budget.
"""
import argparse, fnmatch, json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import wfconfig  # noqa: E402

GENERATED = ["*.Designer.cs", "*ModelSnapshot.cs", "*.g.cs", "*.g.i.cs",
             "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "packages.lock.json",
             "*.min.js", "*.min.css", "*.snap"]
TEST_DIR = re.compile(r"(^|/)(tests?|__tests__|e2e|[^/]*\.Tests?)(/|$)", re.I)
TEST_FILE = ["*Tests.cs", "*Test.cs", "*.test.*", "*.spec.*"]


def git(wt, *args):
    r = subprocess.run(["git", "-C", wt, *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def find_repo(wt):
    cfg = wfconfig.load()
    key, repo = wfconfig.repo_for_worktree(cfg, wt)
    space = wfconfig.space_of_worktree(wt)
    profile = space.get("profile") if space else None
    base = (repo or {}).get("base")
    if not base and space:
        base = next((r.get("base") for r in space.get("repos", {}).values()
                     if os.path.realpath(r.get("worktree", "")) == os.path.realpath(wt)), None)
    return {"profile": profile, "repo": key, "base": base,
            "budget_lines": wfconfig.value(cfg, "pr_budget_lines", repo, profile),
            "budget_tickets": wfconfig.value(cfg, "pr_budget_tickets", repo, profile)}


def kind(path):
    name = os.path.basename(path)
    if any(fnmatch.fnmatch(name, p) for p in GENERATED):
        return "generated"
    if TEST_DIR.search(path) or any(fnmatch.fnmatch(name, p) for p in TEST_FILE):
        return "tests"
    if name.lower().endswith(".md") or path.startswith("docs/"):
        return "docs"
    return "code"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("worktree")
    ap.add_argument("--base")
    ap.add_argument("--tickets", type=int)
    a = ap.parse_args()
    wt = os.path.abspath(os.path.expanduser(a.worktree))
    info = find_repo(wt)
    base = a.base or info["base"]
    if not base:
        raise SystemExit("Keine Basis bekannt: Repo nicht in config/workflow.toml, --base angeben.")
    fork = git(wt, "merge-base", base, "HEAD")
    sums = {k: 0 for k in ("code", "tests", "generated", "docs")}
    top = []
    for line in git(wt, "diff", "--numstat", f"{fork}..HEAD").splitlines():
        added, deleted, path = line.split("\t", 2)
        if added == "-":  # binaer
            continue
        n = int(added) + int(deleted)
        k = kind(path)
        sums[k] += n
        if k == "code":
            top.append((n, path))
    commits = int(git(wt, "rev-list", "--count", f"{fork}..HEAD") or 0)
    lines_budget = info["budget_lines"]
    over_lines = lines_budget is not None and sums["code"] > lines_budget
    over_tickets = (a.tickets is not None and info["budget_tickets"] is not None
                    and a.tickets > info["budget_tickets"])
    print(json.dumps({
        "profil": info["profile"], "repo": info["repo"], "basis": base, "commits": commits,
        "zeilen": sums, "budget_zeilen": lines_budget,
        "tickets": a.tickets, "budget_tickets": info["budget_tickets"],
        "ueber_budget": over_lines or over_tickets,
        "groesste_code_dateien": [p for _, p in sorted(top, reverse=True)[:5]],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
