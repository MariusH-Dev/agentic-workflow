"""Replay a boundary defect with the workflow tools, using a disposable local repository."""

import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import space
import wfconfig

SLUG = "free-shipping"
TICKET = "Ab 50 Euro ist der Versand kostenlos. Darunter kostet er 4 Euro."


def tool(script, *args):
    """Run an actual CLI command and propagate failures with its diagnostic output."""
    result = subprocess.run(
        [sys.executable, "-B", ROOT / script, *args], text=True, stdout=subprocess.PIPE
    )
    if result.returncode:
        raise SystemExit(result.stdout or f"{script} failed")
    return json.loads(result.stdout)


def commit(worktree, comparison, message):
    source = f"def shipping(total):\n    return 0 if total {comparison} 50 else 4\n"
    (worktree / "shop.py").write_text(source, encoding="utf-8")
    space.git(worktree, "add", "shop.py")
    space.git(worktree, "commit", "-qm", message)


def review(worktree, cases):
    """Reload the generated shop code for each review round."""
    shipping = runpy.run_path(str(worktree / "shop.py"))["shipping"]
    findings = []
    for amount, expected in cases.items():
        actual = shipping(amount)
        if actual != expected:
            findings.append(f"{amount} € ergaben {actual} € Versand, erwartet waren {expected} €.")
    return findings


def record(gate, result, note):
    tool("tools/capture.py", "gate", SLUG, gate, result, "--by", "skript", "--note", note)
    print(f"{gate}  {result:<4}  {note}")


def run(root):
    checkout = root / "shop"
    checkout.mkdir()
    space.git(checkout, "init", "-q", "-b", "main")
    space.git(checkout, "commit", "--allow-empty", "-qm", "Start demo shop")

    config = root / "workflow.toml"
    config.write_text(
        f"""[layout]
worktree_root = {json.dumps(str(root / "spaces"))}
[profiles.solo]
pr_budget_lines = 60
pr_budget_tickets = 1
[repos.shop]
checkout = {json.dumps(str(checkout))}
base = "main"
fetch = false
""",
        encoding="utf-8",
    )
    os.environ["WORKFLOW_CONFIG"] = str(config)
    cfg = wfconfig.load()
    folder = Path(space.space_dir(cfg, SLUG))
    folder.mkdir(parents=True)
    state = space.new_state(SLUG, "solo", "single", 0)
    entry, notes = space.make_worktree(cfg, str(folder), SLUG, "shop", "solo", state)
    if notes:
        raise SystemExit("\n".join(notes))
    state["repos"]["shop"] = entry
    space.save_state(folder, state)
    worktree = Path(entry["worktree"])

    print(TICKET)
    commit(worktree, ">", "Add free shipping for large orders")
    cases = {49: 4, 51: 0}
    if review(worktree, cases):
        raise SystemExit("Unerwarteter Fehler beim ersten Testlauf.")
    record("G5", "pass", "Die Beispiele mit 49 € und 51 € stimmen.")

    cases[50] = 0
    findings = review(worktree, cases)
    if len(findings) != 1:
        raise SystemExit("Der Grenzfall muss den ersten Entwurf widerlegen.")
    record("G6", "fail", findings[0])
    commit(worktree, ">=", "Include the exact shipping threshold")
    if review(worktree, cases):
        raise SystemExit("Die Korrektur hat den Fehler nicht behoben.")
    record("G6", "pass", "Alle drei Beträge stimmen nach der Korrektur.")

    size = tool("scripts/pr_size.py", worktree, "--tickets", "1")
    if size["profil"] != "solo" or size["ueber_budget"] or size["commits"] != 2:
        raise SystemExit(f"Unerwartetes PR-Budget: {size}")
    record("G8", "pass", f"{size['zeilen']['code']} von {size['budget_zeilen']} Codezeilen.")
    gates = space.load_state(folder)["gates"]
    if [g["ergebnis"] for g in gates] != ["pass", "fail", "pass", "pass"]:
        raise SystemExit("Das Protokoll ist unvollständig.")
    if (checkout / "shop.py").exists() or space.git(checkout, "status", "--porcelain"):
        raise SystemExit("Der Hauptzweig wurde verändert.")
    print("Der Hauptzweig ist unverändert. Kein Push, kein Merge.")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="workflow-demo-") as directory:
        # Keep hooks, global Git settings and enclosing Git worktrees out of the demo.
        environment = {
            "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
            "HOME": directory,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Workflow Demo",
            "GIT_AUTHOR_EMAIL": "demo@example.invalid",
            "GIT_COMMITTER_NAME": "Workflow Demo",
            "GIT_COMMITTER_EMAIL": "demo@example.invalid",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        with patch.dict(os.environ, environment, clear=True):
            run(Path(directory).resolve())
