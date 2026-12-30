---
name: bugfix
description: "Einen reproduzierbaren Bug bis zum Fix führen (Profil feature): Space mit Orchestrator, Bug im Tracker, Matts Diagnose-Schleife mit Regressionstest durch einen Worker, Codex-Review, PR, Retro."
argument-hint: "Symptom, Bug-ID bzw. Pfad aus dem Tracker oder Slug eines laufenden Bug-Spaces"
disable-model-invocation: true
---

# Bugfix

Für einen Bug, der reproduzierbar ist oder es werden kann. Ist die Ursache offen und ein Fix nicht in Sicht, ist `/analyze` der Einstieg. Ist der Fix offensichtlich und ein Einzeiler, ist es `/solo`. Der Fluss endet mit Fix, Regressionstest, Review und PR.

Der Fluss läuft über zwei Sessions: die, die den Space anlegt, und den Orchestrator im Space, der ab dann steuert. Der Stand liegt im Tracker (Bug-Datei, Status) und im Space (`space.json`, `CONTEXT.md`). Jeder Aufruf: Lage ermitteln, fälligen Schritt nennen, genau diesen ausführen, aufhören. Der Orchestrator implementiert nie; Diagnose und Fix macht der Worker.

Prüfe zuerst `test "${HERDR_ENV:-}" = 1`; schlägt das fehl, sag es und hör auf. Werkzeug, Konfiguration und Layout: `~/Dev/agent-workflows/workflow/skills/feature/PROFILES.md`. Tracker-Doku: `~/Dev/agent-workflows/workflow/docs/trackers/local.md`, bei `tracker = "github"` zusätzlich `~/Dev/agent-workflows/workflow/docs/github-tracker.md`. Werkzeugaufrufe: `python3 ~/Dev/agent-workflows/workflow/tools/space.py <kommando> …`. Gate-Protokoll, Entscheidungen, optionale private Exporte, Commit-Trailer, Preflight und Tracker `github` (`capture`, `gh_tracker`): Abschnitt „Protokoll, Artefakte, Tracker `github`“ in PROFILES.md. Dieser Fluss schreibt G5, G6 (über `/review`), G8 und über `/pr` und `/done` G10 bis G13.

## 1. Lage ermitteln

1. **Space:** Argument ein Slug: `<worktree_root>/<slug>/space.json`. Argument eine Bug-ID: Zeile `Bug: <id>` in `<worktree_root>/*/CONTEXT.md`. Ohne Argument: liegt `$PWD` unter `worktree_root`, ist der Space-Ordner `<worktree_root>/<slug>/`. Keine Treffer: kein Space.
2. **Stufe:** `stage` in `space.json`.
3. **Bug:** Zeile `Bug: <id>` in der `CONTEXT.md`.
4. **Fix:** Zeile `Fix: <commit>`.
5. **PR:** Zeile `PR:`; gemergt, wenn der Branch im Basis-Branch des Repos liegt (`git merge-base --is-ancestor <branch> <base>`).

| Lage | Schritt |
|---|---|
| kein Space | 2 Space anlegen |
| Stufe 1, keine Zeile `Bug:` | 3 Bug im Tracker |
| Stufe 1, Bug da | 4 Materialisieren |
| Stufe 2, keine Zeile `Fix:` | 5 Diagnose und Fix |
| `Fix:` da, kein PR | 6 Review und PR |
| PR offen oder gemergt, keine Zeile `Retro:` | 7 Retro |
| PR gemergt, Retro vermerkt | `/done` |

Nenne dem Menschen Lage und Schritt in zwei Sätzen, dann führe ihn aus.

## 2. Space anlegen

Nur, wenn es keinen gibt. Rolle hier: du legst an, startest den Orchestrator, hörst auf.

1. Doppelte vermeiden: offene Tickets und Bugs nach dem Kern des Symptoms durchsuchen (Fehlertext, Paketname; `grep` über `<worktree_root>/*/tickets/` und `<worktree_root>/*/bugs/`, Status nicht `resolved`). Ein Treffer in einem laufenden Space ist der Anker: nenne ihn und hör auf. Ein Befund aus `/analyze` (`~/Dev/Scratch/<slug>/bug.md`) ist der Ausgangspunkt des neuen Bugs.
2. Slug vom Menschen, kebab-case, englisch, Vorschlag mit Präfix `fix-`; er wird Space-Ordner, Agentenname und Branch `<branch_prefix><slug>`. Fehlt er, schlag einen vor und lass ihn bestätigen.
3. `space.py stage1 <slug> --no-handoff`; `warnung` weitergeben.
4. `CONTEXT.md` ergänzen: `Repo: <repo-key>`, Symptom in einem Satz, bekannte Repro-Schritte, gegebenenfalls Pfad des Analyse-Befunds.
5. Orchestrator starten (Agent aus `space.json` unter `agents.orch`):

   ```bash
   herdr agent wait <agent> --until idle --timeout 60000
   herdr agent prompt <agent> "/bugfix <slug>"
   herdr agent wait <agent> --until working --timeout 15000
   ```

   Meldet das letzte `wait` `working`, sag dem Menschen in einem Satz, dass der Bugfix im Pane `<pane>` läuft. Schlägt ein Schritt fehl, sag ihm, dass er dort `/bugfix <slug>` tippt. Fertig, wenn der Orchestrator arbeitet oder der Hinweis gegeben ist.

