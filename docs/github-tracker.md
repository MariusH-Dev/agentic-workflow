# GitHub-Tracker

Adapter für den Tracker `github`: `tools/gh_tracker.py`. Er spiegelt Spec und Tickets eines Spaces nach GitHub Issues, verknüpft sie als Sub-Issues und Abhängigkeiten, pflegt Status und Project und legt den einen PR je Story und Repo an. Er arbeitet nur über die GitHub CLI `gh` (REST über `gh api`, Projects über `gh project`). Die lokalen Dateien im Feature-Root (`spec.md`, `tickets/NN-slug.md`) bleiben die Arbeitsfassung der Agenten; GitHub ist das sichtbare Register.

Aufruf: `python3 ~/Dev/agent-workflows/workflow/tools/gh_tracker.py <kommando> …`, Antwort JSON, Exit 0 Erfolg, 1 verweigert (`abbruch`, `probleme`), 2 Aufruffehler. Gib nur die für das gewählte Ziel benötigten Rechte frei. Bei klassischen Tokens für private Repositories kann das `repo` und für optionale Projects zusätzlich `project` bedeuten. Fehlt ein Scope, meldet der Adapter ihn als Problem (`fehlender_scope`), statt still zu überspringen.

## Konfiguration

```toml
[profiles.feature]
tracker        = "github"        # oder "local"
github_project = 1               # optional: Nummer des Projects (Owner = Owner des Repos)

[repos.app]
github = "owner/name"            # Pflicht bei tracker = "github"
```

## Inhalte vor der Veröffentlichung prüfen

`publish` prüft alle Titel und Texte im ausgewählten Stapel vor dem ersten Schreibzugriff. `pr` prüft den Titel und den fertigen PR-Text. Bei einem Treffer der [Textfilter](agent-artifacts.md) verweigert der Adapter die Übertragung und meldet Regel und Zeile. Prüfe trotzdem selbst auf interne Namen, Projektbezüge und andere schützenswerte Informationen. Die Veröffentlichung als Issue ist unabhängig von der späteren Freigabe eines Code-Pushs.

## Zuordnung

| Lokal | GitHub |
|---|---|
| `spec.md` (Story) | Issue mit Label `story`, Body = Spec, Marker `<!-- wf:<slug>:story -->` |
| `tickets/NN-slug.md` | Issue mit Label `ticket`, Sub-Issue der Story, Marker `<!-- wf:<slug>:NN -->` |
| `**Blocked by:** 01, 02` | Abhängigkeit „blocked by“ (REST `issues/{n}/dependencies/blocked_by`) |
| `**Status:** ready-for-agent \| claimed \| resolved` | Label `status:<wert>`; `resolved` schließt das Ticket (completed) |
| Bug-Datei `bugs/<slug>.md` | Issue mit Label `bug`, Marker `<!-- wf:<slug>:bug -->` |
| PR je Story und Repo | `gh pr create --head <branch> --base <base>`, Body mit `Closes #<story>` und Ticketliste |
| Project (optional) | jedes Issue als Item; Feld `Status`: ready-for-agent → `Todo`, claimed → `In Progress`, resolved → `Done` |

Die Zuordnung steht in `<space>/tracker.json` (`{"repo": "owner/name", "story": 12, "tickets": {"01": 13}, "bug": null, "pr": {"app": 14}, "project_items": {...}}`). Geht sie verloren, findet `sync` die Issues über die Marker wieder.

## Kommandos

