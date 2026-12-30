# Issue tracker: lokale Markdown-Dateien

> Abgeleitet von `setup-matt-pocock-skills/issue-tracker-local.md` aus mattpocock/skills v1.3.1, MIT-Lizenz, Copyright (c) 2026 Matt Pocock. Angepasst: Ablage im Feature-Root des Spaces statt `.scratch/` im Repo, `tickets/` statt `issues/`, Bug-Dateien, Status-Werte und Frontier für `/feature`; ins Deutsche übertragen.

Tracker `local` (`tracker = "local"` in `WORKFLOW_CONFIG` (Fallback `config/workflow.toml`)). Matts Muster, nur der Ort ist anders: nicht `.scratch/` im Repo, sondern das Feature-Root des Spaces, `<worktree_root>/<slug>/`:

- `spec.md`: die Story
- `tickets/NN-<slug>.md`: die Tasks
- `bugs/<slug>.md`: ein Bug (`/bugfix`; ein Befund aus `/analyze` liegt vorher unter `~/Dev/Scratch/<slug>/bug.md`)
- `pr-body.md`: der PR, solange es keinen Remote gibt

Nach `space.py teardown` liegt alles unter `<worktree_root>/.archive/<slug>/`.

## Konventionen

- Die Spec ist `spec.md` nach Matts Spec-Vorlage.
- Ein Ticket je Datei, `tickets/NN-<slug>.md`, ab `01` in Abhängigkeitsreihenfolge, nie eine Sammeldatei.
- Jede Ticket- und Bug-Datei hat `**Blocked by:**` (Nummern oder "None"; bei Bugs meist "None") und eine Zeile `**Status:** ready-for-agent | claimed | resolved`.
- Kommentare unten unter `## Comments`.

## When a skill says "publish to the issue tracker"

Dateien an den genannten Ort im Feature-Root schreiben, Verzeichnis anlegen, wenn es fehlt.

## When a skill says "fetch the relevant ticket"

Die Datei lesen; der Mensch nennt Nummer oder Pfad.

## Frontier, claim, resolve

- Frontier: alle Tickets mit `Status: ready-for-agent`, deren `Blocked by` nur `resolved` nennt; niedrigste Nummer zuerst.
- Claim: `Status: claimed` setzen, bevor Arbeit beginnt.
- Resolve: Akzeptanzkriterien abhaken, `Status: resolved` setzen.
