# Nachweise und Datenschutz

Ein Space hält fest, wer eine Prüfung durchgeführt hat, mit welchem Ergebnis und auf welcher Grundlage. Das reicht für den normalen Ablauf. Alle Befehle in diesem Dokument starten im Plugin-Verzeichnis. Für einen eigenen Space muss [WORKFLOW_CONFIG](setup.md) gesetzt sein.

## Prüfungen und Entscheidungen

```sh
python3 tools/capture.py gate lieferzeit G7 pass --by mensch --note "Grenzwert geprüft"
python3 tools/capture.py decision lieferzeit --topic "Freigabe" --text "Änderung zurückstellen" --gate G11
```

`gate` akzeptiert G1 bis G13, als Ergebnis `pass`, `fail` oder `skip` und als Prüfer `mensch`, `agent` oder `skript`. Optional verweist `--evidence` auf eine lokale Datei. Der Pfad wird absolut gespeichert. Ein fehlender Beleg erzeugt einen Hinweis. `decision` speichert Thema und kurze Entscheidung, optional mit Gate.

Beide Befehle ergänzen unter einer Dateisperre die lokale `space.json`. Notizen und Entscheidungstexte durchlaufen den Textfilter. Verwende kurze sachliche Angaben. Shell-Verlauf, Argumentlisten, Dateinamen und Belege können weiterhin vertrauliche Inhalte enthalten. Beim Abbau verschiebt das Space-Werkzeug die verbleibenden Unterlagen in das lokale Archiv unter `<worktree_root>/.archive`.

## Optionaler lokaler Export

Nur ausführen, wenn die Daten für einen lokalen Nachweis benötigt werden und du sie verarbeiten darfst. Ein Export enthält auch **unbereinigte Texte**. Er wird weder von den Skills automatisch gestartet noch einem Git-Commit hinzugefügt.

```sh
export WF_EVIDENCE_ARCHIVE="$HOME/.local/share/agent-workflow/evidence"
python3 tools/capture.py snapshot lieferzeit --phase review --confirm-export
```

Ohne `WF_EVIDENCE_ARCHIVE` gilt `~/Dev/.agent-evidence-archive`. Das Ziel muss außerhalb von Git-Repositories und des aktuellen Spaces liegen. Der Export legt neue private Archivordner mit Modus `0700` an. Bereits vorhandene Ordner müssen dem aktuellen Benutzer gehören und dürfen keine Gruppen- oder Fremdrechte haben. Das Werkzeug ändert diese Rechte nicht.

`--repo KEY` wählt bei mehreren Worktrees das Repository für die Commit-Liste aus. Die Auswahl der Space-Dateien gilt für den gesamten Space. Die JSON-Antwort nennt `run_id`, `ziel` und `archiv`.

| Ordner unter dem Archiv | Inhalt |
|---|---|
| `<run-id>/` | Rohtexte aus dem Space und `SHA256SUMS` für die archivierten Dateien |
| `runs/<run-id>/` | Gefilterte Arbeitskopie mit Manifest, Entscheidungen, Gates, Übergaben und verfügbaren Planungs- und Reviewtexten |
| `runs/<run-id>/redactions.jsonl` | Bei Treffern oder Auslassungen die Regeln und Gründe |

Der Export berücksichtigt `space.json`, `CONTEXT.md`, `spec.md`, Tickets, Bugs, Reviewrunden, textliche Abnahmen, `tracker.json` und `pr-body.md`. Verlinkte Space-Dateien, erkannte Bilder, Medien und Binärdaten bleiben draußen. Längere Texte über 2 MiB werden in der Arbeitskopie als gzip gespeichert. Das Feld `sha256_repo` im Manifest bezeichnet aus Kompatibilitätsgründen die Datei in der gefilterten Arbeitskopie. Der Status `lokal` bedeutet, dass keine Schlüssel- oder Token-Regel angesprochen hat. Er bescheinigt keine Freigabe zur Veröffentlichung.

### Sitzungen gesondert auswählen

Standardmäßig liest der Export keine Sitzungsprotokolle. Nur die zusätzliche Option `--include-sessions` aktiviert die Suche in lokalen Claude- und Codex-Protokollen. Wähle die Option beim gewünschten Export. Jeder Export verschiebt den Beginn des nächsten Zeitfensters.

- Claude-Projekte liegen standardmäßig in `~/.claude/projects`, überschreibbar mit `WF_CLAUDE_PROJECTS`.
- Die Codex-Suche liest Sitzungsdateien unter `~/.codex/sessions` bzw. `WF_CODEX_SESSIONS` und prüft das Arbeitsverzeichnis in den Metadaten.
- Das Zeitfenster reicht vom letzten Export dieses Spaces oder seiner Erstellung bis zum aktuellen Export. Nur die ausgewählten Zeilen werden als Rohtext archiviert. Eine Zuordnung über Zeitfenster und Pfad kann ungenau sein.
- Gefilterte Transkripte, Werkzeugereignisse und lesbare Ein- und Ausgaben können trotz Filter Quelltext, interne Namen und personenbezogene Daten enthalten. Bewahre beide Ordner privat auf, berücksichtige lokale Backups und lösche sie nach Ende der benötigten Aufbewahrung.

## Vor dem Commit prüfen

```sh
python3 tools/capture.py preflight --staged --repo /pfad/zum/worktree
python3 tools/capture.py preflight /pfad/zur/datei
python3 tools/redact.py scan /pfad/zur/datei
python3 tools/redact.py apply /pfad/zur/datei --out /pfad/zur/kopie
```

`preflight --staged` prüft die Git-Indexversion. `preflight PFAD…` prüft Dateien oder Verzeichnisse. Die Ausgabe nennt Datei, Zeile und Regel. Die Prüfung umfasst unter anderem typische Zugangsdaten, private Schlüssel, Sitzungslinks, E-Mail-Adressen und lokale Benutzerpfade. Sie erkennt weder beliebige Geschäftsgeheimnisse noch vertrauliche Bildinhalte. Defekte gzip-Dateien und gzip-Ausgaben über 64 MiB blockieren die Prüfung.

Dateien über 5 MiB und bekannte Audio- oder Videoformate erfordern eine bewusste Ausnahme in `.preflight-allow` im Repo-Stamm. Jede Zeile enthält ein Glob-Muster für Pfad oder Dateinamen. Ausnahmen heben die Textprüfung nicht auf. Nutze enge Muster und prüfe Inhalte selbst.

`capture.py install-hook <worktree>` installiert den Hook im gemeinsamen Git-Verzeichnis. Fremde Hooks werden nicht überschrieben. Bei `core.hooksPath` können andere Hooks Vorrang haben. `stage2` und `solo` melden Installationsprobleme in `notes`. Behebe Funde vor dem Commit.

Die Befehle liefern JSON. Exit 0 bedeutet Erfolg, 1 bedeutet einen Fund oder eine verweigerte Aktion, 2 einen Aufruf- oder Konfigurationsfehler.
