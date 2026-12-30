# Der Entwicklungs-Workflow: Konzept und Ablauf

Wie der Workflow funktioniert und warum er so gebaut ist. Einrichten: `setup.md`. Alle Befehle auf einen Blick: `cheatsheet.md`. Vertrag für Werkzeug und Konfiguration: `space-tool.md`. Agentenartefakte und Gate-Protokoll: `agent-artifacts.md`. Tracker `github`: `github-tracker.md`.

## 1. Zwei Schichten

Matt Pococks Skills (`mattpocock-skills`, Repo `mattpocock/skills`) sind die Basis. Sie werden als Plugin in Claude Code und Codex installiert und bleiben unverändert; dieses Repo enthält keine Kopie davon. Darüber liegt die eigene Schicht: Skills, die Schritt für Schritt durch einen Fluss führen und Matts Skills per Skill-Tool rufen (`grilling`, `domain-modeling`, `tdd`, `diagnosing-bugs`) oder den Menschen bitten, sie zu tippen (`to-spec`, `to-tickets`, `wayfinder`; die sind bei Matt nur vom Menschen aufrufbar).

Warum kein Fork: ein Fork driftet beim ersten Release ab. Wo die eigene Schicht von Matt abweicht, ist sie benannt: Reviewer auf einem anderen Modell über Herdr statt Subagents desselben Modells, lokaler Tracker im Feature-Root, ein Skill für Merge-Konflikte (bei Matt in v1.3.0 entfernt). Einige Texte sind von Matts Skills abgeleitet; welche, steht in `NOTICE.md`.

Die eigene Schicht hat elf Skills:

| Skill | Rolle | Aufruf |
|---|---|---|
| `workflow` | Router: welcher Skill passt, Phasengrenzen, Rollen | Mensch |
| `feature` | Stepper durch den vollen Fluss (Profil `feature`) | Mensch |
| `solo` | Stepper für winzige Änderungen (Profil `solo`) | Mensch |
| `bugfix` | reproduzierbarer Bug bis Fix, Regressionstest, Review, PR | Mensch |
| `analyze` | Vorfall mit offener Ursache: Belege, Hypothesen, Bug-Befund | Mensch |
| `review` | Review auf einem anderen Modell, Zwei-Achsen-Brief | Mensch und Skills |
| `pr` | Pushreife, Body nach Vorlage, eine Frage, PR anlegen | Mensch und Skills |
| `retro` | Verbesserungen an der Umgebung des Agenten | Mensch und Skills |
| `done` | Abschluss: Merge protokollieren, Tracker, Lektionen, Abbau | Mensch und Skills |
| `merge-conflicts` | Konflikte nach Absicht lösen | Mensch |
| `workflow-setup` | Einrichtung und Prüfung | Mensch |

## 2. Zwei Profile

| | `feature` | `solo` |
|---|---|---|
| Für | alles, was Planung braucht | nur winzige Änderungen: Text in einer Sprachdatei, zwei, drei Zeilen Pipeline, ein offensichtlicher Einzeiler |
| Werkzeug | `stage1`, `stage2`, `context`, `recycle`, `teardown` | `solo`, `teardown` |
| Agenten | Orchestrator, je Repo Worker und Codex-Reviewer | ein Claude, Codex-Reviewer optional |
| Planung | Grillen, Schnitt, Spec, Tickets | keine |
| Budget | `pr_budget_lines`, `pr_budget_tickets` aus `[defaults]` bzw. Repo | eigenes, kleines Budget in `[profiles.solo]`, ein Ticket |
| Gates | G1 bis G13 | G5, G8, G10 bis G13; G6 nur mit Reviewer |

Solo ist keine Abkürzung für Features. Wächst eine Solo-Änderung über ihr Budget oder über eine Stelle hinaus, hält der Skill an und schlägt `/feature` vor.

## 3. Drei Orte für Zustand

**Tracker** (`tracker` in der Konfiguration, `local` oder `github`): Spec, Tickets, Bugs und PR-Body als Markdown im Feature-Root `<worktree_root>/<slug>/` (`trackers/local.md`). Bei `github` spiegelt `tools/gh_tracker.py` diese Dateien als Issues mit Sub-Issues, Abhängigkeiten, Status-Labels und optional Project, legt den PR je Story und Repo an und liest seinen Zustand (`github-tracker.md`); die lokalen Dateien bleiben die Arbeitsfassung der Agenten. Was über die Session hinaus gelten soll, steht dort. Die Story ist der Anker eines Features.

