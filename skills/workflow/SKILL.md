---
name: workflow
description: "Welcher Workflow-Skill passt zur Lage: Feature, Solo, Bugfix, Analyse, Review, PR, Merge-Konflikte, Retro, Abschluss. Router über die eigene Skill-Schicht und Matt Pococks Basis."
disable-model-invocation: true
---

# Workflow

Du merkst dir nicht jeden Skill, also frag. Bevor du sagst, was ein Skill tut, oder empfiehlst, einen Schritt auszulassen, lies seine SKILL.md: die Zeilen hier sind Orientierung.

Zwei Schichten: **Matts Basis** (`mattpocock-skills`, als Plugin installiert, unverändert, in Claude Code und Codex) und **unsere Schicht** (`~/Dev/agent-workflows/workflow`), die Schritt für Schritt führt und Matts Skills per Skill-Tool ruft. `review`, `pr`, `retro` und `done` sind modellaufrufbar, weil andere Skills sie als Schritte rufen; alle übrigen ruft nur der Mensch.

Konfiguration: `WORKFLOW_CONFIG` (Fallback `config/workflow.toml`). Werkzeug: `python3 ~/Dev/agent-workflows/workflow/tools/space.py`, Vertrag in `docs/space-tool.md`. Dazu `tools/capture.py` (Gate-Protokoll, Entscheidungen, optionale private Exporte, Preflight; `docs/agent-artifacts.md`) und `tools/gh_tracker.py` (Tracker `github`; `docs/github-tracker.md`).

## Zwei Profile

| Profil | Wann | Einstieg |
|---|---|---|
| `feature` | alles, was Planung braucht: neues Verhalten, mehrere Dateien oder Schichten, mehr als ein offensichtlicher Fix | `/feature <slug>`, für Bugs `/bugfix` |
| `solo` | nur winzige Änderungen ohne Planung: Text in einer Sprachdatei, zwei, drei Zeilen Pipeline, ein offensichtlicher Einzeiler | `/solo <repo> <slug>` |

Im Zweifel `feature`. Solo hat ein hartes, kleines Budget; wächst die Änderung darüber, geht es mit `/feature` weiter.

## Drei Orte für Zustand

| Ort | Hält | Nie |
|---|---|---|
| Tracker (`local`: Markdown im Feature-Root `<worktree_root>/<slug>/`, `docs/trackers/local.md`; `github`: dieselben Dateien, gespiegelt als Issues, `docs/github-tracker.md`) | Spec = Story, Ticket = Task, Bug, PR-Body | Begründungen, Glossar |
| Repo oder Overlay | `GLOSSARY.md`, `docs/adr/`, `CODING_STANDARDS.md`, `docs/agents/` | Aufgaben, Stand |
| Wiki, optional | Produktentscheidungen (DEC), Risiken, Lektionen, Projektseite | Aufgaben, Code |

Ohne Wiki liegen Entscheidungen als ADR in `docs/adr/`, Lektionen in `docs/agents/lessons.md`, Risiken in `docs/agents/risks.md`. Ob die Agentendoku committet oder als Overlay neben dem Repo liegt, sagt `agent_docs` je Repo in der Konfiguration; `scripts/overlay.py` linkt sie an die Standardpfade.

## Protokoll und Artefakte

Jedes Gate schreibt der zuständige Skill mit `capture.py gate`, auch bei `fail`. Entscheidungen mit `capture.py decision` knapp protokollieren. Gate-Protokolle bleiben lokal. Keine automatischen Exporte, keine Sitzungsdaten in Commits, Issues oder PRs. Details in `docs/agent-artifacts.md`.

## Hauptfluss `feature`

**`/feature`** ist ein Stepper: bei jedem Aufruf liest er Tracker und Space, nennt den fälligen Schritt und führt genau den aus.

