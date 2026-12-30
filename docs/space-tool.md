# Space-Werkzeug und Konfiguration

Ein Werkzeug für alle Profile: `tools/space.py`. Es legt Spaces an, startet Agenten in Herdr, misst Kontext, recycelt Agenten und baut Spaces mit harten Vorbedingungen ab. Es trifft keine Produktentscheidungen; die Skills (`feature`, `bugfix`, `solo`, `done`) rufen es auf.

Aufruf: `python3 ~/Dev/agent-workflows/workflow/tools/space.py <kommando> …`. Jede Antwort ist JSON auf stdout. Exit 0 bei Erfolg, 1 bei verweigerter Aktion (JSON mit `"abbruch": true` und `"probleme": [...]`), 2 bei Aufruffehlern.

## 1. Profile

| Profil | Zweck | Kommandos | Agenten |
|---|---|---|---|
| `feature` | der volle Workflow: Grillen, Schnitt, Spec, Tickets, Worker, Codex-Review, Gates G1–G13 | `stage1`, `stage2`, `context`, `recycle`, `teardown` | Orchestrator (Claude), je Repo ein Worker (Claude) und ein Reviewer (Codex) |
| `solo` | kleine Änderungen ohne Planung: Text in einer Sprachdatei, zwei, drei Zeilen Pipeline, ein offensichtlicher Fix | `solo`, `teardown` | ein Claude im Worktree, Reviewer nur mit `--review` |

Solo hat eine harte Obergrenze (`pr_budget_lines`, `pr_budget_tickets = 1` im Profil). Wächst die Änderung darüber, ist das kein Solo mehr: `pr_size.py` meldet `ueber_budget`, und der Skill `solo` schlägt `/feature` vor.

## 2. Konfiguration über `WORKFLOW_CONFIG`

Verwende eine [private Kopie](setup.md) von `config/workflow.toml` und setze `WORKFLOW_CONFIG`. Die Datei gilt für `space.py`, `gh_tracker.py`, `capture.py`, `pr_size.py` und `overlay.py`. Repos stehen einmal unter `[repos]` und gelten für beide Profile.

```toml
[defaults]                # gilt, wo Profil oder Repo nichts setzen
agent_docs        = "committed"   # committed | overlay
pr_template       = "matt"        # matt | prose
release_branch    = "main"
pr_budget_lines   = 800
pr_budget_tickets = 5

[layout]
worktree_root     = "~/Dev/.worktrees"
port_step         = 100
warn_spaces       = 6
reserved_ports    = []
context_threshold = 40            # Prozent; darüber wird recycelt

[profiles.feature]
tracker           = "local"       # local | github (github-tracker.md)
orchestrator_kind = "claude"
worker_kind       = "claude"
reviewer_kind     = "codex"

[profiles.solo]
tracker           = "local"
worker_kind       = "claude"
reviewer_kind     = "codex"
pr_budget_lines   = 60
pr_budget_tickets = 1

# [repos.<key>]: <key> ist das Argument für stage2 und solo
# name          Ordnername des Worktrees im Space
# checkout      Haupt-Checkout
# base          Ref, von dem Branches abzweigen und in dem sie am Ende liegen
# fetch         vor dem Abzweigen `git fetch origin` (false ohne Remote)
# branch_prefix Präfix des Branches, Branch = <prefix><slug>
# agent_key     Kurzname des Workers: Agent <slug>-<agent_key>, Reviewer <slug>-<agent_key>-rev
# check         Befehl für Build und Tests (Worker, /pr, /solo)
# seed_link     nicht getrackte Pflichtdateien, als Symlink in den Worktree
# seed_clone    Verzeichnisse, per APFS-Clone (cp -c) kopiert
# ports         Ports des Haupt-Checkouts; Space n bekommt (n + 1) * port_step dazu
# run           Startbefehle mit {portname}
# notes         Regeln, die in die CLAUDE.local.md des Worktrees kommen
# db            optional: { engine = "postgres"|"mssql", container, settings, key }
#               → stage2 legt per scripts/space_db.py <source>_<slug> an, teardown löscht sie
# agent_docs, pr_template, release_branch, pr_budget_*: überschreiben [defaults]
```

Auflösung eines Werts: Repo → Profil → `[defaults]`.

## 3. Layout eines Spaces

```text
<worktree_root>/<slug>/            Space-Ordner = Feature-Root
  space.json                       Zustand (vom Werkzeug geschrieben)
  CONTEXT.md                       Gedächtnis (Skeleton vom Werkzeug, Inhalt von den Skills)
  spec.md, tickets/NN-slug.md      Tracker local
  review/<ticket>-r<n>.md          Befunde des Reviewers
  handpruefung/, abnahme-<datum>/  Belege
  pr-body.md
  <repo-name>/                     Git-Worktree je Repo (ab Stufe 2 bzw. solo)
<worktree_root>/.archive/<slug>/   nach teardown: Space-Ordner ohne Worktrees
```

