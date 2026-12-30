---
name: workflow-setup
description: "Den Entwicklungs-Workflow auf diesem Rechner einrichten oder prüfen: Harness, Matts Plugin, Link-Skript, Herdr-Plugin, Konfiguration und Repos, Space-Werkzeug, Overlays, Playwright-CLI, gh mit Scopes, Preflight-Hook und Beweisarchiv. Schreibt nur ins Workflow-Repo und die Harness-Konfiguration."
argument-hint: "leer zum Prüfen und Einrichten; 'check' nur prüfen"
disable-model-invocation: true
---

# Workflow-Setup

Du richtest den Workflow aus `~/Dev/agent-workflows/workflow` ein oder prüfst ihn. Jeder Schritt prüft zuerst und ändert nur, was fehlt; mit Argument `check` änderst du nichts und berichtest nur. Du schreibst nie in ein Produkt-Repo. Am Ende steht eine Tabelle: Schritt, Zustand, was getan wurde, was offen bleibt.

Bevor du etwas installierst, nenne dem Menschen den Befehl und warte auf sein Ja; Prüfungen laufen ohne Rückfrage.

## 1. Harness erkennen

Du weißt, ob du Claude Code oder Codex bist. Sag es in einem Satz; Schritte 3 und 4 verzweigen danach. Ein anderer Harness: die Skills kommen über das Agent-Skills-Format aus `~/.agents/skills`, Matts Skills über `npx skills@latest add mattpocock/skills`.

## 2. Workflow-Repo

`test -d ~/Dev/agent-workflows/workflow/skills`. Fehlt es, frag nach der Quelle und klone nach `~/Dev/agent-workflows/workflow`. Fertig, wenn `~/Dev/agent-workflows/workflow/config/workflow.toml` lesbar ist (`python3 -c 'import tomllib,os;tomllib.load(open(os.path.expanduser("~/Dev/agent-workflows/workflow/config/workflow.toml"),"rb"))'`).

## 3. Matts Skills als Plugin

- **Claude Code:** `claude plugin list` zeigt `mattpocock-skills@mattpocock` mit Version 1.3.1 oder neuer. Sonst: `claude plugin marketplace add mattpocock/skills`, dann `claude plugin install mattpocock-skills@mattpocock`.
- **Codex:** `codex plugin list` zeigt `mattpocock-skills@mattpocock`. Sonst: `codex plugin marketplace add mattpocock/skills`, dann `codex plugin add mattpocock-skills@mattpocock`.
- In beiden Fällen: keine Kopien von Matts Skills in `~/.agents/skills`, `~/.claude/skills`, `~/.codex/skills` (Namen wie `grilling`, `handoff`, `tdd`, `to-spec`, `writing-for-agents`). Gefundene Kopien dem Menschen nennen und nach Ja entfernen. In `~/.claude/settings.json` darf `skillOverrides` keinen von Matts Skills abschalten.

Fertig, wenn das Plugin gelistet ist und keine Kopie existiert.

## 4. Eigene Skills verlinken

`~/Dev/agent-workflows/workflow/scripts/link-skills.sh` (idempotent; entfernt auch Links auf Skills, die es nicht mehr gibt). Danach zeigt `ls -la ~/.claude/skills ~/.agents/skills` Symlinks für alle elf: `workflow`, `feature`, `solo`, `bugfix`, `analyze`, `review`, `pr`, `retro`, `done`, `merge-conflicts`, `workflow-setup`. Codex liest `~/.agents/skills` und folgt Symlinks.

Fertig, wenn alle elf Links stehen.

## 5. Herdr und Space-Werkzeug

- `herdr --version` (mindestens 0.8.0), `herdr plugin list` zeigt `workflow`. Sonst: `herdr plugin link ~/Dev/agent-workflows/workflow`. Keybinding `prefix+shift+w` in `~/.config/herdr/config.toml` auf `herdr plugin pane open --plugin workflow --entrypoint cheatsheet`; fehlt es, den Block aus `README.md` anhängen.
- `python3 ~/Dev/agent-workflows/workflow/tools/space.py list` antwortet mit JSON und Exit 0.