1. **Space anlegen** (`space.py stage1`), Orchestrator startet und **grillt** mit Matts `grilling` und `domain-modeling`. Mensch bestätigt das Verständnis.
2. **Schnitt** in Stories, wenn das Vorhaben nicht in einen PR passt. Mensch stimmt zu. Ist der Weg im Nebel: Matts `wayfinder`.
3. **DEC**, nur für Produkt- oder Cross-Repo-Entscheidungen.
4. **Spec und Tickets** mit Matts `to-spec` und `to-tickets` (tippt der Mensch). Jedes Ticket ein Tracer Bullet durch alle Schichten.
5. **Materialisieren** (`space.py stage2`): Worktrees, Worker, Reviewer.
6. **Umsetzen**, je Ticket: Worker mit `tdd`, `/review` durch Codex, Handprüfung, Größenwächter `pr_size.py`, Recycle der Agenten.
7. **Abnahme** der ganzen Story, dann **`/pr`** (Mensch gibt frei), Merge durch den Menschen.
8. **`/retro`**, dann **`/done`**: Tracker schließen, Abbau (`space.py teardown`).

## Fluss `solo`

**`/solo <repo> <slug>`**: `space.py solo` legt einen Worktree mit einem Claude an, der ändert, `check` laufen lässt, das Budget misst, optional reviewen lässt, committet, `/pr` ruft. Nach dem Merge `/done`.

## On-Ramps

- **Kaputt und reproduzierbar** → **`/bugfix`**: Space, Bug im Tracker, Matts `diagnosing-bugs` mit Regressionstest, Review, PR, Retro.
- **Vorfall mit offener Ursache** → **`/analyze`**: Quellen, Zeitachse, Hypothesen mit Belegen; endet in einem Bug-Befund und bietet `/bugfix` an.
- **Merge oder Rebase steckt** → **`/merge-conflicts`**.
- **Fremde Issues stapeln sich** → Matts `triage`. **Weg im Nebel** → Matts `wayfinder`, dann `/feature` je Story.

## Phasengrenzen

Eine Phase endet, wenn du denkst "das ist durch". Nur dort entscheidest du, der erste Treffer gewinnt:

1. **Weiter in der Session**, wenn die nächste Phase diese als Primärquelle braucht (Grillen bis Tickets) oder genug Fenster übrig ist.
2. **`/clear`**, wenn nichts hier für das Nächste zählt. Im Space macht das `space.py recycle` nach jedem Ticket.
3. **Matts `handoff`**, nur wenn etwas reist: anderer Harness, anderes Verzeichnis, ein Nebenstrang.
4. **Subagent**, wenn die Aufgabe ohne Steuerung laufen kann.
5. **`/compact`** sonst, mit Anweisung, was die Zusammenfassung behalten soll.

## Rollen

- **Orchestrator** (`<slug>-orch`, nur `feature`): liest `CONTEXT.md` und `space.json`, schneidet Aufträge, promptet Worker und Reviewer, bewertet Befunde, prüft von Hand, meldet Pushreife. Implementiert nie, pusht nie ohne Freigabe.
- **Worker** (`<slug>-<agent_key>`): ein ganzes Ticket nach dem anderen, `tdd`, lokal committen, Rückmeldung mit Commit-Hashes. Promptet nie einen anderen Agenten. In `solo` ist er der einzige Agent.
- **Reviewer** (`<slug>-<agent_key>-rev`): anderes Modell (`reviewer_kind`, Codex), ändert keinen Code, committet nie, schreibt Befunde mit Datei und Zeile.
- **Mensch**: bestätigt das Verständnis, stimmt dem Schnitt zu, gibt den Push frei, merged.

## Standalone

Matts `grill-me`, `prototype`, `research`, `to-questionnaire`, `wait-what`, `writing-for-agents` (vor jedem Schreiben einer SKILL.md), `improve-codebase-architecture`, `teach`.

## Einrichtung

**`/workflow-setup`**. Details: `~/Dev/agent-workflows/workflow/docs/setup.md`.
