---
name: feature
description: "Ein Feature von der Idee bis zum Abschluss, Schritt für Schritt (Profil feature): grillen, Schnitt in Stories, DEC, Story, Tasks, Space, Umsetzung mit Worker und Codex-Review, Handprüfung, Größenwächter, Abnahme, PR, Retro, Abschluss. Ermittelt bei jedem Aufruf den Stand und führt den nächsten Schritt aus."
argument-hint: "Slug des Features (kebab-case, englisch); leer, wenn du schon im Space bist; list zeigt alle laufenden Spaces zur Auswahl"
disable-model-invocation: true
---

# Feature

Du führst ein Feature durch den Hauptfluss des Profils `feature`. Der Fluss ist länger als eine Session, deshalb speicherst du nichts selbst: der Stand liegt im Tracker (Spec, Tickets, Status; lokal nach `~/Dev/agent-workflows/workflow/docs/trackers/local.md`, bei `tracker = "github"` zusätzlich als Issues gespiegelt) und im Space (`space.json`, `CONTEXT.md`). Jeder Aufruf: Lage ermitteln, fälligen Schritt nennen, genau diesen ausführen, aufhören.

Werkzeug, Konfiguration, Layout und `CONTEXT.md`-Zeilen: [PROFILES.md](PROFILES.md). Alle Werkzeugaufrufe in der Form `python3 ~/Dev/agent-workflows/workflow/tools/space.py <kommando> …`. Gate-Protokoll, Entscheidungen, optionale private Exporte, Commit-Trailer, Preflight und Tracker `github` (`capture`, `gh_tracker`): Abschnitt „Protokoll, Artefakte, Tracker `github`“ in [PROFILES.md](PROFILES.md); jedes Gate unten schreibst du dort mit `capture gate`, jede Entscheidung des Menschen mit `capture decision`.

Kleine Änderungen ohne Planung (Text in einer Sprachdatei, zwei, drei Zeilen Pipeline, ein offensichtlicher Einzeiler) laufen nicht hier, sondern über `/solo`. Ist das Vorhaben offensichtlich so klein, sag das und schlag `/solo` vor, bevor du einen Space anlegst.

Die Einheit ist Matts Spec: eine User Story, ein Space, ein PR je Repo. Jeder PR muss allein in den Basis-Branch mergebar sein; was in `release_branch` (Standard `main`) liegt, gilt als live. Deshalb wird zweimal vertikal geschnitten: das Vorhaben in Stories (Schritt 3b), die Story in Tickets (Schritt 5).

Der Orchestrator implementiert nie. Er schneidet Aufträge, promptet Worker und Reviewer, bewertet Befunde, prüft von Hand und meldet Pushreife; Code schreiben, testen und committen die Worker.

Stand einer Story aus einem Schnitt: **offen** (noch kein PR), **PR offen** (Zeile `PR:` in der `CONTEXT.md` ihres Spaces, Branch noch nicht im Basis-Branch), **gemergt** (Branch im Basis-Branch, `git merge-base --is-ancestor <branch> <base>`).

Mehrere Spaces laufen parallel, und der Mensch springt zwischen ihnen. Wartest du auf ihn (Rückfrage, Entscheidung, ein Skill, den er tippen muss, Pushreife), zeig es an: `herdr notification show "<slug>: <worum es geht>" --sound request`.

Prüfe zuerst `test "${HERDR_ENV:-}" = 1`. Schlägt das fehl, sag, dass du nicht in Herdr läufst, und hör auf.

## 0. Übersicht: `list`

Mit dem Argument `list` (oder `--all`): `space.py list` (bzw. `list --all`, dann auch `.archive/`). Je Space dazu Zeile `Story:` und `Gestapelt auf:` aus der `CONTEXT.md`, Titel der Spec, Stand der Tickets aus dem Feature-Root und ob die Agenten leben (`space.py status <slug>`). Bei `tracker = "github"` je Space mit Story zusätzlich `gh_tracker sync <slug> <repo-key>`; Abweichungen kommen in die Tabelle. Tabelle: Slug, Profil, Stufe, Story, gestapelt auf, fälliger Schritt (aus der Tabelle in Abschnitt 1, ohne die Tickets im Detail zu laden), Agenten. Dann fragen, mit welchem Slug es weitergeht, und mit diesem Slug in Abschnitt 1 einsteigen. Ist der Herdr-Workspace zu: das Werkzeug kennt kein Wiederöffnen; sag es dem Menschen, `stage1` und `stage2` nicht wiederholen.