## 4. `space.json`

```json
{
  "schema": 1,
  "slug": "beispiel",
  "profile": "feature",
  "stage": 1,
  "created": "2026-10-29T10:00:00+01:00",
  "space_index": 0,
  "workspace_id": "w3",
  "repos": {
    "app": {"name": "app", "worktree": "/…/beispiel/app", "branch": "beispiel", "base": "main",
            "ports": {"web": 5273}, "db": null,
            "stacked_on": {"branch": "vorgaenger", "story": "12", "commit": "abc1234"}}
  },
  "agents": {
    "orch":   {"name": "beispiel-orch",   "kind": "claude", "role": "orchestrator", "pane": "w3:p1"},
    "app":    {"name": "beispiel-app",    "kind": "claude", "role": "worker",   "repo": "app", "pane": "w3:p2"},
    "app-rev":{"name": "beispiel-app-rev","kind": "codex",  "role": "reviewer", "repo": "app", "pane": "w3:p4"}
  },
  "dec": null,
  "events": [
    {"at": "…", "cmd": "stage1", "detail": {}},
    {"at": "…", "cmd": "context", "detail": {"agent": "beispiel-orch", "used_percent": 31}},
    {"at": "…", "cmd": "recycle", "detail": {"agent": "beispiel-app", "kind": "claude"}}
  ],
  "closed": null
}
```

`stage`: `1` (nur Orchestrator), `2` (materialisiert), `"single"` (solo). `events` ist ein Protokoll jeder Werkzeug-Aktion mit Zeitstempel; es ist Rohmaterial für den Artefakt-Nachweis und wird nie gekürzt.

## 5. Kommandos

### `stage1 <slug> [--no-handoff] [--no-agents]`

Legt den Space-Ordner an, schreibt `space.json` (profile `feature`, stage 1) und ein `CONTEXT.md`-Skeleton (`# <slug>`, `Profil: feature`), wenn es fehlt. Herdr: `workspace create --cwd <space> --label <slug> --no-focus`, Tab umbenannt in `Plan`, im Root-Pane Agent `<slug>-orch` (`orchestrator_kind`).
Ohne `--no-handoff` bekommt der Orchestrator den Prompt `/feature <slug>`; mit `--no-handoff` wird er gestartet, aber nicht gepromptet (die aufrufende Session briefen ihn bzw. bleibt Orchestrator). `--no-agents`: nur Ordner, Zustand und Workspace (Testmodus).
Verweigert, wenn der Space-Ordner mit `space.json` schon existiert oder ein Herdr-Workspace `<slug>` offen ist. Warnung (`"warnung"`) ab `warn_spaces` offenen Spaces, angelegt wird trotzdem.

### `stage2 <slug> <repo>… [--dec PATH] [--base BRANCH --base-story ID] [--db-empty] [--no-handoff] [--no-agents]`

Nur auf einem Space mit stage 1. Je Repo: Worktree `<space>/<name>` auf Branch `<branch_prefix><slug>` von `base` (bzw. `--base`; dann `stacked_on` mit `commit = git merge-base`), `fetch` vorher wenn gesetzt, Seeds, Ports mit Versatz des Space-Index (reservierte Ports überspringen), `CLAUDE.local.md` im Worktree (Branch, Rolle, Ports, `run`, `check`, `notes`, Verweis auf `../CONTEXT.md`) und Eintrag `/CLAUDE.local.md` in `info/exclude`. Bei `agent_docs = "overlay"`: `scripts/overlay.py link`. Bei `db`: `scripts/space_db.py create` (mit `--db-empty` eine leere Datenbank statt der Kopie).
Herdr: Tab `Build` (Workspace des Spaces) mit Worker-Panes `<slug>-<agent_key>` (`worker_kind`, cwd Worktree), Tab `Review` mit `<slug>-<agent_key>-rev` (`reviewer_kind`, cwd Worktree). Worker und Reviewer werden gestartet, nicht gepromptet; ohne `--no-handoff` bekommt der Orchestrator `/feature <slug>`.
Setzt stage 2, schreibt `dec`, `repos`, `agents`. Idempotent für einen bereits vorhandenen Worktree (übernimmt ihn, meldet es in `notes`).

### `solo <repo> <slug> [--review] [--db-empty] [--no-agents]`

Space mit profile `solo`, stage `"single"`: Ordner, `space.json`, `CONTEXT.md`-Skeleton (`Profil: solo`), ein Worktree wie in stage2, ein Herdr-Workspace mit Tab `Fix`, Agent `<slug>-<agent_key>` (`worker_kind`). Mit `--review` zusätzlich Reviewer `<slug>-<agent_key>-rev` rechts. Kein Orchestrator, keine Stufen.

### `context <slug> [--agent NAME]`