Fertig, wenn Plugin und Werkzeug antworten.

## 6. Konfiguration und Repos

Prüfe `WORKFLOW_CONFIG`. Bei der Einrichtung nach Zustimmung eine private Kopie der Vorlage gemäß `docs/setup.md` anlegen. Im Prüfmodus nur auf fehlende Konfiguration hinweisen. Private Werte nicht ausgeben. Geh mit dem Menschen je Eintrag unter `[repos]` durch: `checkout` vorhanden (`test -d`), `base`, `fetch`, `branch_prefix`, `agent_key`, `check` (läuft im Checkout?), `agent_docs` (`overlay` oder `committed`), `pr_template` (`matt` oder `prose`), optional `ports`, `run`, `db`. Fehlende Flags gelten aus `[defaults]`. Prüfe `[layout] worktree_root` (Ordner existiert oder wird angelegt) und die Budgets in `[profiles.solo]`. Änderungen nach Freigabe ausschließlich in die private Kopie schreiben. Prüfe, dass Herdr dieselbe Variable erbt.

Für jedes Repo mit `agent_docs = "overlay"`: `overlays/<repo>/` enthält `GLOSSARY.md`, `CODING_STANDARDS.md`, `docs/adr/`, `docs/agents/`; fehlt etwas, leg es an (Glossar leer mit Kopfzeile, Standards mit den dokumentierten Konventionen des Repos). Das Linken in Worktrees macht `space.py stage2` bzw. `solo`.

Fertig, wenn jedes Repo einen Checkout, einen `check` und beide Flags hat.

## 7. Werkzeuge für Handprüfung und PR

- `playwright-cli --version` antwortet (Installation in `docs/setup.md`).
- `gh auth status` ist angemeldet, wenn ein Repo `fetch = true` hat (für `/pr` und `teardown`).
- **gh-Rechte:** Prüfe den konkreten Bedarf für das Ziel-Repository. Rechte für Projects nur bei `github_project`, Workflow-Rechte nur für Änderungen an GitHub-Actions-Dateien. Keine pauschale Erweiterung von Token-Rechten. Das Konto und seine Zugangsdaten bleiben unter Kontrolle des Menschen.
- **Tracker `github`:** jedes Repo, für das `tracker = "github"` gilt, hat `github = "owner/name"` unter `[repos.<key>]`. `gh_tracker.py labels` legt Labels im Repo an und läuft deshalb erst in `/feature` bzw. `/bugfix`, nicht hier.

## 7b. Preflight und Beweisarchiv

- `capture.py install-hook` funktioniert, geprüft in einem Wegwerf-Repo statt in einem Produkt-Repo:

  ```bash
  tmp=$(mktemp -d) && git -C "$tmp" init -q
  python3 ~/Dev/agent-workflows/workflow/tools/capture.py install-hook "$tmp"              # Exit 0, "status": "installiert"
  python3 ~/Dev/agent-workflows/workflow/tools/capture.py preflight --staged --repo "$tmp"  # Exit 0, "funde": []
  rm -rf "$tmp"
  ```

- Optionales Beweisarchiv (`WF_EVIDENCE_ARCHIVE`, Standard `~/Dev/.agent-evidence-archive`) nur auf Zugriffsrechte prüfen. Es muss privat (0700) und außerhalb von Repositories liegen. Keine Exporte oder Sitzungszugriffe beim Einrichten.
- `git config --global --get core.hooksPath` ist leer. Ist es gesetzt, liest Git die Hooks dort und nicht im Hook-Ordner des Repos, in den `install-hook` schreibt (es meldet das als Hinweis): dem Menschen melden.

Fertig, wenn der Probelauf Exit 0 liefert und das Archiv fehlt oder `700` hat.

## 8. Abschluss

Tabelle ausgeben. Nenne, was der Mensch noch tun muss (Herdr neu starten für ein neues Keybinding). Verweise auf `docs/setup.md` und `/workflow` für den Einstieg.