## 1. Lage ermitteln

1. **Space:** Mit Argument: `<worktree_root>/<argument>/space.json`. Ohne Argument: liegt `$PWD` unter `worktree_root`, ist der Space-Ordner `<worktree_root>/<slug>/`. Gibt es keinen: Schritt 2. Profil `solo` in `space.json`: falscher Skill, verweise auf `/solo <slug>` und hör auf. Steht `Bug:` in der `CONTEXT.md`, ist es ein Bug-Space (das Werkzeug briefet Orchestratoren beim Start und nach `recycle` mit `/feature`): sag dem Menschen, dass er `/bugfix <slug>` tippt (nur vom Menschen aufrufbar), und hör auf.
2. **Stufe:** `stage` in `space.json`: `1` (nur Orchestrator) oder `2` (materialisiert).
3. **Story:** Zeile `Story: <id>` in der `CONTEXT.md`. Sie steht erst, wenn Schritt 5 die Story geschrieben hat. `Backlog: <id>` ist nur der Ausgangspunkt (Story aus einem Schnitt) und zählt nicht.
4. **Tickets:** `tickets/NN-<slug>.md` im Feature-Root. Frontier = Tickets mit `Status: ready-for-agent`, deren `Blocked by` nur `resolved` nennt.
5. **PR:** Zeile `PR:` in der `CONTEXT.md`; gemergt, wenn der Branch im Basis-Branch liegt.
6. **Tracker `github`:** nach einer Unterbrechung oder ohne `tracker.json` im Feature-Root, sobald die Story veröffentlicht ist: `gh_tracker sync <slug> <repo-key>`. Maßgeblich für die Lage bleiben die lokalen Dateien; Abweichungen meldest du.

Daraus der fällige Schritt, der erste Treffer gewinnt:

| Lage | Schritt |
|---|---|
| kein Space | 2 Space anlegen |
| Stufe 1, `CONTEXT.md` ohne `## Ergebnis der Grilling-Session` | 3 Grillen |
| Stufe 1, Grilling-Ergebnis da, keine Zeile `Schnitt:` | 3b Schnitt |
| Stufe 1, `Schnitt:` da, keine Zeile `DEC:` | 4 DEC |
| Stufe 1, keine Story | 5 Story und Tasks |
| Stufe 1, Story da | 6 Materialisieren |
| Stufe 2, Frontier nicht leer oder Ticket `claimed` | 7 Umsetzen |
| Stufe 2, alle Tickets `resolved`, keine Zeile `Abnahme:` | 7b Abnahme |
| Stufe 2, `Abnahme:` da, kein PR | 8 PR |
| PR offen oder gemergt, keine Zeile `Retro:` | 9 Retro |
| PR gemergt, Retro vermerkt | 10 Abschluss |

Nenne dem Menschen Lage und Schritt in zwei Sätzen, dann führe ihn aus.

## 2. Space anlegen

Nur, wenn es keinen gibt. Rolle hier: du legst an, startest den Orchestrator, hörst auf; gesteuert wird aus dem Space heraus.

1. Der Slug kommt vom Menschen und steht ab jetzt fest: kebab-case, englisch, er wird Space-Ordner, Agentenname und Branch `<branch_prefix><slug>`. Fehlt er oder ist er kein Slug, schlag einen vor und lass ihn bestätigen.
2. **Startsperre (G1)**, nur mit Backlog-ID: lies die Vorgänger der Story (`Blocked by` im `## Story-Schnitt` der `CONTEXT.md`, aus der sie stammt, gegebenenfalls unter `.archive/`) und ihren Stand.
   - Alle gemergt: der Space zweigt normal vom Basis-Branch ab.
   - Genau einer nicht gemergt, und der hat einen offenen PR: gestapelt. Seinen Branch liest du aus seinem `space.json`. Merke Branch und Story-ID für Punkt 4 und Schritt 6.
   - Sonst: kein Space. Nenne die fehlenden Vorgänger und hör auf. Ohne Space gibt es kein Protokoll; G1 `fail` steht dann nur in deiner Antwort.