## 3. Bug im Tracker

Du bist der Orchestrator. Bug-Datei nach der Tracker-Doku: `bugs/<slug>.md` im Feature-Root, Titel aus Nutzersicht, Repro-Schritte soweit bekannt, `**Status:** ready-for-agent`; aus einem Analyse-Befund übernimmst du Zeitachse und Hypothesen mit Status. `Bug: <slug>` in die `CONTEXT.md`. Bei `tracker = "github"`: `gh_tracker labels <repo-key>` (einmal je Repo), dann `gh_tracker publish <slug> <repo-key>`; die Issue-Nummer aus `zuordnung.bug` neben die Zeile `Bug:`.

Fertig, wenn die Bug-Datei liegt, die Zeile steht und der Bug bei `github` veröffentlicht ist.

## 4. Materialisieren

`space.py stage2 <slug> <repo> --no-handoff`. Worktree, Ports, `CLAUDE.local.md`, Overlay-Links und Space-Datenbank legt das Werkzeug an. Agentennamen aus `space.json` in die `CONTEXT.md`. Steht in `notes` eine Zeile `preflight-hook:`, fehlt der Pre-Commit-Hook: dem Menschen melden.

Fertig, wenn `space.json` Stufe 2 zeigt, Worker und Reviewer idle sind.

## 5. Diagnose und Fix

Lies die `CONTEXT.md` vollständig. Bug-Datei auf `Status: claimed` (bei `github`: `gh_tracker status <slug> bug claimed`).

Worker prompten, mit `--wait`: Bug-Titel, Repro-Schritte, Verweis auf `../CONTEXT.md`, `GLOSSARY.md`, `CODING_STANDARDS.md`, und wörtlich: `Call the Skill tool with "diagnosing-bugs"`. Die Schleife verlangt zuerst eine enge, rot-fähige Rückkopplung (ein Befehl, der auf diesen Bug rot geht), dann minimieren, Hypothesen, Instrumentierung, Regressionstest vor dem Fix, Aufräumen. Commits mit `git commit --trailer "Space: <slug>" --trailer "Ticket: <Bug-ID>"`, nie mit `--no-verify`; meldet der Pre-Commit-Hook einen Fund, beheben und erneut committen. Bei privaten Aufzeichnungen anhalten und melden. Rückmeldung: Befehl der Rückkopplung, bestätigte Hypothese, Commit-Hashes, ob ein Seam für den Regressionstest existierte. Am Ende `check` aus der `CLAUDE.local.md` grün.

**G5:** nach der Rückmeldung `capture gate <slug> G5 pass --by agent --note "<commit-hashes>"`; fehlt Commit oder grüner `check`, `fail` mit Grund, bevor der nächste Prompt rausgeht.

Ein Fix ist ein PR und bleibt klein. Nach jedem Commit-Stand `pr_size.py <worktree> --tickets 1` und `capture gate <slug> G8 pass|fail --by skript --note '<JSON: zeilen, budget_zeilen, tickets, budget_tickets, ueber_budget>'`. Meldet es `ueber_budget: true` oder baut der Fix mehrere Schichten um, hältst du an: der kleinste Fix, der das Symptom stoppt, geht als Bugfix raus, der Umbau wird nach Rückfrage eine Story über `/feature` (Antwort als Entscheidung mit `--topic "Umfang"`).

Nach der Rückmeldung: `space.py recycle <slug> <agent_key>` (der Worker schreibt vorher seinen Stand in die `CONTEXT.md`).

Fertig, wenn die ursprüngliche Rückkopplung grün ist, der Regressionstest rot war und grün ist (oder das Fehlen eines Seams in der `CONTEXT.md` steht), alle `[DEBUG-…]`-Spuren weg sind und `Fix: <commit>` mit der bestätigten Hypothese in der `CONTEXT.md` steht.

## 6. Review und PR

1. Call the Skill tool with "review". Maßstab ist die Bug-Datei statt einer Story; die Spec-Achse prüft, ob das Symptom des Nutzers behoben ist, nicht ein Nachbarsymptom. Berechtigte Befunde an den Worker, danach erneut; `Fix:` auf den neuen Commit setzen. Gate G6 und strittige Befunde protokolliert `/review`.
2. Bug-Datei auf `Status: resolved` (bei `github`: `gh_tracker status <slug> bug resolved`).
3. `space.py recycle <slug> <agent_key>-rev`.
4. Call the Skill tool with "pr". Der PR-Body nennt die Bug-ID; die bestätigte Hypothese steht unter Evidence.

Fertig, wenn `/pr` die Zeile `PR:` geschrieben hat. Den Merge macht der Mensch.

## 7. Retro

1. Call the Skill tool with "retro", mit der Frage: was hätte diesen Bug verhindert oder früher gezeigt? Fehlt ein Seam, ist das ein Kandidat für Matts `improve-codebase-architecture`.
2. Ist der Bug ein Risiko für andere Stellen oder Repos: Risiko-Notiz ins Wiki, wenn eingerichtet, sonst in `docs/agents/risks.md` des Repos.

Fertig, wenn `Retro: <datum>` in der `CONTEXT.md` steht. Nach dem Merge: `/done`.
