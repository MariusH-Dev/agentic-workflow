---
name: done
description: "Ein Feature, einen Bugfix oder eine Solo-Änderung nach dem Merge abschließen: Merge protokollieren, Tracker schließen, Lektionen ablegen, Agentenartefakte sichern, Space mit Prüfung abbauen, nächste Welle anbieten. Use when the PR is merged, the user says the work is done, or a flow reaches the closing step."
argument-hint: "Slug des Spaces; leer, wenn du darin stehst"
---

# Done

Abschluss in sechs Schritten, in dieser Reihenfolge; jeder prüft, bevor er etwas verändert. Werkzeug, Konfiguration und Layout: `~/Dev/agent-workflows/workflow/skills/feature/PROFILES.md`. Werkzeugaufrufe: `python3 ~/Dev/agent-workflows/workflow/tools/space.py <kommando> …`. Gate-Protokoll, Entscheidungen, optionale private Exporte, Preflight und Tracker `github` (`capture`, `gh_tracker`): Abschnitt „Protokoll, Artefakte, Tracker `github`“ in PROFILES.md. Dieser Skill schreibt G12 und G13.

## 1. Voraussetzungen (G12)

Space: Argument oder `$PWD` unter `worktree_root`; Profil aus `space.json`. Aus `CONTEXT.md` und Repo:

- `PR:` vorhanden und gemergt: je Repo `git merge-base --is-ancestor <branch> <base>`, mit Remote zusätzlich `gh pr view <branch> --json state` = `MERGED` (Squash-Merges); bei Tracker `github` stattdessen `gh_tracker pr-state <slug> <repo-key>` mit `state: MERGED`. Fehlt der Merge, sag es und hör auf; der Merge ist Sache des Menschen.
- Merge gesehen: `capture gate <slug> G12 pass --by mensch --note "<PR-URL oder lokal> gemergt"`, einmal (steht in `space.json` → `gates` schon ein G12, nicht erneut).
- `Retro: <datum>` vorhanden. Profil `feature`: fehlt sie, call the Skill tool with "retro" zuerst. Profil `solo`: frag einmal, ob eine Retro lohnt, Antwort als `capture decision <slug> --topic "Retro" --text "<kurze Entscheidung>"`; Nein → `Retro: entfällt (solo)`.

Fertig, wenn Merge und Retro stehen und G12 protokolliert ist.

## 2. Tracker schließen

Nach der Tracker-Doku `~/Dev/agent-workflows/workflow/docs/trackers/local.md`: alle Tickets der Story `Status: resolved` (sollten es seit `/feature` sein, sonst jetzt mit Vermerk unter `## Comments`), eine Bug-Datei ebenso. Bei Tracker `github` je offenem Ticket `gh_tracker status <slug> <NN> resolved`, dazu `gh_tracker status <slug> story resolved` bzw. `bug`. `solo` hat keine Tracker-Dateien; der Schritt entfällt.

Fertig, wenn keine Ticket- oder Bug-Datei des Spaces mehr ohne `Status: resolved` ist.

## 3. Lektionen und nächster Schritt

- **Mit Wiki** (`~/Dev/Wiki/CLAUDE.md` existiert), nach dessen Regeln: Lektion, wenn `CONTEXT.md` oder Retro etwas Übertragbares enthalten (mit PR und Commit als Verweis, kein Code, keine Secrets); neue Risiken; Projektseite mit nächstem Schritt; DEC, die sich als ergänzungsbedürftig erwiesen hat, nur als Vorschlag an den Menschen.
- **Ohne Wiki:** Lektionen hat `/retro` schon in `docs/agents/lessons.md` abgelegt, Risiken liegen in `docs/agents/risks.md`; hier nichts Neues schreiben.
- Nichts Übertragbares: keine Lektion erzwingen.

Fertig, wenn der Mensch weiß, wo Lektion und nächster Schritt stehen (Pfad oder "keine").

## 4. Lokale Unterlagen prüfen

Prüfe, dass die freigegebenen Änderungen im Zielbranch liegen. Private Notizen, Gate-Protokolle, Sitzungen und Archivdaten bleiben lokal. Keine zusätzlichen Commits oder PRs für Aufzeichnungen erstellen. Liegen im Worktree noch nicht gesicherte Änderungen, melde sie dem Menschen und stoppe vor dem Abbau.

## 5. Space abbauen (G13)

`space.py teardown <slug>`. Das Werkzeug prüft je Worktree (nichts uncommittet, Branch gemergt, mit Remote nichts ungepusht) und bricht mit einer Liste ab, statt zu fragen. Bei Abbruch: `capture gate <slug> G13 fail --by skript --note "<probleme>"`, Probleme dem Menschen zeigen und lösen, dann erneut; `--force` nur auf seine ausdrückliche Ansage (Antwort als Entscheidung mit `--gate G13`). Das Werkzeug löscht Worktrees, gemergte Branches und die Space-Datenbank und verschiebt den Space-Ordner nach `<worktree_root>/.archive/<slug>/`. Danach erreicht `capture` den Space nicht mehr; das bestandene G13 steht als Event `teardown` in `.archive/<slug>/space.json`.

Fertig, wenn das Werkzeug mit Exit 0 antwortet. Melde: Story bzw. Bug bzw. Änderung, PR, Lektion (Pfad oder "keine").

## 6. Nächste Welle

Nur `feature`: hat die Story Nachfolger im `## Story-Schnitt` (jetzt unter `.archive/<slug>/CONTEXT.md`), führe Schritt 2b aus `~/Dev/agent-workflows/workflow/skills/feature/SKILL.md` aus, Herkunft `/done`. Gestapelte Nachfolger, die schon laufen, setzen ihren Branch im PR-Schritt selbst um. Fertig, wenn der Mensch gewählt hat oder es keinen Nachfolger gibt.
