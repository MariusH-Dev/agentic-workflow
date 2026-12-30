# Drittkomponenten

Dieses Repo baut auf fremder Arbeit auf. Hier steht jede Komponente mit Herkunft, Lizenz und Art der Nutzung. Das Repo selbst steht unter der MIT-Lizenz (`LICENSE`); die Lizenzen unten gelten für die jeweiligen Anteile.

## Matt Pocock, Skills (`mattpocock/skills`)

- Quelle: https://github.com/mattpocock/skills, Tag v1.3.1 (Commit `0b6cee10f260a2e048279cf737bfd3e37b1fce0b`); eine Datei aus v1.2.3
- Lizenz: MIT, Copyright (c) 2026 Matt Pocock, Text in `LICENSES/mattpocock-skills-MIT.txt`
- Nutzung: als Plugin `mattpocock-skills` in Claude Code und Codex installiert, unverändert, nicht in diesem Repo enthalten. Die eigenen Skills rufen seine Skills auf.

Kopierte oder abgeleitete Dateien in diesem Repo:

| Datei hier | Upstream-Datei | Art | Was geändert ist |
|---|---|---|---|
| `skills/pr/TEMPLATE.md` | `skills/engineering/pr/SKILL.md` (v1.3.1) | Kopie | Text ab "Use this template" unverändert; deutscher Herkunftsvermerk davor, Frontmatter entfernt |
| `skills/retro/SKILL.md` | `skills/engineering/retro/SKILL.md` (v1.3.1) | Ableitung | übersetzt, modellaufrufbar, Kategorien umgruppiert und um "Workflow" ergänzt, Schritt "Ablegen" ergänzt |
| `skills/review/BRIEF.md` | `skills/engineering/code-review/SKILL.md` (v1.3.1) | Ableitung | Briefe beider Subagents zu einem Brief zusammengelegt, übersetzt; Smell-Baseline ist eine Übersetzung seiner Liste |
| `skills/review/SKILL.md` | `skills/engineering/code-review/SKILL.md` (v1.3.1) | Ableitung | Schritt Fixpunkt und Zwei-Achsen-Schema übernommen; Reviewer auf anderem Modell über Herdr statt Subagents, Bewertung der Befunde ergänzt |
| `skills/merge-conflicts/SKILL.md` | `skills/engineering/resolving-merge-conflicts/SKILL.md` (v1.2.3, in v1.3.0 entfernt) | Ableitung | fünf Schritte übersetzt und erweitert (Fertig-Kriterien, Konfiguration, generierte Dateien, Push-Regel) |
| `docs/trackers/local.md` | `skills/engineering/setup-matt-pocock-skills/issue-tracker-local.md` (v1.3.1) | Ableitung | Ablage im Feature-Root statt `.scratch/`, Bugs, Status, Frontier; übersetzt |

Alle übrigen Skills (`workflow`, `feature`, `solo`, `bugfix`, `analyze`, `pr/SKILL.md`, `done`, `workflow-setup`) sind eigener Text, der Matts Skills aufruft oder sich auf sie bezieht.

## HumanLayer, `show-me` (`humanlayer/skills`)

- Quelle: https://github.com/humanlayer/skills, `plugins/show-me/skills/show-me/SKILL.md` (Autor Dex Horthy)
- Lizenz: MIT, Copyright (c) 2026 HumanLayer, Text in `LICENSES/humanlayer-skills-MIT.txt`
- Nutzung: indirekt. Matts `pr` übernimmt laut seiner `CREDITS.md` den Abschnitt Summary (Menü der Visuals und Hinweise zur Platzierung) nahezu wörtlich aus `show-me`. Damit enthält `skills/pr/TEMPLATE.md` diesen Text. Dieses Repo hat nichts direkt aus `show-me` kopiert.

## Werkzeuge (nicht enthalten, nur aufgerufen)

| Werkzeug | Rolle | Lizenz |
|---|---|---|
| Herdr | Terminal-Multiplexer, Workspaces, Panes, Agenten, Plugin-Host | eigene Lizenz des Projekts |
| Claude Code (Anthropic) | Harness für Orchestrator und Worker | Nutzungsbedingungen von Anthropic |
| Codex (OpenAI) | Harness für den Reviewer | Lizenz bzw. Nutzungsbedingungen von OpenAI |
| Playwright-CLI (`@playwright/cli`, Microsoft) | Browser je Space für die Handprüfung | Lizenz des npm-Pakets |
| GitHub CLI (`gh`) | PRs und Merge-Status bei Repos mit Remote | Lizenz des Projekts |

## Referenzen ohne übernommenen Text

- Martin Fowler, Refactoring, Kapitel 3: Namen der Code-Smells in der Smell-Baseline, über Matts `code-review`.
