# Profile, Werkzeug, Konfiguration

Verbindlich ist `~/Dev/agent-workflows/workflow/docs/space-tool.md`. Hier steht nur, was `feature`, `bugfix`, `solo`, `review`, `pr`, `retro` und `done` daraus brauchen.

- **Konfiguration:** `WORKFLOW_CONFIG` (Fallback `config/workflow.toml`). Repos stehen einmal unter `[repos.<key>]` und gelten für beide Profile. Ein Wert wird aufgelöst: Repo, dann `[profiles.<profil>]`, dann `[defaults]`.
- **Werkzeug:** `python3 ~/Dev/agent-workflows/workflow/tools/space.py <kommando> …`, Antwort JSON auf stdout. Exit 0 Erfolg, 1 verweigert (`"abbruch": true`, `"probleme": [...]`), 2 Aufruffehler. Bei Exit 1 die Probleme dem Menschen zeigen, nie mit `--force` umgehen, ohne dass er es ausdrücklich sagt.

| Profil | Skills | Kommandos | `stage` | Agenten |
|---|---|---|---|---|
| `feature` | `/feature`, `/bugfix` | `stage1`, `stage2`, `context`, `recycle`, `teardown` | `1`, dann `2` | Orchestrator `<slug>-orch`, je Repo Worker `<slug>-<agent_key>` und Reviewer `<slug>-<agent_key>-rev` |
| `solo` | `/solo` | `solo`, `teardown` | `"single"` | ein Claude `<slug>-<agent_key>`, Reviewer nur mit `--review` |

Kommandos (Flags genau wie im Vertrag):

- `stage1 <slug> [--no-handoff] [--no-agents]`: Space-Ordner, `space.json`, `CONTEXT.md`-Skeleton, Herdr-Workspace mit Tab `Plan` und Orchestrator. Ohne `--no-handoff` bekommt der Orchestrator `/feature <slug>`.
- `stage2 <slug> <repo>… [--dec PATH] [--base BRANCH --base-story ID] [--no-handoff] [--no-agents]`: je Repo Worktree `<slug>/<repo-name>/` auf Branch `<branch_prefix><slug>`, Seeds, Ports, `CLAUDE.local.md`, Overlay-Links bei `agent_docs = "overlay"`, Space-Datenbank bei `db`; Tab `Build` mit Workern, Tab `Review` mit Reviewern.
- `solo <repo> <slug> [--review] [--no-agents]`: Space mit einem Worktree, Tab `Fix`, ein Claude, mit `--review` zusätzlich ein Reviewer.
- `context <slug> [--agent NAME]`: Füllstand aus dem Bildschirm; `over` gegen `context_threshold`. `used_percent: null` heißt: nicht erkannt.
- `recycle <slug> <rolle>`: Rolle `orch`, `<agent_key>` oder `<agent_key>-rev`; nur wenn der Agent `idle` oder `done` ist.
- `teardown <slug> [--force]`: prüft je Worktree uncommittet, gemergt, ungepusht; verschiebt den Space-Ordner nach `.archive/<slug>/`.
- `list [--all]`, `status <slug>`.

Layout, `worktree_root` aus `[layout]`:

```text
<worktree_root>/<slug>/            Space-Ordner = Feature-Root
  space.json  CONTEXT.md  spec.md  tickets/NN-slug.md  bugs/<slug>.md
  review/<ticket>-r<n>.md  handpruefung/  abnahme-<datum>/  pr-body.md  tracker.json
  <repo-name>/                     Worktree je Repo
<worktree_root>/.archive/<slug>/   nach teardown
```

