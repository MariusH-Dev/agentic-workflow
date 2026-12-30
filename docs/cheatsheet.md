# Cheat-Sheet

Alles, was du selbst tippst. In Claude Code `/name`, in Codex `$name`. Matts Skills heißen in Claude `/mattpocock-skills:name`, in Codex `$name`. Eckige Klammern: optional. Einrichtung: `setup.md`, Begründungen: `workflow.md`.

## Einstieg

| Skill | Wann | Argumente |
|---|---|---|
| `/workflow` | Du weißt nicht, welcher Skill passt. | keine |
| `/workflow-setup [check]` | Neuer Rechner oder nach einem `git pull` im Workflow-Repo. | `check` prüft nur. Headless: `claude -p "/workflow-setup check"` |

## Profil `feature`

| Skill | Wann | Argumente |
|---|---|---|
| `/feature <slug>` | Neues Feature. Legt den Space an und startet das Grillen im Orchestrator-Pane. Jeder weitere Aufruf ermittelt den Stand und macht den nächsten Schritt. | `slug` kebab-case, englisch; wird Space-Ordner, Branch `<branch_prefix><slug>`, Agentenname. Leer im Space-Ordner. |
| `/feature list` | Welche Spaces laufen, in welchem Stand. | `list` oder `--all` |
| `/mattpocock-skills:to-spec` | Wenn der Orchestrator darum bittet: Spec aus dem Grillen. | keine; der Auftrag steht in Chat und `CONTEXT.md` |
| `/mattpocock-skills:to-tickets` | Direkt danach: Tickets mit `Blocked by`. | keine |
| `/mattpocock-skills:wayfinder` | Wenn der Orchestrator meldet, dass der Weg im Nebel liegt. | keine |
| `/bugfix <symptom, bug-id oder pfad>` | Etwas ist kaputt und reproduzierbar. Space, Bug-Datei, Diagnose mit Regressionstest, Review, PR. | Symptom in einem Satz, Slug eines Bug-Spaces oder Pfad eines Befunds aus `/analyze` |

Reihenfolge, die `/feature` einhält: Space, Grillen, Schnitt, DEC, Spec und Tickets, Materialisieren, je Ticket Worker, Review, Handprüfung, Größe, Recycle; Abnahme, PR, Merge durch dich, Retro, Done.

## Profil `solo`

| Skill | Wann | Argumente |
|---|---|---|
| `/solo <repo> <slug>` | Nur winzige Änderungen: Text in einer Sprachdatei, zwei, drei Zeilen Pipeline, offensichtlicher Einzeiler. Ein Worktree, ein Claude, Check, Budget, optional Review, Commit, PR. | `repo` Schlüssel aus `[repos]`, `slug` kebab-case; im Space nur `<slug>` oder leer |

Wächst die Änderung über das Solo-Budget, schlägt der Skill `/feature` vor.

## Schritte, die Skills selbst rufen, die du aber auch tippen kannst

| Skill | Wann | Argumente |
|---|---|---|
| `/review [fixpunkt] [reviewer]` | Ein committeter Stand soll geprüft werden. | Branch oder Commit, Name des Reviewer-Agenten |
| `/pr [repo]` | Review sauber. Prüft Pushreife und Größe, fragt einmal, legt den PR an. | Repo oder Worktree, wenn nicht eindeutig |
| `/retro [space]` | Nach dem PR, in derselben Session. | Session oder Space, leer für die aktuelle |
| `/done [slug]` | PR gemergt. Merge protokollieren, Tracker, Lektionen, Abbau. | Slug, leer im Space |

## On-Ramps

| Skill | Wann | Argumente |
|---|---|---|
| `/analyze <vorfall> <quelle>` | Ursache offen. Endet in einem Bug-Befund, bietet `/bugfix` an. | Vorfall in einem Satz, Quelle (Logs, Foto, Gerät, Meldung) |
| `/merge-conflicts [worktree]` | Merge oder Rebase steckt. | Worktree, wenn nicht der aktuelle |

## Matts Skills, die du direkt tippst

| Skill | Wann |
|---|---|
| `ask-matt` | Router über Matts Skills, wenn `/workflow` nichts trifft. |
| `grill-me` | Grillen ohne Repo (Idee, Plan, Entscheidung). |
| `triage` | Fremde Issues oder PRs stapeln sich. |
| `improve-codebase-architecture` | Repo nach Vertiefungschancen scannen. |
| `handoff "<zweck>"` | Gespräch für eine andere Session verdichten. |
| `teach "<thema>"`, `to-questionnaire`, `wait-what` | Lernen, Fragebogen, Antwort hat nicht gezündet. |