3. `space.py stage1 <slug> --no-handoff`. Das Briefing kommt aus diesem Skill, nicht vom Werkzeug. Meldet die Antwort `warnung`, gib sie in einem Satz weiter; angelegt ist trotzdem. Danach G1: `capture gate <slug> G1 pass --by agent --note "<alle Vorgänger gemergt | gestapelt auf <branch> (Story <id>)>"`, ohne Backlog-ID `capture gate <slug> G1 skip --by agent --note "kein Backlog"`.
4. Ergänze `<worktree_root>/<slug>/CONTEXT.md` (das Skeleton schreibt das Werkzeug): `Repo: <repo-key aus $PWD>`, falls genannt `Backlog: <id>` (nicht `Story:`, sonst überspringt die Lage das Grillen), gestapelt zusätzlich `Basis: <branch> (Story <id>)`, dazu in einem Satz, was der Mensch will. Das ist alles, was der Orchestrator vom Anlegen erfährt.
5. Starte den Orchestrator; Agentenname und Pane stehen in der Antwort von `stage1` bzw. in `space.json` unter `agents.orch`. Ein Slash-Befehl, den Herdr ins Pane tippt, kommt dort an wie vom Menschen getippt.

   ```bash
   herdr agent wait <agent> --until idle --timeout 60000
   herdr agent prompt <agent> "/feature <slug>"
   herdr agent wait <agent> --until working --timeout 15000
   ```

   Meldet das letzte `wait` den Zustand `working`, sag dem Menschen in einem Satz, dass das Grillen im Pane `<pane>` läuft, und hör auf. Schlägt ein Schritt fehl (Rechteabfrage, `agent_not_ready`, Zeitüberschreitung), sag ihm, dass er dort `/feature <slug>` tippt. Fertig, wenn der Orchestrator arbeitet oder der Hinweis gegeben ist.

## 2b. Nächste Welle

Kein Schritt der Lage-Tabelle: `/pr` ruft ihn, wenn der PR einer Story aufgeht, und `/done`, wenn sie gemergt ist.

1. Nachfolger der Story: Stories im `## Story-Schnitt`, deren `Blocked by` diese Story nennt, je Nachfolger seine Vorgänger mit Stand. Kandidat aus `/pr`: alle Vorgänger gemergt außer dieser Story, deren PR jetzt offen ist; der Space wird gestapelt. Kandidat aus `/done`: alle Vorgänger gemergt; der Space zweigt normal ab. Stories, die schon in einer `CONTEXT.md` unter `worktree_root` stehen (`Backlog:` oder `Story:`), fallen raus. Kein Kandidat: der Schritt ist leer.
2. Eine Frage an den Menschen: Liste mit Story-Nummer, Titel, Slug-Vorschlag und ob gestapelt. Er wählt ab oder ändert Slugs. Seine Entscheidung in Kurzform: `capture decision <slug> --topic "Nächste Welle" --text "<kurze Entscheidung>"` in diesem Space, solange er offen ist (Herkunft `/pr`); ist er schon abgebaut (Herkunft `/done`), in jedem neu angelegten Space.
3. Für jede gewählte Story Schritt 2 ab Punkt 3, mit `Backlog: <id>`, `Repo:` wie in diesem Space und bei gestapelten Stories `Basis: <branch dieser Story> (Story <id dieser Story>)`.

Fertig, wenn jeder gewählte Space angelegt ist und sein Orchestrator arbeitet.

## 3. Grillen

Du bist der Orchestrator in Stufe 1. Die Session, die grillt, bleibt der Orchestrator; so bleiben die Begründungen Primärquelle.

