---
name: pr
description: "Pull Request anlegen oder einen PR-Body schreiben. Use when the user wants a pull request, says 'PR', 'pushen und PR', or a flow reaches the PR step: prüft Pushreife, schreibt den Body nach Matts Vorlage oder der Prosa-Regel je Repo, fragt einmal, legt den PR an (lokal als Datei neben den Tickets, mit Remote per gh) und verknüpft ihn mit Spec, Tickets oder Bug."
argument-hint: "Repo oder Worktree, wenn nicht eindeutig"
---

# PR

Der Push ist die Entscheidung des Menschen (G11); du stellst die Frage an der richtigen Stelle. Ohne sein Ja passiert nichts. Den Merge macht immer der Mensch (G12).

Werte aus `WORKFLOW_CONFIG` (Fallback `config/workflow.toml`) (Repo, dann Profil, dann `[defaults]`): `base`, `fetch`, `check`, `pr_template`, `pr_budget_*`. Ziel ist `base`; mit Remote nach `git fetch origin` dessen `origin/<base>`.

Gate-Protokoll, Entscheidungen, optionale private Exporte, Preflight und Tracker `github` (`capture`, `gh_tracker`): Abschnitt „Protokoll, Artefakte, Tracker `github`“ in `~/Dev/agent-workflows/workflow/skills/feature/PROFILES.md`. `<slug>` ist der Space, `<feature-root>` sein Ordner.

## 1. Pushreife (G10)

0. **Gestapelt:** Steht `Gestapelt auf:` oder `Basis:` in der `CONTEXT.md`, prüfe, ob der Branch der Vorgänger-Story schon im Ziel liegt. Nicht gemergt: sag dem Menschen, dass der PR auf den Merge der Story wartet, `herdr notification show "<slug>: PR wartet auf Story <id>" --sound request`, und hör auf. Gemergt: Branch auf das Ziel umsetzen, ohne die Commits des Vorgängers; der Abzweigpunkt steht in `space.json` unter `repos.<key>.stacked_on.commit`:

   ```bash
   git fetch origin   # nur mit Remote
   git rebase --onto <ziel> <abzweig-commit> <branch>
   ```

   Danach `Gestapelt auf: … (umgesetzt <datum>)` in die `CONTEXT.md`.
1. Im Worktree: `git status` sauber, `git log <base>..HEAD --oneline` nicht leer, `check` des Repos grün (steht auch in der `CLAUDE.local.md`). Rot heißt: Befund an den Worker (in `solo`: selbst reparieren), nicht pushen.
2. `CONTEXT.md` je Profil:
   - `feature`: letzte Review-Runde ohne offene Befunde, `Story:` vorhanden, alle Tickets `Status: resolved`, `Abnahme:` vorhanden. Bug-Space: `Bug:` und `Fix:` vorhanden, Bug-Datei `resolved`.
   - `solo`: Review ohne offene Befunde oder `Review: keiner`.
   Fehlt etwas, nenne es und hör auf.
3. **Commits reviewbar:** `git log <base>..HEAD --format='%h %s' --shortstat`. Jeder Commit ist eine Sache, die ein Reviewer für sich prüfen kann; Review-Runden, die denselben Code nachbessern, werden vor dem Push zusammengefasst (`git rebase` mit `fixup`/`squash`, ohne `-i` per `GIT_SEQUENCE_EDITOR`). Betreff imperativ, Ton wie `git log --oneline -20`. Die Trailer `Space:` und `Ticket:` bleiben dabei stehen. Nach dem Push nur noch nach Rückfrage umschreiben (Force-Push).
4. **Auf dem aktuellen Ziel:** mit Remote `git fetch origin`. Liegt das Ziel nicht unter `HEAD`, rebase darauf; Konflikte löst `/merge-conflicts`. Bringt der Branch eine Migration mit und hat das Ziel seit dem Abzweig neue Migrationen bekommen: die eigenen nach der Doku des Repos (`docs/agents/`, `CLAUDE.md`) neu erzeugen, als Fixup in den Commit der Migration, gegen die Datenbank des Spaces anwenden. Danach `check` wie in Punkt 1.
5. **Klein und allein mergebar:** `python3 ~/Dev/agent-workflows/workflow/scripts/pr_size.py <worktree> --tickets <anzahl tickets>` (`solo` und Bugfix: `--tickets 1`). Ergebnis: `capture gate <slug> G8 pass|fail --by skript --note '<JSON: zeilen, budget_zeilen, tickets, budget_tickets, ueber_budget>'`. `ueber_budget: true` heißt: nicht pushen, dem Menschen einen Schnitt vorschlagen (`/feature` Schritt 3b, in `solo` den Wechsel zu `/feature`); pusht er trotzdem, steht der Grund in der `CONTEXT.md` und seine Antwort als Entscheidung mit `--topic "Budget" --gate G8`. Allein mergebar: der Branch ist auf dem aktuellen Ziel grün, und was nach dem Merge sichtbar ist, darf so live gehen. Mehrere Repos: jeder PR verträgt den alten Stand der anderen; Schnittstellen zuerst.

