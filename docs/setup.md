# Einrichtung

## Lokal ausprobieren

Für die [Demo](../examples/shipping.py) und die Tests reichen Git und Python ab 3.11 unter macOS oder Linux. Im Projektverzeichnis ausführen.

```sh
python3 examples/shipping.py
python3 -I -m unittest discover -s tests
```

Die Demo legt ein temporäres Projekt an. Die Tests ersetzen externe Werkzeuge durch lokale Testprogramme. Für diese beiden Schritte brauchst du weder Herdr noch ein GitHub-Konto.

## Eigene Konfiguration

Die [Vorlage](../config/workflow.toml) enthält die Profile `solo` und `feature`. Eigene Checkouts, Befehle und Ports gehören in eine Datei außerhalb des Repositories. Mit den folgenden Befehlen bleibt eine vorhandene Konfiguration erhalten.

```sh
export WORKFLOW_CONFIG="$HOME/.config/agent-workflow/workflow.toml"
mkdir -p "$(dirname "$WORKFLOW_CONFIG")"
if [ ! -e "$WORKFLOW_CONFIG" ]; then
  (umask 077 && cp config/workflow.toml "$WORKFLOW_CONFIG")
fi
```

Öffne `$WORKFLOW_CONFIG` im Editor und ergänze am Ende einen Eintrag für ein eigenes, lokales Git-Repository. Passe Pfad, Basisbranch und Testbefehl an. Für ein Python-Projekt könnte der Eintrag so aussehen.

```toml
[repos.example]
name = "example"
checkout = "~/Dev/example"
base = "main"
fetch = false
branch_prefix = "feature/"
agent_key = "app"
check = "python3 -m unittest discover -s tests"
```

Setze `WORKFLOW_CONFIG` auch in der Umgebung, aus der du Herdr und deine Agenten startest. Ohne die Variable lesen die Werkzeuge die mitgelieferte Vorlage. Prüfe im jeweiligen Terminal die ausgewählte Datei und die Übersicht der Spaces.

```sh
printf '%s\n' "$WORKFLOW_CONFIG"
python3 tools/space.py list
```

Der [Konfigurationsvertrag](space-tool.md) erklärt Ports, Datenbankkopien und Budgets. `check` und `run` sind ausführbare Befehle. Prüfe sie vor dem Einsatz. Über `seed_link` verlinkte Dateien können Zugangsdaten enthalten und sind im Worktree für Agenten lesbar. In der Vorlage sind keine Projekte aktiviert.

## Herdr und Agenten

Das [Plugin](../herdr-plugin.toml) setzt macOS und Herdr ab 0.8.0 voraus. Die Skills verwenden den Installationspfad `~/Dev/agent-workflows/workflow`. Lege den Checkout dort ab, wenn du die Skills unverändert nutzen möchtest. Die Python-Werkzeuge und die Demo funktionieren auch an anderen Orten.

1. Installiere Claude Code und Codex für die Standardrollen. Die [Profile](../skills/feature/PROFILES.md) beschreiben die Aufgabenteilung zwischen Koordination, Umsetzung und Review.
2. Installiere [Matt Pococks Skills](https://github.com/mattpocock/skills) als Plugin in beiden Anwendungen. Die verwendeten Vorlagen und ihre Versionen sind in [NOTICE.md](../NOTICE.md) dokumentiert.
3. Prüfe die lokalen Skills und verlinke sie mit `scripts/link-skills.sh` in `~/.claude/skills` und `~/.agents/skills`. `scripts/link-skills.sh --unlink` entfernt die eigenen Verknüpfungen. Fremde Verknüpfungen bleiben erhalten.
4. Registriere das Plugin mit `herdr plugin link ~/Dev/agent-workflows/workflow`. Das [Tastenkürzel](../README.md) öffnet die Befehlsübersicht. `./help.sh setup` zeigt diese Anleitung.
5. Prüfe die Installation mit `/workflow-setup check` in Claude Code oder `$workflow-setup check` in Codex. Starte aus einem Herdr-Pane mit `/solo example erster-test` oder `/feature erster-test`.

**Rechte im Terminal.** Herdr kann Arbeitsbereiche und Agenten starten, ihnen Aufträge senden und sie beenden. Werkzeuge und Agenten handeln mit ihren jeweiligen lokalen Rechten. Ein Git-Worktree trennt Branches, bietet aber keine Sandbox. Verwende vertrauenswürdige Projekte, lass Bestätigungen für sensible Aktionen aktiv und gib nur benötigte Verzeichnisse und Zugangsdaten frei. Die Tests prüfen die Herdr-Integration mit lokalen Ersatzprogrammen.

## Git und optionale Dienste

- **Lokale Arbeit.** `tracker = "local"` und `fetch = false` halten Tickets und PR-Entwurf im Space. Git benötigt dazu keinen Remote. Der [lokale Tracker](trackers/local.md) beschreibt das Dateiformat.
- **Preflight.** Bei `stage2` und `solo` versucht das Werkzeug, einen Git-Hook für das gesamte Repository einschließlich seiner anderen Worktrees einzurichten. Vorhandene fremde Hooks bleiben erhalten. Bei `core.hooksPath` kann Git den neuen Hook ignorieren. Prüfe die Hinweise und bei Bedarf manuell mit `python3 tools/capture.py preflight --staged --repo <worktree>`.
- **GitHub.** Für Remote-PRs oder den [GitHub-Tracker](github-tracker.md) prüfe mit `gh auth status` Konto und Ziel. Für Issues, Labels und Pull Requests braucht der Adapter passende Schreibrechte am Zielrepo. Projects benötigen eigene Rechte, Änderungen an GitHub-Actions-Dateien können zusätzliche Workflow-Rechte benötigen. Fordere diese Rechte nur für die tatsächlich genutzten Funktionen an. Mit `tracker = "github"` lassen sich Spezifikationen, Tickets und Bugs schon vor einem Code-Push veröffentlichen. Prüfe vorher Inhalt und Sichtbarkeit des Zielrepos.
- **Browser.** Für Handprüfungen mit Chrome unterstützt die Konfiguration die Playwright-CLI (`npm install --prefix ~/.local @playwright/cli@0.1.22`, `~/.local/bin` im Suchpfad). Nutze `--config ~/Dev/agent-workflows/workflow/playwright/cli.config.json`. TLS-Prüfungen bleiben aktiv. Verwende lokale Testzertifikate, denen der Browser vertraut.
- **Datenbank.** `scripts/space_db.py` kann bei konfiguriertem `db` eine Entwicklungsdatenbank kopieren und beim Abbau die Kopie löschen. Verwende ausschließlich dafür vorgesehene Testdaten.

## Was lokal bleibt

Gate-Ergebnisse und kurze Entscheidungen werden im Space protokolliert. Der Abbau archiviert den Space lokal. Der zusätzliche [Snapshot-Export](agent-artifacts.md) ist optional. Weder der Export noch die Übernahme lokaler Sitzungen gehören zum normalen Ablauf. Rohdaten, private Pfade und Aufzeichnungen gehören weder in Commits noch in PRs.
