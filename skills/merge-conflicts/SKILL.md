---
name: merge-conflicts
description: "Konflikte eines laufenden Merge oder Rebase lösen: Primärquellen beider Seiten verstehen, jeden Hunk nach Absicht auflösen, Checks laufen lassen, abschließen. Nie abbrechen, nie Verhalten erfinden."
argument-hint: "Worktree, wenn nicht der aktuelle"
disable-model-invocation: true
---

# Merge-Konflikte

> Abgeleitet von `resolving-merge-conflicts` aus mattpocock/skills v1.2.3 (in v1.3.0 entfernt), MIT-Lizenz, Copyright (c) 2026 Matt Pocock. Angepasst: die fünf Schritte ins Deutsche übertragen und um Fertig-Kriterien, Basis-Branch aus der Konfiguration, Rückfrage bei brechenden Formatänderungen, generierte Dateien und Push-Regel erweitert.

Gilt für `git merge`, `git rebase`, `git cherry-pick` mit Konflikten.

## 1. Lage

`git status`, `git log --oneline --graph -20 HEAD MERGE_HEAD` (bei Rebase: `REBASE_HEAD`, `git rebase --show-current-patch`), Liste der Konfliktdateien. Basis-Branch des Repos: `base` in `WORKFLOW_CONFIG` (Fallback `config/workflow.toml`). Eine Konfliktauflösung, die ein bestehendes Payload- oder Schnittstellenformat ändert, ist eine brechende Änderung und braucht die Rückfrage beim Nutzer, bevor du weitermachst.

Fertig, wenn du beide Seiten benennen kannst: welche Commits von "ours", welche von "theirs", und was das Ziel des Merge ist.

## 2. Primärquellen je Konflikt

Für jede Konfliktdatei beide Seiten bis zur Absicht zurückverfolgen: Commit-Nachrichten (`git log -p <datei>` beider Seiten), die Story oder das Ticket im Tracker, die DEC oder das ADR, die `CONTEXT.md` des Spaces. Erst wenn du sagen kannst, warum jede Seite geändert hat, löst du auf.

Fertig, wenn je Konflikt beide Absichten in einem Satz dastehen.

## 3. Hunks auflösen

Beide Absichten erhalten, wo es geht. Sind sie unvereinbar, gewinnt die Seite, die dem Ziel des Merge entspricht; der Trade-off kommt in die Commit-Nachricht. Kein neues Verhalten erfinden. Immer auflösen, nie `--abort`; wer abbrechen will, ist der Nutzer. Generierte Dateien (Migrationen, Lockfiles, Snapshots) nicht von Hand mischen: eine Seite nehmen und neu erzeugen. Private Aufzeichnungen gehören nicht in die Auflösung.

Fertig, wenn `git diff --check` leer ist und keine Konfliktmarker mehr im Baum sind (`git grep -n '^<<<<<<<'`).

## 4. Checks

Die Checks des Repos finden und laufen lassen, in dieser Reihenfolge: Build oder Typecheck, Tests, Format. Bekannte Baseline-Fehler des Repos sind keine Merge-Schäden. Was der Merge gebrochen hat, reparierst du; was vorher schon rot war, meldest du.

Fertig, wenn die Checks den Stand vor dem Merge erreichen oder übertreffen.

## 5. Abschließen

Nur die geprüften Konfliktdateien stagen, `git merge --continue` oder `git rebase --continue` bis zum Ende, nie mit `--no-verify`; meldet der Pre-Commit-Hook (Preflight) einen Fund, gehört er zur Auflösung. Bei einem Rebase jeden weiteren Konflikt nach demselben Schema. Commit-Nachricht nennt das Ziel und die Trade-offs. Nicht pushen; das entscheidet der Nutzer, `/pr` fragt ihn.

Fertig, wenn `git status` sauber ist und `git log` den Merge oder die rebasten Commits zeigt. Melde dem Nutzer je Konflikt eine Zeile: Datei, gewählte Auflösung, Grund.
