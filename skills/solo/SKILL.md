---
name: solo
description: "Eine winzige Änderung ohne Planung (Profil solo): Text in einer Sprachdatei, zwei, drei Zeilen Pipeline, ein offensichtlicher Einzeiler. Ein Worktree, ein Claude, Check, hartes Budget, optional Codex-Review, Commit, PR, danach /done. Wächst die Änderung, geht es mit /feature weiter."
argument-hint: "<repo> <slug> für einen neuen Space; <slug> oder leer im laufenden Space"
disable-model-invocation: true
---

# Solo

Für Änderungen, die keinen großen Workflow brauchen: Text in einer Sprachdatei ändern, zwei, drei Zeilen in einer Pipeline, ein offensichtlicher Einzeiler. Kein Grillen, keine Spec, keine Tickets, kein Orchestrator. Alles andere ist `/feature` (oder `/bugfix`, wenn die Ursache erst gefunden werden muss).

Werkzeug, Konfiguration und Layout: `~/Dev/agent-workflows/workflow/skills/feature/PROFILES.md`. Werkzeugaufrufe: `python3 ~/Dev/agent-workflows/workflow/tools/space.py <kommando> …`. Der Stand liegt im Space (`space.json`, `CONTEXT.md`); jeder Aufruf: Lage ermitteln, fälligen Schritt nennen, ausführen, aufhören. Gate-Protokoll, Entscheidungen, Commit-Trailer und Preflight (`capture`): Abschnitt „Protokoll, Artefakte, Tracker `github`“ in PROFILES.md. Solo schreibt nur G5, G6 (mit Reviewer), G8 und über `/pr` und `/done` G10 bis G13.

Prüfe zuerst `test "${HERDR_ENV:-}" = 1`; schlägt das fehl, sag es und hör auf.

## 1. Lage ermitteln

1. **Space:** Argument `<repo> <slug>`: `<worktree_root>/<slug>/space.json`. Argument `<slug>`: ebenso. Ohne Argument: liegt `$PWD` unter `worktree_root`, ist der Space-Ordner `<worktree_root>/<slug>/`. Profil `feature` in `space.json`: falscher Skill, verweise auf `/feature <slug>`.
2. **Commit:** `git log <base>..HEAD --oneline` im Worktree.
3. **PR:** Zeile `PR:` in der `CONTEXT.md`; gemergt, wenn der Branch im Basis-Branch liegt.

| Lage | Schritt |
|---|---|
| kein Space | 2 Eignung und Space |
| Space, kein Commit | 3 Ändern und prüfen |
| Commit, kein PR | 4 Review und PR |
| PR gemergt | `/done` |

Nenne Lage und Schritt in einem Satz, dann führe ihn aus.

## 2. Eignung und Space

1. **Eignung:** Beschreib die Änderung in einem Satz und nenne Datei und geschätzte Zeilen. Solo passt nur, wenn die Änderung ohne Rückfragen zur Absicht klar ist, eine Stelle betrifft und weit unter `pr_budget_lines` des Profils `solo` bleibt. Sonst: sag, warum nicht, schlag `/feature` oder `/bugfix` vor und hör auf.
2. Slug vom Menschen, kebab-case, englisch; Repo-Schlüssel aus `[repos]` der Konfiguration. Fehlt etwas, schlag es vor und lass es bestätigen.
3. Review: Frag einmal, ob ein Codex-Reviewer mitläuft. Empfiehl ihn, wenn die Änderung Verhalten ändert (Pipeline, Code); bei reinem Text nicht.
4. `space.py solo <repo> <slug>`, mit `--review`, wenn gewünscht. `warnung` und `notes` der Antwort weitergeben; eine Zeile `preflight-hook:` heißt, der Pre-Commit-Hook fehlt: dem Menschen melden.
5. In die `CONTEXT.md` (Skeleton vom Werkzeug): `Repo: <repo-key>`, die Änderung in einem Satz, Datei. Die Antwort zum Reviewer aus Punkt 3: `capture decision <slug> --topic "Reviewer" --text "<kurze Entscheidung>"`.
6. Den Claude im Space starten (Agent aus `space.json`, Rolle `worker`):

   ```bash
   herdr agent wait <agent> --until idle --timeout 60000
   herdr agent prompt <agent> "/solo <slug>"
   herdr agent wait <agent> --until working --timeout 15000
   ```

   Meldet das letzte `wait` `working`, sag dem Menschen, in welchem Pane es läuft, und hör auf. Schlägt ein Schritt fehl, sag ihm, dass er dort `/solo <slug>` tippt.

## 3. Ändern und prüfen

Du bist der Claude im Worktree und änderst selbst.

1. Lies die `CONTEXT.md`, die `CLAUDE.local.md` des Worktrees und die betroffene Datei. Ändere genau das, was die `CONTEXT.md` beschreibt. Ein Fix mit Seam bekommt einen Regressionstest, der vorher rot war.
2. `check` aus der `CLAUDE.local.md` laufen lassen. Rot durch deine Änderung: reparieren. Rot schon vorher: dem Menschen melden, nicht reparieren.
3. **Budget:** `python3 ~/Dev/agent-workflows/workflow/scripts/pr_size.py <worktree> --tickets 1` (vor dem Commit zusätzlich `git diff --stat` lesen, das Skript misst committete Änderungen; nach dem Commit erneut messen und `capture gate <slug> G8 pass|fail --by skript --note '<JSON: zeilen, budget_zeilen, tickets, budget_tickets, ueber_budget>'`). Bei `ueber_budget: true` oder wenn die Änderung sich als mehr als eine Stelle herausstellt: anhalten, dem Menschen sagen, dass das kein Solo mehr ist, und `/feature` vorschlagen. Den Solo-Space baut er dann mit `space.py teardown <slug> --force` ab, nur auf seine ausdrückliche Ansage; seine Antwort ist eine Entscheidung mit `--topic "Umfang"`.
4. Commit: ein Commit, Betreff imperativ, Ton wie `git log --oneline -20` des Repos, `git commit --trailer "Space: <slug>" --trailer "Ticket: 01"`, nie mit `--no-verify`. Meldet der Pre-Commit-Hook einen Fund, behebst du ihn und committest erneut. Bei privaten Aufzeichnungen anhalten und dem Menschen melden. Dann `capture gate <slug> G5 pass --by agent --note "<commit-hash>"` (rot oder ohne Commit: `fail` mit Grund vor dem nächsten Versuch).

Fertig, wenn `check` grün ist, das Budget eingehalten und der Commit steht.

## 4. Review und PR

1. Hat der Space einen Reviewer (`space.json`, Rolle `reviewer`): Call the Skill tool with "review", Maßstab ist der Satz aus der `CONTEXT.md`. Berechtigte Befunde setzt du selbst um (hier gibt es keinen Orchestrator), danach erneut; G6 je Runde protokolliert `/review`. Ohne Reviewer: `Review: keiner` in die `CONTEXT.md`.
2. Call the Skill tool with "pr" (G10, G11). Den Merge macht der Mensch.

Fertig, wenn `/pr` die Zeile `PR:` geschrieben hat. Sag dem Menschen: nach dem Merge `/done <slug>`.