- **Standards- und Startdoku** für Worker-Prompt und Handprüfung: `CLAUDE.md` des Repos, `CLAUDE.local.md` im Worktree (Branch, Ports, `run`, `check`, `notes`), `CODING_STANDARDS.md`, `GLOSSARY.md`, `docs/agents/`, `docs/adr/` (committet oder per Overlay verlinkt).
- **`CONTEXT.md`-Zeilen**, die die Skills lesen und schreiben: `Profil:`, `Repo:`, `Backlog: <id>`, `Basis: <branch> (Story <id>)`, `Gestapelt auf:`, `Schnitt: <eine Story | n Stories>`, `Story: <id|lokal>`, `DEC: <pfad|keine>`, `Bug: <id>`, `Fix: <commit>`, `Abnahme: <datum>`, `PR: <…>`, `Retro: <datum>`; Abschnitte `## Ergebnis der Grilling-Session`, `## Story-Schnitt`, `## Tickets`, `## Erledigt`.
- **Budget je PR:** `pr_budget_lines`, `pr_budget_tickets` (Auflösung wie oben; `solo` hat eigene, kleine Werte). Messen: `python3 ~/Dev/agent-workflows/workflow/scripts/pr_size.py <worktree> --tickets <n>`, Feld `ueber_budget`.
- **Parallelbetrieb:** keine Obergrenze, Port-Versatz je Space, ab `warn_spaces` offenen Spaces meldet das Werkzeug `warnung`. Browser je Space über die Playwright-CLI (`playwright-cli -s=<slug>`), immer aus dem Feature-Root und mit `--config ~/Dev/agent-workflows/workflow/playwright/cli.config.json` (Chrome, Zertifikatsfehler lokaler Entwicklungsseiten ignoriert).
- **Wiki optional:** Wiki-Schritte gelten nur, wenn `~/Dev/Wiki/CLAUDE.md` existiert. Sonst: Entscheidungen als ADR in `docs/adr/`, Lektionen in `docs/agents/lessons.md`, Risiken in `docs/agents/risks.md`, jeweils im Repo (committet oder Overlay).

## Protokoll, Artefakte, Tracker `github`

Verträge: `~/Dev/agent-workflows/workflow/docs/agent-artifacts.md` und `~/Dev/agent-workflows/workflow/docs/github-tracker.md`. Kurzformen in allen Skills: `capture` = `python3 ~/Dev/agent-workflows/workflow/tools/capture.py`, `gh_tracker` = `python3 ~/Dev/agent-workflows/workflow/tools/gh_tracker.py`. Beide antworten JSON, Exit 0/1/2 wie `space.py`.

