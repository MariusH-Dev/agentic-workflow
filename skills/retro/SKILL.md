---
name: retro
description: "Retrospektive auf eine Coding-Session: Verbesserungen an der Umgebung des Agenten (Navigation, Checks, Standards, Steering, Werkzeuge, Informationszugang), abgelegt, wo sie wirken. Use when a feature or bugfix is done, after a session that went sideways, or a flow reaches the retro step."
argument-hint: "Session oder Space; leer für die aktuelle"
---

# Retro

> Abgeleitet von `retro` aus mattpocock/skills v1.3.1, MIT-Lizenz, Copyright (c) 2026 Matt Pocock. Angepasst: ins Deutsche übertragen, modellaufrufbar (Matts Fassung ruft nur der Mensch, `/feature` und `/bugfix` rufen diesen Schritt), Kategorie Workflow ergänzt, Global AGENTS.md und No-ops zu Steering-Dateien zusammengelegt, Schritt Ablegen ergänzt.

Du schlägst Änderungen an der **Umgebung** des Agenten vor, nicht am Code. Läuft in der Session, die betrachtet wird, vor `/done`; nach einem `/clear` auf das Session-Log oder die `CONTEXT.md` des Spaces.

Call the Skill tool with "writing-for-agents", bevor du Steering-Dateien oder Skills änderst.

## 1. Primärquellen lesen

Die aktuelle Session, sonst die vom Nutzer genannte: Session-Logs auf diesem Rechner, `CONTEXT.md` und `space.json` des Spaces, Review-Befunde, Commits (`git log <base>..HEAD`). Fertig, wenn du die Reihenfolge der Ereignisse nennen kannst: wo Zeit verloren ging, was der Reviewer fand, was der Nutzer korrigierte.

## 2. Kandidaten suchen

Je Kategorie, mit dem Auslöser, bei dem sie greift:

- **Navigation:** Der Agent brauchte lange, um eine Datei oder eine versteckte Abhängigkeit zu finden. Vorschlag: ein Navigationszeiger in `notes` des Repos in der Konfiguration (landet in der `CLAUDE.local.md` jedes Worktrees) oder in `docs/agents/domain.md`.
- **Automatische Checks:** Ein Fehler, den Linter, Typecheck, Test oder ein Dateisystem-Check gefangen hätte. Erst die vorhandenen Checks des Repos lesen (Build-Properties, Pipeline, `package.json`-Skripte): ein Check, der existiert, aber nicht läuft, ist der Befund. Ein Repo ohne Guardrail (kein Pre-Commit, kein CI-Lint) ist selbst ein Befund.
- **Coding Standards:** Der Reviewer hat etwas übersehen oder eine Regel ist unklar. Mechanische Verstöße (festes Muster, verbotene API, Dateiort) werden ein deterministischer Check, nie eine Prosa-Regel. `CODING_STANDARDS.md` bleibt für Ermessensfragen (Konsistenz über Dateien, "passt zum Umfeld").
- **Steering-Dateien:** `CLAUDE.md`, `AGENTS.md`, Orchestrator-Briefings, unsere Skills. Große Dateien nach No-ops absuchen: Sätze, die das Verhalten nicht ändern, fliegen. Was eigentlich ein Standard oder ein Check ist, wandert dorthin.
- **Werkzeug-Ökonomie:** Teure Tool-Aufrufe, token-ineffiziente CLIs oder MCPs, Ausgaben, die niemand brauchte.
- **Informationszugang:** Eine Information fehlte dem Agenten (Dev-Server-Log, Screenshot, Datenbankzugriff, Tracker-Feld).
- **Workflow selbst:** Ein Schritt von `/feature`, `/review`, `/pr` hat nicht gepasst oder gefehlt. Immer prüfen: lag der PR im Budget (`scripts/pr_size.py`), war jedes Ticket ein Tracer Bullet durch alle Schichten, war der PR allein mergebar? Ein Nein ist ein Befund am Schnitt in `/feature` Schritt 3b oder 5, nicht am Code.

Fertig, wenn jeder Kandidat Kategorie, Auslöser aus Schritt 1 und einen konkreten Vorschlag hat.

## 3. Ablegen, wo es wirkt

Nach Schwere geordnet dem Nutzer vorlegen. Läuft die Retro in einem Space, seine Entscheidung in Kurzform: `capture decision <slug> --topic "Retro" --text "<kurze Entscheidung>"` (`capture` siehe Abschnitt „Protokoll, Artefakte, Tracker `github`“ in `~/Dev/agent-workflows/workflow/skills/feature/PROFILES.md`). Dann je Zustimmung:

- Checks und Standards: ins Repo, wenn `agent_docs = "committed"` (Konfiguration `WORKFLOW_CONFIG` (Fallback `config/workflow.toml`)), sonst in `~/Dev/agent-workflows/workflow/overlays/<repo>/` (`CODING_STANDARDS.md`, `docs/agents/`). Ein neuer Check im Repo ist ein Commit auf dem Feature-Branch oder ein eigenes Ticket.
- Lektionen (Übertragbares, Fallen, was viele Review-Runden gelehrt haben): mit Wiki (`~/Dev/Wiki/CLAUDE.md` existiert) nach dessen Regeln. Ohne Wiki in `docs/agents/lessons.md` des Repos, ein Abschnitt je Lektion mit Datum, Story bzw. Bug und Commit als Verweis; bei `committed` ein Commit auf dem Feature-Branch, ist der Branch schon gemergt, geht die Datei mit dem nächsten Story-PR mit; bei `overlay` unter `~/Dev/agent-workflows/workflow/overlays/<repo>/docs/agents/lessons.md`.
- Änderungen an Skills, Briefings oder der Konfiguration dieses Repos: als Vorschlag mit Diff an den Nutzer, nicht direkt schreiben.
- `Retro: <datum>` in die `CONTEXT.md`.

Fertig, wenn jeder angenommene Kandidat an seinem Ort liegt und die abgelehnten mit Grund in der `CONTEXT.md` stehen.

## 4. Abschluss

Halte das Ergebnis knapp und ohne Sitzungsinhalte fest. Keine zusätzlichen Aufzeichnungen erstellen oder verlinken. Falls sich der Code oder die Projektdokumentation geändert hat, prüfe die Änderungen vor einem weiteren Push mit `/pr` und hole dafür eine Freigabe ein.

## Hintergrund

Zwei Stufen, zwei Lasten: der Implementierer trägt den meisten Kontextdruck (suchen, schreiben, debuggen), der Reviewer den wenigsten (er bekommt einen Diff). Deshalb setzt der Reviewer die Standards durch, nicht der Implementierer, und deshalb gehört eine Regel in `CODING_STANDARDS.md` und nicht in die `CLAUDE.md`. Steering-Dateien bleiben Navigationszeiger.