Liest `herdr agent read <agent> --source visible` (Standard: der Orchestrator, sonst der erste Worker) und sucht die letzte Füllstandsangabe. Erkannte Muster (Groß/Klein egal):
`(\d+)% context left` → used = 100 − n · `Context left until auto-compact: (\d+)%` → used = 100 − n · `context[: ]+(\d+)% used` bzw. `(\d+)% used` → used = n · `ctx[: ]+(\d+)%` → used = n.
Antwort: `{"agent", "used_percent" (oder null), "threshold", "over" (bool oder null), "quelle": "bildschirm"}`. Kein Treffer ist kein Fehler: `used_percent: null` mit Hinweis. Event wird protokolliert.

### `recycle <slug> <rolle>`

Rolle: `orch`, `<agent_key>` oder `<agent_key>-rev`. Nur wenn der Agent `idle` oder `done` ist (`herdr agent get`), sonst Abbruch. Claude: Prompt `/clear`, warten, dann Rollen-Briefing (Worker: Worktree, Branch, `../CONTEXT.md` lesen, auf Auftrag warten; Orchestrator: `/feature <slug>`, in Bug-Spaces mit Zeile `Bug:` in der `CONTEXT.md` `/bugfix <slug>`). Codex: Prompt `/new`, warten, dann Platzhalter-Prompt „Bereit. Warte auf den nächsten Review-Brief. Antworte nur mit OK.“ (fängt den bekannten Verlust des ersten Prompts nach `/new` ab), kein Briefing. Event mit Rolle und Agentenart.

### `teardown <slug> [--force]`

Prüft je Worktree: nichts uncommittet; Branch gemergt (`git merge-base --is-ancestor <branch> <base>`; mit Remote zusätzlich `gh pr view <branch> --json state` = `MERGED`, damit Squash-Merges zählen); mit Remote nichts ungepusht. Probleme → Abbruch mit Liste (außer `--force`). Dann: Worktrees entfernen, gemergte Branches löschen, Space-DB löschen, Herdr-Workspace schließen, Space-Ordner ohne Worktrees nach `<worktree_root>/.archive/<slug>/` verschieben, `closed` setzen, Event. Löscht nie etwas außerhalb des Space-Ordners außer Worktree-Registrierung, Branch und Space-DB.

### `list [--all]` · `status <slug>`

`list`: offene Spaces (mit `--all` auch `.archive/`) mit slug, profile, stage, repos, Branches. `status`: `space.json` plus Live-Zustand der Agenten aus `herdr agent list`.

## 6. Grenzen

- Füllstand nur aus dem sichtbaren Bildschirmtext; ändert ein Harness das Format, ist `used_percent` null.
- Codex-Platzhalter-Prompt nach `/new` ist ein Workaround, keine Ursachenbehebung.
- Agentenstart kann an Rechteabfragen des Harness hängen (`agent_not_ready`); das Werkzeug meldet es und bricht nicht ab.

## 7. Präzisierungen (Implementierung)

- Konfigurationspfad überschreibbar mit `WORKFLOW_CONFIG`, Overlay-Ordner mit `WORKFLOW_OVERLAYS` (Tests). Aufruffehler (unbekanntes Repo, ungültiger Slug, fehlende Konfiguration): Exit 2 mit `{"fehler": …}`.
- Warnung: gezählt werden offene Spaces desselben Profils einschließlich des neuen; `warnung` ab `warn_spaces`.
- `space_index`: kleinster Index, den kein offener Space belegt. Ports: `port + (index + 1) * port_step`; ist der Port reserviert oder von einem anderen offenen Space belegt, der nächste freie (+1).
- `fetch = true`: Branch zweigt von `origin/<base>` ab, wenn vorhanden. `base` in `space.json` ist immer die Basis aus der Konfiguration (Ziel des Merges); `--base` landet nur in `stacked_on`, `commit` = `git merge-base <branch> <--base>` beim Anlegen (Spitze des Vorgängers, Ausgangspunkt für `rebase --onto`).
- Seeds (`seed_link`, `seed_clone`) kommen wie `/CLAUDE.local.md` in `info/exclude`, damit sie nie committet werden und `teardown` sie nicht als uncommittet zählt.
- Schlüssel in `agents`: `orch`, `<agent_key>`, `<agent_key>-rev`; das ist auch das Argument von `recycle`. Agentennamen werden auf `[a-z][a-z0-9_-]{0,31}` gebracht, der Slug wird dafür gekürzt.
- `stage2 --no-agents` legt keine Tabs an. Die Space-DB heißt `<quelle>_<slug>` (Slug mit `_` statt Sonderzeichen); `teardown` löscht sie vor dem Entfernen des Worktrees.
- `teardown` löscht nur gemergte Branches; mit `--force` bleibt ein ungemergter Branch erhalten (Hinweis). Existiert `.archive/<slug>` schon, bekommt das Archiv einen Zeitstempel-Suffix.