**Repo oder Overlay**: was der Agent beim Programmieren braucht (`GLOSSARY.md`, `docs/adr/`, `CODING_STANDARDS.md`, `docs/agents/`). Ob die Agentendoku committet wird, sagt `agent_docs` je Repo. Bei `overlay` liegt sie unter `overlays/<repo>/` dieses Repos und wird per `scripts/overlay.py` in jeden Worktree gelinkt, ausgeblendet über `info/exclude`. Die Skills finden sie so immer am selben Ort.

**Wiki, optional**: Produkt- und Cross-Repo-Entscheidungen (DEC), Risiken, Lektionen, Projektseite. Gilt nur, wenn `~/Dev/Wiki/CLAUDE.md` existiert. Ohne Wiki: Entscheidungen als ADR in `docs/adr/`, Lektionen in `docs/agents/lessons.md`, Risiken in `docs/agents/risks.md`.

Der Space selbst (`space.json`, `CONTEXT.md`) ist das Gedächtnis der laufenden Arbeit. Agenten werden geleert und neu gebrieft; die `CONTEXT.md` bleibt.

## 4. Der Fluss im Profil `feature`

`/feature` ist ein Stepper ohne eigenen Zustand: bei jedem Aufruf liest er Tracker und Space, nennt den fälligen Schritt und führt genau diesen aus.

Die Einheit ist Matts Spec: eine User Story, ein Space, ein PR je Repo. Jeder PR muss allein in den Basis-Branch mergebar sein, was in `release_branch` liegt, gilt als live. Deshalb wird zweimal vertikal geschnitten: das Vorhaben in Stories, die Story in Tickets.

```mermaid
flowchart TD
  A["1 Space anlegen: stage1"] -->|G1 Startsperre| B["2 Grillen"]
  B -->|G2 Verständnis, Mensch| C["3 Schnitt in Stories"]
  C -->|G3 Zustimmung, Mensch| D["4 DEC, wenn nötig"]
  D --> E["5 Spec und Tickets"]
  E -->|G4 Ticket-Prüfliste| F["6 Materialisieren: stage2"]
  F --> L
  subgraph L["7 je Ticket"]
    L1["Worker: tdd, check, Commit"] -->|G5| L2["Review durch Codex"]
    L2 -->|G6| L3["Handprüfung"]
    L3 -->|G7| L4["Größenwächter pr_size.py"]
    L4 -->|G8| L5["recycle, context"]
  end
  L --> G["7b Abnahme der Story"]
  G -->|G9| H["8 PR"]
  H -->|G10 Pushreife, G11 Freigabe| I["Merge durch den Menschen"]
  I -->|G12| J["9 Retro"]
  J --> K["10 Done: Tracker, teardown"]
  K -->|G13| Z(["Space archiviert"])
```

1. **Space anlegen.** `space.py stage1` legt nur einen Orchestrator an, ohne Worktree, weil Branch und betroffene Repos Ergebnis der Planung sind. Die Session, die grillt, bleibt Orchestrator; so bleiben die Begründungen Primärquelle.
2. **Grillen** mit Matts `grilling` und `domain-modeling`. Fakten holt der Agent selbst, Entscheidungen trifft der Mensch; Glossar und ADRs wachsen mit.
3. **Schnitt.** Passt das Vorhaben nicht ins Budget, wird es in Stories geschnitten, jede allein live-fähig. Schwer Umkehrbares kommt in die erste Story. Jede weitere Story bekommt ihren eigenen Space; Folgestories können gestapelt auf den Branch eines Vorgängers mit offenem PR starten.
4. **DEC**, nur für Produkt- oder Cross-Repo-Entscheidungen.
5. **Spec und Tickets** mit Matts `to-spec` und `to-tickets`. Jedes Ticket ist ein Tracer Bullet durch alle Schichten, die es braucht, nie nach Schicht, Worker oder Repo geschnitten.
6. **Materialisieren** mit `space.py stage2`: Worktrees, Ports, Space-Datenbank, Worker, Reviewer.
7. **Umsetzen**, ein Ticket nach dem anderen. Der Worker treibt `tdd` und committet lokal, Codex reviewt, der Orchestrator prüft von Hand und misst die Größe. Nach jedem Ticket werden Worker und Reviewer geleert (`recycle`), und der Orchestrator misst seinen eigenen Füllstand (`context`).
8. **Abnahme**: Review der ganzen Story gegen alle Akzeptanzkriterien.
9. **PR**: Pushreife prüfen, Body schreiben, genau einmal fragen. Den Merge macht der Mensch.
10. **Retro** und **Done**: Umgebung verbessern, Tracker schließen, `space.py teardown`.

