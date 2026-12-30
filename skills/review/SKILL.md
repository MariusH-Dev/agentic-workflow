---
name: review
description: "Review eines committeten Standes durch den Reviewer-Agenten auf einem anderen Modell. Use when the user asks to review a branch, commits or a work-in-progress, or a flow reaches the review step: Zwei-Achsen-Brief (Standards und Spec) an den Reviewer im Herdr-Space, Befunde bewerten, Pushreife feststellen."
argument-hint: "Fixpunkt (Branch, Commit) und optional der Reviewer-Agent"
---

# Review

> Abgeleitet von `code-review` aus mattpocock/skills v1.3.1, MIT-Lizenz, Copyright (c) 2026 Matt Pocock. Angepasst: Fixpunkt-Prüfung und Zwei-Achsen-Schema übernommen; statt zweier Subagents desselben Modells ein Reviewer-Agent auf einem anderen Modell über Herdr, Befunde als Datei, Bewertung durch den Orchestrator.

Du bist der Orchestrator (in `solo` der einzige Claude). Der Reviewer läuft auf einem anderen Modell als der Implementierer (`reviewer_kind` in der Konfiguration), als eigener Herdr-Agent, und bekommt den Zwei-Achsen-Brief. Er ändert keinen Code und committet nie. Die Befunde bewertest du, nie der Implementierer.

## 1. Fixpunkt und Maßstab

1. Fixpunkt: `base` des Repos aus `WORKFLOW_CONFIG` (Fallback `config/workflow.toml`) oder der vom Menschen genannte. Im Worktree prüfen: `git rev-parse <fixpunkt>` löst auf, `git diff <fixpunkt>...HEAD` ist nicht leer. Ein falscher Ref oder ein leerer Diff endet hier.
2. Maßstab: Story (`spec.md` im Feature-Root), das umgesetzte Ticket, die DEC wenn vorhanden, die `CONTEXT.md`. Im Bugfix die Bug-Datei, in `solo` die Beschreibung der Änderung in der `CONTEXT.md`.
3. Standards: `CODING_STANDARDS.md` und `GLOSSARY.md` im Worktree (Overlay oder committet) plus die Smell-Baseline aus [BRIEF.md](BRIEF.md).

Fertig, wenn Fixpunkt, Diff und die Pfade der Maßstab-Dateien feststehen.

## 2. Reviewer prompten

Reviewer-Agent aus `space.json`: Eintrag mit `role: reviewer` und dem `repo` des Worktrees (Name `<slug>-<agent_key>-rev`). Gibt es keinen (solo ohne `--review`), sag es und hör auf. Fülle [BRIEF.md](BRIEF.md) aus und sende ihn:

```bash
herdr agent prompt <reviewer> "<brief>"
herdr agent wait <reviewer> --until working --timeout 15000   # schlägt fehl: Brief nicht angekommen, erneut senden
herdr agent wait <reviewer> --timeout 1800000                 # idle, done oder blocked
```

Der Reviewer schreibt beide Abschnitte nach `<worktree_root>/<slug>/review/<ticket>-r<runde>.md`; du liest die Datei, nicht den Pane.

Endet das Warten auf `blocked`, wartet Codex auf eine Freigabe: `herdr agent read <reviewer> --source visible`. Build und Tests im Worktree gibst du mit `herdr agent send-keys <reviewer> y` frei, alles andere legst du dem Menschen vor; dann weiter warten.

Fertig, wenn der Reviewer `idle` ist und die Datei beide Abschnitte trägt, jeder Befund mit Datei und Zeile.

## 3. Befunde bewerten

Jeden Befund einzeln, ohne die Achsen gegeneinander zu verrechnen:

- **Berechtigt:** wird der nächste Auftrag an den Implementierer, mit Datei, Zeile, erwartetem Verhalten. Als Orchestrator setzt du nichts selbst um.
- **Strittig:** an den Menschen, als Beispiel aus diesem Feature in den Begriffen des Glossars (was ändert sich für wen), mit deiner Empfehlung. Entscheidung abwarten; seine Antwort: `capture decision <slug> --topic "Befund <datei>:<zeile>" --text "<kurze Entscheidung>" --gate <G6|G9>`.
- **Verworfen:** mit Grund in die `CONTEXT.md` unter `## Erledigt`.

**Gate je Runde**, wenn ein Space existiert (`capture` siehe Abschnitt „Protokoll, Artefakte, Tracker `github`“ in `~/Dev/agent-workflows/workflow/skills/feature/PROFILES.md`): G9, wenn der Maßstab die ganze Story ist (Abnahme, `/feature` 7b), sonst G6. `capture gate <slug> <G6|G9> pass|fail --by agent --evidence <worktree_root>/<slug>/review/<ticket>-r<runde>.md`; `fail`, solange ein berechtigter oder strittiger Befund offen ist, vor dem nächsten Auftrag. Ohne Space kein Protokoll; sag es.

Pushreif ist der Stand erst, wenn eine Runde ohne offene Befunde steht. Dann melde Repo, Branch, Anzahl der Commits und die Zusammenfassung je Achse. Nichts pushen; das macht `/pr` nach seiner Frage.