1. Nenne vor der ersten Frage die Doku-Pfade, damit `domain-modeling` dorthin schreibt statt nach `$PWD`: bei `agent_docs = "overlay"` liegen `GLOSSARY.md` und `docs/adr/` unter `~/Dev/agent-workflows/workflow/overlays/<repo>/`, bei `committed` im Haupt-Checkout (`checkout` des Repos). Lies das Glossar vor dem Grillen.
2. Steht `Backlog: <id>` in der `CONTEXT.md`, lies die Story aus dem `## Story-Schnitt` und eine vorhandene Spec mit Tickets und nimm sie als Ausgangspunkt: gegrillt wird nur, was dort offen, widersprüchlich oder zu grob ist. Call the Skill tool twice, for "grilling" and "domain-modeling". Grille, bis die Frontier leer ist. Fakten holst du selbst aus Repo und, wenn eingerichtet, Wiki; Entscheidungen trifft der Mensch.
3. Schreibe das Ergebnis in die `CONTEXT.md` unter `## Ergebnis der Grilling-Session`: Ziel, Entscheidungen mit Begründung, Umfang und Nicht-Umfang, betroffene Repos (Schlüssel aus `[repos]`).

4. **G2:** Frag den Menschen, ob das Ergebnis das geteilte Verständnis trifft. Seine Antwort: `capture decision <slug> --topic "Verständnis" --text "<kurze Entscheidung>" --gate G2`. Bestätigt: `capture gate <slug> G2 pass --by mensch`. Korrigiert oder verneint: `capture gate <slug> G2 fail --by mensch`, weiter grillen.

Fertig, wenn der Mensch das geteilte Verständnis bestätigt hat (G2) und Entscheidung und Gate protokolliert sind. Ändert der Mensch später den Umfang, ist das eine Entscheidung mit `--topic "Umfang"`.

## 3b. Schnitt

Passt das Vorhaben in einen PR, der allein mergebar ist? Budget: `pr_budget_lines` (geänderte Zeilen Code ohne Tests, Generiertes und Doku) und `pr_budget_tickets` aus der Konfiguration.

1. Schätze aus dem Grilling-Ergebnis, wie viele Tracer Bullets das Vorhaben braucht und welche Schichten sie berühren. Ein gemergter PR ähnlicher Art ist der Vergleich (`git log --shortstat`, `pr_size.py` auf einem alten Branch).
2. Passt es: nenne die Schätzung und lass den Menschen zustimmen (G3), dann `Schnitt: eine Story` in die `CONTEXT.md`.
3. Passt es nicht: schlag einen Schnitt in Stories vor, nummeriert, mit Titel, `Blocked by` und dem, was nach dem Merge live sichtbar ist. Jede Story ist eine vertikale Scheibe und darf allein live gehen. Ein Zwischenstand ohne sichtbaren Nutzen ist nur erlaubt, wenn er nichts Bestehendes ändert (neue API ohne Oberfläche, Standardwert, der das alte Verhalten erhält). Schwer Umkehrbares (Migration, die Daten umbaut, neues ADR) kommt in die erste Story. Ein Feature-Flag nur, wenn sich ein Teil anders nicht ausliefern lässt, und nur nach Rückfrage. Iteriere, bis der Mensch zustimmt (G3). Jede Antwort auf einen Vorschlag: `capture decision <slug> --topic "Schnitt" --text "<kurze Entscheidung>" --gate G3`; abgelehnt: `capture gate <slug> G3 fail --by mensch`, dann neuer Vorschlag; zugestimmt: `capture gate <slug> G3 pass --by mensch`.
4. Nach Zustimmung: die erste Story läuft in diesem Space weiter. Die übrigen hältst du unter `## Story-Schnitt` fest, je Story Titel, ein Absatz aus dem Grilling-Ergebnis und `Blocked by`. Schneide das Grilling-Ergebnis auf die erste Story zu. Dann `Schnitt: <n> Stories`.
5. Hängen Entscheidungen an Recherche, Prototyp oder fehlenden Fakten, ist das kein Schnitt, sondern Matts `wayfinder` mit der Liste der Stories als Ziel. Der Mensch tippt `/mattpocock-skills:wayfinder` in dieses Pane; danach weiter mit Punkt 3.