### Warum immer ein Orchestrator

Der Implementierer trägt den meisten Kontextdruck (suchen, schreiben, debuggen); Orchestrierung und Entscheidungen würden ihn verwässern. Der Orchestrator hält die Begründungen aus dem Grillen, bewertet Review-Befunde und meldet Pushreife. Er implementiert nie. Einzel- und Cross-Repo unterscheiden sich nur in der Zahl der Worker.

### Warum der Reviewer ein anderes Modell ist

Fehler, die ein Modell beim Schreiben macht, übersieht es beim Lesen eher als ein anderes. Deshalb läuft der Reviewer als eigener Herdr-Agent auf `reviewer_kind` (Codex), mit Matts Zwei-Achsen-Schema: **Standards** (dokumentierte Standards plus Smell-Baseline nach Fowler) und **Spec** (setzt der Diff um, was Story und Ticket verlangen, nicht mehr und nicht weniger). Die Befunde bewertet der Orchestrator, nie der Implementierer.

### Kontext-Hygiene

Nach jedem Ticket werden Worker und Reviewer geleert, nicht erst ab einer Schwelle. Den Orchestrator misst `space.py context`; über `context_threshold` bittet er den Menschen um `/clear` und `/feature <slug>`. Die Messung liest den sichtbaren Bildschirmtext; erkennt sie nichts, ist der Wert `null`, und das wird gemeldet, nicht geraten.

## 5. Der Fluss im Profil `solo`

`/solo <repo> <slug>` prüft zuerst die Eignung, dann `space.py solo` (ein Worktree, ein Claude, mit `--review` ein Codex-Reviewer). Der Claude ändert, lässt `check` laufen, misst mit `pr_size.py --tickets 1`, lässt optional reviewen, committet und ruft `/pr`. Nach dem Merge `/done` mit `teardown`.

## 6. Gates

Jedes Gate-Ergebnis, auch `fail` vor dem nächsten Versuch, schreibt der Skill, dem das Gate gehört, mit `tools/capture.py gate <slug> Gn pass|fail|skip --by mensch|agent|skript` nach `space.json` → `gates`; die Spalte Protokoll nennt Skill und `--by`. Das Protokoll setzt nichts durch, es macht sichtbar, was geprüft wurde.

Wer was durchsetzt, ehrlich getrennt: **Code** heißt, ein Skript misst oder verweigert. **Skill** heißt, die Anweisung steht in einer SKILL.md und wirkt nur, wenn der Agent ihr folgt; nichts hindert einen Agenten technisch daran, sie zu übergehen. **Mensch** heißt, die Entscheidung folgt nicht aus Fakten.

| Gate | Zeitpunkt | Prüfung | Durchgesetzt von | Bei Rot | Protokoll |
|---|---|---|---|---|---|
| G1 Startsperre | Space anlegen | Vorgänger gemergt, oder genau einer mit offenem PR (dann gestapelt) | Skill `feature` | kein Space, fehlende Vorgänger genannt | `feature`, `agent` (Verweigerung ohne Space nicht protokollierbar) |
| G2 Verständnis | Ende Grillen | nichts stillschweigend angenommen | **Mensch** bestätigt | weiter grillen | `feature`, `mensch`, mit Entscheidung |
| G3 Schnitt | nach dem Grillen | Schätzung gegen Budget, jede Story allein live-fähig | Orchestrator schlägt vor, **Mensch** stimmt zu | neuer Schnitt, bei Nebel `wayfinder` | `feature`, `mensch`, mit Entscheidung |
| G4 Ticket-Prüfliste | vor dem Schreiben der Tickets | höchstens `pr_budget_tickets`, keine Schicht allein, Kriterien aus Nutzersicht | Skill `feature` | zurück zum Schnitt bzw. zu `to-tickets` | `feature`, `agent` |
| G5 Ticket gebaut | Ende Worker-Auftrag | testgetrieben, `check` grün, lokaler Commit | Skill `feature` (Worker) | Worker arbeitet weiter oder fragt | `feature`, `bugfix`, `solo`, `agent`, Commit-Hashes |
| G6 Review | nach jedem Commit-Stand | zwei Achsen, Runde ohne offene Befunde | Skill `review`, Codex findet, Orchestrator bewertet | Befund wird Auftrag | `review` je Runde, `agent`, Review-Datei |
| G7 Handprüfung | nach dem Review | Kriterien im laufenden Stack, Zustand in der Space-Datenbank | Skill `feature` (Orchestrator) | Auftrag an den Worker | `feature`, `agent`, `handpruefung/` |
| G8 Größenwächter | nach jedem Ticket, vor dem Push | Code-Zeilen und Ticketzahl gegen Budget | **Code** misst (`scripts/pr_size.py`, Feld `ueber_budget`); Anhalten per Skill | offene Tickets in neue Story; in `solo` Wechsel zu `/feature` | `feature`, `bugfix`, `solo`, `pr`, `skript`, JSON von `pr_size.py` |
| G9 Story-Review | alle Tickets fertig | ganze Story gegen alle Kriterien | Skill `review` | Befund wird Auftrag | `review`, `agent`, Review-Datei |
| G10 Pushreife | vor dem Push | sauber, `check` grün, Review ohne Befunde, Tickets geschlossen, rebased, Budget, allein mergebar | Skill `pr` | kein Push | `pr`, `agent` |
| G11 Push-Freigabe | nach G10 | eine Frage | **Mensch** | nichts passiert | `pr`, `mensch`, mit Entscheidung |
| G12 Merge | nach dem PR | menschliches Review und Merge | **Mensch** | Nacharbeit im Space | `done`, `mensch`, sobald der Merge sichtbar ist |
| G13 Abbau | Abschluss | nichts uncommittet, Branch gemergt, nichts ungepusht | **Code**: `space.py teardown` verweigert mit Exit 1 (außer `--force`); Merge- und Retro-Prüfung vorher im Skill `done` | Abbau verweigert | `done`, `skript`; `pass` schreibt `teardown` selbst in `gates` im archivierten `space.json` |