- **Gate-Protokoll:** jedes Gate-Ergebnis, auch `fail` vor dem nächsten Versuch: `capture gate <slug> Gn pass|fail|skip --by mensch|agent|skript [--evidence <pfad>] [--note <text>]`. Wer welches Gate schreibt, steht in der Tabelle unten. Ohne Space (kein `space.json`) gibt es kein Protokoll; sag das, statt es still auszulassen.
- **Entscheidungen:** Ergebnis knapp und ohne vertrauliche Details festhalten. `capture decision <slug> --topic <thema> --text "<Entscheidung>" [--gate Gn]`. Keine vollständigen Antworten kopieren.
- **Datenschutz:** Keine automatischen Snapshots oder Sitzungsaufzeichnungen. Nur auf ausdrücklichen Wunsch des Menschen einen privaten Export nach den Regeln in `docs/agent-artifacts.md` erstellen. Sitzungen erfordern eine gesonderte Zustimmung. Alle Aufzeichnungen, lokalen Pfade und Archivdaten aus Commits, Issues und PRs heraushalten.
- **Commit-Trailer** an jedem Worker-Commit: `git commit --trailer "Space: <slug>" --trailer "Ticket: <NN>"` (`/bugfix`: `Ticket: <Bug-ID>`, `/solo`: `Ticket: 01`). Beim Zusammenfassen von Commits in `/pr` bleiben die Trailer stehen.
- **Preflight:** `stage2` und `solo` installieren in jedem Worktree den `pre-commit`-Hook (`capture install-hook`); steht in `notes` eine Zeile `preflight-hook:`, ist er nicht installiert: dem Menschen melden. `--no-verify` ist verboten, für jeden Commit. Funde vor dem Commit beheben. Bei privaten Aufzeichnungen anhalten und dem Menschen melden.
- **Tracker `github`** (Wert `tracker`, Auflösung wie oben; Repo-Schlüssel ist die Zeile `Repo:` der `CONTEXT.md`). Die lokalen Dateien im Feature-Root bleiben die Arbeitsfassung der Agenten; GitHub spiegelt sie. Vor der ersten Veröffentlichung Ziel-Repository, Sichtbarkeit und Freigabe prüfen. Der Adapter prüft Texte vor dem Schreiben auf bekannte vertrauliche Muster. Funde lokal beheben.
  - Nach `to-spec` und `to-tickets` bzw. nach der Bug-Datei: `gh_tracker labels <repo-key>` einmal je Repo, dann `gh_tracker publish <slug> <repo-key>`; nach jeder späteren Änderung an Spec oder Tickets erneut `publish`.
  - Claim und Resolve: `gh_tracker status <slug> <NN|story|bug> claimed|resolved` statt die Zeile `**Status:**` von Hand zu setzen; das Werkzeug zieht sie mit.
  - PR: `gh_tracker pr <slug> <repo-key> --title <titel> --body-file <feature-root>/pr-body.md`, danach `gh_tracker pr-state <slug> <repo-key>`. Merge-Prüfung: `pr-state` mit `state: MERGED`.
  - Übersicht und Wiederaufnahme: `gh_tracker sync <slug> <repo-key>`; `abweichungen` und `fehlt` dem Menschen melden, nichts überschreiben.
  - Exit 1 mit `fehlender_scope`: dem Menschen den Befehl `gh auth refresh -s <scope>` nennen, nach seinem Ja wiederholen; nicht umgehen. Sonstiges Exit 1: `probleme` zeigen; ein erneuter Lauf holt den Rest nach.

| Gate | Skill | `--by` | Beleg bzw. Note |
|---|---|---|---|
| G1 Startsperre | `feature` 2 | `agent` | Note: gemergt, gestapelt auf `<branch>`, ohne Backlog-ID `skip` |
| G2 Verständnis | `feature` 3 | `mensch` | Entscheidung mit `--gate G2` |
| G3 Schnitt | `feature` 3b | `mensch` | Entscheidung mit `--gate G3` |
| G4 Ticket-Prüfliste | `feature` 5 | `agent` | Note: Anzahl Tickets, verletzte Punkte |
| G5 Ticket gebaut | `feature` 7, `bugfix` 5, `solo` 3 | `agent` | Note: Commit-Hashes |
| G6 Review | `review` 3, je Runde | `agent` | `--evidence <feature-root>/review/<ticket>-r<n>.md` |
| G7 Handprüfung | `feature` 7 | `agent` | `--evidence <feature-root>/handpruefung` |
| G8 Größenwächter | `feature` 7, `bugfix` 5, `solo` 3, `pr` 1 | `skript` | Note: JSON aus `pr_size.py` mit `zeilen`, `budget_zeilen`, `tickets`, `budget_tickets`, `ueber_budget` |
| G9 Story-Review | `review` 3, Maßstab ganze Story | `agent` | `--evidence` Review-Datei |
| G10 Pushreife | `pr` 1 | `agent` | Note bei `fail`: fehlende Punkte |
| G11 Push-Freigabe | `pr` 3 | `mensch` | Entscheidung mit `--gate G11` |
| G12 Merge | `done` 1, sobald der Merge sichtbar ist | `mensch` | Note: PR-URL oder `lokal` |
| G13 Abbau | `done` 5 | `skript` | `fail` mit den `probleme` von `teardown`; `pass` (bzw. `skip` bei `--force`) schreibt `teardown` selbst in `gates` des archivierten `space.json` |

`solo` schreibt nur G5, G6 (mit Reviewer), G8, G10, G11, G12, G13. `bugfix` schreibt G5, G6, G8, G10 bis G13.