Modellaufrufbare Skills von Matt kannst du ebenfalls tippen: `grilling`, `domain-modeling`, `tdd`, `diagnosing-bugs`, `research`, `prototype`, `code-review`, `writing-for-agents`.

## Space-Werkzeug

`python3 ~/Dev/agent-workflows/workflow/tools/space.py <kommando>`. Die Skills rufen es; direkt nur zum Nachsehen oder im Ausnahmefall. Antwort JSON, Exit 0 ok, 1 verweigert, 2 Aufruffehler.

| Kommando | Zweck |
|---|---|
| `list [--all]` | offene Spaces, mit `--all` auch `.archive/` |
| `status <slug>` | `space.json` plus Live-Zustand der Agenten |
| `stage1 <slug> [--no-handoff] [--no-agents]` | Space mit Orchestrator (Profil `feature`) |
| `stage2 <slug> <repo>… [--dec PATH] [--base BRANCH --base-story ID] [--no-handoff] [--no-agents]` | Worktrees, Worker, Reviewer |
| `solo <repo> <slug> [--review] [--no-agents]` | Solo-Space mit einem Claude |
| `context <slug> [--agent NAME]` | Füllstand eines Agenten |
| `recycle <slug> <rolle>` | Agent leeren und neu briefen; Rolle `orch`, `<agent_key>`, `<agent_key>-rev` |
| `teardown <slug> [--force]` | Abbau mit Prüfung, Archiv nach `.archive/<slug>/`; `--force` nur auf deine Ansage |

## Protokoll und Artefakte

`python3 ~/Dev/agent-workflows/workflow/tools/capture.py <kommando>`. Gate-Protokolle bleiben lokal. Der Export ist optional. [Datenschutz und Befehle](agent-artifacts.md).

| Kommando | Zweck |
|---|---|
| `gate <slug> <G1…G13> pass\|fail\|skip --by mensch\|agent\|skript [--evidence PFAD] [--note TEXT]` | Gate-Ergebnis an `space.json` → `gates` |
| `decision <slug> --topic TEXT --text TEXT [--gate Gn]` | Kurze Entscheidung ohne vertrauliche Angaben |
| `snapshot <slug> --phase <name> --confirm-export [--repo KEY]` | Privater Export außerhalb von Git. Sitzungen nur zusätzlich mit `--include-sessions`. |
| `preflight --staged \| PFAD… [--repo PFAD]` | Prüfung vor dem Commit, Exit 1 bei Fund |
| `install-hook <worktree-oder-repo>` | `pre-commit`-Hook mit `preflight --staged`; macht `space.py` selbst |

Aufzeichnungen bleiben privat. Vor dem Commit Funde beheben und den Hook aktiv lassen.

## Tracker `github`

`python3 ~/Dev/agent-workflows/workflow/tools/gh_tracker.py <kommando>`, nur bei `tracker = "github"` und `github = "owner/name"` am Repo. Vertrag: `github-tracker.md`.

| Kommando | Zweck |
|---|---|
| `labels <repo-key>` | Labels `story`, `ticket`, `bug`, `status:*` anlegen |
| `publish <slug> <repo-key>` | Spec, Tickets bzw. Bug als Issues, Sub-Issues, Abhängigkeiten, Project; idempotent |
| `status <slug> <NN\|story\|bug> <ready-for-agent\|claimed\|resolved>` | Status-Label, Schließen, Project, lokale Zeile `**Status:**` |
| `pr <slug> <repo-key> --title TEXT --body-file PFAD [--draft]` | PR anlegen oder aktualisieren; pusht nicht, merged nie |
| `pr-state <slug> <repo-key>` | `OPEN`/`MERGED`/`CLOSED`, Checks, Review |
| `sync <slug> <repo-key>` | Zuordnung aus Markern, Abweichungen melden |

Fehlt ein Scope (`fehlender_scope`): `gh auth refresh -s <scope>`.

## Weitere Skripte

`scripts/pr_size.py <worktree> [--base <ref>] [--tickets <n>]`, `scripts/overlay.py link|commit|status <worktree>`, Handprüfung mit `playwright-cli -s=<slug> open <url> --config ~/Dev/agent-workflows/workflow/playwright/cli.config.json`.

## Herdr

- Prefix `ctrl+b`. Dieses Cheat-Sheet: `ctrl+b`, dann `shift+w`.
- Profil `feature`: Orchestrator im Tab `Plan`, Worker im Tab `Build`, Reviewer im Tab `Review`. Profil `solo`: Tab `Fix`.