- `labels <repo-key>`: Labels `story`, `ticket`, `bug`, `status:ready-for-agent`, `status:claimed`, `status:resolved` anlegen, wenn sie fehlen.
- `publish <slug> <repo-key>`: Story und alle Tickets anlegen oder aktualisieren (Titel, Body, Labels), Sub-Issues und Abhängigkeiten setzen, Items ins Project. Idempotent: ein zweiter Lauf legt nichts doppelt an. Bug-Spaces: Bug-Datei statt Spec.
- `status <slug> <ticket|story|bug> <ready-for-agent|claimed|resolved>`: Label tauschen, bei `resolved` schließen, Project-Feld setzen, die Zeile `**Status:**` der lokalen Datei mitziehen.
- `pr <slug> <repo-key> --title TEXT --body-file PATH [--draft]`: PR anlegen oder, wenn es für den Branch schon einen gibt, Titel und Body aktualisieren. Hängt `Closes #<story>` und die Ticketliste an, wenn sie fehlen. Setzt keinen Merge, keinen Auto-Merge.
- `pr-state <slug> <repo-key>`: Zustand (`OPEN`/`MERGED`/`CLOSED`), Checks (`gh pr checks`), Review-Entscheidung.
- `sync <slug> <repo-key>`: Zuordnung aus den Markern wiederherstellen und Abweichungen zwischen lokalen Dateien und Issues melden, ohne etwas zu überschreiben.

## Grenzen

- Sub-Issues und Issue-Abhängigkeiten sind REST-Endpunkte von GitHub; ändert GitHub sie, meldet der Adapter den Fehler mit Statuscode.
- Der Adapter merged nie. Merge bleibt beim Menschen (G12).

## Präzisierungen (Implementierung)

- `tracker.json` trägt zusätzlich `ids` (Issue-Nummer → REST-ID; Sub-Issues und Abhängigkeiten verlangen `sub_issue_id` bzw. `issue_id` als REST-ID, nicht Nummer und nicht die GraphQL-`id` aus `gh issue list --json id`) und `project` (Cache von Project-ID, Feld-ID `Status` und Options-IDs). `project_items`: Issue-Nummer → Item-ID. Jede Änderung wird sofort atomar geschrieben.
- Issues werden per `gh api -X POST repos/{o}/{r}/issues` angelegt (liefert Nummer und REST-ID in einem Aufruf), geändert mit `gh issue edit` (nur bei Abweichung), geschlossen mit `gh issue close --reason completed`. Vor dem Anlegen sucht `publish` den Marker; eine verlorene `tracker.json` erzeugt also keine Duplikate. Sub-Issues und „blocked by“ werden vorher gelesen (GET) und nur fehlende gesetzt.
- Status-Label und Project-Feld nur, wenn die Datei eine Zeile `**Status:**` hat; Tickets ohne Zeile gelten als `ready-for-agent`. `status <slug> <NN|story|bug> <wert>`; die lokale Zeile wird auch bei GitHub-Fehlern nachgezogen.
- `publish`, `status`, `sync` verweigern, wenn der aufgelöste `tracker` nicht `github` ist. `publish` verweigert ein anderes Repo als das in `tracker.json`.
- Fehler einzelner Schritte brechen den Lauf nicht ab: Exit 1 mit `probleme` und dem bisher Erreichten; ein erneuter Lauf holt den Rest nach. Fehlender Scope (`missing required scopes`, `INSUFFICIENT_SCOPES`): Problem `fehlender_scope: <scope> …`, Feld `fehlender_scope`, weitere Project-Aufrufe im selben Lauf entfallen.
- `pr`: offener PR für den Branch → `gh pr edit`; nur gemergter → verweigert; sonst `gh pr create`. Branch und Basis aus `space.json`. Liegt der PR in einem anderen Repo als die Issues, lautet die Referenz `owner/name#N`. Ticketliste mit Marker `<!-- wf:<slug>:tickets -->`; ein vorhandenes `Closes|Fixes|Resolves #<story>` zählt. `--draft` wirkt nur beim Anlegen.
- `pr-state`: `state`, `draft`, `review`, `checks` (`gh pr checks --json name,state,bucket,link`, Exit 1/8 sind kein Fehler), `checks_summe` je Bucket.
- `sync` schreibt nur `tracker.json` und meldet `abweichungen` (Titel, Body ohne Marker, Status-Label, offen/geschlossen) und `fehlt`.