Fertig, wenn die Zeile `Schnitt:` steht.

## 4. DEC

Frag den Menschen mit deiner Empfehlung: Braucht das Feature eine DEC? Ja nur bei einer Produkt- oder Cross-Repo-Entscheidung; eine repo-lokale Technikentscheidung ist ein ADR (schon durch `domain-modeling` geschrieben), ein kleines Feature braucht nur die Story.

- Ja, mit Wiki (`~/Dev/Wiki/CLAUDE.md` existiert): DEC nach dessen Regeln. Ohne Wiki: als ADR in `docs/adr/` des führenden Repos mit der Zeile `Art: Produktentscheidung`. Pfad als `DEC: <pfad>` in die `CONTEXT.md`.
- Nein: `DEC: keine`.

Die Antwort des Menschen: `capture decision <slug> --topic "DEC" --text "<kurze Entscheidung>"`.

Fertig, wenn die Zeile steht.

## 5. Story und Tasks

Matts `to-spec` und `to-tickets` sind nur vom Menschen aufrufbar; das Skill-Tool verweigert sie. Du bereitest den Auftrag vor, der Mensch tippt den Skill in dieses Pane, du verarbeitest das Ergebnis.

1. Auftrag an `to-spec` in den Chat und unter `## Auftrag to-spec` in die `CONTEXT.md`: Tracker-Doku `~/Dev/agent-workflows/workflow/docs/trackers/local.md`, Ablage `spec.md` im Feature-Root; eine vorhandene Spec wird aktualisiert; Grundlage ist das Grilling-Ergebnis. Der Mensch tippt `/mattpocock-skills:to-spec`. Danach `Story: lokal` in die `CONTEXT.md`.
2. Auftrag an `to-tickets` ebenso: `tickets/NN-<slug>.md` im Feature-Root, Kanten als `Blocked by`. Gib Matts Schnittregeln wörtlich mit und schärfe sie: jedes Ticket ist ein schmaler, vollständiger Weg durch jede Schicht, die sein Verhalten braucht (Schema, API, Oberfläche, Tests), nie eine Schicht allein; allein vorführbar oder prüfbar; passt in ein frisches Kontextfenster; Prefactoring zuerst; Ausnahme nur der breite Umbau nach Matts expand-contract. Nie nach Worker, Schicht oder Repo schneiden. Gibt es schon Tickets: abgleichen statt anlegen (behalten, was ein Tracer Bullet ist; zu grobe aufteilen; fehlende ergänzen; überflüssige nur nach Rückfrage stilllegen, Vermerk unter `## Comments`, nie löschen; `resolved` bleibt unangetastet). Der Mensch tippt `/mattpocock-skills:to-tickets`.
3. **Ticket-Prüfliste (G4)**, bevor die Tickets geschrieben werden: höchstens `pr_budget_tickets` Tickets, sonst zurück zu 3b; kein Ticket, das nur eine Schicht baut, außer Prefactoring und expand-contract; Akzeptanzkriterien aus Nutzersicht; nach jedem Ticket ist der Branch grün und könnte so gemergt werden. Ticket-Nummern mit Titeln unter `## Tickets` in die `CONTEXT.md`. Ergebnis: `capture gate <slug> G4 pass|fail --by agent --note "<anzahl> Tickets; <verletzte Punkte>"`; `fail` vor dem Rückweg zu 3b bzw. `to-tickets`.
4. **Tracker `github`:** `gh_tracker labels <repo-key>` (einmal je Repo), dann `gh_tracker publish <slug> <repo-key>`. Danach `Story: #<nummer>` aus `zuordnung.story` statt `Story: lokal` in die `CONTEXT.md`. Bei `local` entfällt der Punkt.

Fertig, wenn Spec und Tickets im Feature-Root liegen, in der `CONTEXT.md` stehen und bei `github` veröffentlicht sind. Schritte 3 bis 5 bleiben in einem Kontextfenster; `/clear` erst danach.