Ergebnis G10: `capture gate <slug> G10 pass --by agent`; fehlt ein Punkt, `capture gate <slug> G10 fail --by agent --note "<fehlende Punkte>"`, bevor nachgebessert wird.

Fertig, wenn alle Punkte stehen und G10 protokolliert ist.

## 2. Body schreiben

- `pr_template = "matt"`: Vorlage und Regeln in [TEMPLATE.md](TEMPLATE.md) (Summary mit dem kleinsten Visual, Evidence vorher und nachher, Merge Danger mit Door und Blast Radius). Begriffe aus `GLOSSARY.md`. Merge Danger sagt auch, was nach dem Merge für Nutzer sichtbar ist; bei einer Story aus einem Schnitt nennt der Body den Schnitt und die nächste Story.
- `pr_template = "prose"`: drei bis acht Sätze ohne Überschriften.
- Für beide Vorlagen nur freigegebene, überprüfbare Ergebnisse verwenden. Keine lokalen Pfade, Sitzungslinks oder Aufzeichnungen aufnehmen.

In beiden Fällen: Story, Bug oder (in `solo`) die Änderung nennen, keine Em-Dashes, Tests nur als gelaufen nennen, wenn sie in dieser Session liefen. Body nach `<worktree_root>/<slug>/pr-body.md`, unter 4000 Zeichen (`wc -m`). Titel: Imperativ, höchstens 72 Zeichen, Ton wie `git log --oneline -20` des Repos.

Fertig, wenn Titel und Body dastehen und der Mensch sie gesehen hat.

## 3. Fragen, ablegen

Frag genau einmal: Mit Remote "Branch `<branch>` nach `<ziel>` pushen und den gezeigten PR öffnen?", ohne Remote "Den gezeigten PR-Entwurf lokal ablegen?" Die Antwort: `capture decision <slug> --topic "Push" --text "<kurze Entscheidung>" --gate G11`, dann `capture gate <slug> G11 pass --by mensch` bzw. bei Nein `fail`; bei Nein passiert sonst nichts. Bei Ja:

1. Den freigegebenen Titel und den Inhalt von `pr-body.md` auf vertrauliche Angaben prüfen. `capture preflight <feature-root>/pr-body.md` ausführen. Bei Treffern anhalten und den Entwurf bereinigen.
2. Ablegen:

   - **Ohne Remote** (`fetch = false`): nach der Tracker-Doku `~/Dev/agent-workflows/workflow/docs/trackers/local.md` liegt der Body als `pr-body.md` im Feature-Root neben Spec und Tickets und nennt deren Nummern. Den lokalen Merge nach `<base>` macht der Mensch. `PR: lokal (<pfad zu pr-body.md>)` in die `CONTEXT.md`.
   - **Mit Remote, Tracker `local`:** `git push -u origin <branch>`, dann `gh pr create --base <base> --head <branch> --title "<titel>" --body-file <pfad zu pr-body.md>`. `PR: <url>` in die `CONTEXT.md`.
   - **Mit Remote, Tracker `github`:** `git push -u origin <branch>`, dann `gh_tracker pr <slug> <repo-key> --title "<titel>" --body-file <feature-root>/pr-body.md` (hängt `Closes #<story>` bzw. den Bug und die Ticketliste an), dann `gh_tracker pr-state <slug> <repo-key>`. `PR: <url>` in die `CONTEXT.md`.

Fertig, wenn der Body liegt bzw. der PR existiert und die Zeile `PR:` steht. Melde dem Menschen Pfad oder URL.

## 4. Nächste Welle

Nur `feature`: gehört die Story zu einem Schnitt (`## Story-Schnitt` mit Stories, die auf diese warten), führe Schritt 2b aus `~/Dev/agent-workflows/workflow/skills/feature/SKILL.md` aus, Herkunft `/pr`. Fertig, wenn der Mensch gewählt hat und die gewählten Spaces grillen.