Die Gates G2, G3, G11 und G12 sind bewusst menschlich. Der Mensch merged. Jede menschliche Entscheidung (G2, G3, strittige Befunde, G11, Stapel- und Wellenwahl, Änderung am Umfang) steht in Kurzform über `capture.py decision` in `space.json` → `decisions`.

## 7. Lokale Nachweise

Die Gate-Ergebnisse und Entscheidungen liegen im Space. Ein zusätzlicher [Export](agent-artifacts.md) benötigt eine ausdrückliche Auswahl und speichert Rohtexte und gefilterte Texte getrennt außerhalb von Git. Sitzungen werden nur nach gesonderter Auswahl gelesen.

Worker-Commits tragen die Trailer `Space: <slug>` und `Ticket: <NN>`. `space.py` versucht, den Preflight-Hook im gemeinsamen Git-Verzeichnis einzurichten. Er prüft die für den Commit vorgemerkten Dateien. Die abschließende Prüfung auf interne Namen und vertrauliche Inhalte bleibt beim Menschen.

## 8. On-Ramps

**Bugfix** für einen reproduzierbaren Bug: Space wie `feature`, Bug-Datei im Feature-Root, ein Worker mit Matts `diagnosing-bugs` (erst eine enge, rot-fähige Rückkopplung, dann Hypothesen, Regressionstest vor dem Fix), Review, PR, Retro. Wächst der Fix über das Budget, wird der Umbau eine Story.

**Analyze** für einen Vorfall mit offener Ursache: Quellen sichern, Zeitachse mit Belegen, Hypothesen mit Status. Ergebnis ist ein Bug-Befund (und bei Bedarf eine Risiko-Notiz), damit die Analyse eine Session überlebt; `/bugfix` übernimmt ihn.

**Merge-Konflikte**: Primärquellen beider Seiten, Auflösung nach Absicht, nie abbrechen, nie Verhalten erfinden, Checks, abschließen.

## 9. PR-Beschreibungen

Standard ist Matts Vorlage (`skills/pr/TEMPLATE.md`): Summary als kleinstes Visual, Evidence vorher und nachher, Merge Danger mit One-Way- oder Two-Way-Door und Blast Radius. Je Repo umschaltbar auf Prosa (`pr_template = "prose"`). Tests gelten nur als gelaufen, wenn sie liefen.

## 10. Was bewusst nicht drin ist

Keine Änderung an Matts Skills und keine Kopie davon außer den in `NOTICE.md` genannten Dateien. Kein Einbau von `triage`, `wayfinder` oder `implement-spec` in die Stepper; sie bleiben verfügbar. Kein Branch-Wechsel im Space: eine Story, ein Space. Kein automatischer Push und kein automatischer Merge. Andere Harnesses nur über das Agent-Skills-Format.

## 11. Quellen

Matt Pocock, Skills for Real Engineers, Repo https://github.com/mattpocock/skills (v1.3.1). Werkzeugvertrag: `space-tool.md`. Drittkomponenten und Lizenzen: `../NOTICE.md`.