## 6. Materialisieren

1. Slug ist der des Space-Ordners; `stage2` bekommt denselben.
2. `space.py stage2 <slug> <repo>… --no-handoff`, mit `--dec <pfad>`, wenn eine DEC existiert; `--no-handoff`, weil du der Orchestrator bist. Steht `Basis: <branch> (Story <id>)` in der `CONTEXT.md`, prüfe den Vorgänger erneut: PR noch offen, dann zusätzlich `--base <branch> --base-story <id>`; inzwischen gemergt, dann ohne `--base` und die Zeile löschen. Worktrees, Ports, `CLAUDE.local.md`, Overlay-Links und eine Space-Datenbank (bei `db` in der Konfiguration) legt das Werkzeug an; `warnung` und `notes` der Antwort gibst du weiter.
3. Prüfe bei `agent_docs = "overlay"`: `python3 ~/Dev/agent-workflows/workflow/scripts/overlay.py status <worktree>` zeigt die Standardpfade verlinkt.
4. Steht in `notes` der Antwort eine Zeile `preflight-hook:`, fehlt der Pre-Commit-Hook im Worktree: dem Menschen melden, bevor ein Worker committet.
5. Ergänze die `CONTEXT.md`: Worktrees, Agentennamen (aus `space.json`) und je Ticket, wer es baut. Ein Worker baut ein ganzes Ticket. Berührt ein Ticket mehrere Repos, bekommt es die Worker beider Repos, Schnittstelle zuerst, und ist erst fertig, wenn beide Teile reviewt sind.

Fertig, wenn `space.json` Stufe 2 zeigt, alle Worker idle sind und die `CONTEXT.md` die Zuordnung trägt.

## 7. Umsetzen

Du bist der Orchestrator und implementierst nicht. Ein Ticket nach dem anderen aus der Frontier:

1. Ticket auf `Status: claimed` (bei `github`: `gh_tracker status <slug> <NN> claimed`).
2. **Worker** prompten, mit `--wait`: Ticket-Titel, "What to build" (das ganze Ticket durch alle Schichten), Akzeptanzkriterien, Verweis auf `../CONTEXT.md` und die Standards-Doku (PROFILES.md), und wörtlich: `Call the Skill tool with "tdd"`. Typecheck und Einzeltests laufend, am Ende einmal `check` aus der `CLAUDE.local.md`, lokal committen mit `git commit --trailer "Space: <slug>" --trailer "Ticket: <NN>"`, nie mit `--no-verify`; meldet der Pre-Commit-Hook einen Fund, beheben und erneut committen. Bei privaten Aufzeichnungen anhalten und melden. Rückmeldung nur Commit-Hashes und offene Punkte. Rückfragen stellt der Worker in seiner Antwort und hält an. Fertig gebaut (G5) heißt: `check` grün und committet.
3. Antwort lesen. **G5:** `capture gate <slug> G5 pass --by agent --note "<NN>: <commit-hashes>"`; fehlt Commit oder grüner `check`, `fail` mit dem Grund, bevor der nächste Prompt rausgeht. Fragt der Worker: entscheiden oder den Menschen fragen (dessen Antwort als Entscheidung protokollieren), die Antwort als nächster Prompt.
4. **Review (G6):** Call the Skill tool with "review" für den committeten Stand. Berechtigte Befunde als nächster Auftrag an den Worker, strittige an den Menschen, verworfene mit Grund in die `CONTEXT.md`. Wiederholen, bis eine Runde ohne offene Befunde steht. Gate und Entscheidungen je Runde protokolliert `/review`.
5. **Handprüfung (G7)** im laufenden Stack: Startbefehle aus der `CLAUDE.local.md` des Worktrees (eigene Ports, eigene Datenbank). Kriterien mit Oberfläche über die Playwright-CLI, immer aus dem Feature-Root: `playwright-cli -s=<slug> open <url> --config ~/Dev/agent-workflows/workflow/playwright/cli.config.json --headed`; lesen mit `snapshot` und `find <text>`, handeln mit `click <ref>`, `fill <ref> <text>`, Beleg mit `screenshot --filename=<feature-root>/handpruefung/<ticket>.png`, am Ende `-s=<slug> close`; feste Logins mit `--profile=$HOME/Dev/.browser/<profil>`. Reine API-Kriterien per curl gegen die laufende API. Gespeicherten Zustand in der Datenbank des Spaces gegenprüfen. Ein Fehler ist ein Auftrag an den Worker; ein Bestandsfehler außerhalb des Umfangs wird nach Rückfrage ein Bug im Tracker. Ergebnis: `capture gate <slug> G7 pass|fail --by agent --evidence <feature-root>/handpruefung --note "<NN>"`; `fail` vor dem Auftrag an den Worker.
6. **Größenwächter (G8):** `python3 ~/Dev/agent-workflows/workflow/scripts/pr_size.py <worktree> --tickets <anzahl tickets>` je Worktree, dann `capture gate <slug> G8 pass|fail --by skript --note '<JSON: zeilen, budget_zeilen, tickets, budget_tickets, ueber_budget>'`. Bei `ueber_budget: true` hältst du an und schlägst vor, die offenen Tickets in eine neue Story unter `## Story-Schnitt` zu verschieben; dieser Space geht mit dem Erreichten in 7b und 8. Das Erreichte muss allein mergebar sein. Die Antwort des Menschen ist eine Entscheidung mit `--topic "Umfang" --gate G8`.
7. Ticket auf `Status: resolved` (bei `github`: `gh_tracker status <slug> <NN> resolved`), Akzeptanzkriterien abgehakt, Eintrag unter `## Erledigt`.
8. **Kontext leeren, nach jedem Ticket:** Worker schreibt vorher seinen Stand in die `CONTEXT.md`, dann `space.py recycle <slug> <agent_key>` und `space.py recycle <slug> <agent_key>-rev`. Danach `space.py context <slug>` für dich selbst: `over: true` heißt, du sagst dem Menschen, dass er `/clear` und `/feature <slug>` tippt, und hörst auf; `used_percent: null` meldest du und machst weiter. Sonst nächstes Ticket. Mehrere Worker bekommen parallel je ein Ticket, wenn die Frontier es hergibt und die Tickets keine Datei teilen.

Fertig, wenn alle Tickets `resolved` sind und der letzte Review und die letzte Handprüfung ohne offene Befunde waren. Cross-Repo: Schnittstellen-Änderungen nur nach Rückfrage.

## 7b. Abnahme

1. **Story-Review (G9):** Call the Skill tool with "review", Fixpunkt der Basis-Branch, Maßstab die ganze Story mit allen Akzeptanzkriterien (`spec.md`), dazu Grilling-Ergebnis und Annahmen der `CONTEXT.md`.
2. Abnahme in der Zielumgebung, wenn die Story ändert, was erst dort sichtbar wird: nach dem Playbook des Repos (`docs/agents/`), Belege nach `<feature-root>/abnahme-<datum>/`, Rückbau danach. Sonst entfällt sie, mit Grund in der `CONTEXT.md`.
3. `Abnahme: <datum>` in die `CONTEXT.md`.

Fertig, wenn das Story-Review ohne offene Befunde ist (G9, protokolliert von `/review`) und die Zeile steht.

## 8. PR

Call the Skill tool with "pr" (Pushreife G10, Freigabe durch den Menschen G11). Fertig, wenn `/pr` die Zeile `PR:` geschrieben hat. Den Merge macht der Mensch (G12).

## 9. Retro

Call the Skill tool with "retro". Fertig, wenn die Befunde abgelegt sind und `Retro: <datum>` in der `CONTEXT.md` steht.

## 10. Abschluss

Call the Skill tool with "done" (Merge G12, Tracker, Abbau G13). Steht unter `## Story-Schnitt` eine offene Story, ist sie der nächste Schritt: nenne sie dem Menschen mit `/feature <slug>` und `Backlog: <id>`. Fertig, wenn der Space abgebaut ist.
